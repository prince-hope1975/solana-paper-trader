"""Step 5: Run full $100-$10,000 capital stress tests, 1h cross-timeframe check, Monte Carlo & SVG charts."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from rich.console import Console
from rich.table import Table

from quant_crypto.backtester import load_market_panel, run_backtest
from quant_crypto.cost_model import CEX_OR_HYPERLIQUID_SPOT, SOLANA_DEX_BASE, SOLANA_DEX_STRESS
from quant_crypto.evaluation import (
    bootstrap_trade_statistics,
    evaluate_in_sample_vs_oos,
    run_capital_and_cost_stress_matrix,
    slice_metrics_from_equity,
)
from quant_crypto.reporting import render_bar_comparison_svg, render_multiline_svg
from quant_crypto.strategies import (
    _causal_ema,
    _causal_pct_change,
    _causal_rolling_std,
    _causal_rolling_sum,
    make_benchmark_buy_hold,
    make_benchmark_equal_weight,
    make_s1_rs_momentum_rotation,
    make_s5_dual_mom_voltarget,
    make_s11_sync_liquidation_sniper,
    precompute_features,
)


def run_hyperliquid_ls4_benchmark(panel, feat, start_bar: int = 250, funding_drag_ann: float = 0.0) -> dict[str, Any]:
    """Run optional Track B (Hyperliquid L1 1x unlevered Majors vs High-Vol Alts) for report comparison."""
    T, N = panel.close.shape
    majors = [panel.symbol_index(s) for s in ["BTC", "ETH", "SOL", "LINK"] if panel.symbol_index(s) is not None]
    excl = set(majors)
    eq = np.full(T - start_bar, 2000.0, dtype=np.float64)
    w_cur = np.zeros(N, dtype=np.float64)
    pending_w = None

    for t in range(start_bar, T):
        if t > start_bar:
            p_prev = panel.close[t - 1]
            p_open = panel.open[t]
            val = (~np.isnan(p_prev)) & (~np.isnan(p_open)) & (p_prev > 0) & (p_open > 0)
            r_ov = np.where(val, (p_open / np.where(val, p_prev, 1.0)) - 1.0, 0.0)
            cur_eq = eq[t - 1 - start_bar] * (1.0 + float(np.sum(w_cur * r_ov)))
        else:
            cur_eq = 2000.0
        if pending_w is not None:
            turn = float(np.sum(np.abs(pending_w - w_cur)))
            cur_eq *= 1.0 - turn * (8.5 / 10_000.0)  # 3.5 bps taker + 5 bps slip, $0 gas
            w_cur = pending_w.copy()
            pending_w = None
        p_open = panel.open[t]
        p_close = panel.close[t]
        val = (~np.isnan(p_open)) & (~np.isnan(p_close)) & (p_open > 0) & (p_close > 0)
        r_bar = np.where(val, (p_close / np.where(val, p_open, 1.0)) - 1.0, 0.0)
        short_gross = float(np.sum(np.abs(w_cur[w_cur < 0])))
        fund_bar = short_gross * (funding_drag_ann / (365.25 * 6.0))
        cur_eq *= 1.0 + float(np.sum(w_cur * r_bar)) - fund_bar
        eq[t - start_bar] = max(cur_eq, 1e-6)

        if t < T - 1 and (t - start_bar) % 42 == 0:
            alts = [
                j
                for j in range(N)
                if j not in excl
                and feat.valid_history[t, j] >= 120
                and not math.isnan(feat.vol_std_42[t, j])
                and not math.isnan(feat.vol_usd_6[t, j])
                and feat.vol_usd_6[t, j] >= 1_000_000.0
            ]
            w = np.zeros(N)
            if len(alts) >= 6:
                alts.sort(key=lambda j: feat.vol_std_42[t, j], reverse=True)
                inv_m = np.array([1.0 / max(feat.vol_std_42[t, j], 0.01) for j in majors])
                inv_m /= np.sum(inv_m)
                for idx, j in enumerate(majors):
                    w[j] = +0.60 * inv_m[idx]
                for j in alts[:5]:
                    w[j] = -0.40 / 5.0
            pending_w = w

    ts = panel.timestamps[start_bar:]
    sp_i = int(len(eq) * 0.60)
    return {
        "timestamps": ts,
        "equity": eq,
        "full": slice_metrics_from_equity(ts, eq, panel.bar_seconds),
        "is": slice_metrics_from_equity(ts[:sp_i], eq[:sp_i], panel.bar_seconds),
        "oos": slice_metrics_from_equity(ts[sp_i:], eq[sp_i:], panel.bar_seconds),
    }


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    rep_dir = root / "reports"
    fig_dir = rep_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    console = Console()

    # 1) Load 900-day multi-cycle 4h dataset
    panel = load_market_panel(root / "data" / "processed" / "ecosystem_4h_900d", bar_seconds=14400)
    feat = precompute_features(panel)
    start_bar = 250

    # Primary winner runs (2-slot for $100 starter, 3-slot for $2,000 scaled)
    res_w3 = run_backtest(
        panel,
        make_s11_sync_liquidation_sniper(feat, max_positions=3),
        "SOL_SYNC_LIQ_SNIPER (3-slot, $2k)",
        initial_capital=2000.0,
        cost_model=SOLANA_DEX_BASE,
        start_bar=start_bar,
    )
    res_w2_100 = run_backtest(
        panel,
        make_s11_sync_liquidation_sniper(feat, max_positions=2),
        "SOL_SYNC_LIQ_SNIPER (2-slot, $100)",
        initial_capital=100.0,
        cost_model=SOLANA_DEX_BASE,
        start_bar=start_bar,
    )
    res_btc = run_backtest(panel, make_benchmark_buy_hold("BTC"), "BH_BTC", 2000.0, SOLANA_DEX_BASE, start_bar=start_bar)
    res_sol = run_backtest(panel, make_benchmark_buy_hold("SOL"), "BH_SOL", 2000.0, SOLANA_DEX_BASE, start_bar=start_bar)
    res_ew = run_backtest(
        panel,
        make_benchmark_equal_weight(feat, min_24h_vol_usd=1_000_000.0, exclude_symbols={"BTC", "ETH"}),
        "EW_SOLANA_UNIVERSE",
        2000.0,
        SOLANA_DEX_BASE,
        start_bar=start_bar,
    )
    res_s1 = run_backtest(
        panel,
        make_s1_rs_momentum_rotation(feat, max_positions=3, min_24h_vol_usd=1_000_000.0, exclude_symbols={"BTC", "ETH"}),
        "S1_Naive_Mom_Baseline",
        2000.0,
        SOLANA_DEX_BASE,
        start_bar=start_bar,
    )
    ls4_0 = run_hyperliquid_ls4_benchmark(panel, feat, start_bar=start_bar, funding_drag_ann=0.0)
    ls4_10 = run_hyperliquid_ls4_benchmark(panel, feat, start_bar=start_bar, funding_drag_ann=0.10)

    # 2) Capital & Cost Stress Matrix ($100 -> $10,000, 1x & 2x DEX stress)
    stress_rows = run_capital_and_cost_stress_matrix(
        panel,
        strategy_builder=lambda slots: make_s11_sync_liquidation_sniper(feat, max_positions=slots),
        start_bar=start_bar,
    )

    t_stress = Table(title="SOL_SYNC_LIQ_SNIPER: Capital ($100-$10k) & Execution Cost Stress Matrix (900d)")
    t_stress.add_column("Scenario")
    t_stress.add_column("Tot%", justify="right")
    t_stress.add_column("Final $", justify="right")
    t_stress.add_column("Sharpe", justify="right")
    t_stress.add_column("MaxDD%", justify="right")
    t_stress.add_column("IS%", justify="right")
    t_stress.add_column("OOS%", justify="right")
    t_stress.add_column("OOS Shp", justify="right")
    t_stress.add_column("Win%", justify="right")
    t_stress.add_column("Costs $", justify="right")

    for r in stress_rows:
        t_stress.add_row(
            r["scenario"],
            f"{r['total_return_pct']:+.1f}%",
            f"${r['final_equity_usd']:.2f}",
            f"{r['sharpe']:.2f}",
            f"{r['max_drawdown_pct']:.1f}%",
            f"{r['is_return_pct']:+.1f}%",
            f"{r['oos_return_pct']:+.1f}%",
            f"{r['oos_sharpe']:.2f}",
            f"{r['win_rate_pct']:.1f}%",
            f"${r['total_costs_usd']:.2f}",
        )
    console.print(t_stress)

    # 3) Bootstrap / Monte Carlo (2,000 paths) for BOTH $100 (2-slot) and $2,000 (3-slot)
    mc_3slot = bootstrap_trade_statistics(res_w3.trades, initial_capital=2000.0, n_sims=2000, avg_position_fraction=0.33)
    mc_2slot = bootstrap_trade_statistics(res_w2_100.trades, initial_capital=100.0, n_sims=2000, avg_position_fraction=0.50)

    # 4) Independent 1-Hour Granularity Cross-Timeframe Verification (180d, zero parameter re-tuning!)
    panel_1h = load_market_panel(root / "data" / "processed" / "ecosystem_1h", bar_seconds=3600)
    feat_1h = precompute_features(panel_1h)
    # Exact physical time-equivalent scaling: 50*4h = 200*1h EMA, 42*4h = 168*1h vol, 6*4h = 24*1h vol_24h, 18*4h = 72*1h hold
    ema_200_1h = _causal_ema(panel_1h.close, 200)
    ret1_1h = _causal_pct_change(panel_1h.close, 1)
    vol_168_1h = _causal_rolling_std(ret1_1h, 168)
    vol24_1h = _causal_rolling_sum(panel_1h.volume_usd, 24)

    res_1h_3 = run_backtest(
        panel_1h,
        make_s11_sync_liquidation_sniper(
            feat_1h,
            max_positions=3,
            wash_dist_ema50=-0.15,
            wash_breadth_min=0.45,
            hold_bars=72,
            reentry_cooldown_bars=24,
            hard_stop_pct=0.18,
            min_24h_vol_usd=1_000_000.0,
            min_history_bars=210,
            ema_ref=ema_200_1h,
            vol_ref=vol_168_1h,
            vol_24h_ref=vol24_1h,
        ),
        "SOL_SYNC_LIQ_SNIPER (1h Check, 3-slot)",
        initial_capital=2000.0,
        cost_model=SOLANA_DEX_BASE,
        start_bar=220,
    )
    res_1h_2 = run_backtest(
        panel_1h,
        make_s11_sync_liquidation_sniper(
            feat_1h,
            max_positions=2,
            wash_dist_ema50=-0.15,
            wash_breadth_min=0.45,
            hold_bars=72,
            reentry_cooldown_bars=24,
            hard_stop_pct=0.18,
            min_24h_vol_usd=1_000_000.0,
            min_history_bars=210,
            ema_ref=ema_200_1h,
            vol_ref=vol_168_1h,
            vol_24h_ref=vol24_1h,
        ),
        "SOL_SYNC_LIQ_SNIPER (1h Check, 2-slot, $100)",
        initial_capital=100.0,
        cost_model=SOLANA_DEX_BASE,
        start_bar=220,
    )
    res_1h_sol = run_backtest(panel_1h, make_benchmark_buy_hold("SOL"), "BH_SOL_1h", 2000.0, SOLANA_DEX_BASE, start_bar=220)

    console.print(
        f"\n[bold cyan]Independent 1-Hour Bar Cross-Check (180d, Zero Re-Tuning):[/bold cyan]\n"
        f"  3-slot ($2,000): {res_1h_3.metrics['total_return_pct']:+.1f}% | Sharpe {res_1h_3.metrics['sharpe']:+.2f} | "
        f"MaxDD {res_1h_3.metrics['max_drawdown_pct']:.1f}% | Trades {res_1h_3.metrics['n_trades']} | Win {res_1h_3.metrics['win_rate_pct']:.1f}%\n"
        f"  2-slot ($100)  : {res_1h_2.metrics['total_return_pct']:+.1f}% | Sharpe {res_1h_2.metrics['sharpe']:+.2f} | "
        f"MaxDD {res_1h_2.metrics['max_drawdown_pct']:.1f}% | Trades {res_1h_2.metrics['n_trades']} | Win {res_1h_2.metrics['win_rate_pct']:.1f}%\n"
        f"  BH_SOL (180d)  : {res_1h_sol.metrics['total_return_pct']:+.1f}% | MaxDD {res_1h_sol.metrics['max_drawdown_pct']:.1f}%"
    )

    # 5) Render SVG Charts
    split_idx = int(len(res_w3.equity_curve) * 0.60)
    render_multiline_svg(
        out_path=fig_dir / "equity_comparison.svg",
        title="900-Day Multi-Cycle Cumulative Return: Solana Spot Winner vs Benchmarks",
        subtitle="29 Liquid Solana Ecosystem Tokens (2024-06 to 2026-12) | 25bps DEX Fee + Slippage + Priority Gas | Strictly Causal",
        timestamps=res_w3.timestamps,
        series=[
            ("SOL_SYNC_LIQ (2-slot $100)", (res_w2_100.equity_curve / 100.0 - 1.0) * 100.0),
            ("SOL_SYNC_LIQ (3-slot $2k)", (res_w3.equity_curve / 2000.0 - 1.0) * 100.0),
            ("HL_LS4 (1x Mkt-Neutral)", (ls4_0["equity"] / 2000.0 - 1.0) * 100.0),
            ("BH_BTC", (res_btc.equity_curve / 2000.0 - 1.0) * 100.0),
            ("BH_SOL", (res_sol.equity_curve / 2000.0 - 1.0) * 100.0),
            ("EW_SOLANA", (res_ew.equity_curve / 2000.0 - 1.0) * 100.0),
        ],
        y_suffix="%",
        oos_split_idx=split_idx,
    )

    def _dd(eq: np.ndarray) -> np.ndarray:
        rm = np.maximum.accumulate(eq)
        return (eq / np.maximum(rm, 1e-9) - 1.0) * 100.0

    render_multiline_svg(
        out_path=fig_dir / "drawdown_comparison.svg",
        title="Underwater Drawdown Profile: Crash Risk Protection",
        subtitle="Comparing Max Drawdown of SOL_SYNC_LIQ_SNIPER vs Buy-and-Hold BTC, SOL, and Equal-Weight Solana Alts",
        timestamps=res_w3.timestamps,
        series=[
            ("SOL_SYNC_LIQ (3-slot)", _dd(res_w3.equity_curve)),
            ("HL_LS4 (1x Mkt-Neutral)", _dd(ls4_0["equity"])),
            ("BH_BTC", _dd(res_btc.equity_curve)),
            ("BH_SOL", _dd(res_sol.equity_curve)),
            ("EW_SOLANA", _dd(res_ew.equity_curve)),
        ],
        y_suffix="%",
        oos_split_idx=split_idx,
    )

    render_bar_comparison_svg(
        out_path=fig_dir / "capital_stress_chart.svg",
        title="Capital Tier ($100 to $10,000) & 2x Cost Stress Test",
        subtitle="Net 900-Day Return & Max Drawdown under Realistic Solana DEX Fees vs 2x Stress vs Low-Fee CLOB",
        items=[(r["scenario"], r["total_return_pct"], r["max_drawdown_pct"]) for r in stress_rows],
    )

    # Save full stress & verification artifact JSON
    summary = {
        "winner_3slot_2000": {
            "metrics": res_w3.metrics,
            "split": evaluate_in_sample_vs_oos(res_w3, 14400, 0.60),
            "monte_carlo": mc_3slot,
        },
        "winner_2slot_100": {
            "metrics": res_w2_100.metrics,
            "split": evaluate_in_sample_vs_oos(res_w2_100, 14400, 0.60),
            "monte_carlo": mc_2slot,
        },
        "benchmarks_900d": {
            "BH_BTC": {"metrics": res_btc.metrics, "split": evaluate_in_sample_vs_oos(res_btc, 14400, 0.60)},
            "BH_SOL": {"metrics": res_sol.metrics, "split": evaluate_in_sample_vs_oos(res_sol, 14400, 0.60)},
            "EW_SOLANA_UNIVERSE": {"metrics": res_ew.metrics, "split": evaluate_in_sample_vs_oos(res_ew, 14400, 0.60)},
            "S1_Naive_Mom_Baseline": {"metrics": res_s1.metrics, "split": evaluate_in_sample_vs_oos(res_s1, 14400, 0.60)},
        },
        "optional_track_b_hyperliquid": {
            "zero_funding_drag": {"full": ls4_0["full"], "is": ls4_0["is"], "oos": ls4_0["oos"]},
            "adverse_10pct_funding_drag": {"full": ls4_10["full"], "is": ls4_10["is"], "oos": ls4_10["oos"]},
        },
        "stress_matrix": stress_rows,
        "cross_timeframe_1h_180d": {
            "3slot_2000": res_1h_3.metrics,
            "2slot_100": res_1h_2.metrics,
            "BH_SOL_180d": res_1h_sol.metrics,
        },
    }
    (rep_dir / "stress_test_results.json").write_text(json.dumps(summary, indent=2))
    console.print(f"\n[green]Saved stress tests & SVG charts -> {rep_dir}[/green]")


if __name__ == "__main__":
    main()
