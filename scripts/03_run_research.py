"""Step 3 & 4: Run fair comparative backtest & strict IS/OOS walk-forward across all candidate strategies."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

from quant_crypto.backtester import load_market_panel, run_backtest
from quant_crypto.cost_model import SOLANA_DEX_BASE
from quant_crypto.evaluation import bootstrap_trade_statistics, evaluate_in_sample_vs_oos
from quant_crypto.strategies import (
    make_benchmark_buy_hold,
    make_benchmark_equal_weight,
    make_s1_rs_momentum_rotation,
    make_s2_donchian_breakout,
    make_s3_flow_quality_momentum,
    make_s4_leader_pullback,
    make_s5_dual_mom_voltarget,
    make_s6_ablation_noregime_mom,
    make_s7_liquidation_snapback_mr,
    make_s8_lowvol_oversold_factor,
    make_s9_regime_adaptive_allweather,
    make_s10_capitulation_sniper,
    precompute_features,
)


def run_suite_on_panel(
    panel_dir: Path,
    suite_label: str,
    exclude_from_trading: set[str],
    min_24h_vol_usd: float,
    initial_capital: float = 2000.0,
    start_bar: int = 125,
) -> list[dict[str, Any]]:
    panel = load_market_panel(panel_dir, bar_seconds=14400)
    feat = precompute_features(panel)

    candidates: list[tuple[str, Any, float]] = [
        ("BH_BTC", make_benchmark_buy_hold("BTC"), 1.0),
        ("BH_SOL", make_benchmark_buy_hold("SOL"), 1.0),
        (
            "EW_SOLANA_UNIVERSE",
            make_benchmark_equal_weight(feat, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            1.0 / max(panel.n_assets - len(exclude_from_trading), 1),
        ),
        (
            "S1_RS_Mom_Trend",
            make_s1_rs_momentum_rotation(feat, max_positions=3, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.33,
        ),
        (
            "S2_Donchian_Breakout",
            make_s2_donchian_breakout(feat, max_positions=3, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.33,
        ),
        (
            "S3_Flow_Quality_Mom",
            make_s3_flow_quality_momentum(feat, max_positions=3, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.33,
        ),
        (
            "S4_Leader_Pullback",
            make_s4_leader_pullback(feat, max_positions=3, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.33,
        ),
        (
            "S5_DualMom_VolTarget",
            make_s5_dual_mom_voltarget(feat, max_positions=3, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.33,
        ),
        (
            "S6_Control_NoRegime",
            make_s6_ablation_noregime_mom(feat, max_positions=3, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.33,
        ),
        (
            "S7_Liq_Snapback_MR",
            make_s7_liquidation_snapback_mr(feat, max_positions=3, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.33,
        ),
        (
            "S8_LowVol_Oversold",
            make_s8_lowvol_oversold_factor(feat, max_positions=3, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.33,
        ),
        (
            "S9_AllWeather_Adapt",
            make_s9_regime_adaptive_allweather(feat, max_positions=3, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.33,
        ),
        (
            "S10_Capitulation_Snp",
            make_s10_capitulation_sniper(feat, max_positions=2, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_from_trading),
            0.50,
        ),
    ]

    # Filter out benchmarks whose symbols don't exist in this panel (e.g. DEX-only panel)
    rows: list[dict[str, Any]] = []
    for name, fn, avg_pos_frac in candidates:
        if name == "BH_BTC" and panel.symbol_index("BTC") is None:
            continue
        if name == "BH_SOL" and panel.symbol_index("SOL") is None:
            continue

        res = run_backtest(
            panel=panel,
            strategy_fn=fn,
            strategy_name=name,
            initial_capital=initial_capital,
            cost_model=SOLANA_DEX_BASE,
            start_bar=start_bar,
        )
        split = evaluate_in_sample_vs_oos(res, panel.bar_seconds, is_fraction=0.60)
        boot = bootstrap_trade_statistics(res.trades, initial_capital=initial_capital, avg_position_fraction=avg_pos_frac)
        rows.append(
            {
                "dataset": suite_label,
                "strategy": name,
                "metrics": res.metrics,
                "split": split,
                "bootstrap": boot,
            }
        )
    return rows


def print_table(console: Console, title: str, rows: list[dict[str, Any]]) -> None:
    t = Table(title=title)
    t.add_column("Strategy")
    t.add_column("Tot%", justify="right")
    t.add_column("Sharpe", justify="right")
    t.add_column("MaxDD%", justify="right")
    t.add_column("IS Ret%", justify="right")
    t.add_column("OOS Ret%", justify="right")
    t.add_column("OOS Shp", justify="right")
    t.add_column("Trades", justify="right")
    t.add_column("Win%", justify="right")
    t.add_column("PF", justify="right")
    t.add_column("Exp%", justify="right")
    t.add_column("p-val", justify="right")

    for r in rows:
        m = r["metrics"]
        sp = r["split"]
        bt = r["bootstrap"]
        t.add_row(
            r["strategy"],
            f"{m['total_return_pct']:+.1f}",
            f"{m['sharpe']:.2f}",
            f"{m['max_drawdown_pct']:.1f}",
            f"{sp['in_sample']['return_pct']:+.1f}",
            f"{sp['out_of_sample']['return_pct']:+.1f}",
            f"{sp['out_of_sample']['sharpe']:.2f}",
            str(m["n_trades"]),
            f"{m['win_rate_pct']:.1f}",
            f"{m['profit_factor']:.2f}",
            f"{m['avg_exposure_pct']:.0f}",
            f"{bt['p_value_expectancy']:.3f}" if bt["n_trades"] >= 5 else "-",
        )
    console.print(t)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    eco_dir = root / "data" / "processed" / "ecosystem_4h"
    dex_dir = root / "data" / "processed" / "solana_dex_4h"
    rep_dir = root / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)

    console = Console()
    eco_rows = run_suite_on_panel(
        panel_dir=eco_dir,
        suite_label="Dataset_A_Solana_Ecosystem_4h",
        exclude_from_trading={"BTC", "ETH"},
        min_24h_vol_usd=1_000_000.0,
        initial_capital=2000.0,
        start_bar=125,
    )
    print_table(console, "Dataset A: Solana Ecosystem (4h, ~450d, Solana DEX 25bps+Slip+Gas)", eco_rows)

    dex_rows: list[dict[str, Any]] = []
    if dex_dir.exists() and list(dex_dir.glob("*.csv")):
        dex_rows = run_suite_on_panel(
            panel_dir=dex_dir,
            suite_label="Dataset_B_Live_Solana_DEX_Pools_4h",
            exclude_from_trading=set(),
            min_24h_vol_usd=250_000.0,
            initial_capital=2000.0,
            start_bar=125,
        )
        print_table(console, "Dataset B: Live On-Chain Solana DEX Pools (GeckoTerminal 4h, caveat: survivorship bias)", dex_rows)

    out = {"ecosystem_4h": eco_rows, "solana_dex_4h": dex_rows}
    (rep_dir / "research_comparison.json").write_text(json.dumps(out, indent=2))
    console.print(f"\n[green]Saved research comparison -> {rep_dir / 'research_comparison.json'}[/green]")


if __name__ == "__main__":
    main()
