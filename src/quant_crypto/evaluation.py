"""Walk-forward OOS validation, bootstrap/Monte Carlo testing, and capital/cost stress tests."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

import numpy as np

from quant_crypto.backtester import BacktestResult, MarketPanel, Position, StrategyDecision, TradeRecord, run_backtest
from quant_crypto.cost_model import CEX_OR_HYPERLIQUID_SPOT, SOLANA_DEX_BASE, SOLANA_DEX_STRESS, ExecutionCostModel


def slice_metrics_from_equity(
    timestamps: np.ndarray,
    equity: np.ndarray,
    bar_seconds: int,
) -> dict[str, float]:
    """Compute return, Sharpe, Sortino, and max drawdown on a slice of an equity curve."""
    if len(equity) < 3 or equity[0] <= 0:
        return {"return_pct": 0.0, "sharpe": 0.0, "max_dd_pct": 0.0}
    bars_per_year = (365.25 * 86400.0) / bar_seconds
    rets = np.diff(equity) / np.maximum(equity[:-1], 1e-9)
    tot_ret = (equity[-1] / equity[0]) - 1.0
    vol = float(np.std(rets, ddof=1) * math.sqrt(bars_per_year))
    mean_a = float(np.mean(rets) * bars_per_year)
    sharpe = (mean_a / vol) if vol > 1e-12 else 0.0
    rmax = np.maximum.accumulate(equity)
    mdd = float(np.min((equity / np.maximum(rmax, 1e-9)) - 1.0))
    return {
        "return_pct": round(tot_ret * 100.0, 2),
        "sharpe": round(sharpe, 3),
        "max_dd_pct": round(mdd * 100.0, 2),
    }


def evaluate_in_sample_vs_oos(
    result: BacktestResult,
    bar_seconds: int,
    is_fraction: float = 0.60,
) -> dict[str, Any]:
    """Split a continuous causal backtest into chronological In-Sample (60%) and Locked OOS (40%)."""
    n = len(result.equity_curve)
    split = int(n * is_fraction)
    is_m = slice_metrics_from_equity(result.timestamps[:split], result.equity_curve[:split], bar_seconds)
    oos_m = slice_metrics_from_equity(result.timestamps[split:], result.equity_curve[split:], bar_seconds)

    split_ts = int(result.timestamps[split])
    is_trades = [t for t in result.trades if t.exit_ts < split_ts]
    oos_trades = [t for t in result.trades if t.exit_ts >= split_ts]

    # Quarterly sub-period consistency (4 equal chronological chunks)
    quarters: list[dict[str, Any]] = []
    q_size = n // 4
    for q in range(4):
        s = q * q_size
        e = n if q == 3 else (q + 1) * q_size
        qm = slice_metrics_from_equity(result.timestamps[s:e], result.equity_curve[s:e], bar_seconds)
        qm["period"] = f"Q{q + 1}"
        qm["start"] = datetime.fromtimestamp(int(result.timestamps[s]), timezone.utc).strftime("%Y-%m-%d")
        qm["end"] = datetime.fromtimestamp(int(result.timestamps[e - 1]), timezone.utc).strftime("%Y-%m-%d")
        quarters.append(qm)

    return {
        "split_date_utc": datetime.fromtimestamp(split_ts, timezone.utc).strftime("%Y-%m-%d"),
        "in_sample": {**is_m, "n_trades": len(is_trades)},
        "out_of_sample": {**oos_m, "n_trades": len(oos_trades)},
        "quarters": quarters,
        "positive_quarters": sum(1 for q in quarters if q["return_pct"] > 0),
    }


def bootstrap_trade_statistics(
    trades: list[TradeRecord],
    initial_capital: float = 2000.0,
    n_sims: int = 2000,
    seed: int = 2026,
    avg_position_fraction: float = 0.33,
) -> dict[str, float]:
    """Bootstrap trade returns to quantify statistical significance & tail drawdown risk."""
    if len(trades) < 5:
        return {
            "n_trades": len(trades),
            "prob_profit_pct": 0.0,
            "p_value_expectancy": 1.0,
            "mc_median_return_pct": 0.0,
            "mc_p05_return_pct": 0.0,
            "mc_p95_return_pct": 0.0,
            "mc_p95_max_dd_pct": 0.0,
            "risk_of_40pct_dd_pct": 0.0,
        }

    rng = np.random.default_rng(seed)
    trade_rets = np.array([t.return_pct for t in trades], dtype=np.float64)
    n_tr = len(trade_rets)

    # Approximate per-trade portfolio return impact
    port_step_rets = np.clip(trade_rets * avg_position_fraction, -0.95, 5.0)
    idx = rng.integers(0, n_tr, size=(n_sims, n_tr))
    sampled = port_step_rets[idx]

    # Vectorized compound equity paths
    growth = np.cumprod(1.0 + sampled, axis=1)
    term_ret = growth[:, -1] - 1.0

    # Max drawdown per simulated path
    ones = np.ones((n_sims, 1), dtype=np.float64)
    full_paths = np.hstack([ones, growth])
    rmax = np.maximum.accumulate(full_paths, axis=1)
    dds = (full_paths / np.maximum(rmax, 1e-9)) - 1.0
    max_dds = np.min(dds, axis=1)

    # One-sided bootstrap p-value for H0: mean trade return <= 0
    obs_mean = float(np.mean(trade_rets))
    centered = trade_rets - obs_mean
    null_means = np.mean(centered[idx], axis=1)
    p_val = float(np.mean(null_means >= obs_mean)) if obs_mean > 0 else 1.0

    return {
        "n_trades": int(n_tr),
        "obs_mean_trade_ret_pct": round(obs_mean * 100.0, 3),
        "prob_profit_pct": round(float(np.mean(term_ret > 0.0)) * 100.0, 2),
        "p_value_expectancy": round(p_val, 4),
        "mc_median_return_pct": round(float(np.median(term_ret)) * 100.0, 2),
        "mc_p05_return_pct": round(float(np.percentile(term_ret, 5)) * 100.0, 2),
        "mc_p95_return_pct": round(float(np.percentile(term_ret, 95)) * 100.0, 2),
        "mc_median_max_dd_pct": round(float(np.median(max_dds)) * 100.0, 2),
        "mc_p95_max_dd_pct": round(float(np.percentile(max_dds, 5)) * 100.0, 2),
        "risk_of_40pct_dd_pct": round(float(np.mean(max_dds <= -0.40)) * 100.0, 2),
    }


def run_capital_and_cost_stress_matrix(
    panel: MarketPanel,
    strategy_builder: Callable[[int], Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]],
    start_bar: int = 125,
) -> list[dict[str, Any]]:
    """Test a strategy across realistic user capital tiers ($100 to $10,000) and cost regimes."""
    scenarios = [
        # ($100 starter account: test both 1-slot concentrated and 2-slot diversified)
        {"label": "$100 (1-slot) | Solana DEX Base", "capital": 100.0, "slots": 1, "cost": SOLANA_DEX_BASE},
        {"label": "$100 (2-slot) | Solana DEX Base", "capital": 100.0, "slots": 2, "cost": SOLANA_DEX_BASE},
        {"label": "$100 (2-slot) | Solana DEX 2x Stress", "capital": 100.0, "slots": 2, "cost": SOLANA_DEX_STRESS},
        {"label": "$500 (2-slot) | Solana DEX Base", "capital": 500.0, "slots": 2, "cost": SOLANA_DEX_BASE},
        {"label": "$2,000 (3-slot) | Solana DEX Base", "capital": 2000.0, "slots": 3, "cost": SOLANA_DEX_BASE},
        {"label": "$2,000 (3-slot) | Solana DEX 2x Stress", "capital": 2000.0, "slots": 3, "cost": SOLANA_DEX_STRESS},
        {"label": "$2,000 (3-slot) | Low-Fee Spot/CLOB", "capital": 2000.0, "slots": 3, "cost": CEX_OR_HYPERLIQUID_SPOT},
        {"label": "$10,000 (3-slot) | Solana DEX Base", "capital": 10000.0, "slots": 3, "cost": SOLANA_DEX_BASE},
    ]
    rows: list[dict[str, Any]] = []
    for sc in scenarios:
        fn = strategy_builder(sc["slots"])
        res = run_backtest(
            panel=panel,
            strategy_fn=fn,
            strategy_name=sc["label"],
            initial_capital=sc["capital"],
            cost_model=sc["cost"],
            start_bar=start_bar,
        )
        split = evaluate_in_sample_vs_oos(res, panel.bar_seconds)
        rows.append(
            {
                "scenario": sc["label"],
                "capital_usd": sc["capital"],
                "max_positions": sc["slots"],
                "venue": sc["cost"].venue,
                **res.metrics,
                "is_return_pct": split["in_sample"]["return_pct"],
                "is_sharpe": split["in_sample"]["sharpe"],
                "oos_return_pct": split["out_of_sample"]["return_pct"],
                "oos_sharpe": split["out_of_sample"]["sharpe"],
                "oos_max_dd_pct": split["out_of_sample"]["max_dd_pct"],
            }
        )
    return rows
