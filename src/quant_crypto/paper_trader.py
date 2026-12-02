"""Live multi-week paper-trading engine with SQLite persistence and realistic Solana DEX costs."""

from __future__ import annotations

import json
import math
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import requests

from quant_crypto.cost_model import SOLANA_DEX_BASE, ExecutionCostModel
from quant_crypto.data_fetcher import BINANCE_DATA_BASE, _session
from quant_crypto.reporting import render_multiline_svg


@dataclass
class LiveTokenState:
    symbol: str
    pair: str
    last_ts: int
    last_close: float
    last_open: float
    last_high: float
    last_low: float
    ema_50: float
    dist_ema50: float
    vol_std_42: float
    vol_24h_usd: float
    bar_volume_usd: float
    bar_range_pct: float
    history_bars: int


def _compute_ema_last(values: np.ndarray, span: int) -> float:
    alpha = 2.0 / (span + 1.0)
    ema = float(values[0])
    for v in values[1:]:
        ema = alpha * float(v) + (1.0 - alpha) * ema
    return ema


def fetch_live_universe_states(
    symbols: list[str],
    min_bars: int = 130,
) -> list[LiveTokenState]:
    """Fetch latest 150x 4h candles for each Solana ecosystem token from Binance public data mirror."""
    sess = _session()
    states: list[LiveTokenState] = []
    for sym in symbols:
        pair = f"{sym}USDT"
        try:
            resp = sess.get(
                f"{BINANCE_DATA_BASE}/klines",
                params={"symbol": pair, "interval": "4h", "limit": 160},
                timeout=12,
            )
            if resp.status_code != 200:
                continue
            data = resp.json()
            # Use closed candles (drop the still-forming final candle if its close_time is in the future)
            now_ms = int(time.time() * 1000)
            closed = [k for k in data if int(k[6]) <= now_ms]
            if len(closed) < min_bars:
                closed = data[:-1] if len(data) > min_bars else data
            if len(closed) < 60:
                continue

            closes = np.array([float(k[4]) for k in closed], dtype=np.float64)
            opens = np.array([float(k[1]) for k in closed], dtype=np.float64)
            highs = np.array([float(k[2]) for k in closed], dtype=np.float64)
            lows = np.array([float(k[3]) for k in closed], dtype=np.float64)
            vols = np.array([float(k[7]) for k in closed], dtype=np.float64)

            ema50 = _compute_ema_last(closes, 50)
            rets = np.diff(closes[-43:]) / np.maximum(closes[-43:-1], 1e-9)
            vol_std = float(np.std(rets, ddof=1)) if len(rets) >= 10 else math.nan
            vol_24h = float(np.sum(vols[-6:]))
            c_last = float(closes[-1])
            h_last = float(highs[-1])
            l_last = float(lows[-1])
            o_last = float(opens[-1])

            if ema50 <= 0 or math.isnan(vol_std) or vol_std <= 1e-6:
                continue

            states.append(
                LiveTokenState(
                    symbol=sym,
                    pair=pair,
                    last_ts=int(closed[-1][0]) // 1000,
                    last_close=c_last,
                    last_open=o_last,
                    last_high=h_last,
                    last_low=l_last,
                    ema_50=ema50,
                    dist_ema50=(c_last / ema50) - 1.0,
                    vol_std_42=vol_std,
                    vol_24h_usd=vol_24h,
                    bar_volume_usd=float(vols[-1]),
                    bar_range_pct=max((h_last - l_last) / max(c_last, 1e-9), 0.0),
                    history_bars=len(closed),
                )
            )
            time.sleep(0.03)
        except Exception:
            continue
    return states


class PaperTradingEngine:
    """SQLite-backed multi-account live paper trading engine for SOL_SYNC_LIQ_SNIPER_V1."""

    def __init__(
        self,
        db_path: Path,
        config_path: Path,
        cost_model: ExecutionCostModel | None = None,
    ) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.config = json.loads(config_path.read_text())
        if cost_model is not None:
            self.cost_model = cost_model
        else:
            ec = self.config.get("execution_cost_assumptions", {})
            self.cost_model = ExecutionCostModel(
                venue="solana_dex_paper",
                fee_bps=float(ec.get("fee_bps", 25.0)),
                base_slippage_bps=float(ec.get("base_slippage_bps", 10.0)),
                impact_coeff=float(ec.get("impact_coeff", 0.08)),
                vol_slippage_mult=float(ec.get("vol_slippage_mult", 0.03)),
                stop_extra_slippage_bps=float(ec.get("stop_extra_slippage_bps", 15.0)),
                gas_usd_per_tx=float(ec.get("gas_usd_per_tx", 0.005)),
                min_trade_usd=float(ec.get("min_trade_usd", 5.0)),
            )
        self._init_schema()

    def _conn(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path))
        con.row_factory = sqlite3.Row
        return con

    def _init_schema(self) -> None:
        with self._conn() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    account_id TEXT PRIMARY KEY,
                    profile TEXT NOT NULL,
                    initial_capital REAL NOT NULL,
                    cash_usd REAL NOT NULL,
                    max_positions INTEGER NOT NULL,
                    max_single_weight REAL NOT NULL,
                    last_exit_ts INTEGER NOT NULL DEFAULT 0,
                    created_at_utc TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS positions (
                    account_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    entry_ts INTEGER NOT NULL,
                    entry_price REAL NOT NULL,
                    qty REAL NOT NULL,
                    cost_basis_usd REAL NOT NULL,
                    stop_price REAL NOT NULL,
                    entry_fee_usd REAL NOT NULL,
                    entry_slippage_usd REAL NOT NULL,
                    entry_gas_usd REAL NOT NULL,
                    PRIMARY KEY (account_id, symbol)
                );
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    entry_ts INTEGER NOT NULL,
                    exit_ts INTEGER NOT NULL,
                    hold_hours REAL NOT NULL,
                    entry_price REAL NOT NULL,
                    exit_price REAL NOT NULL,
                    qty REAL NOT NULL,
                    cost_basis_usd REAL NOT NULL,
                    net_proceeds_usd REAL NOT NULL,
                    net_pnl_usd REAL NOT NULL,
                    return_pct REAL NOT NULL,
                    total_costs_usd REAL NOT NULL,
                    exit_reason TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS equity_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    ts INTEGER NOT NULL,
                    equity_usd REAL NOT NULL,
                    cash_usd REAL NOT NULL,
                    positions_usd REAL NOT NULL,
                    exposure_pct REAL NOT NULL,
                    n_positions INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS scan_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts INTEGER NOT NULL,
                    ts_utc TEXT NOT NULL,
                    eligible_count INTEGER NOT NULL,
                    washed_count INTEGER NOT NULL,
                    washed_breadth REAL NOT NULL,
                    signal_triggered INTEGER NOT NULL,
                    top_candidates_json TEXT NOT NULL
                );
                """
            )

    def ensure_default_accounts(self) -> None:
        """Create starter_100 ($100, 2-slot) and scaled_2000 ($2,000, 3-slot) accounts if absent."""
        now_iso = datetime.now(timezone.utc).isoformat()
        profiles = self.config.get("capital_profiles", {})
        with self._conn() as con:
            for prof_name, pcfg in profiles.items():
                row = con.execute("SELECT account_id FROM accounts WHERE account_id = ?", (prof_name,)).fetchone()
                if row is None:
                    cap = float(pcfg["initial_capital_usd"])
                    con.execute(
                        """
                        INSERT INTO accounts (account_id, profile, initial_capital, cash_usd, max_positions, max_single_weight, last_exit_ts, created_at_utc)
                        VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                        """,
                        (
                            prof_name,
                            prof_name,
                            cap,
                            cap,
                            int(pcfg["max_positions"]),
                            float(pcfg.get("max_single_weight", 0.55)),
                            now_iso,
                        ),
                    )

    def process_market_snapshot(
        self,
        states: list[LiveTokenState],
        now_ts: int | None = None,
    ) -> dict[str, Any]:
        """Run one deterministic signal evaluation + paper order execution step across all accounts."""
        self.ensure_default_accounts()
        sig_cfg = self.config["signal"]
        uni_cfg = self.config["universe"]

        wash_dist = float(sig_cfg["wash_dist_ema50"])
        wash_breadth_min = float(sig_cfg["wash_breadth_min"])
        hold_seconds = int(sig_cfg["hold_hours"]) * 3600
        cooldown_seconds = int(sig_cfg["reentry_cooldown_bars"]) * int(self.config["bar_seconds"])
        hard_stop_pct = float(sig_cfg["hard_stop_pct"])
        gross_exposure = float(sig_cfg["gross_exposure"])
        min_vol_24h = float(uni_cfg["min_24h_volume_usd"])

        state_map = {s.symbol: s for s in states}
        ts = now_ts if now_ts is not None else (max((s.last_ts for s in states), default=int(time.time())))

        elig = [s for s in states if s.vol_24h_usd >= min_vol_24h and s.history_bars >= 60]
        washed = [s for s in elig if s.dist_ema50 <= wash_dist]
        washed.sort(key=lambda s: s.vol_std_42)  # Lowest realized vol survivors first
        breadth = (len(washed) / len(elig)) if len(elig) >= 10 else 0.0
        signal_triggered = (len(elig) >= 10) and (breadth >= wash_breadth_min)

        closest = sorted(elig, key=lambda s: s.dist_ema50)[:8]
        top_cand_payload = [
            {
                "symbol": s.symbol,
                "price": round(s.last_close, 6),
                "dist_ema50_pct": round(s.dist_ema50 * 100.0, 2),
                "vol_std_pct": round(s.vol_std_42 * 100.0, 2),
                "vol_24h_m": round(s.vol_24h_usd / 1e6, 2),
                "is_washed": s.dist_ema50 <= wash_dist,
            }
            for s in closest
        ]

        events: list[str] = []
        with self._conn() as con:
            con.execute(
                """
                INSERT INTO scan_logs (ts, ts_utc, eligible_count, washed_count, washed_breadth, signal_triggered, top_candidates_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    datetime.fromtimestamp(ts, timezone.utc).isoformat(),
                    len(elig),
                    len(washed),
                    round(breadth, 4),
                    1 if signal_triggered else 0,
                    json.dumps(top_cand_payload),
                ),
            )

            accounts = con.execute("SELECT * FROM accounts ORDER BY initial_capital ASC").fetchall()
            for acc in accounts:
                acc_id = acc["account_id"]
                cash = float(acc["cash_usd"])
                max_pos = int(acc["max_positions"])
                max_w = float(acc["max_single_weight"])
                last_exit_ts = int(acc["last_exit_ts"])

                open_pos = con.execute("SELECT * FROM positions WHERE account_id = ?", (acc_id,)).fetchall()

                # 1) Check hard stops & 72h hold-time exits on existing positions
                remaining = 0
                for pos in open_pos:
                    sym = pos["symbol"]
                    st = state_map.get(sym)
                    if st is None:
                        remaining += 1
                        continue
                    held_sec = ts - int(pos["entry_ts"])
                    stop_hit = st.last_low <= float(pos["stop_price"])
                    time_hit = held_sec >= hold_seconds

                    if stop_hit or time_hit:
                        if stop_hit:
                            ref_px = min(st.last_open, float(pos["stop_price"]))
                            reason = "hard_stop_18pct"
                            is_stop = True
                        else:
                            ref_px = st.last_close
                            reason = "hold_complete_72h"
                            is_stop = False

                        fill_p, net_proc, fee, slip, gas = self.cost_model.sell_fill(
                            reference_price=ref_px,
                            qty=float(pos["qty"]),
                            bar_volume_usd=st.bar_volume_usd,
                            bar_range_pct=st.bar_range_pct,
                            is_stop=is_stop,
                        )
                        cash += net_proc
                        cost_basis = float(pos["cost_basis_usd"])
                        pnl = net_proc - cost_basis
                        ret_pct = pnl / max(cost_basis, 1e-9)
                        tot_costs = (
                            float(pos["entry_fee_usd"]) + float(pos["entry_slippage_usd"]) + float(pos["entry_gas_usd"])
                            + fee + slip + gas
                        )
                        con.execute("DELETE FROM positions WHERE account_id = ? AND symbol = ?", (acc_id, sym))
                        con.execute(
                            """
                            INSERT INTO trades (
                                account_id, symbol, entry_ts, exit_ts, hold_hours, entry_price, exit_price,
                                qty, cost_basis_usd, net_proceeds_usd, net_pnl_usd, return_pct, total_costs_usd, exit_reason
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                acc_id, sym, int(pos["entry_ts"]), ts, round(held_sec / 3600.0, 2),
                                float(pos["entry_price"]), fill_p, float(pos["qty"]),
                                cost_basis, net_proc, pnl, ret_pct, tot_costs, reason,
                            ),
                        )
                        last_exit_ts = ts
                        events.append(
                            f"[{acc_id}] SELL {sym} @ ${fill_p:.4f} ({reason}) PnL ${pnl:+.2f} ({ret_pct*100:+.1f}%)"
                        )
                    else:
                        remaining += 1

                # 2) If flat & cooldown elapsed & synchronized washout triggered -> enter top-K survivors
                if remaining == 0 and signal_triggered and (ts - last_exit_ts >= cooldown_seconds):
                    picks = washed[:max_pos]
                    if picks:
                        inv_v = {s.symbol: 1.0 / max(s.vol_std_42, 0.015) for s in picks}
                        tot_iv = sum(inv_v.values())
                        weights = {sym: min(max_w, (v / tot_iv) * gross_exposure) for sym, v in inv_v.items()}
                        sw = sum(weights.values())
                        if sw > 0 and sw < gross_exposure and max_pos >= 2:
                            uncapped = [sym for sym, w in weights.items() if w < max_w - 1e-6]
                            if uncapped:
                                add = (gross_exposure - sw) / len(uncapped)
                                for sym in uncapped:
                                    weights[sym] = min(max_w, weights[sym] + add)

                        start_eq = cash
                        for s in picks:
                            spend = min(start_eq * weights[s.symbol], cash)
                            if spend < self.cost_model.min_trade_usd:
                                continue
                            fill_p, qty, fee, slip, gas = self.cost_model.buy_fill(
                                reference_price=s.last_close,
                                target_notional_usd=spend,
                                bar_volume_usd=s.bar_volume_usd,
                                bar_range_pct=s.bar_range_pct,
                            )
                            if qty <= 0:
                                continue
                            cash -= spend
                            stop_px = fill_p * (1.0 - hard_stop_pct)
                            con.execute(
                                """
                                INSERT INTO positions (
                                    account_id, symbol, entry_ts, entry_price, qty, cost_basis_usd,
                                    stop_price, entry_fee_usd, entry_slippage_usd, entry_gas_usd
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (acc_id, s.symbol, ts, fill_p, qty, spend, stop_px, fee, slip, gas),
                            )
                            events.append(
                                f"[{acc_id}] BUY  {s.symbol} ${spend:.2f} @ ${fill_p:.4f} (stop ${stop_px:.4f}, dist {s.dist_ema50*100:.1f}%)"
                            )

                # 3) Update account cash & record mark-to-market snapshot
                con.execute(
                    "UPDATE accounts SET cash_usd = ?, last_exit_ts = ? WHERE account_id = ?",
                    (cash, last_exit_ts, acc_id),
                )
                cur_pos = con.execute("SELECT * FROM positions WHERE account_id = ?", (acc_id,)).fetchall()
                pos_val = 0.0
                for p in cur_pos:
                    st = state_map.get(p["symbol"])
                    px = st.last_close if st is not None else float(p["entry_price"])
                    pos_val += float(p["qty"]) * px
                eq = cash + pos_val
                exp_pct = (pos_val / eq * 100.0) if eq > 1e-9 else 0.0
                con.execute(
                    """
                    INSERT INTO equity_snapshots (account_id, ts, equity_usd, cash_usd, positions_usd, exposure_pct, n_positions)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (acc_id, ts, eq, cash, pos_val, exp_pct, len(cur_pos)),
                )

        return {
            "timestamp_utc": datetime.fromtimestamp(ts, timezone.utc).isoformat(),
            "eligible_tokens": len(elig),
            "washed_tokens": len(washed),
            "washed_breadth_pct": round(breadth * 100.0, 1),
            "trigger_threshold_pct": round(wash_breadth_min * 100.0, 1),
            "signal_triggered": signal_triggered,
            "events": events,
            "closest_candidates": top_cand_payload,
            "accounts": self.get_status()["accounts"],
        }

    def get_status(self) -> dict[str, Any]:
        """Read full status of all paper accounts, open positions, and closed trade stats from SQLite."""
        self.ensure_default_accounts()
        with self._conn() as con:
            accounts_out: list[dict[str, Any]] = []
            for acc in con.execute("SELECT * FROM accounts ORDER BY initial_capital ASC").fetchall():
                acc_id = acc["account_id"]
                init_cap = float(acc["initial_capital"])
                cash = float(acc["cash_usd"])
                snap = con.execute(
                    "SELECT * FROM equity_snapshots WHERE account_id = ? ORDER BY id DESC LIMIT 1",
                    (acc_id,),
                ).fetchone()
                eq = float(snap["equity_usd"]) if snap else cash
                exp = float(snap["exposure_pct"]) if snap else 0.0
                pos_rows = [dict(r) for r in con.execute("SELECT * FROM positions WHERE account_id = ?", (acc_id,)).fetchall()]
                tr_rows = [dict(r) for r in con.execute("SELECT * FROM trades WHERE account_id = ? ORDER BY id DESC", (acc_id,)).fetchall()]
                wins = sum(1 for t in tr_rows if t["net_pnl_usd"] > 0)
                tot_costs = sum(t["total_costs_usd"] for t in tr_rows)
                accounts_out.append(
                    {
                        "account_id": acc_id,
                        "initial_capital_usd": init_cap,
                        "equity_usd": round(eq, 2),
                        "cash_usd": round(cash, 2),
                        "return_pct": round(((eq / init_cap) - 1.0) * 100.0, 2),
                        "exposure_pct": round(exp, 1),
                        "max_positions": int(acc["max_positions"]),
                        "open_positions": pos_rows,
                        "closed_trades_count": len(tr_rows),
                        "win_rate_pct": round((wins / len(tr_rows)) * 100.0, 1) if tr_rows else 0.0,
                        "total_costs_usd": round(tot_costs, 2),
                        "recent_trades": tr_rows[:10],
                    }
                )
            last_scan = con.execute("SELECT * FROM scan_logs ORDER BY id DESC LIMIT 1").fetchone()
            return {
                "accounts": accounts_out,
                "last_scan": dict(last_scan) if last_scan else None,
            }

    def export_live_equity_svg(self, out_path: Path) -> None:
        """Render live paper-trading equity curves if >= 2 snapshots exist."""
        with self._conn() as con:
            series: list[tuple[str, np.ndarray]] = []
            ts_ref: np.ndarray | None = None
            for acc in con.execute("SELECT account_id, initial_capital FROM accounts ORDER BY initial_capital ASC").fetchall():
                rows = con.execute(
                    "SELECT ts, equity_usd FROM equity_snapshots WHERE account_id = ? ORDER BY id ASC",
                    (acc["account_id"],),
                ).fetchall()
                if len(rows) >= 2:
                    ts_arr = np.array([int(r["ts"]) for r in rows], dtype=np.int64)
                    ret_arr = np.array([(float(r["equity_usd"]) / float(acc["initial_capital"]) - 1.0) * 100.0 for r in rows])
                    if ts_ref is None:
                        ts_ref = ts_arr
                    if len(ret_arr) == len(ts_ref):
                        series.append((acc["account_id"], ret_arr))
            if ts_ref is not None and series:
                render_multiline_svg(
                    out_path=out_path,
                    title="Live Paper-Trading Equity Curve (SOL_SYNC_LIQ_SNIPER_V1)",
                    subtitle="Real-time fake-money simulation with 25bps Solana DEX fees + slippage + gas",
                    timestamps=ts_ref,
                    series=series,
                    y_suffix="%",
                )

    def export_live_dashboard_md(
        self,
        out_path: Path,
        scan_result: dict[str, Any],
        states: list[LiveTokenState] | None = None,
        svg_rel_path: str = "reports/figures/paper_equity.svg",
    ) -> None:
        """Render a GitHub-friendly live paper-trading dashboard markdown page."""
        price_map = {s.symbol: s.last_close for s in (states or [])}
        ts_utc = str(scan_result.get("timestamp_utc") or datetime.now(timezone.utc).isoformat())
        now_ts = int(datetime.fromisoformat(ts_utc.replace("Z", "+00:00")).timestamp())
        washed = int(scan_result.get("washed_tokens") or 0)
        elig = int(scan_result.get("eligible_tokens") or 0)
        breadth = float(scan_result.get("washed_breadth_pct") or 0.0)
        trigger = float(scan_result.get("trigger_threshold_pct") or 45.0)
        triggered = bool(scan_result.get("signal_triggered"))

        filled = min(10, max(0, int(round((breadth / max(trigger, 1.0)) * 10))))
        meter = "#" * filled + "-" * (10 - filled)
        mode_badge = "ACTIVE SIGNAL (DEPLOYING)" if triggered else "STANDBY (100% USDC CASH)"

        lines: list[str] = [
            "# Live Paper-Trading Dashboard (`SOL_SYNC_LIQ_SNIPER_V1`)",
            "",
            f"**Last 4h Candle Scanned (UTC):** `{ts_utc}`  ",
            f"**Status:** `{mode_badge}`  ",
            f"**Washout Meter:** `[{meter}]` **{washed}/{elig}** liquid Solana tokens `<= -15%` below EMA50 (**{breadth:.1f}%** vs **{trigger:.1f}%** trigger)",
            "",
            "---",
            "",
            "## Paper Accounts (`$100` Starter vs `$2,000` Scaled)",
            "",
            "| Account | Start ($) | Equity ($) | Cash ($) | Return | Exposure | Open Slots | Closed Trades | Win Rate | Total Costs ($) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]

        accounts = scan_result.get("accounts") or self.get_status()["accounts"]
        for a in accounts:
            lines.append(
                f"| `{a['account_id']}` | ${a['initial_capital_usd']:.2f} | **${a['equity_usd']:.2f}** | "
                f"${a['cash_usd']:.2f} | **{a['return_pct']:+.2f}%** | {a['exposure_pct']:.1f}% | "
                f"{len(a['open_positions'])}/{a['max_positions']} | {a['closed_trades_count']} | "
                f"{a['win_rate_pct']:.1f}% | ${a['total_costs_usd']:.2f} |"
            )

        lines.extend(["", "## Open Positions", ""])
        any_open = False
        open_rows: list[str] = [
            "| Account | Symbol | Entry ($) | Current ($) | Unrealized | Hard Stop ($) | Held (hrs / 72h) |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
        for a in accounts:
            for p in a["open_positions"]:
                any_open = True
                cur_px = price_map.get(p["symbol"], float(p["entry_price"]))
                unrl = ((cur_px / max(float(p["entry_price"]), 1e-9)) - 1.0) * 100.0
                held_h = max((now_ts - int(p["entry_ts"])) / 3600.0, 0.0)
                open_rows.append(
                    f"| `{a['account_id']}` | **{p['symbol']}** | ${float(p['entry_price']):.6g} | "
                    f"${cur_px:.6g} | {unrl:+.2f}% | ${float(p['stop_price']):.6g} | {held_h:.1f}h / 72h |"
                )
        if any_open:
            lines.extend(open_rows)
        else:
            lines.append("No open positions. Capital is sitting safely in USDC cash waiting for the next synchronized ecosystem washout.")

        if (out_path.parent / svg_rel_path).exists():
            lines.extend(["", "## Live Equity Curve", "", f"![Live Paper Equity Curve]({svg_rel_path})"])

        lines.extend(
            [
                "",
                "## Most Oversold Liquid Solana Tokens Right Now",
                "",
                "| Symbol | Price ($) | Dist vs EMA50 | 4h Vol Std | 24h Vol ($M) | Washed (`<= -15%`) |",
                "|---|---:|---:|---:|---:|:---:|",
            ]
        )
        for c in scan_result.get("closest_candidates") or []:
            lines.append(
                f"| **{c['symbol']}** | ${c['price']:.6g} | {c['dist_ema50_pct']:+.2f}% | "
                f"{c['vol_std_pct']:.2f}% | ${c['vol_24h_m']:.2f}M | {'YES' if c['is_washed'] else 'no'} |"
            )

        lines.extend(["", "## Recent Closed Trades", ""])
        all_trades: list[dict[str, Any]] = []
        for a in accounts:
            for tr in a.get("recent_trades") or []:
                all_trades.append({**tr, "account_id": a["account_id"]})
        all_trades.sort(key=lambda x: int(x["exit_ts"]), reverse=True)
        if all_trades:
            lines.extend(
                [
                    "| Exit UTC | Account | Symbol | Hold | Entry ($) | Exit ($) | Net PnL ($) | Return | Reason |",
                    "|---|---|---|---:|---:|---:|---:|---:|---|",
                ]
            )
            for tr in all_trades[:20]:
                ex_dt = datetime.fromtimestamp(int(tr["exit_ts"]), timezone.utc).strftime("%Y-%m-%d %H:%M")
                lines.append(
                    f"| {ex_dt} | `{tr['account_id']}` | **{tr['symbol']}** | {float(tr['hold_hours']):.1f}h | "
                    f"${float(tr['entry_price']):.6g} | ${float(tr['exit_price']):.6g} | "
                    f"${float(tr['net_pnl_usd']):+.2f} | {float(tr['return_pct'])*100:+.2f}% | `{tr['exit_reason']}` |"
                )
        else:
            lines.append("No closed paper trades yet. Check back after the next synchronized market washout.")

        lines.extend(
            [
                "",
                "---",
                "*Updated automatically every 4 hours via GitHub Actions (`SOL_SYNC_LIQ_SNIPER_V1`). Simulated paper money only.*",
                "",
            ]
        )
        out_path.write_text("\n".join(lines))
