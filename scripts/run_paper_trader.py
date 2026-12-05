"""Live multi-week paper-trading CLI for SOL_SYNC_LIQ_SNIPER_V1 ($100 & $2,000 paper accounts)."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from rich.console import Console
from rich.table import Table

from quant_crypto.notifier import dispatch_alerts
from quant_crypto.paper_trader import PaperTradingEngine, fetch_live_universe_states


def print_dashboard(console: Console, status: dict, scan_result: dict | None = None) -> None:
    t_acc = Table(title="Live Paper-Trading Accounts (SOL_SYNC_LIQ_SNIPER_V1)")
    t_acc.add_column("Account")
    t_acc.add_column("Start $", justify="right")
    t_acc.add_column("Equity $", justify="right")
    t_acc.add_column("Cash $", justify="right")
    t_acc.add_column("Return%", justify="right")
    t_acc.add_column("Exp%", justify="right")
    t_acc.add_column("Open", justify="right")
    t_acc.add_column("Trades", justify="right")
    t_acc.add_column("Win%", justify="right")
    t_acc.add_column("Costs $", justify="right")

    for a in status["accounts"]:
        t_acc.add_row(
            a["account_id"],
            f"${a['initial_capital_usd']:.2f}",
            f"${a['equity_usd']:.2f}",
            f"${a['cash_usd']:.2f}",
            f"{a['return_pct']:+.2f}%",
            f"{a['exposure_pct']:.1f}%",
            f"{len(a['open_positions'])}/{a['max_positions']}",
            str(a["closed_trades_count"]),
            f"{a['win_rate_pct']:.1f}%",
            f"${a['total_costs_usd']:.2f}",
        )
    console.print(t_acc)

    if scan_result is not None:
        sig_txt = "[bold green]TRIGGERED (DEPLOYING)[/bold green]" if scan_result["signal_triggered"] else "[yellow]STANDBY (100% USDC CASH)[/yellow]"
        console.print(
            f"\n[bold]Live Washout Meter ({scan_result['timestamp_utc']}):[/bold] "
            f"{scan_result['washed_tokens']}/{scan_result['eligible_tokens']} tokens <= -15% vs EMA50 "
            f"([bold]{scan_result['washed_breadth_pct']:.1f}%[/bold] vs trigger {scan_result['trigger_threshold_pct']:.1f}%) -> {sig_txt}"
        )
        if scan_result["events"]:
            for ev in scan_result["events"]:
                console.print(f"  [bold cyan]{ev}[/bold cyan]")

        t_c = Table(title="Most Oversold Liquid Solana Candidates (Live 4h Scan)")
        t_c.add_column("Symbol")
        t_c.add_column("Price ($)", justify="right")
        t_c.add_column("vs EMA50", justify="right")
        t_c.add_column("4h Vol Std", justify="right")
        t_c.add_column("24h Vol ($M)", justify="right")
        t_c.add_column("Washed?", justify="center")
        for c in scan_result["closest_candidates"]:
            t_c.add_row(
                c["symbol"],
                f"{c['price']:.6g}",
                f"{c['dist_ema50_pct']:+.2f}%",
                f"{c['vol_std_pct']:.2f}%",
                f"{c['vol_24h_m']:.2f}",
                "YES" if c["is_washed"] else "no",
            )
        console.print(t_c)


def main() -> None:
    parser = argparse.ArgumentParser(description="Live Solana Paper-Trading Simulator")
    parser.add_argument("--once", action="store_true", help="Run one live market scan and paper execution cycle")
    parser.add_argument("--watch", action="store_true", help="Run continuously on a fixed interval (for multi-week live test)")
    parser.add_argument("--interval-minutes", type=int, default=240, help="Polling interval in minutes for --watch (default: 240 = 4h)")
    parser.add_argument("--status", action="store_true", help="Display current SQLite ledger status offline")
    parser.add_argument("--notify", action="store_true", help="Send smart ntfy/Telegram alerts (trades, >=30% watch, daily UTC digest)")
    parser.add_argument("--notify-always", action="store_true", help="Force sending ntfy/Telegram status alert immediately (useful for testing)")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    db_path = root / "data" / "paper_trading.db"
    cfg_path = root / "config" / "strategy.json"
    status_json = root / "reports" / "paper_status.json"
    eq_svg = root / "reports" / "figures" / "paper_equity.svg"
    dashboard_md = root / "PAPER_DASHBOARD.md"

    engine = PaperTradingEngine(db_path=db_path, config_path=cfg_path)
    console = Console()

    if args.status and not args.once and not args.watch:
        st = engine.get_status()
        print_dashboard(console, st)
        return

    symbols = engine.config["universe"]["symbols"]

    def _run_cycle() -> None:
        console.print("[cyan]Fetching live 4h OHLCV candles for Solana ecosystem universe...[/cyan]")
        states = fetch_live_universe_states(symbols)
        result = engine.process_market_snapshot(states)
        status = engine.get_status()
        status_json.parent.mkdir(parents=True, exist_ok=True)
        status_json.write_text(json.dumps(result, indent=2))
        engine.export_live_equity_svg(eq_svg)
        engine.export_live_dashboard_md(dashboard_md, scan_result=result, states=states)
        print_dashboard(console, status, scan_result=result)

        if args.notify or args.notify_always:
            price_map = {s.symbol: s.last_close for s in states}
            alert_res = dispatch_alerts(result, force_always=args.notify_always, price_map=price_map)
            console.print(
                f"\n[bold]Alerts:[/bold] send={alert_res['should_send']} | "
                f"ntfy={alert_res['ntfy']} | telegram={alert_res['telegram']}"
            )

    if args.watch:
        console.print(f"[bold green]Starting continuous live paper trader (every {args.interval_minutes} min)...[/bold green]")
        while True:
            try:
                _run_cycle()
            except Exception as exc:
                console.print(f"[red]Cycle error: {exc}[/red]")
            time.sleep(max(args.interval_minutes, 1) * 60)
    else:
        _run_cycle()


if __name__ == "__main__":
    main()
