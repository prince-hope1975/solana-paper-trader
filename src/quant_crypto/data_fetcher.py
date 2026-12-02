"""Market data fetcher for Solana ecosystem (Binance Vision long-horizon + GeckoTerminal DEX pools)."""

from __future__ import annotations

import csv
import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

# Binance public market-data mirror (works globally without geo-blocks, zero auth)
BINANCE_DATA_BASE = "https://data-api.binance.vision/api/v3"
OKX_DATA_BASE = "https://www.okx.com/api/v5/market"
GECKOTERMINAL_BASE = "https://api.geckoterminal.com/api/v2"
DEXSCREENER_BASE = "https://api.dexscreener.com"

# Canonical liquid Solana ecosystem universe (native SPL tokens + Solana wrapped majors)
# Intentionally includes winners, infra/DeFi, AND high-beta tokens with large drawdowns
# to mitigate survivorship bias in multi-regime backtesting.
SOLANA_ECOSYSTEM_SYMBOLS: list[dict[str, str]] = [
    {"symbol": "SOL", "pair": "SOLUSDT", "sector": "native"},
    {"symbol": "BTC", "pair": "BTCUSDT", "sector": "benchmark"},
    {"symbol": "ETH", "pair": "ETHUSDT", "sector": "benchmark"},
    {"symbol": "JUP", "pair": "JUPUSDT", "sector": "defi"},
    {"symbol": "RAY", "pair": "RAYUSDT", "sector": "defi"},
    {"symbol": "JTO", "pair": "JTOUSDT", "sector": "defi"},
    {"symbol": "PYTH", "pair": "PYTHUSDT", "sector": "infra"},
    {"symbol": "ORCA", "pair": "ORCAUSDT", "sector": "defi"},
    {"symbol": "KMNO", "pair": "KMNOUSDT", "sector": "defi"},
    {"symbol": "W", "pair": "WUSDT", "sector": "infra"},
    {"symbol": "TNSR", "pair": "TNSRUSDT", "sector": "nft_defi"},
    {"symbol": "RENDER", "pair": "RENDERUSDT", "sector": "depin_ai"},
    {"symbol": "IO", "pair": "IOUSDT", "sector": "depin_ai"},
    {"symbol": "FIDA", "pair": "FIDAUSDT", "sector": "infra"},
    {"symbol": "BONK", "pair": "BONKUSDT", "sector": "meme"},
    {"symbol": "WIF", "pair": "WIFUSDT", "sector": "meme"},
    {"symbol": "BOME", "pair": "BOMEUSDT", "sector": "meme"},
    {"symbol": "PENGU", "pair": "PENGUUSDT", "sector": "meme"},
    {"symbol": "PNUT", "pair": "PNUTUSDT", "sector": "meme"},
    {"symbol": "ACT", "pair": "ACTUSDT", "sector": "ai_meme"},
    {"symbol": "TRUMP", "pair": "TRUMPUSDT", "sector": "meme"},
    {"symbol": "LAYER", "pair": "LAYERUSDT", "sector": "infra"},
    {"symbol": "GMT", "pair": "GMTUSDT", "sector": "gaming"},
    {"symbol": "AUDIO", "pair": "AUDIOUSDT", "sector": "consumer"},
    {"symbol": "HNT", "pair": "HNTUSDT", "sector": "depin"},
    {"symbol": "AIXBT", "pair": "AIXBTUSDT", "sector": "ai"},
    {"symbol": "VIRTUAL", "pair": "VIRTUALUSDT", "sector": "ai"},
    {"symbol": "PUMP", "pair": "PUMPUSDT", "sector": "meme_infra"},
    {"symbol": "FARTCOIN", "pair": "FARTCOINUSDT", "sector": "meme"},
    {"symbol": "POPCAT", "pair": "POPCATUSDT", "sector": "meme"},
    {"symbol": "MEW", "pair": "MEWUSDT", "sector": "meme"},
    {"symbol": "DRIFT", "pair": "DRIFTUSDT", "sector": "defi"},
    {"symbol": "GRASS", "pair": "GRASSUSDT", "sector": "depin_ai"},
    {"symbol": "ME", "pair": "MEUSDT", "sector": "nft_defi"},
    {"symbol": "LINK", "pair": "LINKUSDT", "sector": "infra"},
]

STABLE_SYMBOLS = {
    "USDC", "USDT", "PYUSD", "USDS", "DAI", "USDG", "FDUSD", "USDE", "EURC", "USTC",
    "WSOL", "SOL", "MSOL", "JITOSOL", "BSOL", "JUPSOL", "INF", "BNSOL",
}


@dataclass
class PoolMetadata:
    pool_address: str
    name: str
    base_symbol: str
    base_address: str
    quote_symbol: str
    dex: str
    reserve_usd: float
    volume_24h_usd: float
    txns_24h_buys: int
    txns_24h_sells: int
    price_usd: float
    pool_created_at: str | None


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": "quant-crypto-research/0.1", "Accept": "application/json"})
    return s


def fetch_binance_klines(
    session: requests.Session,
    pair: str,
    interval: str = "4h",
    days: int = 400,
) -> list[dict[str, Any]]:
    """Fetch paginated OHLCV bars from Binance public data mirror."""
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - days * 86_400 * 1000
    rows: list[dict[str, Any]] = []
    cur = start_ms

    while cur < end_ms:
        params = {
            "symbol": pair,
            "interval": interval,
            "startTime": cur,
            "endTime": end_ms,
            "limit": 1000,
        }
        resp = session.get(f"{BINANCE_DATA_BASE}/klines", params=params, timeout=20)
        if resp.status_code == 400:
            # Symbol not listed on Binance spot
            return []
        resp.raise_for_status()
        data = resp.json()
        if not data:
            break
        for k in data:
            rows.append(
                {
                    "timestamp": int(k[0]) // 1000,
                    "open": float(k[1]),
                    "high": float(k[2]),
                    "low": float(k[3]),
                    "close": float(k[4]),
                    "volume_base": float(k[5]),
                    "volume_usd": float(k[7]),
                    "trades": int(k[8]),
                    "taker_buy_usd": float(k[10]),
                }
            )
        last_open_ms = int(data[-1][0])
        if last_open_ms <= cur or len(data) < 1000:
            break
        cur = last_open_ms + 1
        time.sleep(0.05)

    # Deduplicate and sort chronologically
    dedup = {r["timestamp"]: r for r in rows}
    return [dedup[t] for t in sorted(dedup.keys())]


def fetch_okx_klines(
    session: requests.Session,
    symbol: str,
    bar: str = "4H",
    days: int = 400,
) -> list[dict[str, Any]]:
    """Fallback OHLCV fetcher via OKX public history-candles for tokens not on Binance spot."""
    inst_id = f"{symbol}-USDT"
    end_ms = int(time.time() * 1000)
    start_ms = end_ms - days * 86_400 * 1000
    rows: list[dict[str, Any]] = []
    after: int | None = None

    for _ in range(28):
        params: dict[str, Any] = {"instId": inst_id, "bar": bar, "limit": 100}
        if after is not None:
            params["after"] = str(after)
        try:
            resp = session.get(f"{OKX_DATA_BASE}/history-candles", params=params, timeout=8)
        except Exception:
            break
        if resp.status_code != 200:
            break
        payload = resp.json()
        if payload.get("code") != "0":
            break
        data = payload.get("data") or []
        if not data:
            break
        for k in data:
            ts_ms = int(k[0])
            if ts_ms < start_ms:
                continue
            rows.append(
                {
                    "timestamp": ts_ms // 1000,
                    "open": float(k[1]),
                    "high": float(k[2]),
                    "low": float(k[3]),
                    "close": float(k[4]),
                    "volume_base": float(k[5]),
                    "volume_usd": float(k[7]),
                    "trades": 0,
                    "taker_buy_usd": float(k[7]) * 0.5,
                }
            )
        oldest_ms = int(data[-1][0])
        if oldest_ms <= start_ms or (after is not None and oldest_ms >= after):
            break
        after = oldest_ms
        time.sleep(0.10)

    dedup = {r["timestamp"]: r for r in rows}
    return [dedup[t] for t in sorted(dedup.keys())]


def fetch_gecko_top_solana_pools(
    session: requests.Session,
    pages: int = 4,
    min_reserve_usd: float = 500_000.0,
    min_vol_24h_usd: float = 250_000.0,
) -> list[PoolMetadata]:
    """Fetch top liquid Solana DEX pools directly from GeckoTerminal."""
    pools: list[PoolMetadata] = []
    seen_base: set[str] = set()

    for page in range(1, pages + 1):
        url = f"{GECKOTERMINAL_BASE}/networks/solana/pools"
        resp = session.get(
            url,
            params={"page": page, "sort": "h24_volume_usd_desc"},
            timeout=20,
        )
        if resp.status_code == 429:
            time.sleep(2.5)
            resp = session.get(
                url,
                params={"page": page, "sort": "h24_volume_usd_desc"},
                timeout=20,
            )
        if resp.status_code != 200:
            break
        data = resp.json().get("data") or []
        for item in data:
            attr = item.get("attributes") or {}
            rel = item.get("relationships") or {}
            name = str(attr.get("name") or "")
            parts = [p.strip() for p in name.split("/")]
            if len(parts) < 2:
                continue
            base_sym = parts[0].upper()
            quote_sym = parts[1].split()[0].upper()
            if base_sym in STABLE_SYMBOLS:
                continue
            reserve = float(attr.get("reserve_in_usd") or 0.0)
            vol24 = float((attr.get("volume_usd") or {}).get("h24") or 0.0)
            if reserve < min_reserve_usd or vol24 < min_vol_24h_usd:
                continue
            base_id = str((rel.get("base_token") or {}).get("data", {}).get("id", ""))
            base_addr = base_id.replace("solana_", "")
            if base_addr in seen_base or base_sym in seen_base:
                continue
            seen_base.add(base_addr)
            seen_base.add(base_sym)

            dex_id = str((rel.get("dex") or {}).get("data", {}).get("id", "unknown"))
            tx24 = (attr.get("transactions") or {}).get("h24") or {}
            pools.append(
                PoolMetadata(
                    pool_address=str(attr.get("address") or ""),
                    name=name,
                    base_symbol=base_sym,
                    base_address=base_addr,
                    quote_symbol=quote_sym,
                    dex=dex_id,
                    reserve_usd=reserve,
                    volume_24h_usd=vol24,
                    txns_24h_buys=int(tx24.get("buys") or 0),
                    txns_24h_sells=int(tx24.get("sells") or 0),
                    price_usd=float(attr.get("base_token_price_usd") or 0.0),
                    pool_created_at=attr.get("pool_created_at"),
                )
            )
        time.sleep(0.5)

    pools.sort(key=lambda p: p.volume_24h_usd, reverse=True)
    return pools


def fetch_gecko_pool_ohlcv(
    session: requests.Session,
    pool_address: str,
    timeframe: str = "hour",
    aggregate: int = 4,
    limit: int = 1000,
) -> list[dict[str, Any]]:
    """Fetch OHLCV candles for a Solana DEX pool from GeckoTerminal."""
    url = f"{GECKOTERMINAL_BASE}/networks/solana/pools/{pool_address}/ohlcv/{timeframe}"
    for attempt in range(3):
        resp = session.get(
            url,
            params={"aggregate": aggregate, "limit": limit, "currency": "usd"},
            timeout=20,
        )
        if resp.status_code == 429:
            time.sleep(2.5 * (attempt + 1))
            continue
        if resp.status_code != 200:
            return []
        ohlcv = (
            resp.json()
            .get("data", {})
            .get("attributes", {})
            .get("ohlcv_list", [])
        )
        rows = [
            {
                "timestamp": int(c[0]),
                "open": float(c[1]),
                "high": float(c[2]),
                "low": float(c[3]),
                "close": float(c[4]),
                "volume_usd": float(c[5]),
            }
            for c in ohlcv
        ]
        dedup = {r["timestamp"]: r for r in rows}
        return [dedup[t] for t in sorted(dedup.keys())]
    return []


def save_ohlcv_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _load_existing_csv(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open("r", newline="") as f:
        for row in csv.DictReader(f):
            rows.append(
                {
                    "timestamp": int(float(row["timestamp"])),
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    "volume_usd": float(row.get("volume_usd") or 0.0),
                }
            )
    return rows


def fetch_all_research_data(
    out_dir: Path,
    days_4h: int = 450,
    days_1h: int = 180,
    max_gecko_pools: int = 20,
) -> dict[str, Any]:
    """Download both Dataset A (broad Solana ecosystem) and Dataset B (live Solana DEX pools)."""
    session = _session()
    eco_4h_dir = out_dir / "ecosystem_4h"
    eco_1h_dir = out_dir / "ecosystem_1h"
    dex_4h_dir = out_dir / "solana_dex_4h"
    eco_4h_dir.mkdir(parents=True, exist_ok=True)
    eco_1h_dir.mkdir(parents=True, exist_ok=True)
    dex_4h_dir.mkdir(parents=True, exist_ok=True)

    eco_manifest: list[dict[str, Any]] = []
    for item in SOLANA_ECOSYSTEM_SYMBOLS:
        sym = item["symbol"]
        pair = item["pair"]
        f4 = eco_4h_dir / f"{sym}.csv"
        f1 = eco_1h_dir / f"{sym}.csv"
        source = "binance"

        if f4.exists():
            rows_4h = _load_existing_csv(f4)
            rows_1h = _load_existing_csv(f1)
        else:
            try:
                rows_4h = fetch_binance_klines(session, pair, interval="4h", days=days_4h)
            except Exception:
                rows_4h = []
            if len(rows_4h) < 120:
                continue
            save_ohlcv_csv(f4, rows_4h)
            try:
                rows_1h = fetch_binance_klines(session, pair, interval="1h", days=days_1h)
            except Exception:
                rows_1h = []
            if rows_1h:
                save_ohlcv_csv(f1, rows_1h)

        if len(rows_4h) < 120:
            continue

        eco_manifest.append(
            {
                "symbol": sym,
                "pair": pair,
                "sector": item["sector"],
                "source": source,
                "bars_4h": len(rows_4h),
                "bars_1h": len(rows_1h),
                "start_utc": datetime.fromtimestamp(rows_4h[0]["timestamp"], timezone.utc).isoformat(),
                "end_utc": datetime.fromtimestamp(rows_4h[-1]["timestamp"], timezone.utc).isoformat(),
                "median_4h_vol_usd": sorted(r["volume_usd"] for r in rows_4h)[len(rows_4h) // 2],
            }
        )

    # Dataset B: Live on-chain Solana DEX pools via GeckoTerminal
    try:
        pools = fetch_gecko_top_solana_pools(
            session, pages=4, min_reserve_usd=500_000.0, min_vol_24h_usd=250_000.0
        )
    except Exception:
        pools = []

    dex_manifest: list[dict[str, Any]] = []
    for pool in pools[:max_gecko_pools]:
        safe_sym = "".join(c for c in pool.base_symbol if c.isalnum() or c in ("_", "-"))
        fname = f"{safe_sym}_{pool.pool_address[:6]}.csv"
        fpath = dex_4h_dir / fname
        if fpath.exists():
            rows = _load_existing_csv(fpath)
        else:
            try:
                rows = fetch_gecko_pool_ohlcv(session, pool.pool_address, timeframe="hour", aggregate=4, limit=1000)
            except Exception:
                rows = []
            time.sleep(0.85)  # Respect GeckoTerminal 30 req/min free rate limit
            if len(rows) >= 60:
                save_ohlcv_csv(fpath, rows)
        if len(rows) < 60:
            continue
        meta = asdict(pool)
        meta["file"] = fname
        meta["bars_4h"] = len(rows)
        meta["start_utc"] = datetime.fromtimestamp(rows[0]["timestamp"], timezone.utc).isoformat()
        meta["end_utc"] = datetime.fromtimestamp(rows[-1]["timestamp"], timezone.utc).isoformat()
        dex_manifest.append(meta)

    manifest = {
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "ecosystem_count": len(eco_manifest),
        "dex_pool_count": len(dex_manifest),
        "ecosystem_tokens": eco_manifest,
        "solana_dex_pools": dex_manifest,
    }
    (out_dir / "dataset_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest
