"""Step 1: Query live DefiLlama liquidity/volume and select optimal chain."""

from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console
from rich.table import Table

from quant_crypto.chain_selector import evaluate_chains


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    raw_dir = root / "data" / "raw"
    out_file = root / "data" / "processed" / "chain_selection.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)

    result = evaluate_chains(raw_output_dir=raw_dir)
    out_file.write_text(json.dumps(result, indent=2))

    console = Console()
    table = Table(title="Live Blockchain Liquidity & Small-Capital Viability Ranking")
    table.add_column("Rank", justify="right")
    table.add_column("Chain")
    table.add_column("TVL ($B)", justify="right")
    table.add_column("DEX 24h ($B)", justify="right")
    table.add_column("DEX 30d ($B)", justify="right")
    table.add_column("Gas/Swap", justify="right")
    table.add_column("RT Cost @ $100", justify="right")
    table.add_column("Viable ($100)?", justify="center")
    table.add_column("Score", justify="right")

    for i, r in enumerate(result["rankings"], start=1):
        table.add_row(
            str(i),
            r["chain"],
            f"{r['tvl_usd'] / 1e9:.2f}",
            f"{r['dex_vol_24h_usd'] / 1e9:.2f}",
            f"{r['dex_vol_30d_usd'] / 1e9:.2f}",
            f"${r['avg_swap_gas_usd']:.3f}",
            f"{r['roundtrip_cost_pct_100usd']:.2f}%",
            "YES" if r["small_account_viable"] else "NO",
            f"{r['composite_score']:.2f}",
        )

    console.print(table)
    sel = result["selected_chain"]
    if sel:
        console.print(
            f"\n[bold green]Selected Chain:[/bold green] {sel['chain']} "
            f"(30d DEX Vol: ${sel['dex_vol_30d_usd']/1e9:.2f}B, "
            f"TVL: ${sel['tvl_usd']/1e9:.2f}B, "
            f"RT Cost @ $100: {sel['roundtrip_cost_pct_100usd']:.2f}%, "
            f"Router: {sel['router']})"
        )


if __name__ == "__main__":
    main()
