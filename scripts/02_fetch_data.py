"""Step 2: Fetch Dataset A (Solana ecosystem 4h+1h) and Dataset B (live Solana DEX pools)."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.table import Table

from quant_crypto.data_fetcher import fetch_all_research_data


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    out_dir = root / "data" / "processed"
    console = Console()
    console.print("[bold cyan]Fetching Dataset A (Solana ecosystem 4h/1h) & Dataset B (Solana DEX pools)...[/bold cyan]")

    manifest = fetch_all_research_data(out_dir=out_dir, days_4h=450, days_1h=180, max_gecko_pools=20)

    t1 = Table(title=f"Dataset A: Solana Ecosystem Universe ({manifest['ecosystem_count']} tokens)")
    t1.add_column("Symbol")
    t1.add_column("Sector")
    t1.add_column("Source")
    t1.add_column("4h Bars", justify="right")
    t1.add_column("1h Bars", justify="right")
    t1.add_column("Med 4h Vol ($M)", justify="right")
    t1.add_column("Start UTC")

    for row in manifest["ecosystem_tokens"]:
        t1.add_row(
            row["symbol"],
            row["sector"],
            row["source"],
            str(row["bars_4h"]),
            str(row["bars_1h"]),
            f"{row['median_4h_vol_usd'] / 1e6:.2f}",
            row["start_utc"][:10],
        )
    console.print(t1)

    t2 = Table(title=f"Dataset B: Live On-Chain Solana DEX Pools ({manifest['dex_pool_count']} pools)")
    t2.add_column("Token")
    t2.add_column("DEX")
    t2.add_column("Reserve ($M)", justify="right")
    t2.add_column("24h Vol ($M)", justify="right")
    t2.add_column("4h Bars", justify="right")
    t2.add_column("Start UTC")

    for p in manifest["solana_dex_pools"]:
        t2.add_row(
            p["base_symbol"],
            p["dex"],
            f"{p['reserve_usd'] / 1e6:.2f}",
            f"{p['volume_24h_usd'] / 1e6:.2f}",
            str(p["bars_4h"]),
            p["start_utc"][:10],
        )
    console.print(t2)


if __name__ == "__main__":
    main()
