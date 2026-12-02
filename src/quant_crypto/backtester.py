"""Strictly causal bar-by-bar multi-token portfolio backtester (zero lookahead)."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np

from quant_crypto.cost_model import SOLANA_DEX_BASE, ExecutionCostModel


@dataclass
class MarketPanel:
    """Aligned 2D numpy panel of shape (T, N) across all assets in the universe."""

    timestamps: np.ndarray          # (T,) int64 unix seconds
    symbols: list[str]              # (N,) asset names
    open: np.ndarray                # (T, N) float64, NaN before listing / missing
    high: np.ndarray                # (T, N)
    low: np.ndarray                 # (T, N)
    close: np.ndarray               # (T, N)
    volume_usd: np.ndarray          # (T, N)
    taker_buy_ratio: np.ndarray     # (T, N) 0..1 (0.5 if unavailable)
    bar_seconds: int                # e.g. 14400 for 4h, 3600 for 1h

    @property
    def n_bars(self) -> int:
        return int(len(self.timestamps))

    @property
    def n_assets(self) -> int:
        return len(self.symbols)

    def symbol_index(self, symbol: str) -> int | None:
        try:
            return self.symbols.index(symbol)
        except ValueError:
            return None

    def slice_bars(self, start_idx: int, end_idx: int) -> "MarketPanel":
        return MarketPanel(
            timestamps=self.timestamps[start_idx:end_idx],
            symbols=list(self.symbols),
            open=self.open[start_idx:end_idx],
            high=self.high[start_idx:end_idx],
            low=self.low[start_idx:end_idx],
            close=self.close[start_idx:end_idx],
            volume_usd=self.volume_usd[start_idx:end_idx],
            taker_buy_ratio=self.taker_buy_ratio[start_idx:end_idx],
            bar_seconds=self.bar_seconds,
        )


def load_market_panel(
    csv_dir: Path,
    exclude_symbols: set[str] | None = None,
    bar_seconds: int = 14400,
) -> MarketPanel:
    """Load per-symbol OHLCV CSVs into an aligned (T, N) MarketPanel without backfilling."""
    exclude = exclude_symbols or set()
    raw_by_sym: dict[str, dict[int, dict[str, float]]] = {}
    all_ts: set[int] = set()

    for csv_path in sorted(csv_dir.glob("*.csv")):
        sym = csv_path.stem
        if sym in exclude:
            continue
        series: dict[int, dict[str, float]] = {}
        with csv_path.open("r", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                ts = int(float(row["timestamp"]))
                o = float(row["open"])
                h = float(row["high"])
                lo = float(row["low"])
                c = float(row["close"])
                v = float(row.get("volume_usd") or 0.0)
                tbuy = float(row.get("taker_buy_usd") or (v * 0.5))
                if c <= 0 or o <= 0:
                    continue
                series[ts] = {
                    "open": o,
                    "high": h,
                    "low": lo,
                    "close": c,
                    "volume_usd": v,
                    "taker_buy_ratio": (tbuy / v) if v > 0 else 0.5,
                }
                all_ts.add(ts)
        if series:
            raw_by_sym[sym] = series

    timestamps = np.array(sorted(all_ts), dtype=np.int64)
    symbols = sorted(raw_by_sym.keys())
    T, N = len(timestamps), len(symbols)

    open_a = np.full((T, N), np.nan, dtype=np.float64)
    high_a = np.full((T, N), np.nan, dtype=np.float64)
    low_a = np.full((T, N), np.nan, dtype=np.float64)
    close_a = np.full((T, N), np.nan, dtype=np.float64)
    vol_a = np.full((T, N), np.nan, dtype=np.float64)
    tbuy_a = np.full((T, N), np.nan, dtype=np.float64)

    ts_to_idx = {int(ts): i for i, ts in enumerate(timestamps)}
    for j, sym in enumerate(symbols):
        for ts, d in raw_by_sym[sym].items():
            i = ts_to_idx[ts]
            open_a[i, j] = d["open"]
            high_a[i, j] = d["high"]
            low_a[i, j] = d["low"]
            close_a[i, j] = d["close"]
            vol_a[i, j] = d["volume_usd"]
            tbuy_a[i, j] = d["taker_buy_ratio"]

    return MarketPanel(
        timestamps=timestamps,
        symbols=symbols,
        open=open_a,
        high=high_a,
        low=low_a,
        close=close_a,
        volume_usd=vol_a,
        taker_buy_ratio=tbuy_a,
        bar_seconds=bar_seconds,
    )


@dataclass
class Position:
    symbol: str
    asset_idx: int
    entry_bar: int
    entry_ts: int
    entry_price: float
    qty: float
    cost_basis_usd: float
    entry_fee_usd: float
    entry_slippage_usd: float
    entry_gas_usd: float
    highest_price: float
    stop_price: float | None = None
    trailing_atr_mult: float | None = None
    trailing_pct: float | None = None


@dataclass
class TradeRecord:
    symbol: str
    entry_ts: int
    exit_ts: int
    entry_bar: int
    exit_bar: int
    bars_held: int
    entry_price: float
    exit_price: float
    qty: float
    cost_basis_usd: float
    net_proceeds_usd: float
    net_pnl_usd: float
    return_pct: float
    total_fees_usd: float
    total_slippage_usd: float
    total_gas_usd: float
    exit_reason: str


@dataclass
class StrategyDecision:
    """Target portfolio decision emitted strictly at the close of bar t, executed at open of bar t+1."""

    target_weights: dict[int, float]           # asset_idx -> weight in [0, 1], sum <= 1.0
    stop_prices: dict[int, float | None] = field(default_factory=dict)  # initial/hard stop per asset
    trailing_pct: float | None = None          # e.g. 0.12 for 12% trailing stop from peak
    trailing_atr_mult: float | None = None     # e.g. 2.5 * ATR trailing stop
    atr_by_asset: dict[int, float] = field(default_factory=dict)
    force_rebalance: bool = False              # if False, only rotate changed slots (cuts churn!)


@dataclass
class BacktestResult:
    strategy_name: str
    initial_capital: float
    timestamps: np.ndarray
    equity_curve: np.ndarray
    cash_curve: np.ndarray
    exposure_curve: np.ndarray
    trades: list[TradeRecord]
    metrics: dict[str, float]


def compute_performance_metrics(
    timestamps: np.ndarray,
    equity: np.ndarray,
    exposure: np.ndarray,
    trades: list[TradeRecord],
    bar_seconds: int,
    initial_capital: float,
) -> dict[str, float]:
    """Compute institutional quant performance and risk statistics."""
    if len(equity) < 2:
        return {}

    bars_per_year = (365.25 * 86400.0) / bar_seconds
    rets = np.diff(equity) / np.maximum(equity[:-1], 1e-9)
    total_ret = (equity[-1] / initial_capital) - 1.0
    n_years = max((timestamps[-1] - timestamps[0]) / (365.25 * 86400.0), 1e-6)
    cagr = ((max(equity[-1], 1e-9) / initial_capital) ** (1.0 / n_years)) - 1.0 if equity[-1] > 0 else -1.0

    vol_ann = float(np.std(rets, ddof=1) * math.sqrt(bars_per_year)) if len(rets) > 1 else 0.0
    mean_ann = float(np.mean(rets) * bars_per_year)
    sharpe = (mean_ann / vol_ann) if vol_ann > 1e-12 else 0.0

    downside = rets[rets < 0.0]
    down_vol = float(np.sqrt(np.mean(downside ** 2)) * math.sqrt(bars_per_year)) if len(downside) > 0 else 0.0
    sortino = (mean_ann / down_vol) if down_vol > 1e-12 else (10.0 if mean_ann > 0 else 0.0)

    running_max = np.maximum.accumulate(equity)
    drawdowns = (equity / np.maximum(running_max, 1e-9)) - 1.0
    max_dd = float(np.min(drawdowns))
    calmar = (cagr / abs(max_dd)) if abs(max_dd) > 1e-9 else 0.0

    n_trades = len(trades)
    wins = [t for t in trades if t.net_pnl_usd > 0]
    losses = [t for t in trades if t.net_pnl_usd <= 0]
    win_rate = (len(wins) / n_trades) if n_trades > 0 else 0.0
    gross_profit = sum(t.net_pnl_usd for t in wins)
    gross_loss = abs(sum(t.net_pnl_usd for t in losses))
    profit_factor = (gross_profit / gross_loss) if gross_loss > 1e-9 else (10.0 if gross_profit > 0 else 0.0)

    avg_win_pct = float(np.mean([t.return_pct for t in wins])) if wins else 0.0
    avg_loss_pct = float(np.mean([t.return_pct for t in losses])) if losses else 0.0
    expectancy_pct = float(np.mean([t.return_pct for t in trades])) if trades else 0.0
    avg_bars_held = float(np.mean([t.bars_held for t in trades])) if trades else 0.0

    total_fees = sum(t.total_fees_usd for t in trades)
    total_slip = sum(t.total_slippage_usd for t in trades)
    total_gas = sum(t.total_gas_usd for t in trades)
    total_costs = total_fees + total_slip + total_gas
    cost_drag_pct = (total_costs / initial_capital) * 100.0

    return {
        "total_return_pct": round(total_ret * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "annual_vol_pct": round(vol_ann * 100.0, 2),
        "sharpe": round(sharpe, 3),
        "sortino": round(sortino, 3),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "calmar": round(calmar, 3),
        "n_trades": int(n_trades),
        "win_rate_pct": round(win_rate * 100.0, 2),
        "profit_factor": round(profit_factor, 3),
        "avg_win_pct": round(avg_win_pct * 100.0, 2),
        "avg_loss_pct": round(avg_loss_pct * 100.0, 2),
        "expectancy_pct": round(expectancy_pct * 100.0, 3),
        "avg_hold_hours": round(avg_bars_held * (bar_seconds / 3600.0), 1),
        "avg_exposure_pct": round(float(np.mean(exposure)) * 100.0, 1),
        "total_fees_usd": round(total_fees, 2),
        "total_slippage_usd": round(total_slip, 2),
        "total_gas_usd": round(total_gas, 2),
        "total_costs_usd": round(total_costs, 2),
        "cost_drag_pct_of_init": round(cost_drag_pct, 2),
        "final_equity_usd": round(float(equity[-1]), 2),
    }


def run_backtest(
    panel: MarketPanel,
    strategy_fn: Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None],
    strategy_name: str = "strategy",
    initial_capital: float = 2000.0,
    cost_model: ExecutionCostModel = SOLANA_DEX_BASE,
    start_bar: int = 120,
    rebalance_drift_threshold: float = 0.25,
    max_portfolio_drawdown_halt: float | None = None,
    cooldown_bars_after_stop: int = 3,
) -> BacktestResult:
    """Execute a strictly causal bar-by-bar portfolio backtest.

    Causality contract:
    1. Decisions generated at end of bar `t-1` use ONLY bars `0..t-1`.
    2. Orders from that decision execute at `open[t]` (never `close[t-1]` with peeking).
    3. Intrabar stops on bar `t` compare `low[t]` against the stop price computed at `t-1`,
       and fill at `min(open[t], stop_price)` minus adverse stop slippage.
    4. Trailing stops update at the end of bar `t` using `high[t]` / `close[t]` for bar `t+1`.
    """
    T = panel.n_bars
    if start_bar >= T - 2:
        raise ValueError(f"start_bar={start_bar} too large for panel length {T}")

    cash = float(initial_capital)
    positions: dict[int, Position] = {}
    trades: list[TradeRecord] = []
    cooldown_until: dict[int, int] = {}

    equity_curve = np.full(T - start_bar, initial_capital, dtype=np.float64)
    cash_curve = np.full(T - start_bar, initial_capital, dtype=np.float64)
    exposure_curve = np.zeros(T - start_bar, dtype=np.float64)
    out_ts = panel.timestamps[start_bar:]

    pending_decision: StrategyDecision | None = None
    peak_equity = float(initial_capital)

    def _bar_range_pct(t: int, j: int) -> float:
        c = panel.close[t, j]
        h = panel.high[t, j]
        lo = panel.low[t, j]
        if math.isnan(c) or c <= 0 or math.isnan(h) or math.isnan(lo):
            return 0.03
        return max((h - lo) / c, 0.0)

    def _bar_vol(t: int, j: int) -> float:
        v = panel.volume_usd[t, j]
        return 100_000.0 if (math.isnan(v) or v <= 0) else float(v)

    def _close_position(
        asset_idx: int,
        t: int,
        ref_price: float,
        reason: str,
        is_stop: bool = False,
    ) -> None:
        nonlocal cash
        pos = positions.pop(asset_idx)
        fill_p, net_proc, fee, slip, gas = cost_model.sell_fill(
            reference_price=ref_price,
            qty=pos.qty,
            bar_volume_usd=_bar_vol(t, asset_idx),
            bar_range_pct=_bar_range_pct(t, asset_idx),
            is_stop=is_stop,
        )
        cash += net_proc
        pnl = net_proc - pos.cost_basis_usd
        ret_pct = pnl / max(pos.cost_basis_usd, 1e-9)
        trades.append(
            TradeRecord(
                symbol=pos.symbol,
                entry_ts=pos.entry_ts,
                exit_ts=int(panel.timestamps[t]),
                entry_bar=pos.entry_bar,
                exit_bar=t,
                bars_held=t - pos.entry_bar,
                entry_price=pos.entry_price,
                exit_price=fill_p,
                qty=pos.qty,
                cost_basis_usd=pos.cost_basis_usd,
                net_proceeds_usd=net_proc,
                net_pnl_usd=pnl,
                return_pct=ret_pct,
                total_fees_usd=pos.entry_fee_usd + fee,
                total_slippage_usd=pos.entry_slippage_usd + slip,
                total_gas_usd=pos.entry_gas_usd + gas,
                exit_reason=reason,
            )
        )
        if is_stop and cooldown_bars_after_stop > 0:
            cooldown_until[asset_idx] = t + cooldown_bars_after_stop

    for t in range(start_bar, T):
        # ------------------------------------------------------------------
        # 1) Execute pending decision from bar t-1 at OPEN of bar t
        # ------------------------------------------------------------------
        if pending_decision is not None:
            dec = pending_decision
            pending_decision = None

            # Normalize weights so sum <= 1.0 and exclude cooled-down assets for new entries
            target_w: dict[int, float] = {}
            for j, w in dec.target_weights.items():
                if w <= 1e-6:
                    continue
                if j not in positions and cooldown_until.get(j, -1) > t:
                    continue
                op = panel.open[t, j]
                if math.isnan(op) or op <= 0:
                    continue
                target_w[j] = float(w)
            w_sum = sum(target_w.values())
            if w_sum > 1.0:
                target_w = {j: w / w_sum for j, w in target_w.items()}

            # First: exit positions no longer in target_w
            for j in list(positions.keys()):
                if j not in target_w:
                    op = panel.open[t, j]
                    if math.isnan(op) or op <= 0:
                        continue
                    reason = "regime_cash" if len(target_w) == 0 else "signal_rotate"
                    _close_position(j, t, float(op), reason=reason, is_stop=False)

            # Compute current total equity at OPEN of bar t
            eq_open = cash
            for j, pos in positions.items():
                op = panel.open[t, j]
                px = float(op) if (not math.isnan(op) and op > 0) else pos.highest_price
                eq_open += pos.qty * px

            # Optional rebalance of existing positions only if drift exceeds threshold (prevents fee churn!)
            if dec.force_rebalance:
                for j, pos in list(positions.items()):
                    op = panel.open[t, j]
                    if math.isnan(op) or op <= 0:
                        continue
                    cur_val = pos.qty * float(op)
                    tgt_val = eq_open * target_w[j]
                    if cur_val > tgt_val * (1.0 + rebalance_drift_threshold):
                        trim_val = cur_val - tgt_val
                        if trim_val >= cost_model.min_trade_usd:
                            trim_qty = min(trim_val / float(op), pos.qty * 0.95)
                            fill_p, net_proc, fee, slip, gas = cost_model.sell_fill(
                                float(op), trim_qty, _bar_vol(t, j), _bar_range_pct(t, j), is_stop=False
                            )
                            frac = trim_qty / pos.qty
                            pos.qty -= trim_qty
                            pos.cost_basis_usd *= (1.0 - frac)
                            cash += net_proc

            # Open new positions (or top-up if force_rebalance)
            for j, w in target_w.items():
                op = panel.open[t, j]
                if math.isnan(op) or op <= 0:
                    continue
                tgt_val = eq_open * w
                if j in positions:
                    continue  # Hold existing winner without paying swap fees to micro-adjust!
                spend = min(tgt_val, cash)
                if spend < cost_model.min_trade_usd:
                    continue
                fill_p, qty, fee, slip, gas = cost_model.buy_fill(
                    reference_price=float(op),
                    target_notional_usd=spend,
                    bar_volume_usd=_bar_vol(t, j),
                    bar_range_pct=_bar_range_pct(t, j),
                )
                if qty <= 0:
                    continue
                cash -= spend
                init_stop = dec.stop_prices.get(j)
                if init_stop is None and dec.trailing_pct is not None:
                    init_stop = fill_p * (1.0 - dec.trailing_pct)
                elif init_stop is None and dec.trailing_atr_mult is not None:
                    atr_v = dec.atr_by_asset.get(j)
                    if atr_v and atr_v > 0:
                        init_stop = fill_p - dec.trailing_atr_mult * atr_v

                positions[j] = Position(
                    symbol=panel.symbols[j],
                    asset_idx=j,
                    entry_bar=t,
                    entry_ts=int(panel.timestamps[t]),
                    entry_price=fill_p,
                    qty=qty,
                    cost_basis_usd=spend,
                    entry_fee_usd=fee,
                    entry_slippage_usd=slip,
                    entry_gas_usd=gas,
                    highest_price=fill_p,
                    stop_price=init_stop,
                    trailing_atr_mult=dec.trailing_atr_mult,
                    trailing_pct=dec.trailing_pct,
                )

        # ------------------------------------------------------------------
        # 2) Check intrabar stops on bar t using stop_price set BEFORE bar t
        # ------------------------------------------------------------------
        for j in list(positions.keys()):
            pos = positions[j]
            lo = panel.low[t, j]
            op = panel.open[t, j]
            if math.isnan(lo) or lo <= 0:
                continue
            if pos.stop_price is not None and float(lo) <= pos.stop_price:
                # Gap-down honest fill: cannot fill above bar open if bar gapped below stop
                ref_stop_px = min(float(op), pos.stop_price) if (not math.isnan(op) and op > 0) else pos.stop_price
                reason = "trailing_stop" if pos.highest_price > pos.entry_price * 1.02 else "hard_stop"
                _close_position(j, t, ref_stop_px, reason=reason, is_stop=True)

        # ------------------------------------------------------------------
        # 3) Mark-to-market at CLOSE of bar t & update trailing stops for t+1
        # ------------------------------------------------------------------
        pos_val = 0.0
        for j, pos in positions.items():
            cl = panel.close[t, j]
            hi = panel.high[t, j]
            px = float(cl) if (not math.isnan(cl) and cl > 0) else pos.highest_price
            pos_val += pos.qty * px
            if not math.isnan(hi) and hi > pos.highest_price:
                pos.highest_price = float(hi)
            # Ratchet trailing stop upward only
            if pos.trailing_pct is not None:
                cand_stop = pos.highest_price * (1.0 - pos.trailing_pct)
                if pos.stop_price is None or cand_stop > pos.stop_price:
                    pos.stop_price = cand_stop

        eq_close = cash + pos_val
        idx_out = t - start_bar
        equity_curve[idx_out] = eq_close
        cash_curve[idx_out] = cash
        exposure_curve[idx_out] = (pos_val / eq_close) if eq_close > 1e-9 else 0.0
        if eq_close > peak_equity:
            peak_equity = eq_close

        # ------------------------------------------------------------------
        # 4) Query strategy strictly using data <= t (executed on bar t+1)
        # ------------------------------------------------------------------
        if t < T - 1:
            if max_portfolio_drawdown_halt is not None:
                dd = (eq_close / max(peak_equity, 1e-9)) - 1.0
                if dd <= -abs(max_portfolio_drawdown_halt):
                    pending_decision = StrategyDecision(target_weights={})
                    continue

            dec = strategy_fn(panel, t, positions)
            if dec is not None:
                # Also update ATR trailing stops causally from bar t ATR
                for j, pos in positions.items():
                    if pos.trailing_atr_mult is not None and j in dec.atr_by_asset:
                        atr_v = dec.atr_by_asset[j]
                        if atr_v > 0:
                            cand = pos.highest_price - pos.trailing_atr_mult * atr_v
                            if pos.stop_price is None or cand > pos.stop_price:
                                pos.stop_price = cand
                pending_decision = dec

    # Liquidate open positions at final bar close for accurate realized/total accounting
    last_t = T - 1
    for j in list(positions.keys()):
        cl = panel.close[last_t, j]
        px = float(cl) if (not math.isnan(cl) and cl > 0) else positions[j].highest_price
        _close_position(j, last_t, px, reason="end_of_test", is_stop=False)
    equity_curve[-1] = cash
    cash_curve[-1] = cash
    exposure_curve[-1] = 0.0

    metrics = compute_performance_metrics(
        timestamps=out_ts,
        equity=equity_curve,
        exposure=exposure_curve,
        trades=trades,
        bar_seconds=panel.bar_seconds,
        initial_capital=initial_capital,
    )
    return BacktestResult(
        strategy_name=strategy_name,
        initial_capital=initial_capital,
        timestamps=out_ts,
        equity_curve=equity_curve,
        cash_curve=cash_curve,
        exposure_curve=exposure_curve,
        trades=trades,
        metrics=metrics,
    )
