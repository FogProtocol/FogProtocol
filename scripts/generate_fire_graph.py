#!/usr/bin/env python3
"""Generate an animated burning-fire GitHub contribution graph SVG.

Queries GitHub's GraphQL API (contributionsCollection) for the given user and
renders both light and dark animated SVGs where contribution intensity levels
0..4 map to shades of fire (ash -> ember -> orange -> gold -> white-hot) with
flickering flame tongues and rising ember particles.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

GRAPHQL_URL = "https://api.github.com/graphql"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

THEMES = {
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "text": "#1f2328",
        "muted": "#656d76",
        "accent": "#ea580c",
        "cell_empty": "#ebedf0",
        "cell_stroke": "#e2e8f0",
        "levels": {
            1: ("#9a3412", "#c2410c", "#fb923c"),
            2: ("#c2410c", "#ea580c", "#fdba74"),
            3: ("#ea580c", "#f59e0b", "#fde047"),
            4: ("#f97316", "#facc15", "#fef9c3"),
        },
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "text": "#f0f6fc",
        "muted": "#8b949e",
        "accent": "#fb923c",
        "cell_empty": "#161b22",
        "cell_stroke": "#21262d",
        "levels": {
            1: ("#7f1d1d", "#b91c1c", "#f97316"),
            2: ("#9a3412", "#ea580c", "#fb923c"),
            3: ("#ea580c", "#f59e0b", "#fde047"),
            4: ("#f97316", "#facc15", "#fef9c3"),
        },
    },
}

MONTH_NAMES = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def fetch_calendar(username: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "fire-contribution-graph",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def build_demo_calendar() -> dict:
    """Generate a deterministic 53-week demo calendar for local preview."""
    today = dt.date.today()
    start = today - dt.timedelta(days=52 * 7 + today.weekday() + 1)
    weeks = []
    total = 0
    cur = start
    for w in range(53):
        days = []
        for d in range(7):
            if cur > today:
                break
            # Create a realistic cluster + an active 7-day burning streak at the end
            days_ago = (today - cur).days
            if days_ago <= 6:
                level_idx = 4 if days_ago % 2 == 0 else 3
                count = 4 + (6 - days_ago)
            elif w >= 42 and (w + d) % 2 == 0:
                level_idx = ((w * 3 + d) % 4) + 1
                count = level_idx * 2
            elif (w * 7 + d) in (120, 178, 224, 240, 295):
                level_idx = 2
                count = 3
            else:
                level_idx = 0
                count = 0
            level_name = next(k for k, v in LEVEL_MAP.items() if v == level_idx)
            total += count
            days.append(
                {
                    "date": cur.isoformat(),
                    "contributionCount": count,
                    "contributionLevel": level_name,
                }
            )
            cur += dt.timedelta(days=1)
        if days:
            weeks.append({"contributionDays": days})
    return {"totalContributions": total, "weeks": weeks}


def compute_streaks(weeks: list[dict]) -> tuple[int, int, set[str]]:
    """Return (current_streak, longest_streak, active_streak_dates)."""
    all_days = [day for week in weeks for day in week["contributionDays"]]
    all_days.sort(key=lambda d: d["date"])

    longest = 0
    run = 0
    for day in all_days:
        if day["contributionCount"] > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0

    # Current streak allows today to still be 0 if yesterday was active
    current = 0
    streak_dates: set[str] = set()
    idx = len(all_days) - 1
    if idx >= 0 and all_days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and all_days[idx]["contributionCount"] > 0:
        current += 1
        streak_dates.add(all_days[idx]["date"])
        idx -= 1

    return current, longest, streak_dates


def render_svg(calendar: dict, theme_name: str, username: str) -> str:
    theme = THEMES[theme_name]
    weeks = calendar["weeks"]
    total = calendar["totalContributions"]
    current_streak, longest_streak, streak_dates = compute_streaks(weeks)

    cell = 11
    gap = 3
    step = cell + gap
    pad_left = 36
    pad_top = 46
    num_weeks = len(weeks)
    width = pad_left + num_weeks * step + 18
    height = pad_top + 7 * step + 34

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{username} animated contribution fire graph">',
        "<defs>",
        '  <linearGradient id="fireGrad1" x1="0" y1="1" x2="0" y2="0">'
        f'<stop offset="0%" stop-color="{theme["levels"][1][0]}"/>'
        f'<stop offset="65%" stop-color="{theme["levels"][1][1]}"/>'
        f'<stop offset="100%" stop-color="{theme["levels"][1][2]}"/>'
        "</linearGradient>",
        '  <linearGradient id="fireGrad2" x1="0" y1="1" x2="0" y2="0">'
        f'<stop offset="0%" stop-color="{theme["levels"][2][0]}"/>'
        f'<stop offset="55%" stop-color="{theme["levels"][2][1]}"/>'
        f'<stop offset="100%" stop-color="{theme["levels"][2][2]}"/>'
        "</linearGradient>",
        '  <linearGradient id="fireGrad3" x1="0" y1="1" x2="0" y2="0">'
        f'<stop offset="0%" stop-color="{theme["levels"][3][0]}"/>'
        f'<stop offset="50%" stop-color="{theme["levels"][3][1]}"/>'
        f'<stop offset="100%" stop-color="{theme["levels"][3][2]}"/>'
        "</linearGradient>",
        '  <linearGradient id="fireGrad4" x1="0" y1="1" x2="0" y2="0">'
        f'<stop offset="0%" stop-color="{theme["levels"][4][0]}"/>'
        f'<stop offset="45%" stop-color="{theme["levels"][4][1]}"/>'
        f'<stop offset="100%" stop-color="{theme["levels"][4][2]}"/>'
        "</linearGradient>",
        '  <radialGradient id="streakGlow" cx="50%" cy="60%" r="60%">'
        '<stop offset="0%" stop-color="#fef08a" stop-opacity="0.75"/>'
        '<stop offset="55%" stop-color="#f97316" stop-opacity="0.32"/>'
        '<stop offset="100%" stop-color="#f97316" stop-opacity="0"/>'
        "</radialGradient>",
        "</defs>",
        "<style>",
        f'  .label {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 10px; fill: {theme["muted"]}; }}',
        f'  .title {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 12.5px; font-weight: 700; fill: {theme["text"]}; }}',
        f'  .streak {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 11.5px; font-weight: 700; fill: {theme["accent"]}; }}',
        "</style>",
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="{theme["bg"]}" stroke="{theme["border"]}" />',
    ]

    # Header bar: animated mini-flame + title + streak summary
    parts.append(
        '<g transform="translate(14, 10)">'
        '<path d="M7 1 C8.8 4.2 12 6.1 12 9.5 A5 5 0 1 1 2 9.5 C2 7 3.6 5.2 4.7 3.8 C4.9 5.3 5.8 6.1 6.5 6.3 C6 4.4 6.2 2.4 7 1 Z" fill="url(#fireGrad3)">'
        '<animateTransform attributeName="transform" type="scale" values="1 1;1.06 0.94;0.96 1.08;1 1" dur="1.4s" repeatCount="indefinite"/>'
        "</path>"
        '<path d="M7 5.2 C8.1 7 9.4 8 9.4 9.7 A2.4 2.4 0 1 1 4.6 9.7 C4.6 8.1 5.9 6.8 7 5.2 Z" fill="#fef9c3"/>'
        "</g>"
    )
    parts.append(
        f'<text x="32" y="23" class="title">{total} contributions</text>'
    )
    streak_text = (
        f"Current Streak: {current_streak}d (Burning)  |  Longest: {longest_streak}d"
        if current_streak > 0
        else f"Longest Streak: {longest_streak}d"
    )
    parts.append(
        f'<text x="{width - 16}" y="23" text-anchor="end" class="streak">{streak_text}</text>'
    )

    # Month labels
    last_month = None
    for w_idx, week in enumerate(weeks):
        first_day = week["contributionDays"][0]["date"]
        month = int(first_day.split("-")[1])
        if month != last_month and w_idx < num_weeks - 1:
            mx = pad_left + w_idx * step
            parts.append(f'<text x="{mx}" y="{pad_top - 8}" class="label">{MONTH_NAMES[month]}</text>')
            last_month = month

    # Day labels
    for row_idx, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        ly = pad_top + row_idx * step + 9
        parts.append(f'<text x="10" y="{ly}" class="label">{label}</text>')

    # Cells + burning flames
    for w_idx, week in enumerate(weeks):
        for day in week["contributionDays"]:
            date_obj = dt.date.fromisoformat(day["date"])
            # GitHub rows: Sunday = 0 .. Saturday = 6
            row_idx = (date_obj.weekday() + 1) % 7
            x = pad_left + w_idx * step
            y = pad_top + row_idx * step
            lvl = LEVEL_MAP.get(day["contributionLevel"], 0)
            is_streak = day["date"] in streak_dates

            if lvl == 0:
                parts.append(
                    f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{theme["cell_empty"]}" stroke="{theme["cell_stroke"]}" stroke-width="0.6"/>'
                )
                continue

            base_col, mid_col, tip_col = theme["levels"][lvl]
            dur = max(0.85, 1.55 - lvl * 0.14)
            delay = round(((w_idx * 0.17 + row_idx * 0.11) % 1.3), 2)

            # Warm aura behind active streak or intense cells
            if is_streak or lvl >= 3:
                cx = x + cell / 2
                cy = y + cell / 2
                parts.append(
                    f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{8.5 if is_streak else 6.8}" fill="url(#streakGlow)">'
                    f'<animate attributeName="opacity" values="0.45;0.95;0.55;0.45" dur="{dur:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                    "</circle>"
                )

            # Base ember square with subtle heat pulse
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{base_col}">'
                f'<animate attributeName="fill" values="{base_col};{mid_col};{base_col}" dur="{dur + 0.4:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                "</rect>"
            )

            # Outer animated flame tongue anchored at bottom-center of cell
            bx = x + cell / 2
            by = y + cell - 0.5
            flame_h = 6.5 + lvl * 1.45 + (1.4 if is_streak else 0.0)
            flame_w = 3.8 + lvl * 0.35
            d1 = (
                f"M 0 0 C {-flame_w:.1f} {-flame_h * 0.25:.1f}, {-flame_w * 0.8:.1f} {-flame_h * 0.72:.1f}, 0 {-flame_h:.1f} "
                f"C {flame_w * 0.8:.1f} {-flame_h * 0.72:.1f}, {flame_w:.1f} {-flame_h * 0.25:.1f}, 0 0 Z"
            )
            d2 = (
                f"M 0 0 C {-flame_w * 1.15:.1f} {-flame_h * 0.3:.1f}, {-flame_w * 0.45:.1f} {-flame_h * 0.75:.1f}, -0.8 {-flame_h * 1.14:.1f} "
                f"C {flame_w * 0.65:.1f} {-flame_h * 0.72:.1f}, {flame_w * 0.95:.1f} {-flame_h * 0.25:.1f}, 0 0 Z"
            )
            d3 = (
                f"M 0 0 C {-flame_w * 0.95:.1f} {-flame_h * 0.28:.1f}, {-flame_w * 0.6:.1f} {-flame_h * 0.72:.1f}, 0.8 {-flame_h * 1.08:.1f} "
                f"C {flame_w * 0.55:.1f} {-flame_h * 0.68:.1f}, {flame_w * 1.1:.1f} {-flame_h * 0.28:.1f}, 0 0 Z"
            )

            parts.append(
                f'<g transform="translate({bx:.1f} {by:.1f})">'
                f'<path d="{d1}" fill="url(#fireGrad{lvl})">'
                f'<animate attributeName="d" values="{d1};{d2};{d3};{d1}" dur="{dur:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                "</path>"
            )

            # Bright inner flame core for levels >= 2
            if lvl >= 2:
                ih = flame_h * 0.58
                iw = flame_w * 0.52
                id1 = f"M 0 -0.5 C {-iw:.1f} {-ih * 0.3:.1f}, {-iw * 0.6:.1f} {-ih * 0.75:.1f}, 0 {-ih:.1f} C {iw * 0.6:.1f} {-ih * 0.75:.1f}, {iw:.1f} {-ih * 0.3:.1f}, 0 -0.5 Z"
                id2 = f"M 0 -0.5 C {-iw * 1.1:.1f} {-ih * 0.3:.1f}, {-iw * 0.4:.1f} {-ih * 0.75:.1f}, 0.5 {-ih * 1.12:.1f} C {iw * 0.5:.1f} {-ih * 0.7:.1f}, {iw * 0.95:.1f} {-ih * 0.3:.1f}, 0 -0.5 Z"
                parts.append(
                    f'<path d="{id1}" fill="{tip_col}" opacity="0.92">'
                    f'<animate attributeName="d" values="{id1};{id2};{id1}" dur="{dur * 0.8:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                    "</path>"
                )

            # Rising ember spark for high intensity or active streak
            if lvl >= 3 or is_streak:
                parts.append(
                    f'<circle cx="0" cy="{-flame_h * 0.6:.1f}" r="1.15" fill="#fef08a">'
                    f'<animate attributeName="cy" values="{-flame_h * 0.5:.1f};{-flame_h * 1.55:.1f}" dur="{dur * 1.25:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="0.95;0" dur="{dur * 1.25:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                    "</circle>"
                )

            parts.append("</g>")

    # Legend (Less [ash -> white-hot] More)
    legend_y = height - 20
    lx = width - 134
    parts.append(f'<text x="{lx - 28}" y="{legend_y + 9}" class="label">Less</text>')
    legend_colors = [
        theme["cell_empty"],
        theme["levels"][1][1],
        theme["levels"][2][1],
        theme["levels"][3][1],
        theme["levels"][4][2],
    ]
    for idx, col in enumerate(legend_colors):
        cx = lx + idx * 14
        parts.append(
            f'<rect x="{cx}" y="{legend_y}" width="10" height="10" rx="2" fill="{col}" stroke="{theme["cell_stroke"]}" stroke-width="0.5"/>'
        )
    parts.append(f'<text x="{lx + 74}" y="{legend_y + 9}" class="label">More</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate animated fire contribution SVG")
    parser.add_argument("--user", default="FogProtocol", help="GitHub username")
    parser.add_argument("--out-dir", default="dist", help="Output directory")
    parser.add_argument("--demo", action="store_true", help="Use demo calendar data instead of GitHub API")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    token = os.environ.get("GITHUB_TOKEN", "")
    if args.demo or not token:
        if not args.demo:
            print("GITHUB_TOKEN not set; generating demo fire graph.")
        calendar = build_demo_calendar()
    else:
        try:
            calendar = fetch_calendar(args.user, token)
        except urllib.error.URLError as exc:
            raise SystemExit(f"Failed to fetch GitHub contributions: {exc}") from exc

    (out_dir / "fire-graph.svg").write_text(
        render_svg(calendar, "light", args.user), encoding="utf-8"
    )
    (out_dir / "fire-graph-dark.svg").write_text(
        render_svg(calendar, "dark", args.user), encoding="utf-8"
    )
    print(f"Generated fire-graph.svg and fire-graph-dark.svg in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
