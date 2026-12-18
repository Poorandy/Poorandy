#!/usr/bin/env python3
"""Generate dual-theme GitHub profile analytics SVGs for Poorandy.

Uses Python 3.10+ standard library only. Fetches GitHub GraphQL contribution
metrics via PROFILE_TOKEN / GITHUB_TOKEN (or `gh` CLI locally).
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import subprocess
import urllib.request
from collections import defaultdict
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "Poorandy")
ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

THEMES = {
    "dark": {
        "bg": "#0f151d",
        "border": "#212c3a",
        "divider": "#1b2532",
        "tile_bg": "#131c26",
        "tile_border": "#223042",
        "title": "#34d399",
        "ink": "#f1f5f9",
        "body": "#cbd5e1",
        "muted": "#64748b",
        "grid": "#1e293b",
        "bar_dim": "#1e3a3a",
        "bar_mid": "#10b981",
        "bar_peak_top": "#34d399",
        "bar_peak_bot": "#0891b2",
        "accent_a": "#34d399",
        "accent_b": "#22d3ee",
        "accent_c": "#f59e0b",
        "accent_d": "#60a5fa",
    },
    "light": {
        "bg": "#f8fafc",
        "border": "#e2e8f0",
        "divider": "#e2e8f0",
        "tile_bg": "#ffffff",
        "tile_border": "#e2e8f0",
        "title": "#059669",
        "ink": "#0f172a",
        "body": "#334155",
        "muted": "#64748b",
        "grid": "#e2e8f0",
        "bar_dim": "#cbd5e1",
        "bar_mid": "#10b981",
        "bar_peak_top": "#059669",
        "bar_peak_bot": "#0891b2",
        "accent_a": "#059669",
        "accent_b": "#0891b2",
        "accent_c": "#d97706",
        "accent_d": "#2563eb",
    },
}


def fetch_github_data(username: str) -> dict:
    token = os.environ.get("PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN")
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")

    if token:
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": f"{username}-profile-generator",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    else:
        proc = subprocess.run(
            ["gh", "api", "graphql", "-f", f"query={GRAPHQL_QUERY}", "-f", f"login={username}"],
            check=True,
            capture_output=True,
            text=True,
        )
        data = json.loads(proc.stdout)

    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]


def prepare_analytics(collection: dict) -> dict:
    cal = collection["contributionCalendar"]
    total = cal["totalContributions"]

    days = [
        day
        for week in cal["weeks"]
        for day in week["contributionDays"]
    ]
    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    longest_streak = 0
    cur_streak = 0
    for d in days:
        if d["contributionCount"] > 0:
            cur_streak += 1
            longest_streak = max(longest_streak, cur_streak)
        else:
            cur_streak = 0

    monthly_totals: dict[str, int] = defaultdict(int)
    for d in days:
        monthly_totals[d["date"][:7]] += d["contributionCount"]

    sorted_months = sorted(monthly_totals.keys())[-12:]
    months = []
    for ym in sorted_months:
        year, month = map(int, ym.split("-"))
        months.append({
            "ym": ym,
            "label": dt.date(year, month, 1).strftime("%b"),
            "count": monthly_totals[ym],
        })

    avg_per_active = round(total / active_days, 1) if active_days else 0.0
    return {
        "total": total,
        "active_days": active_days,
        "longest_streak": longest_streak,
        "avg_per_active": avg_per_active,
        "months": months,
    }


def nice_ceil(value: int) -> int:
    if value <= 10:
        return 10
    for step in (25, 50, 100, 200, 250, 500):
        if value <= step * 6:
            return ((value + step - 1) // step) * step
    return ((value + 99) // 100) * 100


def render_analytics_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    months = stats["months"]
    max_raw = max((m["count"] for m in months), default=1)
    y_max = nice_ceil(max_raw)
    y_mid = y_max // 2
    peak_idx = max(range(len(months)), key=lambda i: months[i]["count"])
    peak = months[peak_idx]

    # Left panel bar chart: x=54..544, y=82..196
    plot_left = 56.0
    plot_right = 544.0
    plot_top = 86.0
    plot_bottom = 196.0
    plot_h = plot_bottom - plot_top

    n = len(months)
    slot_w = (plot_right - plot_left) / max(n, 1)
    bar_w = min(24.0, slot_w * 0.58)

    bar_parts = []
    for i, m in enumerate(months):
        cx = plot_left + (i + 0.5) * slot_w
        bx = cx - bar_w / 2.0
        ratio = m["count"] / y_max if y_max else 0.0
        bh = max(ratio * plot_h, 3.0 if m["count"] > 0 else 2.0)
        by = plot_bottom - bh

        is_peak = i == peak_idx and m["count"] > 0
        if is_peak:
            fill = "url(#peakBar)"
            label_fill = t["ink"]
            label_weight = "600"
        elif m["count"] > 0:
            fill = "url(#stdBar)"
            label_fill = t["muted"]
            label_weight = "500"
        else:
            fill = t["bar_dim"]
            label_fill = t["muted"]
            label_weight = "500"

        bar_parts.append(
            f'    <rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="{fill}" />'
        )
        if is_peak:
            bar_parts.append(
                f'    <text x="{cx:.1f}" y="{by - 6:.1f}" text-anchor="middle" class="mono" font-size="9.5" font-weight="600" fill="{t["title"]}">{m["count"]:,}</text>'
            )
        bar_parts.append(
            f'    <text x="{cx:.1f}" y="214" text-anchor="middle" class="mono" font-size="9.5" font-weight="{label_weight}" fill="{label_fill}">{html.escape(m["label"])}</text>'
        )

    # Right panel: 2x2 metric tiles (x=576..816)
    tiles = [
        ("TOTAL", f'{stats["total"]:,}', "contributions", t["accent_a"], 576, 80),
        ("ACTIVE", f'{stats["active_days"]}', "days / 365", t["accent_b"], 700, 80),
        ("PEAK", f'{peak["count"]:,}', f'in {peak["label"]}', t["accent_c"], 576, 152),
        ("PACE", f'{stats["avg_per_active"]:.1f}', "per active day", t["accent_d"], 700, 152),
    ]
    tile_parts = []
    for label, val, sub, accent, tx, ty in tiles:
        tile_parts.append(
            f'    <g transform="translate({tx}, {ty})">\n'
            f'      <rect x="0" y="0" width="116" height="62" rx="9" fill="{t["tile_bg"]}" stroke="{t["tile_border"]}" stroke-width="1" />\n'
            f'      <circle cx="13" cy="15" r="2.6" fill="{accent}" />\n'
            f'      <text x="21" y="18.2" class="mono" font-size="9" font-weight="600" fill="{t["muted"]}" letter-spacing="0.7">{label}</text>\n'
            f'      <text x="12" y="41" class="sans" font-size="19" font-weight="700" fill="{t["ink"]}">{html.escape(val)}</text>\n'
            f'      <text x="12" y="54" class="sans" font-size="9.8" fill="{t["muted"]}">{html.escape(sub)}</text>\n'
            f'    </g>'
        )

    return f"""<svg width="840" height="238" viewBox="0 0 840 238" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title desc">
  <title id="title">Contribution Cadence — {html.escape(USERNAME)}</title>
  <desc id="desc">Past 12 months GitHub contribution bar chart ({stats["total"]:,} total contributions across {stats["active_days"]} active days).</desc>

  <defs>
    <linearGradient id="peakBar" x1="0" y1="86" x2="0" y2="196" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{t["bar_peak_top"]}" />
      <stop offset="100%" stop-color="{t["bar_peak_bot"]}" />
    </linearGradient>
    <linearGradient id="stdBar" x1="0" y1="86" x2="0" y2="196" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{t["bar_mid"]}" stop-opacity="0.72" />
      <stop offset="100%" stop-color="{t["bar_peak_bot"]}" stop-opacity="0.32" />
    </linearGradient>
  </defs>

  <style>
    .sans {{
      font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Ubuntu, "Helvetica Neue", sans-serif;
    }}
    .mono {{
      font-family: "JetBrains Mono", "SF Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    }}
  </style>

  <!-- Outer card -->
  <rect x="0.5" y="0.5" width="839" height="237" rx="12" fill="{t["bg"]}" stroke="{t["border"]}" stroke-width="1" />

  <!-- Header -->
  <text x="24" y="34" class="sans" font-size="16.5" font-weight="600" fill="{t["title"]}">Activity Overview<tspan dx="10" font-size="11.5" font-weight="400" fill="{t["muted"]}">· Past 12 Months</tspan></text>
  <text x="816" y="34" text-anchor="end" class="mono" font-size="10.5" fill="{t["muted"]}">Longest streak: {stats["longest_streak"]}d</text>
  <rect x="24" y="48" width="792" height="1" fill="{t["divider"]}" />

  <!-- Left panel: Monthly bar chart -->
  <g>
    <text x="24" y="68" class="mono" font-size="9.5" font-weight="600" fill="{t["muted"]}" letter-spacing="0.9">MONTHLY CONTRIBUTIONS</text>

    <line x1="56" y1="86" x2="544" y2="86" stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="3 4" />
    <line x1="56" y1="141" x2="544" y2="141" stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="3 4" />
    <line x1="56" y1="196" x2="544" y2="196" stroke="{t["divider"]}" stroke-width="1" />

    <text x="48" y="89.5" text-anchor="end" class="mono" font-size="9.5" fill="{t["muted"]}">{y_max}</text>
    <text x="48" y="144.5" text-anchor="end" class="mono" font-size="9.5" fill="{t["muted"]}">{y_mid}</text>
    <text x="48" y="199" text-anchor="end" class="mono" font-size="9.5" fill="{t["muted"]}">0</text>

{chr(10).join(bar_parts)}
  </g>

  <!-- Vertical separator -->
  <rect x="560" y="62" width="1" height="154" fill="{t["divider"]}" />

  <!-- Right panel: 2x2 KPI tiles -->
  <g>
    <text x="576" y="68" class="mono" font-size="9.5" font-weight="600" fill="{t["muted"]}" letter-spacing="0.9">SUMMARY</text>
{chr(10).join(tile_parts)}
  </g>
</svg>
"""


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Fetching GitHub GraphQL contributions for {USERNAME}...")
    collection = fetch_github_data(USERNAME)
    stats = prepare_analytics(collection)

    for theme_name in ("dark", "light"):
        svg = render_analytics_svg(stats, theme_name)
        out_path = ASSETS_DIR / f"analytics-{theme_name}.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"Wrote {out_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
