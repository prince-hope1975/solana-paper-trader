"""Zero-cost alert dispatcher for ntfy.sh phone push and Telegram Bot messages."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import requests


def should_send_alert(scan_result: dict[str, Any], force_always: bool = False) -> tuple[bool, str, str]:
    """Decide whether to send an alert and return (send, priority, headline).

    Smart anti-spam rules:
    - Always send URGENT alert when any BUY or SELL order executes.
    - Always send HIGH alert when washout breadth >= 30% (approaching 45% trigger).
    - Send daily digest once per day on the 00:00 UTC candle.
    - Send immediately whenever force_always=True (manual test / workflow_dispatch).
    """
    events = scan_result.get("events") or []
    breadth = float(scan_result.get("washed_breadth_pct") or 0.0)
    trigger = float(scan_result.get("trigger_threshold_pct") or 45.0)
    ts_str = str(scan_result.get("timestamp_utc") or "")

    if events:
        return True, "high", f"SOL Sniper TRADE Executed ({len(events)} fills)"
    if breadth >= 30.0:
        return True, "default", f"SOL Sniper Watch: Washout {breadth:.1f}% / {trigger:.0f}%"

    # Daily digest at 00:00 UTC candle (or 04:00 UTC fallback if force_always)
    is_midnight = "T00:00:" in ts_str
    if force_always or is_midnight:
        return True, "low", f"SOL Sniper Daily Status ({breadth:.1f}% washed)"

    return False, "low", ""


def format_alert_message(scan_result: dict[str, Any]) -> str:
    """Format a compact, mobile-readable status & trade summary."""
    ts_utc = str(scan_result.get("timestamp_utc") or datetime.now(timezone.utc).isoformat())[:16].replace("T", " ")
    washed = int(scan_result.get("washed_tokens") or 0)
    elig = int(scan_result.get("eligible_tokens") or 0)
    breadth = float(scan_result.get("washed_breadth_pct") or 0.0)
    trigger = float(scan_result.get("trigger_threshold_pct") or 45.0)
    sig = "TRIGGERED" if scan_result.get("signal_triggered") else "STANDBY (USDC)"

    lines = [
        f"Time: {ts_utc} UTC",
        f"Washout: {washed}/{elig} ({breadth:.1f}% / {trigger:.0f}% trigger) -> {sig}",
    ]

    events = scan_result.get("events") or []
    if events:
        lines.append("")
        lines.append("TRADES:")
        for ev in events:
            lines.append(f"  * {ev}")

    lines.append("")
    lines.append("ACCOUNTS:")
    for a in scan_result.get("accounts") or []:
        lines.append(
            f"  * {a['account_id']}: ${a['equity_usd']:.2f} ({a['return_pct']:+.2f}%) | "
            f"Open {len(a['open_positions'])}/{a['max_positions']} | Trades {a['closed_trades_count']}"
        )

    cands = (scan_result.get("closest_candidates") or [])[:4]
    if cands:
        top_txt = ", ".join(f"{c['symbol']} {c['dist_ema50_pct']:+.1f}%" for c in cands)
        lines.append(f"Closest EMA50: {top_txt}")

    return "\n".join(lines)


def send_ntfy(topic: str, title: str, message: str, priority: str = "default", server: str = "https://ntfy.sh") -> bool:
    """Send push notification to ntfy.sh (free, zero signup, mobile app)."""
    clean_topic = topic.strip().strip("/")
    if not clean_topic:
        return False
    url = f"{server.rstrip('/')}/{clean_topic}"
    resp = requests.post(
        url,
        data=message.encode("utf-8"),
        headers={"Title": title, "Priority": priority, "Tags": "chart_with_upwards_trend"},
        timeout=12,
    )
    resp.raise_for_status()
    return True


def send_telegram(bot_token: str, chat_id: str, title: str, message: str) -> bool:
    """Send Telegram Bot message via official Bot API."""
    token = bot_token.strip()
    cid = chat_id.strip()
    if not token or not cid:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {"chat_id": cid, "text": f"{title}\n\n{message}"}
    resp = requests.post(url, json=payload, timeout=12)
    resp.raise_for_status()
    return True


def dispatch_alerts(scan_result: dict[str, Any], force_always: bool = False) -> dict[str, Any]:
    """Read env vars (NTFY_TOPIC, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID) and dispatch enabled alerts."""
    send, priority, title = should_send_alert(scan_result, force_always=force_always)
    out: dict[str, Any] = {"should_send": send, "title": title, "ntfy": "skipped", "telegram": "skipped"}
    if not send:
        return out

    body = format_alert_message(scan_result)

    ntfy_topic = os.environ.get("NTFY_TOPIC", "").strip()
    ntfy_server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").strip() or "https://ntfy.sh"
    if ntfy_topic:
        try:
            send_ntfy(ntfy_topic, title, body, priority=priority, server=ntfy_server)
            out["ntfy"] = "sent"
        except Exception as exc:
            out["ntfy"] = f"error: {exc}"

    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if tg_token and tg_chat:
        try:
            send_telegram(tg_token, tg_chat, title, body)
            out["telegram"] = "sent"
        except Exception as exc:
            out["telegram"] = f"error: {exc}"

    return out
