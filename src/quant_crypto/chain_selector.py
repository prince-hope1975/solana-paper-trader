"""Live blockchain liquidity & execution-economics selector using DefiLlama public APIs."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

DEFILLAMA_CHAINS_URL = "https://api.llama.fi/v2/chains"
DEFILLAMA_DEXS_URL = (
    "https://api.llama.fi/overview/dexs"
    "?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true"
)
DEFILLAMA_PERPS_URL = (
    "https://api.llama.fi/overview/derivatives"
    "?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true"
)

# Realistic retail execution profiles per chain (conservative estimates for liquid altcoin pools)
CHAIN_EXECUTION_PROFILES: dict[str, dict[str, Any]] = {
    "Solana": {
        "gecko_network": "solana",
        "dexscreener_chain": "solana",
        "avg_swap_gas_usd": 0.005,       # Priority fee + base fee via Jupiter
        "typical_pool_fee_bps": 25.0,    # 0.25% typical altcoin Raydium/Orca/Meteora pool
        "native_symbol": "SOL",
        "router": "Jupiter Aggregator (Raydium/Orca/Meteora)",
    },
    "Base": {
        "gecko_network": "base",
        "dexscreener_chain": "base",
        "avg_swap_gas_usd": 0.015,
        "typical_pool_fee_bps": 25.0,
        "native_symbol": "ETH",
        "router": "Aerodrome / Uniswap v3",
    },
    "BSC": {
        "gecko_network": "bsc",
        "dexscreener_chain": "bsc",
        "avg_swap_gas_usd": 0.08,
        "typical_pool_fee_bps": 25.0,
        "native_symbol": "BNB",
        "router": "PancakeSwap v3",
    },
    "Arbitrum": {
        "gecko_network": "arbitrum",
        "dexscreener_chain": "arbitrum",
        "avg_swap_gas_usd": 0.03,
        "typical_pool_fee_bps": 25.0,
        "native_symbol": "ETH",
        "router": "Uniswap v3 / Camelot",
    },
    "Ethereum": {
        "gecko_network": "eth",
        "dexscreener_chain": "ethereum",
        "avg_swap_gas_usd": 5.00,        # Prohibitive for $100 accounts
        "typical_pool_fee_bps": 30.0,
        "native_symbol": "ETH",
        "router": "Uniswap v3",
    },
    "Sui": {
        "gecko_network": "sui-network",
        "dexscreener_chain": "sui",
        "avg_swap_gas_usd": 0.005,
        "typical_pool_fee_bps": 25.0,
        "native_symbol": "SUI",
        "router": "Cetus / Turbos",
    },
    "Avalanche": {
        "gecko_network": "avax",
        "dexscreener_chain": "avalanche",
        "avg_swap_gas_usd": 0.05,
        "typical_pool_fee_bps": 25.0,
        "native_symbol": "AVAX",
        "router": "LFJ / Uniswap",
    },
    "Hyperliquid L1": {
        "gecko_network": "hyperevm",
        "dexscreener_chain": "hyperliquid",
        "avg_swap_gas_usd": 0.00,
        "typical_pool_fee_bps": 3.5,     # Orderbook taker fee
        "native_symbol": "HYPE",
        "router": "Hyperliquid CLOB",
    },
}


@dataclass
class ChainScore:
    chain: str
    tvl_usd: float
    dex_vol_24h_usd: float
    dex_vol_7d_usd: float
    dex_vol_30d_usd: float
    perp_vol_30d_usd: float
    turnover_30d_ratio: float
    avg_swap_gas_usd: float
    typical_pool_fee_bps: float
    roundtrip_cost_pct_100usd: float
    roundtrip_cost_pct_2000usd: float
    small_account_viable: bool
    composite_score: float
    gecko_network: str
    router: str
    native_symbol: str


def _fetch_json(url: str, timeout: int = 25) -> Any:
    resp = requests.get(url, timeout=timeout, headers={"User-Agent": "quant-crypto-research/0.1"})
    resp.raise_for_status()
    return resp.json()


def _aggregate_protocol_volume_by_chain(payload: dict[str, Any]) -> dict[str, dict[str, float]]:
    """Sum 24h, 7d, 30d volumes per chain from DefiLlama overview endpoint."""
    agg: dict[str, dict[str, float]] = {}
    for proto in payload.get("protocols", []):
        breakdown24 = proto.get("breakdown24h") or {}
        # Prefer chain-level breakdown if present; otherwise split evenly or assign single chain
        chains = proto.get("chains") or []
        t24 = float(proto.get("total24h") or 0.0)
        t7 = float(proto.get("total7d") or 0.0)
        t30 = float(proto.get("total30d") or 0.0)

        if isinstance(breakdown24, dict) and breakdown24:
            # Compute chain share from 24h breakdown and apply to 7d/30d when multi-chain
            chain_24: dict[str, float] = {}
            for c_name, sub in breakdown24.items():
                if isinstance(sub, dict):
                    chain_24[c_name] = sum(float(v or 0.0) for v in sub.values())
                elif isinstance(sub, (int, float)):
                    chain_24[c_name] = float(sub)
            total_b24 = sum(chain_24.values())
            for c_name, v24 in chain_24.items():
                share = (v24 / total_b24) if total_b24 > 0 else (1.0 / max(len(chain_24), 1))
                entry = agg.setdefault(c_name, {"24h": 0.0, "7d": 0.0, "30d": 0.0})
                entry["24h"] += v24
                entry["7d"] += t7 * share
                entry["30d"] += t30 * share
        elif len(chains) == 1:
            c_name = chains[0]
            entry = agg.setdefault(c_name, {"24h": 0.0, "7d": 0.0, "30d": 0.0})
            entry["24h"] += t24
            entry["7d"] += t7
            entry["30d"] += t30
    return agg


def _normalize_chain_name(name: str) -> str:
    low = name.strip().lower()
    mapping = {
        "solana": "Solana",
        "ethereum": "Ethereum",
        "base": "Base",
        "bsc": "BSC",
        "binance": "BSC",
        "arbitrum": "Arbitrum",
        "sui": "Sui",
        "avalanche": "Avalanche",
        "avax": "Avalanche",
        "hyperliquid": "Hyperliquid L1",
        "hyperliquid l1": "Hyperliquid L1",
    }
    return mapping.get(low, name)


def evaluate_chains(raw_output_dir: Path | None = None) -> dict[str, Any]:
    """Fetch live DefiLlama chain TVL, DEX volume, and perp volume and rank chains."""
    chains_raw = _fetch_json(DEFILLAMA_CHAINS_URL)
    dexs_raw = _fetch_json(DEFILLAMA_DEXS_URL)
    try:
        perps_raw = _fetch_json(DEFILLAMA_PERPS_URL)
    except Exception:
        perps_raw = {"protocols": []}

    if raw_output_dir is not None:
        raw_output_dir.mkdir(parents=True, exist_ok=True)
        (raw_output_dir / "defillama_chains.json").write_text(json.dumps(chains_raw, indent=2))
        (raw_output_dir / "defillama_dexs_summary.json").write_text(
            json.dumps(
                {
                    "total24h": dexs_raw.get("total24h"),
                    "total7d": dexs_raw.get("total7d"),
                    "total30d": dexs_raw.get("total30d"),
                    "allChains": dexs_raw.get("allChains"),
                },
                indent=2,
            )
        )

    tvl_map: dict[str, float] = {}
    for row in chains_raw:
        cname = _normalize_chain_name(str(row.get("name", "")))
        tvl_map[cname] = tvl_map.get(cname, 0.0) + float(row.get("tvl") or 0.0)

    dex_agg_raw = _aggregate_protocol_volume_by_chain(dexs_raw)
    dex_agg: dict[str, dict[str, float]] = {}
    for k, v in dex_agg_raw.items():
        nk = _normalize_chain_name(k)
        e = dex_agg.setdefault(nk, {"24h": 0.0, "7d": 0.0, "30d": 0.0})
        e["24h"] += v["24h"]
        e["7d"] += v["7d"]
        e["30d"] += v["30d"]

    perp_agg_raw = _aggregate_protocol_volume_by_chain(perps_raw)
    perp_agg: dict[str, dict[str, float]] = {}
    for k, v in perp_agg_raw.items():
        nk = _normalize_chain_name(k)
        e = perp_agg.setdefault(nk, {"24h": 0.0, "7d": 0.0, "30d": 0.0})
        e["24h"] += v["24h"]
        e["7d"] += v["7d"]
        e["30d"] += v["30d"]

    scores: list[ChainScore] = []
    for chain, prof in CHAIN_EXECUTION_PROFILES.items():
        tvl = tvl_map.get(chain, 0.0)
        dvol = dex_agg.get(chain, {"24h": 0.0, "7d": 0.0, "30d": 0.0})
        pvol = perp_agg.get(chain, {"24h": 0.0, "7d": 0.0, "30d": 0.0})

        vol_30d = dvol["30d"]
        vol_7d = dvol["7d"]
        vol_24h = dvol["24h"]
        perp_30d = pvol["30d"]

        # Skip chains with negligible spot DEX activity for spot multi-token winner rotation
        if vol_30d <= 0 and perp_30d <= 0:
            continue

        turnover = (vol_30d / tvl) if tvl > 0 else 0.0

        # Round-trip execution cost (%) for a $100 position (e.g. $50-$100 trade) vs $2,000 ($500 trade)
        gas_rt = 2.0 * prof["avg_swap_gas_usd"]
        fee_rt_pct = 2.0 * (prof["typical_pool_fee_bps"] / 100.0)  # in %
        rt_cost_100 = fee_rt_pct + (gas_rt / 100.0) * 100.0
        rt_cost_2000 = fee_rt_pct + (gas_rt / 500.0) * 100.0

        # Hard filter: if gas alone eats >1% of a $100 trade, it's not viable for a small starter account
        small_viable = (gas_rt / 100.0) <= 0.01 and vol_30d > 5e8

        # Composite score: spot DEX liquidity + volume velocity + cost efficiency for $100-$2,000 accounts
        log_vol30 = math.log10(max(vol_30d, 1.0))
        log_vol7 = math.log10(max(vol_7d, 1.0))
        log_tvl = math.log10(max(tvl, 1.0))
        cost_penalty = rt_cost_100 * 1.5  # Heavily penalize high gas chains

        composite = (
            0.45 * log_vol30
            + 0.25 * log_vol7
            + 0.20 * log_tvl
            + 0.10 * min(turnover, 15.0)
            - cost_penalty
        )
        if not small_viable:
            composite -= 10.0

        scores.append(
            ChainScore(
                chain=chain,
                tvl_usd=round(tvl, 2),
                dex_vol_24h_usd=round(vol_24h, 2),
                dex_vol_7d_usd=round(vol_7d, 2),
                dex_vol_30d_usd=round(vol_30d, 2),
                perp_vol_30d_usd=round(perp_30d, 2),
                turnover_30d_ratio=round(turnover, 3),
                avg_swap_gas_usd=prof["avg_swap_gas_usd"],
                typical_pool_fee_bps=prof["typical_pool_fee_bps"],
                roundtrip_cost_pct_100usd=round(rt_cost_100, 4),
                roundtrip_cost_pct_2000usd=round(rt_cost_2000, 4),
                small_account_viable=small_viable,
                composite_score=round(composite, 4),
                gecko_network=prof["gecko_network"],
                router=prof["router"],
                native_symbol=prof["native_symbol"],
            )
        )

    scores.sort(key=lambda x: x.composite_score, reverse=True)
    selected = scores[0] if scores else None
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "selected_chain": asdict(selected) if selected else None,
        "rankings": [asdict(s) for s in scores],
    }
