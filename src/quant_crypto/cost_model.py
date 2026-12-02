"""Realistic execution cost model for Solana DEX (Jupiter/Raydium/Orca) and CEX venues."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ExecutionCostModel:
    """Models swap fees, square-root market impact, volatility slippage, and on-chain gas."""

    venue: str = "solana_dex"
    fee_bps: float = 25.0               # 0.25% typical Solana altcoin DEX pool fee
    base_slippage_bps: float = 10.0     # 0.10% routing + spread + MEV baseline
    impact_coeff: float = 0.08          # sqrt(order_usd / bar_vol_usd) market impact factor
    vol_slippage_mult: float = 0.03     # extra slippage proportional to bar (H-L)/C
    stop_extra_slippage_bps: float = 15.0  # adverse fill penalty on stop-loss triggers
    gas_usd_per_tx: float = 0.005       # Solana base + priority fee per swap
    min_trade_usd: float = 5.0          # Prevent dust orders

    def estimate_slippage_bps(
        self,
        notional_usd: float,
        bar_volume_usd: float,
        bar_range_pct: float = 0.02,
        is_stop: bool = False,
    ) -> float:
        safe_vol = max(bar_volume_usd, 25_000.0)
        impact_bps = self.impact_coeff * math.sqrt(max(notional_usd, 0.0) / safe_vol) * 10_000.0
        vol_bps = max(bar_range_pct, 0.0) * self.vol_slippage_mult * 10_000.0
        stop_bps = self.stop_extra_slippage_bps if is_stop else 0.0
        # Cap extreme pathological slippage on bad candle ticks at 500 bps (5%)
        return min(self.base_slippage_bps + impact_bps + vol_bps + stop_bps, 500.0)

    def buy_fill(
        self,
        reference_price: float,
        target_notional_usd: float,
        bar_volume_usd: float,
        bar_range_pct: float = 0.02,
    ) -> tuple[float, float, float, float, float]:
        """Return (fill_price, qty, fee_usd, slippage_usd, gas_usd) for a buy spending target_notional_usd."""
        if target_notional_usd <= self.gas_usd_per_tx + 1e-9 or reference_price <= 0:
            return reference_price, 0.0, 0.0, 0.0, 0.0

        slip_bps = self.estimate_slippage_bps(target_notional_usd, bar_volume_usd, bar_range_pct, is_stop=False)
        fee_rate = self.fee_bps / 10_000.0
        slip_rate = slip_bps / 10_000.0

        usable_usd = target_notional_usd - self.gas_usd_per_tx
        fee_usd = usable_usd * fee_rate
        net_for_asset = usable_usd - fee_usd
        fill_price = reference_price * (1.0 + slip_rate)
        qty = net_for_asset / fill_price
        slippage_usd = net_for_asset - (qty * reference_price)
        return fill_price, qty, fee_usd, max(slippage_usd, 0.0), self.gas_usd_per_tx

    def sell_fill(
        self,
        reference_price: float,
        qty: float,
        bar_volume_usd: float,
        bar_range_pct: float = 0.02,
        is_stop: bool = False,
    ) -> tuple[float, float, float, float, float]:
        """Return (fill_price, net_proceeds_usd, fee_usd, slippage_usd, gas_usd) for selling qty."""
        if qty <= 0 or reference_price <= 0:
            return reference_price, 0.0, 0.0, 0.0, 0.0

        gross_ref = qty * reference_price
        slip_bps = self.estimate_slippage_bps(gross_ref, bar_volume_usd, bar_range_pct, is_stop=is_stop)
        fee_rate = self.fee_bps / 10_000.0
        slip_rate = slip_bps / 10_000.0

        fill_price = reference_price * (1.0 - slip_rate)
        gross_fill = qty * fill_price
        fee_usd = gross_fill * fee_rate
        slippage_usd = gross_ref - gross_fill
        net_proceeds = max(gross_fill - fee_usd - self.gas_usd_per_tx, 0.0)
        return fill_price, net_proceeds, fee_usd, max(slippage_usd, 0.0), self.gas_usd_per_tx


# Preset cost profiles for stress-testing
SOLANA_DEX_BASE = ExecutionCostModel(
    venue="solana_dex_realistic",
    fee_bps=25.0,
    base_slippage_bps=10.0,
    impact_coeff=0.08,
    vol_slippage_mult=0.03,
    stop_extra_slippage_bps=15.0,
    gas_usd_per_tx=0.005,
    min_trade_usd=5.0,
)

SOLANA_DEX_STRESS = ExecutionCostModel(
    venue="solana_dex_stress_2x",
    fee_bps=35.0,
    base_slippage_bps=25.0,
    impact_coeff=0.15,
    vol_slippage_mult=0.06,
    stop_extra_slippage_bps=30.0,
    gas_usd_per_tx=0.05,
    min_trade_usd=5.0,
)

CEX_OR_HYPERLIQUID_SPOT = ExecutionCostModel(
    venue="low_fee_spot",
    fee_bps=10.0,
    base_slippage_bps=5.0,
    impact_coeff=0.05,
    vol_slippage_mult=0.02,
    stop_extra_slippage_bps=10.0,
    gas_usd_per_tx=0.0,
    min_trade_usd=5.0,
)
