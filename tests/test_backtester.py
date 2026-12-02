"""Unit tests verifying zero lookahead bias, stop honesty, and exact cost accounting."""

from __future__ import annotations

import math
import unittest

import numpy as np

from quant_crypto.backtester import MarketPanel, StrategyDecision, run_backtest
from quant_crypto.cost_model import SOLANA_DEX_BASE, ExecutionCostModel


def _make_synthetic_panel(n_bars: int = 200) -> MarketPanel:
    rng = np.random.default_rng(42)
    ts = np.arange(n_bars, dtype=np.int64) * 14400 + 1_700_000_000
    symbols = ["SOL", "TOK_A", "TOK_B"]
    N = len(symbols)
    close = np.zeros((n_bars, N), dtype=np.float64)
    close[0] = [100.0, 10.0, 5.0]
    drifts = [0.0005, 0.0020, -0.0010]
    for t in range(1, n_bars):
        for j in range(N):
            r = drifts[j] + rng.normal(0, 0.02)
            close[t, j] = max(close[t - 1, j] * math.exp(r), 0.01)

    open_p = np.vstack([close[0:1], close[:-1]])
    high_p = np.maximum(open_p, close) * 1.015
    low_p = np.minimum(open_p, close) * 0.985
    vol = np.full((n_bars, N), 2_000_000.0, dtype=np.float64)
    tbuy = np.full((n_bars, N), 0.52, dtype=np.float64)
    return MarketPanel(
        timestamps=ts,
        symbols=symbols,
        open=open_p,
        high=high_p,
        low=low_p,
        close=close,
        volume_usd=vol,
        taker_buy_ratio=tbuy,
        bar_seconds=14400,
    )


class TestBacktesterIntegrity(unittest.TestCase):
    def test_zero_lookahead_invariance(self) -> None:
        """Altering future prices after bar k must NOT change equity at or before bar k."""
        panel1 = _make_synthetic_panel(160)
        panel2 = _make_synthetic_panel(160)
        split = 100
        # Wildly corrupt future bars > split
        panel2.close[split + 1 :] *= 5.0
        panel2.open[split + 1 :] *= 5.0
        panel2.high[split + 1 :] *= 5.0
        panel2.low[split + 1 :] *= 5.0

        def mom_strat(panel: MarketPanel, t: int, positions: dict) -> StrategyDecision | None:
            if t % 6 != 0:
                return None
            # Strictly causal momentum over past 12 bars
            ret = (panel.close[t] / panel.close[t - 12]) - 1.0
            best = int(np.argmax(ret))
            if ret[best] > 0:
                return StrategyDecision(target_weights={best: 0.95}, trailing_pct=0.10)
            return StrategyDecision(target_weights={})

        r1 = run_backtest(panel1, mom_strat, initial_capital=1000.0, start_bar=30)
        r2 = run_backtest(panel2, mom_strat, initial_capital=1000.0, start_bar=30)

        idx = split - 30
        np.testing.assert_allclose(r1.equity_curve[: idx + 1], r2.equity_curve[: idx + 1], rtol=0, atol=1e-12)

    def test_gap_down_stop_fills_at_open_not_stop_price(self) -> None:
        """If bar opens below stop_price, stop must fill at open (minus slippage), never stop_price."""
        ts = np.arange(10, dtype=np.int64) * 14400
        # Price stays at 100, then on bar 5 gaps down to open=70, low=65, close=75
        open_p = np.array([[100.0]] * 5 + [[70.0]] + [[75.0]] * 4)
        close_p = np.array([[100.0]] * 5 + [[75.0]] * 5)
        high_p = np.maximum(open_p, close_p)
        low_p = np.array([[99.0]] * 5 + [[65.0]] + [[74.0]] * 4)
        vol = np.full((10, 1), 10_000_000.0)
        tbuy = np.full((10, 1), 0.5)
        panel = MarketPanel(ts, ["SOL"], open_p, high_p, low_p, close_p, vol, tbuy, 14400)

        def buy_once(p: MarketPanel, t: int, pos: dict) -> StrategyDecision | None:
            if t == 2:
                return StrategyDecision(target_weights={0: 1.0}, stop_prices={0: 90.0})
            return None

        zero_cost = ExecutionCostModel(fee_bps=0, base_slippage_bps=0, impact_coeff=0, vol_slippage_mult=0, stop_extra_slippage_bps=0, gas_usd_per_tx=0)
        res = run_backtest(panel, buy_once, initial_capital=1000.0, cost_model=zero_cost, start_bar=2)
        self.assertEqual(len(res.trades), 1)
        self.assertAlmostEqual(res.trades[0].exit_price, 70.0, places=6)
        self.assertEqual(res.trades[0].exit_reason, "hard_stop")

    def test_pnl_and_cash_conservation_small_account(self) -> None:
        """Sum of realized trade PnLs must exactly match final_equity - initial_capital even at $100."""
        panel = _make_synthetic_panel(150)

        def strat(p: MarketPanel, t: int, pos: dict) -> StrategyDecision | None:
            if t % 12 != 0:
                return None
            ret = (p.close[t] / p.close[t - 18]) - 1.0
            best = int(np.argmax(ret))
            return StrategyDecision(target_weights={best: 0.95} if ret[best] > 0 else {}, trailing_pct=0.08)

        res = run_backtest(panel, strat, initial_capital=100.0, cost_model=SOLANA_DEX_BASE, start_bar=30)
        total_pnl = sum(tr.net_pnl_usd for tr in res.trades)
        self.assertAlmostEqual(res.equity_curve[-1], 100.0 + total_pnl, places=6)
        self.assertTrue(np.all(res.cash_curve >= -1e-9))
        self.assertTrue(np.all(res.equity_curve > 0))


if __name__ == "__main__":
    unittest.main()
