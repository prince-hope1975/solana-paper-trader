"""Zero-cost plain-English alert dispatcher for ntfy.sh phone push and Telegram Bot."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import requests


def _has_open_positions(scan_result: dict[str, Any]) -> bool:
    for a in scan_result.get("accounts") or []:
        if a.get("open_positions"):
            return True
    return False


def should_send_alert(scan_result: dict[str, Any], force_always: bool = False) -> tuple[bool, str, str]:
    """Decide whether to send an alert and return (send, priority, plain_english_title).

    Anti-spam rules:
    - Always send HIGH-priority alert when any BUY or SELL order executes.
    - While holding open trades, send a status update twice a day (00:00 and 12:00 UTC).
    - While in cash, send a heads-up when >= 30% of coins have crashed (approaching 45% buy trigger).
    - While in cash and calm, send one short daily check-in at 00:00 UTC.
    - Send immediately whenever force_always=True (manual test run).
    """
    events = scan_result.get("events") or []
    breadth = float(scan_result.get("washed_breadth_pct") or 0.0)
    trigger = float(scan_result.get("trigger_threshold_pct") or 45.0)
    ts_str = str(scan_result.get("timestamp_utc") or "")
    accounts = scan_result.get("accounts") or []
    has_open = _has_open_positions(scan_result)

    # Pick starter $100 account for compact headline summary when available
    acc_100 = next((a for a in accounts if a.get("account_id") == "starter_100"), accounts[0] if accounts else None)

    if events:
        buys = sum(1 for e in events if " BUY " in e or "BUY " in e)
        sells = sum(1 for e in events if " SELL " in e or "SELL " in e)
        if buys and not sells:
            return True, "high", f"Bot Bought Coins (Market Crash {breadth:.0f}%)"
        if sells and not buys:
            return True, "high", "Bot Sold Coins (Trade Finished)"
        return True, "high", f"Bot Trade Executed ({len(events)} orders)"

    is_midnight = "T00:00:" in ts_str
    is_noon = "T12:00:" in ts_str

    if has_open and (force_always or is_midnight or is_noon):
        if acc_100:
            eq = float(acc_100["equity_usd"])
            ret = float(acc_100["return_pct"])
            return True, "default", f"Open Trades Update: ${eq:.2f} ({ret:+.1f}%)"
        return True, "default", "Open Trades Update"

    if not has_open and breadth >= 30.0:
        return True, "default", f"Heads Up: Market Dropping ({breadth:.0f}% / {trigger:.0f}% buy trigger)"

    if force_always or is_midnight:
        if acc_100:
            eq = float(acc_100["equity_usd"])
            return True, "low", f"Safe in Cash: ${eq:.2f} (Market Calm)"
        return True, "low", "Daily Check-In: Safe in Cash"

    return False, "low", ""


def _friendly_account_name(account_id: str, init_cap: float) -> str:
    if account_id == "starter_100":
        return "$100 Starter"
    if account_id == "scaled_2000":
        return "$2,000 Scaled"
    return f"${init_cap:,.0f} Account"


def _friendly_event_line(raw_event: str) -> str:
    # Convert internal log line like:
    # "[starter_100] BUY  LINK $49.29 @ $7.4213 (stop $6.0855, dist -16.2%)"
    # into clean plain English
    clean = raw_event.replace("[starter_100]", "[$100]").replace("[scaled_2000]", "[$2,000]")
    clean = " ".join(clean.split())
    return clean


def format_alert_message(
    scan_result: dict[str, Any],
    price_map: dict[str, float] | None = None,
    hold_hours_target: int = 72,
) -> str:
    """Format a plain-English, mobile-friendly alert message with zero quant jargon."""
    prices = price_map or {}
    ts_str = str(scan_result.get("timestamp_utc") or datetime.now(timezone.utc).isoformat())
    try:
        now_ts = int(datetime.fromisoformat(ts_str.replace("Z", "+00:00")).timestamp())
    except Exception:
        now_ts = int(datetime.now(timezone.utc).timestamp())

    washed = int(scan_result.get("washed_tokens") or 0)
    elig = int(scan_result.get("eligible_tokens") or 0)
    breadth = float(scan_result.get("washed_breadth_pct") or 0.0)
    trigger = float(scan_result.get("trigger_threshold_pct") or 45.0)
    triggered = bool(scan_result.get("signal_triggered"))
    events = scan_result.get("events") or []
    accounts = scan_result.get("accounts") or []
    has_open = _has_open_positions(scan_result)

    lines: list[str] = []

    # 1) Plain-English summary sentence
    if events:
        lines.append(
            f"Market alert: {washed} of {elig} major Solana coins dropped >15% ({breadth:.0f}%). "
            "New fake-money trades just executed:"
        )
        for ev in events:
            lines.append(f"  - {_friendly_event_line(ev)}")
    elif has_open:
        lines.append(
            "Currently holding coins bought during the recent market drop. "
            f"The bot will automatically sell back to cash after {hold_hours_target}h (or early if a -18% stop-loss hits)."
        )
    elif triggered:
        lines.append(
            f"Big market drop right now ({washed} of {elig} coins down >15%, {breadth:.0f}%). "
            "Waiting for cooldown or next buy slot."
        )
    else:
        lines.append(
            f"No trades right now. Only {washed} of {elig} Solana coins dropped >15% "
            f"({breadth:.0f}% — bot waits for {trigger:.0f}% to buy). Your paper money is safe in cash."
        )

    # 2) Clear account balances + open coin performance
    lines.append("")
    for a in accounts:
        init_cap = float(a["initial_capital_usd"])
        eq = float(a["equity_usd"])
        pnl_usd = eq - init_cap
        ret_pct = float(a["return_pct"])
        label = _friendly_account_name(str(a["account_id"]), init_cap)
        lines.append(f"{label}: ${eq:,.2f} ({pnl_usd:+.2f} / {ret_pct:+.2f}%)")

        open_pos = a.get("open_positions") or []
        if open_pos:
            for p in open_pos:
                sym = str(p["symbol"])
                entry_p = float(p["entry_price"])
                cur_p = float(prices.get(sym, entry_p))
                coin_pct = ((cur_p / max(entry_p, 1e-9)) - 1.0) * 100.0
                stop_p = float(p["stop_price"])
                held_h = max((now_ts - int(p["entry_ts"])) / 3600.0, 0.0)
                left_h = max(hold_hours_target - held_h, 0.0)
                lines.append(
                    f"  • {sym}: {coin_pct:+.1f}% (${entry_p:.4g} -> ${cur_p:.4g}) | "
                    f"Stop ${stop_p:.4g} | Sells in ~{left_h:.0f}h"
                )
        else:
            lines.append("  • 100% in safe cash (USDC)")

        n_closed = int(a.get("closed_trades_count") or 0)
        if n_closed > 0:
            lines.append(f"  • Completed trades: {n_closed} ({float(a.get('win_rate_pct') or 0):.0f}% wins)")

    lines.append("")
    lines.append(f"Checked: {ts_str[:16].replace('T', ' ')} UTC (Paper money only)")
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


def dispatch_alerts(
    scan_result: dict[str, Any],
    force_always: bool = False,
    price_map: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Read env vars (NTFY_TOPIC, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID) and dispatch enabled alerts."""
    send, priority, title = should_send_alert(scan_result, force_always=force_always)
    out: dict[str, Any] = {"should_send": send, "title": title, "ntfy": "skipped", "telegram": "skipped"}
    if not send:
        return out

    body = format_alert_message(scan_result, price_map=price_map)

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
