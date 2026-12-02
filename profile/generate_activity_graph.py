#!/usr/bin/env python3
"""Generate GitHub contribution line charts for the profile README.

Uses the public github-contributions-api endpoint so the SVG can be refreshed
by a scheduled GitHub Action without any third-party graph service.
"""

import json
import os
import urllib.request
from datetime import date, timedelta

API = "https://github-contributions-api.jogruber.de/v4/{user}?y=last"
USER = "RiemannChow"
WIDTH, HEIGHT = 880, 220
PAD_L, PAD_R, PAD_T, PAD_B = 52, 20, 34, 34

THEMES = {
    "light": {
        "bg": "#ffffff",
        "text": "#1f2328",
        "muted": "#656d76",
        "grid": "#d8dee4",
        "line": "#2da44e",
        "area": "rgba(45,164,78,0.13)",
        "dot": "#ffffff",
    },
    "dark": {
        "bg": "#0d1117",
        "text": "#e6edf3",
        "muted": "#8b949e",
        "grid": "#30363d",
        "line": "#3fb950",
        "area": "rgba(63,185,80,0.18)",
        "dot": "#0d1117",
    },
}


def fetch_contributions(user):
    req = urllib.request.Request(
        API.format(user=user),
        headers={"User-Agent": "grovemq-profile-activity-graph/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    return data["contributions"], data.get("total", {}).get("lastYear", 0)


def weekly_series(contributions):
    """Bucket daily counts into 7-day sums, oldest first."""
    buckets = []
    for i in range(0, len(contributions), 7):
        chunk = contributions[i:i + 7]
        buckets.append(sum(int(item.get("count", 0)) for item in chunk))
    return buckets


def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_svg(values, total, theme, name, start, end):
    t = THEMES[theme]
    n = len(values)
    peak = max(values) if values else 0
    scale = peak if peak > 0 else 1
    plot_w = WIDTH - PAD_L - PAD_R
    plot_h = HEIGHT - PAD_T - PAD_B
    xs = [PAD_L + (plot_w * i / max(n - 1, 1)) for i in range(n)]
    ys = [PAD_T + plot_h - (plot_h * v / scale) for v in values]

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-label="{esc(USER)} GitHub contributions in the last year">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="10" fill="{t["bg"]}"/>',
        f'<text x="{PAD_L}" y="22" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="13" font-weight="600" fill="{t["text"]}">Contribution activity</text>',
        f'<text x="{WIDTH - PAD_R}" y="22" text-anchor="end" '
        f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="12" fill="{t["muted"]}">{total} contributions in the last year</text>',
    ]

    # horizontal grid lines with value labels
    for i in range(3):
        val = scale * i / 2
        y = PAD_T + plot_h - plot_h * i / 2
        parts.append(
            f'<line x1="{PAD_L}" y1="{y:.1f}" x2="{WIDTH - PAD_R}" y2="{y:.1f}" '
            f'stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="3 4"/>'
        )
        parts.append(
            f'<text x="{PAD_L - 10}" y="{y + 4:.1f}" text-anchor="end" '
            f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" '
            f'font-size="11" fill="{t["muted"]}">{int(round(val))}</text>'
        )

    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    area = f"M {xs[0]:.1f},{PAD_T + plot_h:.1f} " + " ".join(
        f"L {x:.1f},{y:.1f}" for x, y in zip(xs, ys)
    ) + f" L {xs[-1]:.1f},{PAD_T + plot_h:.1f} Z"
    parts.append(f'<path d="{area}" fill="{t["area"]}"/>')
    parts.append(
        f'<polyline points="{points}" fill="none" stroke="{t["line"]}" '
        f'stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>'
    )
    # highlight the most recent point
    parts.append(
        f'<circle cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="3.5" '
        f'fill="{t["line"]}" stroke="{t["dot"]}" stroke-width="1.5"/>'
    )

    parts.append(
        f'<text x="{PAD_L}" y="{HEIGHT - 10}" '
        f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="11" fill="{t["muted"]}">{start}</text>'
    )
    parts.append(
        f'<text x="{WIDTH - PAD_R}" y="{HEIGHT - 10}" text-anchor="end" '
        f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="11" fill="{t["muted"]}">{end}</text>'
    )
    parts.append(
        f'<text x="{WIDTH / 2:.1f}" y="{HEIGHT - 10}" text-anchor="middle" '
        f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="11" fill="{t["muted"]}">weekly contributions · @{esc(USER)}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    contributions, total = fetch_contributions(USER)
    values = weekly_series(contributions)
    start = date.fromisoformat(contributions[0]["date"]).strftime("%b %Y")
    end = date.fromisoformat(contributions[-1]["date"]).strftime("%b %Y")
    out_dir = os.path.dirname(os.path.abspath(__file__))
    for theme in ("light", "dark"):
        path = os.path.join(out_dir, f"activity-{theme}.svg")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(build_svg(values, total, theme, f"activity-{theme}", start, end))
        print(f"wrote {path} ({total} contributions, {len(values)} weeks)")


if __name__ == "__main__":
    main()
