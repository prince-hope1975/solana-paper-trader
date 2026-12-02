"""Lightweight pure-SVG quant chart generator (zero heavy plotting dependencies)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np


PALETTE = [
    "#22c55e",  # vibrant green (winner)
    "#38bdf8",  # cyan
    "#f59e0b",  # amber
    "#a855f7",  # purple
    "#ef4444",  # red
    "#94a3b8",  # slate
]


def _fmt_date(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")


def render_multiline_svg(
    out_path: Path,
    title: str,
    subtitle: str,
    timestamps: np.ndarray,
    series: list[tuple[str, np.ndarray]],
    y_label: str = "Value",
    y_suffix: str = "%",
    oos_split_idx: int | None = None,
    width: int = 960,
    height: int = 440,
) -> None:
    """Render a clean, high-contrast dark-theme multi-series line chart as pure SVG."""
    pad_l, pad_r, pad_t, pad_b = 76, 30, 64, 62
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    n = len(timestamps)
    if n < 2 or not series:
        return

    all_vals = np.concatenate([s[1] for s in series])
    y_min = float(np.nanmin(all_vals))
    y_max = float(np.nanmax(all_vals))
    if abs(y_max - y_min) < 1e-9:
        y_min -= 1.0
        y_max += 1.0
    margin = (y_max - y_min) * 0.08
    y_min -= margin
    y_max += margin

    def sx(i: int) -> float:
        return pad_l + (i / (n - 1)) * plot_w

    def sy(v: float) -> float:
        return pad_t + plot_h - ((v - y_min) / (y_max - y_min)) * plot_h

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#0b1120" rx="8"/>',
        f'<text x="{pad_l}" y="28" fill="#f8fafc" font-family="ui-sans-serif, system-ui, sans-serif" font-size="17" font-weight="700">{title}</text>',
        f'<text x="{pad_l}" y="47" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12">{subtitle}</text>',
    ]

    # Shaded OOS region
    if oos_split_idx is not None and 0 < oos_split_idx < n:
        x_sp = sx(oos_split_idx)
        lines.append(
            f'<rect x="{x_sp:.1f}" y="{pad_t}" width="{(pad_l + plot_w - x_sp):.1f}" height="{plot_h}" fill="#1e293b" opacity="0.55"/>'
        )
        lines.append(
            f'<line x1="{x_sp:.1f}" y1="{pad_t}" x2="{x_sp:.1f}" y2="{pad_t + plot_h}" stroke="#64748b" stroke-dasharray="5,5" stroke-width="1.2"/>'
        )
        lines.append(
            f'<text x="{x_sp + 6:.1f}" y="{pad_t + 16}" fill="#cbd5e1" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11" font-weight="600">LOCKED OUT-OF-SAMPLE (OOS)</text>'
        )

    # Horizontal grid & Y labels
    for k in range(6):
        frac = k / 5.0
        yv = y_min + frac * (y_max - y_min)
        yp = sy(yv)
        lines.append(f'<line x1="{pad_l}" y1="{yp:.1f}" x2="{pad_l + plot_w}" y2="{yp:.1f}" stroke="#1e293b" stroke-width="1"/>')
        lines.append(
            f'<text x="{pad_l - 10}" y="{yp + 4:.1f}" text-anchor="end" fill="#94a3b8" font-family="ui-monospace, monospace" font-size="11">{yv:.1f}{y_suffix}</text>'
        )

    # Zero line if within range
    if y_min < 0.0 < y_max:
        y0 = sy(0.0)
        lines.append(f'<line x1="{pad_l}" y1="{y0:.1f}" x2="{pad_l + plot_w}" y2="{y0:.1f}" stroke="#475569" stroke-width="1.2"/>')

    # X-axis date ticks
    for k in range(6):
        idx = min(int(round(k * (n - 1) / 5.0)), n - 1)
        xp = sx(idx)
        lines.append(
            f'<text x="{xp:.1f}" y="{pad_t + plot_h + 20}" text-anchor="middle" fill="#94a3b8" font-family="ui-monospace, monospace" font-size="11">{_fmt_date(int(timestamps[idx]))}</text>'
        )

    # Downsample points slightly for crisp small SVG files
    step = max(1, n // 420)
    sample_indices = list(range(0, n, step))
    if sample_indices[-1] != n - 1:
        sample_indices.append(n - 1)

    for s_idx, (label, arr) in enumerate(series):
        color = PALETTE[s_idx % len(PALETTE)]
        sw = 2.4 if s_idx == 0 else 1.5
        op = 1.0 if s_idx == 0 else 0.85
        pts = " ".join(f"{sx(i):.1f},{sy(float(arr[i])):.1f}" for i in sample_indices if not np.isnan(arr[i]))
        lines.append(f'<polyline fill="none" stroke="{color}" stroke-width="{sw}" opacity="{op}" points="{pts}"/>')

    # Legend at bottom
    lx = pad_l
    ly = height - 16
    for s_idx, (label, arr) in enumerate(series):
        color = PALETTE[s_idx % len(PALETTE)]
        end_v = float(arr[-1])
        txt = f"{label} ({end_v:+.1f}{y_suffix})"
        lines.append(f'<rect x="{lx}" y="{ly - 9}" width="12" height="10" fill="{color}" rx="2"/>')
        lines.append(
            f'<text x="{lx + 17}" y="{ly}" fill="#e2e8f0" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11">{txt}</text>'
        )
        lx += max(155, len(txt) * 7 + 28)

    lines.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines))


def render_bar_comparison_svg(
    out_path: Path,
    title: str,
    subtitle: str,
    items: list[tuple[str, float, float]],  # (label, total_ret_pct, max_dd_pct)
    width: int = 920,
    height: int = 390,
) -> None:
    """Render horizontal bar chart for capital-tier & cost stress tests."""
    pad_l, pad_r, pad_t, pad_b = 270, 80, 64, 36
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    if not items:
        return

    vals = [x[1] for x in items]
    vmin = min(0.0, min(vals))
    vmax = max(10.0, max(vals))
    span = max(vmax - vmin, 1.0)

    def sx(v: float) -> float:
        return pad_l + ((v - vmin) / span) * plot_w

    row_h = plot_h / len(items)
    x0 = sx(0.0)

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#0b1120" rx="8"/>',
        f'<text x="24" y="28" fill="#f8fafc" font-family="ui-sans-serif, system-ui, sans-serif" font-size="17" font-weight="700">{title}</text>',
        f'<text x="24" y="47" fill="#94a3b8" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12">{subtitle}</text>',
        f'<line x1="{x0:.1f}" y1="{pad_t}" x2="{x0:.1f}" y2="{pad_t + plot_h}" stroke="#475569" stroke-width="1.2"/>',
    ]

    for i, (label, ret_pct, dd_pct) in enumerate(items):
        y = pad_t + i * row_h + row_h * 0.2
        bh = row_h * 0.56
        xv = sx(ret_pct)
        bx = min(x0, xv)
        bw = max(abs(xv - x0), 2.0)
        color = "#22c55e" if ret_pct >= 0 else "#ef4444"
        lines.append(
            f'<text x="{pad_l - 12}" y="{y + bh * 0.72:.1f}" text-anchor="end" fill="#e2e8f0" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11.5">{label}</text>'
        )
        lines.append(f'<rect x="{bx:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" fill="{color}" rx="3"/>')
        lbl_x = (xv + 6) if ret_pct >= 0 else (xv - 6)
        anchor = "start" if ret_pct >= 0 else "end"
        lines.append(
            f'<text x="{lbl_x:.1f}" y="{y + bh * 0.72:.1f}" text-anchor="{anchor}" fill="#f8fafc" font-family="ui-monospace, monospace" font-size="11">{ret_pct:+.1f}% (DD {dd_pct:.1f}%)</text>'
        )

    lines.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines))
