"""Candidate multi-token quantitative crypto strategies (strictly causal indicators)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

import numpy as np

from quant_crypto.backtester import MarketPanel, Position, StrategyDecision


@dataclass
class PrecomputedFeatures:
    """Strictly causal rolling features (value at index t uses ONLY data <= t)."""

    close: np.ndarray
    ret_6: np.ndarray        # ~24h on 4h bars
    ret_18: np.ndarray       # ~3d
    ret_42: np.ndarray       # ~7d
    ret_84: np.ndarray       # ~14d
    ret_180: np.ndarray      # ~30d
    ema_20: np.ndarray
    ema_50: np.ndarray
    ema_120: np.ndarray
    atr_14: np.ndarray
    vol_std_42: np.ndarray   # realized return volatility over 42 bars
    vol_usd_6: np.ndarray    # rolling 24h USD volume (sum of 6 4h bars)
    vol_usd_42_mean: np.ndarray  # rolling 7d mean bar USD volume
    vol_surge: np.ndarray    # 24h mean bar vol / 7d mean bar vol
    er_24: np.ndarray        # Kaufman Efficiency Ratio over 24 bars (trend cleanliness)
    tbuy_12: np.ndarray      # 48h mean taker buy ratio
    high_36: np.ndarray      # 36-bar rolling max high (prior bars up to t)
    low_18: np.ndarray       # 18-bar rolling min low
    rsi_6: np.ndarray        # 6-bar RSI for pullback entries
    valid_history: np.ndarray  # count of consecutive valid close bars up to t


def _causal_ema(arr: np.ndarray, span: int) -> np.ndarray:
    T, N = arr.shape
    out = np.full((T, N), np.nan, dtype=np.float64)
    alpha = 2.0 / (span + 1.0)
    for j in range(N):
        ema = math.nan
        for t in range(T):
            v = arr[t, j]
            if math.isnan(v):
                continue
            if math.isnan(ema):
                ema = v
            else:
                ema = alpha * v + (1.0 - alpha) * ema
            out[t, j] = ema
    return out


def _causal_pct_change(close: np.ndarray, lag: int) -> np.ndarray:
    T, N = close.shape
    out = np.full((T, N), np.nan, dtype=np.float64)
    if lag < T:
        prev = close[:-lag]
        curr = close[lag:]
        valid = (~np.isnan(prev)) & (~np.isnan(curr)) & (prev > 0)
        out[lag:] = np.where(valid, (curr / np.where(valid, prev, 1.0)) - 1.0, np.nan)
    return out


def _causal_rolling_mean(arr: np.ndarray, window: int) -> np.ndarray:
    T, N = arr.shape
    out = np.full((T, N), np.nan, dtype=np.float64)
    for t in range(window - 1, T):
        sl = arr[t - window + 1 : t + 1]
        with np.errstate(all="ignore"):
            out[t] = np.nanmean(sl, axis=0)
    return out


def _causal_rolling_sum(arr: np.ndarray, window: int) -> np.ndarray:
    T, N = arr.shape
    out = np.full((T, N), np.nan, dtype=np.float64)
    for t in range(window - 1, T):
        sl = arr[t - window + 1 : t + 1]
        valid_any = np.any(~np.isnan(sl), axis=0)
        s = np.nansum(sl, axis=0)
        out[t] = np.where(valid_any, s, np.nan)
    return out


def _causal_rolling_std(arr: np.ndarray, window: int) -> np.ndarray:
    T, N = arr.shape
    out = np.full((T, N), np.nan, dtype=np.float64)
    for t in range(window - 1, T):
        sl = arr[t - window + 1 : t + 1]
        counts = np.sum(~np.isnan(sl), axis=0)
        with np.errstate(all="ignore"):
            sd = np.nanstd(sl, axis=0, ddof=1)
        out[t] = np.where(counts >= max(window // 2, 4), sd, np.nan)
    return out


def _causal_rolling_max(arr: np.ndarray, window: int) -> np.ndarray:
    T, N = arr.shape
    out = np.full((T, N), np.nan, dtype=np.float64)
    for t in range(window - 1, T):
        sl = arr[t - window + 1 : t + 1]
        with np.errstate(all="ignore"):
            out[t] = np.nanmax(sl, axis=0)
    return out


def _causal_rolling_min(arr: np.ndarray, window: int) -> np.ndarray:
    T, N = arr.shape
    out = np.full((T, N), np.nan, dtype=np.float64)
    for t in range(window - 1, T):
        sl = arr[t - window + 1 : t + 1]
        with np.errstate(all="ignore"):
            out[t] = np.nanmin(sl, axis=0)
    return out


def precompute_features(panel: MarketPanel) -> PrecomputedFeatures:
    """Precompute strictly causal indicators over the MarketPanel."""
    T, N = panel.close.shape
    c = panel.close
    h = panel.high
    lo = panel.low
    v = panel.volume_usd

    ret_1 = _causal_pct_change(c, 1)
    ret_6 = _causal_pct_change(c, 6)
    ret_18 = _causal_pct_change(c, 18)
    ret_42 = _causal_pct_change(c, 42)
    ret_84 = _causal_pct_change(c, 84)
    ret_180 = _causal_pct_change(c, 180)

    ema_20 = _causal_ema(c, 20)
    ema_50 = _causal_ema(c, 50)
    ema_120 = _causal_ema(c, 120)

    # True Range & ATR(14)
    prev_c = np.vstack([np.full((1, N), np.nan), c[:-1]])
    tr1 = h - lo
    tr2 = np.abs(h - prev_c)
    tr3 = np.abs(lo - prev_c)
    tr = np.fmax(tr1, np.fmax(tr2, tr3))
    atr_14 = _causal_ema(tr, 14)

    vol_std_42 = _causal_rolling_std(ret_1, 42)
    vol_usd_6 = _causal_rolling_sum(v, 6)
    vol_usd_6_mean = vol_usd_6 / 6.0
    vol_usd_42_mean = _causal_rolling_mean(v, 42)
    vol_surge = np.where(
        (~np.isnan(vol_usd_42_mean)) & (vol_usd_42_mean > 0),
        vol_usd_6_mean / np.where(vol_usd_42_mean > 0, vol_usd_42_mean, 1.0),
        np.nan,
    )

    # Kaufman Efficiency Ratio over 24 bars (clean trend vs chop)
    abs_diff = np.vstack([np.full((1, N), np.nan), np.abs(c[1:] - c[:-1])])
    path_24 = _causal_rolling_sum(abs_diff, 24)
    net_24 = np.full((T, N), np.nan, dtype=np.float64)
    if T > 24:
        net_24[24:] = np.abs(c[24:] - c[:-24])
    er_24 = np.where(
        (~np.isnan(path_24)) & (path_24 > 0),
        net_24 / np.where(path_24 > 0, path_24, 1.0),
        np.nan,
    )

    tbuy_12 = _causal_rolling_mean(panel.taker_buy_ratio, 12)
    high_36 = _causal_rolling_max(h, 36)
    low_18 = _causal_rolling_min(lo, 18)

    # RSI(6)
    diff_c = np.vstack([np.full((1, N), np.nan), c[1:] - c[:-1]])
    gains = np.where(np.isnan(diff_c), np.nan, np.maximum(diff_c, 0.0))
    losses = np.where(np.isnan(diff_c), np.nan, np.maximum(-diff_c, 0.0))
    avg_g = _causal_ema(gains, 6)
    avg_l = _causal_ema(losses, 6)
    rs = np.where((~np.isnan(avg_l)) & (avg_l > 1e-12), avg_g / np.where(avg_l > 1e-12, avg_l, 1.0), 100.0)
    rsi_6 = 100.0 - (100.0 / (1.0 + rs))

    valid_history = np.zeros((T, N), dtype=np.int32)
    for j in range(N):
        cnt = 0
        for t in range(T):
            if not math.isnan(c[t, j]) and c[t, j] > 0:
                cnt += 1
            else:
                cnt = 0
            valid_history[t, j] = cnt

    return PrecomputedFeatures(
        close=c,
        ret_6=ret_6,
        ret_18=ret_18,
        ret_42=ret_42,
        ret_84=ret_84,
        ret_180=ret_180,
        ema_20=ema_20,
        ema_50=ema_50,
        ema_120=ema_120,
        atr_14=atr_14,
        vol_std_42=vol_std_42,
        vol_usd_6=vol_usd_6,
        vol_usd_42_mean=vol_usd_42_mean,
        vol_surge=vol_surge,
        er_24=er_24,
        tbuy_12=tbuy_12,
        high_36=high_36,
        low_18=low_18,
        rsi_6=rsi_6,
        valid_history=valid_history,
    )


def _eligible_assets(
    panel: MarketPanel,
    feat: PrecomputedFeatures,
    t: int,
    min_history: int = 85,
    min_24h_vol_usd: float = 500_000.0,
    exclude_symbols: set[str] | None = None,
) -> list[int]:
    excl = exclude_symbols or set()
    out: list[int] = []
    for j, sym in enumerate(panel.symbols):
        if sym in excl:
            continue
        if feat.valid_history[t, j] < min_history:
            continue
        v24 = feat.vol_usd_6[t, j]
        if math.isnan(v24) or v24 < min_24h_vol_usd:
            continue
        if math.isnan(feat.vol_std_42[t, j]) or feat.vol_std_42[t, j] <= 1e-6:
            continue
        out.append(j)
    return out


def _market_regime_ok(
    panel: MarketPanel,
    feat: PrecomputedFeatures,
    t: int,
    eligible: list[int],
    mode: str = "btc_or_sol_ema120",
    min_breadth: float = 0.35,
) -> tuple[bool, float]:
    """Return (regime_bullish, regime_scale in [0, 1])."""
    btc_idx = panel.symbol_index("BTC")
    sol_idx = panel.symbol_index("SOL")

    def _above_ema(idx: int | None, ema_arr: np.ndarray) -> bool | None:
        if idx is None:
            return None
        c = feat.close[t, idx]
        e = ema_arr[t, idx]
        if math.isnan(c) or math.isnan(e):
            return None
        return bool(c > e)

    # Universe breadth: share of eligible tokens above EMA50
    above_50 = 0
    total_50 = 0
    for j in eligible:
        c = feat.close[t, j]
        e = feat.ema_50[t, j]
        if not math.isnan(c) and not math.isnan(e):
            total_50 += 1
            if c > e:
                above_50 += 1
    breadth = (above_50 / total_50) if total_50 > 0 else 0.0

    if mode == "none":
        return True, 1.0

    btc_ok = _above_ema(btc_idx, feat.ema_120)
    sol_ok = _above_ema(sol_idx, feat.ema_120)
    btc_50 = _above_ema(btc_idx, feat.ema_50)
    sol_50 = _above_ema(sol_idx, feat.ema_50)

    if mode == "btc_and_sol":
        ok = (btc_ok is not False) and (sol_ok is not False) and (breadth >= min_breadth)
        return ok, (1.0 if ok else 0.0)

    if mode == "btc_or_sol_ema120":
        # Bullish if either major leader is above slow trend AND breadth isn't collapsed
        leader_ok = (btc_ok is True) or (sol_ok is True) or (btc_ok is None and sol_ok is None)
        ok = leader_ok and (breadth >= min_breadth)
        return ok, (1.0 if ok else 0.0)

    if mode == "soft_regime":
        # Continuous scaling: 1.0 in full bull, 0.5 in mixed/chop, 0.0 in bear crash
        score = 0.0
        if btc_ok is True:
            score += 0.35
        if sol_ok is True:
            score += 0.35
        if btc_50 is True or sol_50 is True:
            score += 0.15
        if breadth >= 0.45:
            score += 0.15
        if score >= 0.65:
            return True, 1.0
        if score >= 0.35 and breadth >= min_breadth:
            return True, 0.5
        return False, 0.0

    # Pure breadth regime (works even on DEX-only pools without BTC)
    ok = breadth >= min_breadth
    return ok, (1.0 if ok else 0.0)


def _inverse_vol_weights(
    selected: list[int],
    feat: PrecomputedFeatures,
    t: int,
    gross_exposure: float = 0.96,
    max_single_weight: float = 0.50,
) -> dict[int, float]:
    if not selected or gross_exposure <= 0:
        return {}
    inv_vols = {}
    for j in selected:
        sd = feat.vol_std_42[t, j]
        inv_vols[j] = 1.0 / max(float(sd), 0.015)
    total = sum(inv_vols.values())
    raw = {j: (v / total) * gross_exposure for j, v in inv_vols.items()}
    # Cap single-position concentration if multiple assets held
    if len(selected) >= 2:
        capped = {j: min(w, max_single_weight) for j, w in raw.items()}
        s = sum(capped.values())
        if s > 0 and s < gross_exposure:
            # Redistribute only if within cap
            rem = gross_exposure - s
            uncapped = [j for j, w in capped.items() if w < max_single_weight - 1e-6]
            if uncapped:
                add = rem / len(uncapped)
                for j in uncapped:
                    capped[j] = min(max_single_weight, capped[j] + add)
        return capped
    return raw


def _zscore_dict(raw: dict[int, float]) -> dict[int, float]:
    if len(raw) < 2:
        return {k: 0.0 for k in raw}
    vals = np.array(list(raw.values()), dtype=np.float64)
    mu = float(np.mean(vals))
    sd = float(np.std(vals, ddof=1))
    if sd < 1e-12:
        return {k: 0.0 for k in raw}
    return {k: float(np.clip((v - mu) / sd, -3.0, 3.0)) for k, v in raw.items()}


# =============================================================================
# Strategy Factories
# =============================================================================

def make_benchmark_buy_hold(symbol: str) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        idx = panel.symbol_index(symbol)
        if idx is None or idx in positions:
            return None
        return StrategyDecision(target_weights={idx: 0.99})
    return _fn


def make_benchmark_equal_weight(
    feat: PrecomputedFeatures,
    rebalance_every: int = 180,  # ~30d on 4h bars
    min_24h_vol_usd: float = 500_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        if t % rebalance_every != 0 and len(positions) > 0:
            return None
        elig = _eligible_assets(panel, feat, t, min_history=42, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if not elig:
            return StrategyDecision(target_weights={})
        w = 0.98 / len(elig)
        return StrategyDecision(target_weights={j: w for j in elig}, force_rebalance=True)
    return _fn


def make_s1_rs_momentum_rotation(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    keep_rank: int = 6,
    rebalance_every: int = 6,          # every 24h on 4h bars
    trailing_atr_mult: float = 3.2,
    hard_stop_pct: float = 0.14,
    regime_mode: str = "soft_regime",
    min_breadth: float = 0.30,
    min_24h_vol_usd: float = 500_000.0,
    exclude_symbols: set[str] | None = None,
    use_inv_vol: bool = True,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S1: Risk-Adjusted Cross-Sectional Relative-Strength Momentum + Volume Surge + Regime Filter."""

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        atr_map = {j: float(feat.atr_14[t, j]) for j in positions if not math.isnan(feat.atr_14[t, j])}
        if t % rebalance_every != 0:
            return StrategyDecision(
                target_weights={j: 1.0 / max(len(positions), 1) for j in positions},
                trailing_atr_mult=trailing_atr_mult,
                atr_by_asset=atr_map,
            ) if positions else None

        elig = _eligible_assets(panel, feat, t, min_history=85, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if not elig:
            return StrategyDecision(target_weights={})

        ok, scale = _market_regime_ok(panel, feat, t, elig, mode=regime_mode, min_breadth=min_breadth)
        if not ok or scale <= 0:
            return StrategyDecision(target_weights={})

        # Compute cross-sectional factor scores
        mom_raw: dict[int, float] = {}
        vol_raw: dict[int, float] = {}
        qual_raw: dict[int, float] = {}

        for j in elig:
            r18 = feat.ret_18[t, j]
            r42 = feat.ret_42[t, j]
            r84 = feat.ret_84[t, j]
            sd = feat.vol_std_42[t, j]
            vs = feat.vol_surge[t, j]
            er = feat.er_24[t, j]
            c = feat.close[t, j]
            e50 = feat.ema_50[t, j]

            if any(math.isnan(x) for x in (r18, r42, r84, sd, vs, er, c, e50)):
                continue
            # Absolute trend gate: only hold tokens in positive medium-term trend
            if c <= e50 or (0.5 * r42 + 0.5 * r84) <= 0.0:
                continue
            # Avoid buying extreme vertical blow-off tops (>60% in 24h)
            r6 = feat.ret_6[t, j]
            if not math.isnan(r6) and r6 > 0.60 and j not in positions:
                continue

            # Risk-adjusted multi-horizon momentum
            mom_raw[j] = (0.30 * r18 + 0.45 * r42 + 0.25 * r84) / max(sd, 0.015)
            # Positive-return volume surge (log-damped)
            vol_raw[j] = math.log(max(min(vs, 8.0), 0.25)) * (1.0 if r18 > 0 else -0.5)
            # Trend cleanliness (Kaufman ER)
            qual_raw[j] = float(er)

        if not mom_raw:
            return StrategyDecision(target_weights={})

        z_mom = _zscore_dict(mom_raw)
        z_vol = _zscore_dict(vol_raw)
        z_qual = _zscore_dict(qual_raw)
        scores = {
            j: 0.60 * z_mom[j] + 0.20 * z_vol[j] + 0.20 * z_qual[j]
            for j in mom_raw
        }
        ranked = sorted(scores.keys(), key=lambda j: scores[j], reverse=True)
        rank_pos = {j: r for r, j in enumerate(ranked)}

        # Hysteresis: retain current holdings if still in top `keep_rank`
        selected: list[int] = [j for j in positions if j in rank_pos and rank_pos[j] < keep_rank]
        selected.sort(key=lambda j: scores[j], reverse=True)
        selected = selected[:max_positions]

        for j in ranked:
            if len(selected) >= max_positions:
                break
            if j not in selected:
                selected.append(j)

        gross = 0.96 * scale * (len(selected) / max_positions if len(selected) < max_positions else 1.0)
        if use_inv_vol:
            weights = _inverse_vol_weights(selected, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.96)
        else:
            w = gross / len(selected)
            weights = {j: w for j in selected}

        stops: dict[int, float | None] = {}
        atrs: dict[int, float] = {}
        for j in selected:
            c = float(feat.close[t, j])
            a = float(feat.atr_14[t, j]) if not math.isnan(feat.atr_14[t, j]) else c * 0.04
            atrs[j] = a
            stops[j] = max(c * (1.0 - hard_stop_pct), c - trailing_atr_mult * a)

        return StrategyDecision(
            target_weights=weights,
            stop_prices=stops,
            trailing_atr_mult=trailing_atr_mult,
            atr_by_asset=atrs,
        )

    return _fn


def make_s2_donchian_breakout(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    rebalance_every: int = 3,          # every 12h on 4h bars
    vol_surge_min: float = 1.15,
    trailing_atr_mult: float = 3.5,
    regime_mode: str = "btc_or_sol_ema120",
    min_breadth: float = 0.25,
    min_24h_vol_usd: float = 500_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S2: Multi-Token 36-bar Donchian High Breakout + Volume Confirmation + Chandelier Exit."""

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        atr_map = {j: float(feat.atr_14[t, j]) for j in positions if not math.isnan(feat.atr_14[t, j])}
        if t < 40 or t % rebalance_every != 0:
            return StrategyDecision(
                target_weights={j: 1.0 / max(len(positions), 1) for j in positions},
                trailing_atr_mult=trailing_atr_mult,
                atr_by_asset=atr_map,
            ) if positions else None

        elig = _eligible_assets(panel, feat, t, min_history=85, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if not elig:
            return StrategyDecision(target_weights={})

        ok, scale = _market_regime_ok(panel, feat, t, elig, mode=regime_mode, min_breadth=min_breadth)

        # Keep existing positions unless they broke 18-bar Donchian low or regime completely failed
        selected: list[int] = []
        for j in positions:
            c = feat.close[t, j]
            lo18 = feat.low_18[t - 1, j]
            if not math.isnan(c) and not math.isnan(lo18) and c > lo18:
                selected.append(j)

        # Look for fresh breakouts if regime ok and slots open
        if ok and len(selected) < max_positions:
            breakouts: list[tuple[float, int]] = []
            for j in elig:
                if j in selected:
                    continue
                c = feat.close[t, j]
                prev_hi = feat.high_36[t - 1, j]
                vs = feat.vol_surge[t, j]
                e50 = feat.ema_50[t, j]
                sd = feat.vol_std_42[t, j]
                if any(math.isnan(x) for x in (c, prev_hi, vs, e50, sd)):
                    continue
                if c >= prev_hi * 0.995 and c > e50 and vs >= vol_surge_min:
                    score = (feat.ret_42[t, j] / max(sd, 0.015)) + 0.5 * math.log(max(vs, 1.0))
                    if not math.isnan(score):
                        breakouts.append((score, j))
            breakouts.sort(reverse=True)
            for _, j in breakouts:
                if len(selected) >= max_positions:
                    break
                selected.append(j)

        if not selected:
            return StrategyDecision(target_weights={})

        gross = 0.96 * (len(selected) / max_positions)
        weights = _inverse_vol_weights(selected, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.96)
        atrs = {j: float(feat.atr_14[t, j]) for j in selected if not math.isnan(feat.atr_14[t, j])}
        stops = {j: float(feat.close[t, j]) - trailing_atr_mult * atrs.get(j, float(feat.close[t, j]) * 0.04) for j in selected}
        return StrategyDecision(
            target_weights=weights,
            stop_prices=stops,
            trailing_atr_mult=trailing_atr_mult,
            atr_by_asset=atrs,
        )

    return _fn


def make_s3_flow_quality_momentum(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    keep_rank: int = 6,
    rebalance_every: int = 6,
    trailing_pct: float = 0.14,
    regime_mode: str = "soft_regime",
    min_breadth: float = 0.30,
    min_24h_vol_usd: float = 500_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S3: Order-Flow (Taker-Buy Pressure) + Kaufman Efficiency Ratio + Risk-Adj Momentum."""

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        if t % rebalance_every != 0:
            return None

        elig = _eligible_assets(panel, feat, t, min_history=85, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if not elig:
            return StrategyDecision(target_weights={})

        ok, scale = _market_regime_ok(panel, feat, t, elig, mode=regime_mode, min_breadth=min_breadth)
        if not ok or scale <= 0:
            return StrategyDecision(target_weights={})

        flow_raw: dict[int, float] = {}
        mom_raw: dict[int, float] = {}
        er_raw: dict[int, float] = {}
        for j in elig:
            tb = feat.tbuy_12[t, j]
            r18 = feat.ret_18[t, j]
            r42 = feat.ret_42[t, j]
            er = feat.er_24[t, j]
            sd = feat.vol_std_42[t, j]
            c = feat.close[t, j]
            e50 = feat.ema_50[t, j]
            if any(math.isnan(x) for x in (tb, r18, r42, er, sd, c, e50)):
                continue
            if c <= e50 or r42 <= 0.0:
                continue
            flow_raw[j] = tb - 0.50
            mom_raw[j] = (0.4 * r18 + 0.6 * r42) / max(sd, 0.015)
            er_raw[j] = er

        if not mom_raw:
            return StrategyDecision(target_weights={})

        zf = _zscore_dict(flow_raw)
        zm = _zscore_dict(mom_raw)
        ze = _zscore_dict(er_raw)
        scores = {j: 0.45 * zm[j] + 0.30 * zf[j] + 0.25 * ze[j] for j in mom_raw}
        ranked = sorted(scores.keys(), key=lambda j: scores[j], reverse=True)
        rank_pos = {j: r for r, j in enumerate(ranked)}

        selected = [j for j in positions if j in rank_pos and rank_pos[j] < keep_rank]
        selected.sort(key=lambda j: scores[j], reverse=True)
        selected = selected[:max_positions]
        for j in ranked:
            if len(selected) >= max_positions:
                break
            if j not in selected:
                selected.append(j)

        gross = 0.96 * scale * (len(selected) / max_positions if len(selected) < max_positions else 1.0)
        weights = _inverse_vol_weights(selected, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.96)
        return StrategyDecision(target_weights=weights, trailing_pct=trailing_pct)

    return _fn


def make_s4_leader_pullback(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    rebalance_every: int = 3,
    rsi_entry_max: float = 42.0,
    rsi_exit_min: float = 75.0,
    trailing_pct: float = 0.12,
    regime_mode: str = "btc_or_sol_ema120",
    min_breadth: float = 0.30,
    min_24h_vol_usd: float = 500_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S4: Trend-Leader Dip Buyer (long strong EMA120 leaders on short-term RSI pullbacks)."""

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        if t % rebalance_every != 0:
            return None

        elig = _eligible_assets(panel, feat, t, min_history=120, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if not elig:
            return StrategyDecision(target_weights={})

        ok, scale = _market_regime_ok(panel, feat, t, elig, mode=regime_mode, min_breadth=min_breadth)

        # Keep existing positions until RSI bounce target hit or trend broken
        selected: list[int] = []
        for j in positions:
            c = feat.close[t, j]
            e120 = feat.ema_120[t, j]
            rsi = feat.rsi_6[t, j]
            if math.isnan(c) or math.isnan(e120) or math.isnan(rsi):
                continue
            if c > e120 and rsi < rsi_exit_min:
                selected.append(j)

        if ok and len(selected) < max_positions:
            cands: list[tuple[float, int]] = []
            for j in elig:
                if j in selected:
                    continue
                c = feat.close[t, j]
                e120 = feat.ema_120[t, j]
                r84 = feat.ret_84[t, j]
                rsi = feat.rsi_6[t, j]
                sd = feat.vol_std_42[t, j]
                if any(math.isnan(x) for x in (c, e120, r84, rsi, sd)):
                    continue
                if c > e120 and r84 > 0.05 and rsi <= rsi_entry_max:
                    # Prefer strongest macro leaders with deepest oversold dip
                    score = (r84 / max(sd, 0.015)) + (rsi_entry_max - rsi) * 0.05
                    cands.append((score, j))
            cands.sort(reverse=True)
            for _, j in cands:
                if len(selected) >= max_positions:
                    break
                selected.append(j)

        if not selected:
            return StrategyDecision(target_weights={})

        gross = 0.96 * (len(selected) / max_positions)
        weights = _inverse_vol_weights(selected, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.96)
        return StrategyDecision(target_weights=weights, trailing_pct=trailing_pct)

    return _fn


def make_s5_dual_mom_voltarget(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    keep_rank: int = 5,
    rebalance_every: int = 12,         # every 48h on 4h bars (very low fee drag!)
    target_ann_vol: float = 0.55,
    trailing_pct: float = 0.16,
    min_24h_vol_usd: float = 500_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S5: Low-Turnover Dual Momentum + Volatility-Targeting Cash Overlay."""
    bars_per_year = 365.25 * 6.0  # 4h bars

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        if t % rebalance_every != 0:
            return None

        elig = _eligible_assets(panel, feat, t, min_history=120, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if not elig:
            return StrategyDecision(target_weights={})

        # Dual momentum: token must beat BOTH cash (>0) AND have positive 7d & 14d momentum
        scores: dict[int, float] = {}
        for j in elig:
            r42 = feat.ret_42[t, j]
            r84 = feat.ret_84[t, j]
            sd = feat.vol_std_42[t, j]
            c = feat.close[t, j]
            e120 = feat.ema_120[t, j]
            if any(math.isnan(x) for x in (r42, r84, sd, c, e120)):
                continue
            if r42 > 0.0 and r84 > 0.0 and c > e120:
                scores[j] = (0.5 * r42 + 0.5 * r84) / max(sd, 0.015)

        if not scores:
            return StrategyDecision(target_weights={})

        ranked = sorted(scores.keys(), key=lambda j: scores[j], reverse=True)
        rank_pos = {j: r for r, j in enumerate(ranked)}
        selected = [j for j in positions if j in rank_pos and rank_pos[j] < keep_rank]
        selected.sort(key=lambda j: scores[j], reverse=True)
        selected = selected[:max_positions]
        for j in ranked:
            if len(selected) >= max_positions:
                break
            if j not in selected:
                selected.append(j)

        # Volatility targeting: scale down gross exposure when selected assets are hyper-volatile
        avg_bar_vol = float(np.mean([feat.vol_std_42[t, j] for j in selected]))
        ann_vol = avg_bar_vol * math.sqrt(bars_per_year)
        vol_scale = min(1.0, target_ann_vol / max(ann_vol, 0.20))

        # Combine with breadth throttle
        ok, reg_scale = _market_regime_ok(panel, feat, t, elig, mode="soft_regime", min_breadth=0.25)
        if not ok:
            return StrategyDecision(target_weights={})

        gross = 0.96 * vol_scale * reg_scale * (len(selected) / max_positions)
        weights = _inverse_vol_weights(selected, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.96)
        return StrategyDecision(target_weights=weights, trailing_pct=trailing_pct)

    return _fn


def make_s6_ablation_noregime_mom(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    keep_rank: int = 6,
    rebalance_every: int = 6,
    trailing_pct: float = 0.15,
    min_24h_vol_usd: float = 500_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S6 (Control/Ablation): Pure Top-K Momentum WITHOUT Market Regime Filter."""
    return make_s1_rs_momentum_rotation(
        feat=feat,
        max_positions=max_positions,
        keep_rank=keep_rank,
        rebalance_every=rebalance_every,
        trailing_atr_mult=3.2,
        hard_stop_pct=trailing_pct,
        regime_mode="none",
        min_breadth=0.0,
        min_24h_vol_usd=min_24h_vol_usd,
        exclude_symbols=exclude_symbols,
        use_inv_vol=True,
    )


def make_s7_liquidation_snapback_mr(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    rebalance_every: int = 3,          # Check every 12h for capitulation setups
    dist_ema120_thresh: float = -0.22, # Deep dislocation below slow EMA
    dist_ema50_thresh: float = -0.12,
    max_hold_bars: int = 36,           # 6 days max hold (never bag-hold dying coins)
    hard_stop_pct: float = 0.16,
    take_profit_pct: float = 0.16,
    min_24h_vol_usd: float = 1_000_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S7: Cross-Sectional Oversold Liquidation Snapback + Low-Vol Survivor Filter.

    Economic thesis: Leveraged liquidations & panic DEX dumps overshoot fair value on
    high-liquidity Solana survivors. Buy extreme dislocations with low-vol survivor quality,
    exit on mean-reversion to EMA20 / take-profit / time stop. Sit in cash otherwise.
    """

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        if t % rebalance_every != 0:
            return None

        elig = _eligible_assets(panel, feat, t, min_history=125, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if not elig:
            return StrategyDecision(target_weights={})

        # 1) Manage existing positions: exit on EMA20 mean reversion, TP, or max hold time
        selected: list[int] = []
        for j, pos in positions.items():
            c = feat.close[t, j]
            e20 = feat.ema_20[t, j]
            held = t - pos.entry_bar
            if math.isnan(c) or math.isnan(e20):
                continue
            ret_since_entry = (c / max(pos.entry_price, 1e-9)) - 1.0
            # Exit winners into mean-reversion bounce or time-stop stalled trades
            if c >= e20 * 1.01 or ret_since_entry >= take_profit_pct or held >= max_hold_bars:
                continue
            selected.append(j)

        # 2) Filter out the wildest top-25% volatility junk coins before picking oversold survivors
        vols = [feat.vol_std_42[t, j] for j in elig if not math.isnan(feat.vol_std_42[t, j])]
        vol_cap = float(np.percentile(vols, 75)) if len(vols) >= 4 else 1.0

        # 3) Score fresh deep-dislocation candidates
        if len(selected) < max_positions:
            cands: list[tuple[float, int]] = []
            for j in elig:
                if j in selected:
                    continue
                c = feat.close[t, j]
                o = panel.open[t, j]
                e50 = feat.ema_50[t, j]
                e120 = feat.ema_120[t, j]
                sd = feat.vol_std_42[t, j]
                vs = feat.vol_surge[t, j]
                if any(math.isnan(x) for x in (c, o, e50, e120, sd, vs)):
                    continue
                if sd > vol_cap:
                    continue
                d50 = (c / e50) - 1.0
                d120 = (c / e120) - 1.0
                # Must be genuinely dislocated below both EMAs AND show stabilization (not collapsing straight down)
                if d120 <= dist_ema120_thresh and d50 <= dist_ema50_thresh and c >= o * 0.99:
                    # Prefer deeper dislocation normalized by vol + higher capitulation volume + lower vol
                    score = (-d120 / max(sd, 0.02)) + 0.4 * math.log(max(min(vs, 6.0), 0.5)) - 15.0 * sd
                    cands.append((score, j))
            cands.sort(reverse=True)
            for _, j in cands:
                if len(selected) >= max_positions:
                    break
                selected.append(j)

        if not selected:
            return StrategyDecision(target_weights={})

        gross = 0.95 * (len(selected) / max_positions)
        weights = _inverse_vol_weights(selected, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.95)
        stops = {j: float(feat.close[t, j]) * (1.0 - hard_stop_pct) for j in selected}
        return StrategyDecision(target_weights=weights, stop_prices=stops)

    return _fn


def make_s8_lowvol_oversold_factor(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    rebalance_every: int = 6,          # Every 24h
    min_hold_bars: int = 12,           # Minimum 48h hold to eliminate fee churn
    max_hold_bars: int = 42,           # Max 7 days
    hard_stop_pct: float = 0.16,
    min_24h_vol_usd: float = 1_000_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S8: Multi-Factor Cross-Sectional Dislocation (-dist_ema120, -ret_84) + Low-Vol Quality (-vol_std)."""

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        if t % rebalance_every != 0:
            return None

        elig = _eligible_assets(panel, feat, t, min_history=125, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if len(elig) < 4:
            return StrategyDecision(target_weights={})

        d120_raw: dict[int, float] = {}
        r84_raw: dict[int, float] = {}
        vol_raw: dict[int, float] = {}
        vs_raw: dict[int, float] = {}

        for j in elig:
            c = feat.close[t, j]
            e120 = feat.ema_120[t, j]
            r84 = feat.ret_84[t, j]
            sd = feat.vol_std_42[t, j]
            vs = feat.vol_surge[t, j]
            if any(math.isnan(x) for x in (c, e120, r84, sd, vs)):
                continue
            d120_raw[j] = (c / e120) - 1.0
            r84_raw[j] = r84
            vol_raw[j] = sd
            vs_raw[j] = math.log(max(min(vs, 6.0), 0.3))

        if len(d120_raw) < 4:
            return StrategyDecision(target_weights={})

        zd = _zscore_dict(d120_raw)
        zr = _zscore_dict(r84_raw)
        zv = _zscore_dict(vol_raw)
        zvs = _zscore_dict(vs_raw)

        # Positive score = deeply oversold + lower volatility + active volume
        scores = {
            j: -0.40 * zd[j] - 0.25 * zr[j] - 0.25 * zv[j] + 0.10 * zvs[j]
            for j in d120_raw
        }

        # Keep held positions until min_hold passed & reversion achieved or max_hold reached
        selected: list[int] = []
        for j, pos in positions.items():
            c = feat.close[t, j]
            e20 = feat.ema_20[t, j]
            held = t - pos.entry_bar
            if math.isnan(c) or math.isnan(e20):
                continue
            if held >= max_hold_bars:
                continue
            if held >= min_hold_bars and c >= e20 * 1.02:
                continue
            selected.append(j)

        # Add fresh top-scoring oversold low-vol quality tokens ONLY when genuinely stretched below EMA50
        ranked = sorted(scores.keys(), key=lambda j: scores[j], reverse=True)
        for j in ranked:
            if len(selected) >= max_positions:
                break
            if j in selected:
                continue
            c = feat.close[t, j]
            e50 = feat.ema_50[t, j]
            if math.isnan(c) or math.isnan(e50):
                continue
            if ((c / e50) - 1.0) <= -0.10 and d120_raw[j] <= -0.15 and scores[j] >= 0.6:
                selected.append(j)

        if not selected:
            return StrategyDecision(target_weights={})

        gross = 0.95 * (len(selected) / max_positions)
        weights = _inverse_vol_weights(selected, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.95)
        stops = {j: float(feat.close[t, j]) * (1.0 - hard_stop_pct) for j in selected}
        return StrategyDecision(target_weights=weights, stop_prices=stops)

    return _fn


def make_s9_regime_adaptive_allweather(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    rebalance_every: int = 6,
    bull_trailing_pct: float = 0.20,
    mr_hard_stop_pct: float = 0.16,
    mr_take_profit_pct: float = 0.16,
    mr_max_hold_bars: int = 36,
    min_24h_vol_usd: float = 1_000_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S9: All-Weather Regime-Adaptive Strategy.

    - Confirmed Macro Bull (BTC > EMA120 AND SOL > EMA120 AND BTC 30d > +5% AND breadth >= 55%):
      Hold low-volatility relative-strength leaders with wide 20% trailing stops (low churn).
    - Bear / Sideways Regime (all other times):
      Deploy capital ONLY into high-conviction oversold liquidation snapbacks on liquid
      low-vol Solana survivors, sitting in USDC cash the rest of the time.
    """

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        if t % rebalance_every != 0:
            return None

        elig = _eligible_assets(panel, feat, t, min_history=180, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if not elig:
            return StrategyDecision(target_weights={})

        btc_idx = panel.symbol_index("BTC")
        sol_idx = panel.symbol_index("SOL")

        above_50 = sum(
            1 for j in elig
            if not math.isnan(feat.close[t, j]) and not math.isnan(feat.ema_50[t, j]) and feat.close[t, j] > feat.ema_50[t, j]
        )
        breadth = above_50 / max(len(elig), 1)

        btc_bull = (
            btc_idx is not None
            and not math.isnan(feat.close[t, btc_idx])
            and not math.isnan(feat.ema_120[t, btc_idx])
            and not math.isnan(feat.ret_180[t, btc_idx])
            and feat.close[t, btc_idx] > feat.ema_120[t, btc_idx]
            and feat.ret_180[t, btc_idx] > 0.05
        )
        sol_bull = (
            sol_idx is not None
            and not math.isnan(feat.close[t, sol_idx])
            and not math.isnan(feat.ema_120[t, sol_idx])
            and feat.close[t, sol_idx] > feat.ema_120[t, sol_idx]
        )
        macro_bull = btc_bull and sol_bull and (breadth >= 0.55)

        if macro_bull:
            # --- BULL ENGINE: Low-turnover quality trend leaders ---
            scores: dict[int, float] = {}
            for j in elig:
                r84 = feat.ret_84[t, j]
                r180 = feat.ret_180[t, j]
                sd = feat.vol_std_42[t, j]
                c = feat.close[t, j]
                e120 = feat.ema_120[t, j]
                if any(math.isnan(x) for x in (r84, r180, sd, c, e120)):
                    continue
                if c > e120 and r84 > 0 and r180 > 0:
                    # Risk-adjusted slow momentum with strong low-vol preference
                    scores[j] = (0.4 * r84 + 0.6 * r180) / max(sd ** 1.5, 0.005)
            if not scores:
                return StrategyDecision(target_weights={})
            ranked = sorted(scores.keys(), key=lambda j: scores[j], reverse=True)
            rank_pos = {j: i for i, j in enumerate(ranked)}
            selected = [j for j in positions if j in rank_pos and rank_pos[j] < max_positions + 4]
            selected.sort(key=lambda j: scores[j], reverse=True)
            selected = selected[:max_positions]
            for j in ranked:
                if len(selected) >= max_positions:
                    break
                if j not in selected:
                    selected.append(j)
            gross = 0.95 * (len(selected) / max_positions)
            weights = _inverse_vol_weights(selected, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.95)
            return StrategyDecision(target_weights=weights, trailing_pct=bull_trailing_pct)

        # --- BEAR / CHOP ENGINE: Selective oversold liquidation snapbacks ---
        selected_mr: list[int] = []
        for j, pos in positions.items():
            c = feat.close[t, j]
            e20 = feat.ema_20[t, j]
            held = t - pos.entry_bar
            if math.isnan(c) or math.isnan(e20):
                continue
            ret_pos = (c / max(pos.entry_price, 1e-9)) - 1.0
            if c >= e20 * 1.01 or ret_pos >= mr_take_profit_pct or held >= mr_max_hold_bars:
                continue
            selected_mr.append(j)

        vols = [feat.vol_std_42[t, j] for j in elig if not math.isnan(feat.vol_std_42[t, j])]
        vol_cap = float(np.percentile(vols, 70)) if len(vols) >= 4 else 1.0

        if len(selected_mr) < max_positions:
            cands: list[tuple[float, int]] = []
            for j in elig:
                if j in selected_mr:
                    continue
                c = feat.close[t, j]
                o = panel.open[t, j]
                e50 = feat.ema_50[t, j]
                e120 = feat.ema_120[t, j]
                sd = feat.vol_std_42[t, j]
                vs = feat.vol_surge[t, j]
                if any(math.isnan(x) for x in (c, o, e50, e120, sd, vs)):
                    continue
                if sd > vol_cap:
                    continue
                d50 = (c / e50) - 1.0
                d120 = (c / e120) - 1.0
                if d120 <= -0.22 and d50 <= -0.12 and c >= o * 0.99:
                    score = (-d120 / max(sd, 0.02)) + 0.4 * math.log(max(min(vs, 6.0), 0.5)) - 15.0 * sd
                    cands.append((score, j))
            cands.sort(reverse=True)
            for _, j in cands:
                if len(selected_mr) >= max_positions:
                    break
                selected_mr.append(j)

        if not selected_mr:
            return StrategyDecision(target_weights={})

        gross = 0.95 * (len(selected_mr) / max_positions)
        weights = _inverse_vol_weights(selected_mr, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.95)
        stops = {j: float(feat.close[t, j]) * (1.0 - mr_hard_stop_pct) for j in selected_mr}
        return StrategyDecision(target_weights=weights, stop_prices=stops)

    return _fn


def make_s10_capitulation_sniper(
    feat: PrecomputedFeatures,
    max_positions: int = 2,
    rebalance_every: int = 1,          # Monitor every 4h bar for sharp liquidation wicks
    dist_ema50_thresh: float = -0.16,
    vol_surge_min: float = 1.35,
    max_hold_bars: int = 30,           # 5 days max
    hard_stop_pct: float = 0.15,
    take_profit_pct: float = 0.15,
    min_24h_vol_usd: float = 1_000_000.0,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S10: High-Conviction Capitulation Reversal Sniper (small-capital friendly, low trade count)."""

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        if t % rebalance_every != 0:
            return None

        elig = _eligible_assets(panel, feat, t, min_history=125, min_24h_vol_usd=min_24h_vol_usd, exclude_symbols=exclude_symbols)
        if not elig:
            return StrategyDecision(target_weights={})

        selected: list[int] = []
        for j, pos in positions.items():
            c = feat.close[t, j]
            e20 = feat.ema_20[t, j]
            held = t - pos.entry_bar
            if math.isnan(c) or math.isnan(e20):
                continue
            ret_pos = (c / max(pos.entry_price, 1e-9)) - 1.0
            if c >= e20 or ret_pos >= take_profit_pct or held >= max_hold_bars:
                continue
            selected.append(j)

        vols = [feat.vol_std_42[t, j] for j in elig if not math.isnan(feat.vol_std_42[t, j])]
        vol_cap = float(np.percentile(vols, 70)) if len(vols) >= 4 else 1.0

        if len(selected) < max_positions:
            cands: list[tuple[float, int]] = []
            for j in elig:
                if j in selected:
                    continue
                c = feat.close[t, j]
                o = panel.open[t, j]
                lo = panel.low[t, j]
                hi = panel.high[t, j]
                e50 = feat.ema_50[t, j]
                e120 = feat.ema_120[t, j]
                sd = feat.vol_std_42[t, j]
                vs = feat.vol_surge[t, j]
                if any(math.isnan(x) for x in (c, o, lo, hi, e50, e120, sd, vs)):
                    continue
                if sd > vol_cap:
                    continue
                d50 = (c / e50) - 1.0
                d120 = (c / e120) - 1.0
                rng = max(hi - lo, 1e-9)
                close_pos_in_bar = (c - lo) / rng  # >0.55 means buyers absorbed the dump
                if d50 <= dist_ema50_thresh and d120 <= -0.20 and vs >= vol_surge_min and c > o and close_pos_in_bar >= 0.55:
                    score = (-d50 / max(sd, 0.02)) + 0.5 * math.log(max(vs, 1.0))
                    cands.append((score, j))
            cands.sort(reverse=True)
            for _, j in cands:
                if len(selected) >= max_positions:
                    break
                selected.append(j)

        if not selected:
            return StrategyDecision(target_weights={})

        gross = 0.95 * (len(selected) / max_positions)
        weights = _inverse_vol_weights(selected, feat, t, gross_exposure=gross, max_single_weight=0.55 if max_positions >= 2 else 0.95)
        stops = {j: float(feat.close[t, j]) * (1.0 - hard_stop_pct) for j in selected}
        return StrategyDecision(target_weights=weights, stop_prices=stops)

    return _fn


def make_s11_sync_liquidation_sniper(
    feat: PrecomputedFeatures,
    max_positions: int = 3,
    wash_dist_ema50: float = -0.15,
    wash_breadth_min: float = 0.45,
    hold_bars: int = 18,               # 72h on 4h bars (or 72 on 1h bars)
    reentry_cooldown_bars: int = 6,    # 24h cooldown after exit
    hard_stop_pct: float = 0.18,
    min_24h_vol_usd: float = 1_000_000.0,
    min_history_bars: int = 125,
    ema_ref: np.ndarray | None = None,
    vol_ref: np.ndarray | None = None,
    vol_24h_ref: np.ndarray | None = None,
    exclude_symbols: set[str] | None = None,
) -> Callable[[MarketPanel, int, dict[int, Position]], StrategyDecision | None]:
    """S11 (WINNER - Track A Solana Spot): Event-Driven Synchronized Liquidation Washout Sniper.

    Zero clock-phase dependency. Monitors every bar causally:
    1. Detects synchronized ecosystem forced-liquidation washouts (>=45% of liquid Solana
       ecosystem trading <= -15% below its 50-bar 4h EMA).
    2. Selects the Top-K lowest-volatility high-liquidity washed-out survivors (filters out
       illiquid dying junk while capturing forced-liquidation overshoots).
    3. Sizes via inverse-volatility weighting with a hard catastrophe stop (-18%), holds for
       the empirically verified 72h snapback window, then returns to USDC cash.
    """
    ema_arr = feat.ema_50 if ema_ref is None else ema_ref
    vol_arr = feat.vol_std_42 if vol_ref is None else vol_ref
    vol24_arr = feat.vol_usd_6 if vol_24h_ref is None else vol_24h_ref
    excl = exclude_symbols or set()
    last_exit_bar = [-999999]

    def _fn(panel: MarketPanel, t: int, positions: dict[int, Position]) -> StrategyDecision | None:
        if positions:
            keep = {j: 1.0 for j, pos in positions.items() if (t - pos.entry_bar) < hold_bars}
            if len(keep) == len(positions):
                return None  # Hold untouched until 72h window completes or hard stop fires
            if not keep:
                last_exit_bar[0] = t
                return StrategyDecision(target_weights={})
            return StrategyDecision(target_weights={j: 0.95 / len(keep) for j in keep})

        if t - last_exit_bar[0] < reentry_cooldown_bars:
            return None

        elig: list[int] = []
        for j, sym in enumerate(panel.symbols):
            if sym in excl:
                continue
            if feat.valid_history[t, j] < min_history_bars:
                continue
            e = ema_arr[t, j]
            sd = vol_arr[t, j]
            v24 = vol24_arr[t, j]
            c = feat.close[t, j]
            if any(math.isnan(x) for x in (e, sd, v24, c)):
                continue
            if e <= 0 or sd <= 1e-6 or v24 < min_24h_vol_usd:
                continue
            elig.append(j)

        if len(elig) < 10:
            return None

        washed = [j for j in elig if ((feat.close[t, j] / ema_arr[t, j]) - 1.0) <= wash_dist_ema50]
        if (len(washed) / len(elig)) < wash_breadth_min:
            return None

        # Rank washed-out survivors by lowest realized volatility (high-liquidity survivor quality)
        washed.sort(key=lambda j: float(vol_arr[t, j]))
        picks = washed[:max_positions]

        inv_vols = {j: 1.0 / max(float(vol_arr[t, j]), 0.015) for j in picks}
        tot_iv = sum(inv_vols.values())
        max_w = 0.55 if max_positions >= 2 else 0.95
        weights = {j: min(max_w, (v / tot_iv) * 0.95) for j, v in inv_vols.items()}
        # Renormalize cleanly up to 0.95 within cap
        s_w = sum(weights.values())
        if s_w > 0 and s_w < 0.95 and max_positions >= 2:
            uncapped = [j for j, w in weights.items() if w < max_w - 1e-6]
            if uncapped:
                add = (0.95 - s_w) / len(uncapped)
                for j in uncapped:
                    weights[j] = min(max_w, weights[j] + add)

        stops = {j: float(feat.close[t, j]) * (1.0 - hard_stop_pct) for j in picks}
        return StrategyDecision(target_weights=weights, stop_prices=stops)

    return _fn
