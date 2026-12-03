#!/usr/bin/env python3
"""Generate GitHub contribution line charts for the profile README.

Uses the public github-contributions-api endpoint so the SVG can be refreshed
by a scheduled GitHub Action without any third-party graph service.
"""

import glob
import hashlib
import json
import os
import re
import urllib.request
from datetime import date, datetime, timezone

API = "https://github-contributions-api.jogruber.de/v4/{user}?y=last"
USER = "RiemannChow"
DAYS = 30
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


def recent_daily(contributions, days=DAYS):
    """Return the last `days` daily contribution counts, oldest first."""
    recent = contributions[-days:]
    return [int(item.get("count", 0)) for item in recent]


def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def smooth_path(xs, ys, top, bottom):
    """Catmull-Rom spline converted to cubic Beziers, clamped to the plot."""
    def clamp(v):
        return max(top, min(bottom, v))

    d = [f"M {xs[0]:.1f},{ys[0]:.1f}"]
    for i in range(len(xs) - 1):
        x0 = xs[i - 1] if i > 0 else xs[i]
        y0 = ys[i - 1] if i > 0 else ys[i]
        x1, y1 = xs[i], ys[i]
        x2, y2 = xs[i + 1], ys[i + 1]
        x3 = xs[i + 2] if i + 2 < len(xs) else x2
        y3 = ys[i + 2] if i + 2 < len(ys) else y2
        c1x, c1y = x1 + (x2 - x0) / 6, clamp(y1 + (y2 - y0) / 6)
        c2x, c2y = x2 - (x3 - x1) / 6, clamp(y2 - (y3 - y1) / 6)
        d.append(
            f"C {c1x:.1f},{c1y:.1f} {c2x:.1f},{c2y:.1f} {x2:.1f},{y2:.1f}"
        )
    return " ".join(d)


def build_svg(values, total, theme, name, start, end, entries, generated_at):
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
        f'aria-label="{esc(USER)} GitHub contributions in the last {DAYS} days">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="10" fill="{t["bg"]}"/>',
        f'<text x="{PAD_L}" y="22" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="13" font-weight="600" fill="{t["text"]}">Contribution activity</text>',
        f'<text x="{WIDTH - PAD_R}" y="22" text-anchor="end" '
        f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="12" fill="{t["muted"]}">{total} contributions in the last {DAYS} days</text>',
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

    curve = smooth_path(xs, ys, PAD_T, PAD_T + plot_h)
    area = (
        curve
        + f" L {xs[-1]:.1f},{PAD_T + plot_h:.1f} L {xs[0]:.1f},{PAD_T + plot_h:.1f} Z"
    )
    parts.append(f'<path d="{area}" fill="{t["area"]}"/>')
    parts.append(
        f'<path d="{curve}" fill="none" stroke="{t["line"]}" '
        f'stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>'
    )
    # per-day markers with exact date/count in the tooltip
    for i, (x, y) in enumerate(zip(xs, ys)):
        item = entries[i]
        parts.append(
            f'<g><title>{esc(item["date"])}: {values[i]} contributions</title>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" '
            f'fill="{t["line"]}" opacity="0.85"/></g>'
        )
    # highlight the most recent point
    parts.append(
        f'<circle cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="4" '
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
        f'font-size="11" fill="{t["muted"]}">smoothed daily trend · @{esc(USER)}</text>'
    )
    parts.append(
        f'<text x="{WIDTH - PAD_R}" y="{HEIGHT - 10}" text-anchor="end" '
        f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="10" fill="{t["muted"]}">updated {esc(generated_at)}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    contributions, _last_year_total = fetch_contributions(USER)
    recent = contributions[-DAYS:]
    values = recent_daily(contributions)
    total = sum(values)
    start = date.fromisoformat(recent[0]["date"]).strftime("%b %d")
    end = date.fromisoformat(recent[-1]["date"]).strftime("%b %d")
    out_dir = os.path.dirname(os.path.abspath(__file__))

    # Content hash drives the filename: when the data changes the path changes,
    # which forces raw.githubusercontent.com CDN to serve the new file.
    fingerprint = "|".join(f"{item['date']}:{value}" for item, value in zip(recent, values))
    digest = hashlib.sha1(fingerprint.encode("utf-8")).hexdigest()[:10]

    readme_path = os.path.join(os.path.dirname(out_dir), "README.md")
    with open(readme_path, encoding="utf-8") as fh:
        readme = fh.read()

    current = re.search(r"activity-light-([a-z0-9]+)\.svg", readme)
    if current and current.group(1) == digest:
        print(f"no data change (fingerprint {digest}, {total} contributions); skipping")
        print("CHANGED=0")
        return

    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    for theme in ("light", "dark"):
        filename = f"activity-{theme}-{digest}.svg"
        path = os.path.join(out_dir, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(
                build_svg(
                    values, total, theme, f"activity-{theme}", start, end, recent,
                    generated_at,
                )
            )
        print(f"wrote {path} ({total} contributions, {len(values)} days, {generated_at})")

    # Remove older hashed variants so the repo does not accumulate stale files.
    for theme in ("light", "dark"):
        for stale in glob.glob(os.path.join(out_dir, f"activity-{theme}-*.svg")):
            if os.path.basename(stale) != f"activity-{theme}-{digest}.svg":
                os.remove(stale)

    # Point README at the new hashed filenames (no query string needed).
    readme = re.sub(
        r"activity-(light|dark)-[a-z0-9]+\.svg(?:\?v=\d+)?",
        rf"activity-\1-{digest}.svg",
        readme,
    )
    with open(readme_path, "w", encoding="utf-8") as fh:
        fh.write(readme)
    print(f"README now points at {digest}")
    print("CHANGED=1")


if __name__ == "__main__":
    main()
