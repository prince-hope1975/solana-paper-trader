"""Unit tests for smart ntfy/Telegram alert routing and PAPER_DASHBOARD.md export."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from quant_crypto.notifier import format_alert_message, should_send_alert
from quant_crypto.paper_trader import LiveTokenState, PaperTradingEngine


class TestNotifierAndDashboard(unittest.TestCase):
    def test_alert_throttling_rules(self) -> None:
        base = {
            "timestamp_utc": "2026-12-02T12:00:00+00:00",
            "eligible_tokens": 20,
            "washed_tokens": 1,
            "washed_breadth_pct": 5.0,
            "trigger_threshold_pct": 45.0,
            "signal_triggered": False,
            "events": [],
            "accounts": [],
            "closest_candidates": [],
        }
        # Calm non-midnight bar -> silent
        send, _, _ = should_send_alert(base, force_always=False)
        self.assertFalse(send)

        # Force always -> sends low-priority status
        send, prio, _ = should_send_alert(base, force_always=True)
        self.assertTrue(send)
        self.assertEqual(prio, "low")

        # Midnight UTC -> daily digest
        mid = {**base, "timestamp_utc": "2026-12-03T00:00:00+00:00"}
        send, prio, _ = should_send_alert(mid, force_always=False)
        self.assertTrue(send)
        self.assertEqual(prio, "low")

        # Washout >= 30% -> watch alert
        watch = {**base, "washed_breadth_pct": 35.0}
        send, prio, title = should_send_alert(watch, force_always=False)
        self.assertTrue(send)
        self.assertEqual(prio, "default")
        self.assertIn("35.0%", title)

        # Trade executed -> high priority immediately
        trade = {**base, "events": ["[starter_100] BUY SOL $50.00 @ $100.00"]}
        send, prio, title = should_send_alert(trade, force_always=False)
        self.assertTrue(send)
        self.assertEqual(prio, "high")
        self.assertIn("TRADE", title)
        msg = format_alert_message(trade)
        self.assertIn("BUY SOL", msg)

    def test_dashboard_markdown_export(self) -> None:
        cfg_path = Path(__file__).resolve().parents[1] / "config" / "strategy.json"
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "paper.db"
            dash_path = Path(td) / "PAPER_DASHBOARD.md"
            eng = PaperTradingEngine(db_path=db_path, config_path=cfg_path)
            states = [
                LiveTokenState(
                    symbol=f"TOK{i}",
                    pair=f"TOK{i}USDT",
                    last_ts=1_760_000_000,
                    last_close=10.0 + i,
                    last_open=10.0 + i,
                    last_high=10.5 + i,
                    last_low=9.8 + i,
                    ema_50=12.0 + i,
                    dist_ema50=-0.16,
                    vol_std_42=0.02 + 0.003 * i,
                    vol_24h_usd=3_000_000.0,
                    bar_volume_usd=500_000.0,
                    bar_range_pct=0.02,
                    history_bars=140,
                )
                for i in range(12)
            ]
            res = eng.process_market_snapshot(states, now_ts=1_760_000_000)
            eng.export_live_dashboard_md(dash_path, scan_result=res, states=states)
            txt = dash_path.read_text()
            self.assertIn("Live Paper-Trading Dashboard", txt)
            self.assertIn("starter_100", txt)
            self.assertIn("scaled_2000", txt)
            self.assertIn("TOK0", txt)


if __name__ == "__main__":
    unittest.main()
