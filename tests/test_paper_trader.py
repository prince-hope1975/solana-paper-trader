"""Unit tests for the SQLite-backed live paper-trading simulator."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from quant_crypto.paper_trader import LiveTokenState, PaperTradingEngine


def _make_states(n_tokens: int, dist_ema50: float, base_ts: int, price_mult: float = 1.0, low_mult: float = 0.99) -> list[LiveTokenState]:
    out = []
    for i in range(n_tokens):
        px = (10.0 + i) * price_mult
        ema50 = px / (1.0 + dist_ema50)
        out.append(
            LiveTokenState(
                symbol=f"TOK{i}",
                pair=f"TOK{i}USDT",
                last_ts=base_ts,
                last_close=px,
                last_open=px,
                last_high=px * 1.01,
                last_low=px * low_mult,
                ema_50=ema50,
                dist_ema50=dist_ema50,
                vol_std_42=0.02 + 0.005 * i,  # TOK0, TOK1, TOK2 are lowest-vol survivors
                vol_24h_usd=5_000_000.0,
                bar_volume_usd=800_000.0,
                bar_range_pct=0.02,
                history_bars=140,
            )
        )
    return out


class TestPaperTradingEngine(unittest.TestCase):
    def test_full_lifecycle_entry_hold_72h_exit_and_stop(self) -> None:
        cfg_path = Path(__file__).resolve().parents[1] / "config" / "strategy.json"
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "paper.db"
            eng = PaperTradingEngine(db_path=db_path, config_path=cfg_path)

            t0 = 1_760_000_000
            # Step 1: Calm market -> no entries, 100% cash
            calm = _make_states(12, dist_ema50=-0.02, base_ts=t0)
            r0 = eng.process_market_snapshot(calm, now_ts=t0)
            self.assertFalse(r0["signal_triggered"])
            self.assertEqual(len(r0["events"]), 0)

            # Step 2: Synchronized liquidation washout (-18% below EMA50 across 12/12 tokens) -> triggers buys!
            t1 = t0 + 14400
            wash = _make_states(12, dist_ema50=-0.18, base_ts=t1, price_mult=1.0)
            r1 = eng.process_market_snapshot(wash, now_ts=t1)
            self.assertTrue(r1["signal_triggered"])

            st1 = eng.get_status()
            acc_100 = next(a for a in st1["accounts"] if a["account_id"] == "starter_100")
            acc_2000 = next(a for a in st1["accounts"] if a["account_id"] == "scaled_2000")
            self.assertEqual(len(acc_100["open_positions"]), 2)
            self.assertEqual(len(acc_2000["open_positions"]), 3)
            self.assertEqual({p["symbol"] for p in acc_100["open_positions"]}, {"TOK0", "TOK1"})
            self.assertEqual({p["symbol"] for p in acc_2000["open_positions"]}, {"TOK0", "TOK1", "TOK2"})

            # Step 3: 72 hours later (+12% bounce) -> clean exit with positive net PnL
            t2 = t1 + 72 * 3600
            bounce = _make_states(12, dist_ema50=-0.05, base_ts=t2, price_mult=1.12)
            r2 = eng.process_market_snapshot(bounce, now_ts=t2)
            self.assertTrue(any("hold_complete_72h" in e for e in r2["events"]))

            # Reload from SQLite to confirm persistence across restarts
            eng_reload = PaperTradingEngine(db_path=db_path, config_path=cfg_path)
            st2 = eng_reload.get_status()
            for a in st2["accounts"]:
                self.assertEqual(len(a["open_positions"]), 0)
                self.assertGreater(a["return_pct"], 8.0)  # +12% gross minus ~0.75% RT DEX costs
                self.assertEqual(a["win_rate_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
