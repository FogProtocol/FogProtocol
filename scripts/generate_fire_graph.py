#!/usr/bin/env python3
"""Generate animated golden-yellow contribution fire graph and streak card SVGs.

Queries GitHub's GraphQL API (contributionsCollection) for the given user and
renders light/dark animated SVGs where contribution intensity levels 1..4 share
a classic golden-yellow flame color and scale distinctly by flame size.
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
    createdAt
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

# Size differentiation across GitHub's 4 active intensity levels (1 = low .. 4 = max)
FLAME_SIZES = {
    1: {"height": 6.8, "width": 2.6, "aura": 6.2, "sparks": 0, "dur": 1.45},
    2: {"height": 11.8, "width": 3.8, "aura": 8.4, "sparks": 0, "dur": 1.25},
    3: {"height": 17.4, "width": 5.0, "aura": 10.8, "sparks": 1, "dur": 1.05},
    4: {"height": 23.2, "width": 6.4, "aura": 13.6, "sparks": 2, "dur": 0.88},
}

THEMES = {
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "text": "#1f2328",
        "muted": "#656d76",
        "accent": "#d97706",
        "cell_empty": "#ebedf0",
        "cell_stroke": "#d8dee4",
        "cell_base": "#d97706",
        "cell_pulse": "#f59e0b",
        "flame_bot": "#f59e0b",
        "flame_mid": "#fbbf24",
        "flame_top": "#fde047",
        "flame_core": "#fef9c3",
    },
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "text": "#f0f6fc",
        "muted": "#8b949e",
        "accent": "#fbbf24",
        "cell_empty": "#161b22",
        "cell_stroke": "#21262d",
        "cell_base": "#b45309",
        "cell_pulse": "#f59e0b",
        "flame_bot": "#f59e0b",
        "flame_mid": "#fbbf24",
        "flame_top": "#fde047",
        "flame_core": "#fef9c3",
    },
}

MONTH_NAMES = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def _fmt_short_date(iso_date: str) -> str:
    d = dt.date.fromisoformat(iso_date)
    return f"{MONTH_NAMES[d.month]} {d.day}"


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
    """Generate a deterministic 53-week demo calendar showcasing all 4 flame sizes."""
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
            days_ago = (today - cur).days
            if days_ago <= 6:
                level_idx = 4 if days_ago % 2 == 0 else 3
                count = 4 + (6 - days_ago)
            elif w >= 44 and (w + d) % 2 == 0:
                level_idx = ((w * 3 + d) % 4) + 1
                count = level_idx * 2
            elif (w * 7 + d) in (120, 178, 224, 240, 295):
                level_idx = ((w + d) % 4) + 1
                count = level_idx * 2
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


def compute_stats(weeks: list[dict]) -> dict:
    """Compute streak lengths, date ranges, peak day, and active streak dates."""
    all_days = [day for week in weeks for day in week["contributionDays"]]
    all_days.sort(key=lambda d: d["date"])

    longest = 0
    longest_start = ""
    longest_end = ""
    run = 0
    run_start = ""
    best_day = {"date": "", "contributionCount": 0}

    for day in all_days:
        cnt = day["contributionCount"]
        if cnt > best_day["contributionCount"]:
            best_day = day
        if cnt > 0:
            if run == 0:
                run_start = day["date"]
            run += 1
            if run >= longest:
                longest = run
                longest_start = run_start
                longest_end = day["date"]
        else:
            run = 0

    current = 0
    streak_dates: set[str] = set()
    cur_end = ""
    cur_start = ""
    idx = len(all_days) - 1
    if idx >= 0 and all_days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and all_days[idx]["contributionCount"] > 0:
        d = all_days[idx]["date"]
        if current == 0:
            cur_end = d
        cur_start = d
        current += 1
        streak_dates.add(d)
        idx -= 1

    first_date = all_days[0]["date"] if all_days else ""

    return {
        "current_streak": current,
        "current_range": f"{_fmt_short_date(cur_start)} - {_fmt_short_date(cur_end)}" if current else "No active streak",
        "longest_streak": longest,
        "longest_range": f"{_fmt_short_date(longest_start)} - {_fmt_short_date(longest_end)}" if longest else "-",
        "streak_dates": streak_dates,
        "window_range": f"{_fmt_short_date(first_date)} - Present" if first_date else "Last 12 months",
        "best_day": best_day,
    }


def _flame_paths(flame_w: float, flame_h: float, *, include_licks: bool) -> tuple[str, str, str]:
    """Return 3 animation keyframes for a golden-yellow flame silhouette."""
    if include_licks:
        d1 = (
            f"M 0 0 "
            f"C {-flame_w:.1f} {-flame_h * 0.18:.1f}, {-flame_w * 0.95:.1f} {-flame_h * 0.60:.1f}, {-flame_w * 0.25:.1f} {-flame_h * 0.78:.1f} "
            f"C {-flame_w * 0.14:.1f} {-flame_h * 0.92:.1f}, 0 {-flame_h:.1f}, 0 {-flame_h:.1f} "
            f"C {flame_w * 0.42:.1f} {-flame_h * 0.78:.1f}, {flame_w * 0.95:.1f} {-flame_h * 0.56:.1f}, {flame_w:.1f} {-flame_h * 0.18:.1f} "
            f"C {flame_w * 0.65:.1f} {-flame_h * 0.04:.1f}, 0 0, 0 0 Z"
        )
        d2 = (
            f"M 0 0 "
            f"C {-flame_w * 1.12:.1f} {-flame_h * 0.22:.1f}, {-flame_w * 0.70:.1f} {-flame_h * 0.65:.1f}, {-flame_w * 0.30:.1f} {-flame_h * 0.88:.1f} "
            f"C {-flame_w * 0.08:.1f} {-flame_h * 1.05:.1f}, -1.1 {-flame_h * 1.14:.1f}, -1.1 {-flame_h * 1.14:.1f} "
            f"C {flame_w * 0.40:.1f} {-flame_h * 0.84:.1f}, {flame_w * 1.04:.1f} {-flame_h * 0.54:.1f}, {flame_w * 0.95:.1f} {-flame_h * 0.18:.1f} "
            f"C {flame_w * 0.60:.1f} {-flame_h * 0.04:.1f}, 0 0, 0 0 Z"
        )
        d3 = (
            f"M 0 0 "
            f"C {-flame_w * 0.95:.1f} {-flame_h * 0.18:.1f}, {-flame_w * 0.85:.1f} {-flame_h * 0.58:.1f}, {-flame_w * 0.14:.1f} {-flame_h * 0.82:.1f} "
            f"C {flame_w * 0.10:.1f} {-flame_h * 0.98:.1f}, 1.2 {-flame_h * 1.10:.1f}, 1.2 {-flame_h * 1.10:.1f} "
            f"C {flame_w * 0.65:.1f} {-flame_h * 0.78:.1f}, {flame_w * 1.10:.1f} {-flame_h * 0.50:.1f}, {flame_w * 1.02:.1f} {-flame_h * 0.20:.1f} "
            f"C {flame_w * 0.65:.1f} {-flame_h * 0.04:.1f}, 0 0, 0 0 Z"
        )
    else:
        d1 = (
            f"M 0 0 C {-flame_w:.1f} {-flame_h * 0.28:.1f}, {-flame_w * 0.78:.1f} {-flame_h * 0.72:.1f}, 0 {-flame_h:.1f} "
            f"C {flame_w * 0.78:.1f} {-flame_h * 0.72:.1f}, {flame_w:.1f} {-flame_h * 0.28:.1f}, 0 0 Z"
        )
        d2 = (
            f"M 0 0 C {-flame_w * 1.10:.1f} {-flame_h * 0.30:.1f}, {-flame_w * 0.55:.1f} {-flame_h * 0.76:.1f}, -0.7 {-flame_h * 1.12:.1f} "
            f"C {flame_w * 0.68:.1f} {-flame_h * 0.72:.1f}, {flame_w * 0.95:.1f} {-flame_h * 0.26:.1f}, 0 0 Z"
        )
        d3 = (
            f"M 0 0 C {-flame_w * 0.95:.1f} {-flame_h * 0.26:.1f}, {-flame_w * 0.68:.1f} {-flame_h * 0.72:.1f}, 0.7 {-flame_h * 1.08:.1f} "
            f"C {flame_w * 0.55:.1f} {-flame_h * 0.76:.1f}, {flame_w * 1.10:.1f} {-flame_h * 0.30:.1f}, 0 0 Z"
        )
    return d1, d2, d3


def render_fire_svg(calendar: dict, theme_name: str, username: str) -> str:
    theme = THEMES[theme_name]
    weeks = calendar["weeks"]
    total = calendar["totalContributions"]
    stats = compute_stats(weeks)
    current_streak = stats["current_streak"]
    longest_streak = stats["longest_streak"]
    streak_dates = stats["streak_dates"]
    best = stats["best_day"]

    cell = 11
    x_step = 15
    y_step = 24  # Generous vertical headroom so Level 1..4 flames scale distinctly
    pad_left = 38
    pad_top = 60
    num_weeks = len(weeks)
    width = pad_left + num_weeks * x_step + 18
    height = pad_top + 7 * y_step + 40

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{username} animated golden contribution fire graph">',
        "<defs>",
        '  <linearGradient id="goldFlame" x1="0" y1="1" x2="0" y2="0">'
        f'<stop offset="0%" stop-color="{theme["flame_bot"]}"/>'
        f'<stop offset="48%" stop-color="{theme["flame_mid"]}"/>'
        f'<stop offset="100%" stop-color="{theme["flame_top"]}"/>'
        "</linearGradient>",
        '  <radialGradient id="goldGlow" cx="50%" cy="45%" r="55%">'
        '<stop offset="0%" stop-color="#fef08a" stop-opacity="0.88"/>'
        '<stop offset="50%" stop-color="#fbbf24" stop-opacity="0.40"/>'
        '<stop offset="100%" stop-color="#f59e0b" stop-opacity="0"/>'
        "</radialGradient>",
        "</defs>",
        "<style>",
        f'  .label {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 10px; fill: {theme["muted"]}; }}',
        f'  .title {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 13px; font-weight: 700; fill: {theme["text"]}; }}',
        f'  .streak {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 12px; font-weight: 700; fill: {theme["accent"]}; }}',
        "</style>",
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="{theme["bg"]}" stroke="{theme["border"]}" />',
    ]

    # Header bar
    parts.append(
        '<g transform="translate(14, 10)">'
        '<path d="M8 0.5 C10.4 4.4 14 6.6 14 10.6 A6 6 0 1 1 2 10.6 C2 7.6 3.8 5.6 5.2 4 C5.5 5.8 6.5 6.8 7.3 7 C6.7 4.7 7 2.2 8 0.5 Z" fill="url(#goldFlame)">'
        '<animateTransform attributeName="transform" type="scale" values="1 1;1.07 0.93;0.95 1.09;1 1" dur="1.3s" repeatCount="indefinite"/>'
        "</path>"
        f'<path d="M8 5.5 C9.3 7.6 10.8 8.8 10.8 10.9 A2.8 2.8 0 1 1 5.2 10.9 C5.2 9 6.7 7.4 8 5.5 Z" fill="{theme["flame_core"]}"/>'
        "</g>"
    )
    best_note = (
        f"  ·  Peak: {best['contributionCount']} on {_fmt_short_date(best['date'])}"
        if best["contributionCount"] > 0
        else ""
    )
    parts.append(
        f'<text x="35" y="24" class="title">{total} contributions (last 12 months){best_note}</text>'
    )
    streak_text = (
        f"Current Streak: {current_streak}d (Burning)  |  Longest: {longest_streak}d"
        if current_streak > 0
        else f"Longest Streak: {longest_streak}d"
    )
    parts.append(
        f'<text x="{width - 16}" y="24" text-anchor="end" class="streak">{streak_text}</text>'
    )

    # Month labels
    last_month = None
    for w_idx, week in enumerate(weeks):
        first_day = week["contributionDays"][0]["date"]
        month = int(first_day.split("-")[1])
        if month != last_month and w_idx < num_weeks - 1:
            mx = pad_left + w_idx * x_step
            parts.append(f'<text x="{mx}" y="{pad_top - 16}" class="label">{MONTH_NAMES[month]}</text>')
            last_month = month

    # Day labels
    for row_idx, label in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        ly = pad_top + row_idx * y_step + 9
        parts.append(f'<text x="10" y="{ly}" class="label">{label}</text>')

    # Cells + single golden-yellow flame scaled by intensity level 1..4
    for w_idx, week in enumerate(weeks):
        for day in week["contributionDays"]:
            date_obj = dt.date.fromisoformat(day["date"])
            row_idx = (date_obj.weekday() + 1) % 7
            x = pad_left + w_idx * x_step
            y = pad_top + row_idx * y_step
            lvl = LEVEL_MAP.get(day["contributionLevel"], 0)
            cnt = day["contributionCount"]
            is_streak = day["date"] in streak_dates
            tooltip = f"{cnt} contribution{'s' if cnt != 1 else ''} on {day['date']}"

            if lvl == 0:
                parts.append(
                    f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{theme["cell_empty"]}" stroke="{theme["cell_stroke"]}" stroke-width="0.6">'
                    f"<title>{tooltip}</title></rect>"
                )
                continue

            spec = FLAME_SIZES[lvl]
            dur = spec["dur"]
            delay = round(((w_idx * 0.17 + row_idx * 0.11) % 1.2), 2)
            flame_h = spec["height"] + (1.5 if is_streak and lvl < 4 else 0.0)
            flame_w = spec["width"]
            aura_r = spec["aura"] + (1.5 if is_streak else 0.0)

            # Warm golden halo scaled to flame size
            cx = x + cell / 2
            cy = y + cell / 2 - flame_h * 0.25
            parts.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{aura_r:.1f}" fill="url(#goldGlow)">'
                f'<animate attributeName="opacity" values="0.45;0.95;0.55;0.45" dur="{dur:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                "</circle>"
            )

            # Base golden ember cell
            parts.append(
                f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{theme["cell_base"]}">'
                f'<animate attributeName="fill" values="{theme["cell_base"]};{theme["cell_pulse"]};{theme["cell_base"]}" dur="{dur + 0.35:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                f"<title>{tooltip}</title></rect>"
            )

            # Single golden-yellow flame scaled by intensity level
            bx = x + cell / 2
            by = y + cell - 0.5
            d1, d2, d3 = _flame_paths(flame_w, flame_h, include_licks=(lvl >= 3))

            parts.append(
                f'<g transform="translate({bx:.1f} {by:.1f})">'
                f"<title>{tooltip}</title>"
                f'<path d="{d1}" fill="url(#goldFlame)">'
                f'<animate attributeName="d" values="{d1};{d2};{d3};{d1}" dur="{dur:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                "</path>"
            )

            # Bright golden-white inner core (scales proportionally with flame size)
            ih = flame_h * 0.56
            iw = flame_w * 0.52
            id1, id2, id3 = _flame_paths(iw, ih, include_licks=False)
            parts.append(
                f'<path d="{id1}" fill="{theme["flame_core"]}" opacity="0.92">'
                f'<animate attributeName="d" values="{id1};{id2};{id3};{id1}" dur="{dur * 0.8:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                "</path>"
            )

            # Rising golden sparks for higher intensity flames (levels 3 & 4)
            if spec["sparks"] >= 1:
                parts.append(
                    f'<circle cx="-1.3" cy="{-flame_h * 0.65:.1f}" r="1.15" fill="{theme["flame_core"]}">'
                    f'<animate attributeName="cy" values="{-flame_h * 0.55:.1f};{-flame_h * 1.40:.1f}" dur="{dur * 1.2:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="0.95;0" dur="{dur * 1.2:.2f}s" begin="{delay}s" repeatCount="indefinite"/>'
                    "</circle>"
                )
            if spec["sparks"] >= 2:
                parts.append(
                    f'<circle cx="1.8" cy="{-flame_h * 0.45:.1f}" r="1.05" fill="{theme["flame_top"]}">'
                    f'<animate attributeName="cy" values="{-flame_h * 0.40:.1f};{-flame_h * 1.30:.1f}" dur="{dur * 1.05:.2f}s" begin="{(delay + 0.35) % 1.2:.2f}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="0.9;0" dur="{dur * 1.05:.2f}s" begin="{(delay + 0.35) % 1.2:.2f}s" repeatCount="indefinite"/>'
                    "</circle>"
                )

            parts.append("</g>")

    # Legend: empty cell + 4 golden-yellow flames growing in size (Less -> More)
    legend_y = height - 16
    lx = width - 134
    parts.append(f'<text x="{lx - 28}" y="{legend_y - 1}" class="label">Less</text>')
    parts.append(
        f'<rect x="{lx}" y="{legend_y - 10}" width="10" height="10" rx="2" fill="{theme["cell_empty"]}" stroke="{theme["cell_stroke"]}" stroke-width="0.5"/>'
    )
    for lvl in (1, 2, 3, 4):
        cx = lx + 7 + lvl * 15
        lh = 5.5 + lvl * 2.7
        lw = 2.0 + lvl * 0.75
        ld1, _, _ = _flame_paths(lw, lh, include_licks=(lvl >= 3))
        parts.append(
            f'<g transform="translate({cx:.1f} {legend_y})">'
            f'<path d="{ld1}" fill="url(#goldFlame)"/>'
            f'<path d="{_flame_paths(lw * 0.5, lh * 0.54, include_licks=False)[0]}" fill="{theme["flame_core"]}" opacity="0.9"/>'
            "</g>"
        )
    parts.append(f'<text x="{lx + 82}" y="{legend_y - 1}" class="label">More</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def render_streak_card_svg(calendar: dict, theme_name: str, username: str) -> str:
    """Render a 3-column GitHub streak card matching the golden-yellow flame palette."""
    is_dark = theme_name == "dark"
    bg = "#0d1117" if is_dark else "#ffffff"
    border = "#30363d" if is_dark else "#d0d7de"
    divider = "#30363d" if is_dark else "#e2e8f0"
    num_col = "#fbbf24" if is_dark else "#d97706"
    ring_col = "#f59e0b"
    ring_track = "#334155" if is_dark else "#e2e8f0"
    label_col = "#f0f6fc" if is_dark else "#1f2328"
    sub_col = "#8b949e" if is_dark else "#656d76"

    total = calendar["totalContributions"]
    stats = compute_stats(calendar["weeks"])
    cur_streak = stats["current_streak"]
    cur_range = stats["current_range"]
    long_streak = stats["longest_streak"]
    long_range = stats["longest_range"]
    win_range = stats["window_range"]

    w, h = 495, 195
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{username} GitHub streak stats">
  <defs>
    <linearGradient id="ringFire" x1="0" y1="1" x2="0" y2="0">
      <stop offset="0%" stop-color="#f59e0b"/>
      <stop offset="55%" stop-color="#fbbf24"/>
      <stop offset="100%" stop-color="#fde047"/>
    </linearGradient>
  </defs>
  <style>
    .num {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 28px; font-weight: 700; fill: {num_col}; text-anchor: middle; }}
    .cnum {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 28px; font-weight: 700; fill: {label_col}; text-anchor: middle; }}
    .lbl {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 13.5px; font-weight: 600; fill: {label_col}; text-anchor: middle; }}
    .sub {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 11px; fill: {sub_col}; text-anchor: middle; }}
  </style>
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="8" fill="{bg}" stroke="{border}"/>
  <line x1="165" y1="32" x2="165" y2="163" stroke="{divider}" stroke-width="1"/>
  <line x1="330" y1="32" x2="330" y2="163" stroke="{divider}" stroke-width="1"/>

  <!-- Left: Total Contributions (Last 12 Months) -->
  <text x="82.5" y="88" class="num">{total}</text>
  <text x="82.5" y="122" class="lbl">Total Contributions</text>
  <text x="82.5" y="145" class="sub">{win_range}</text>

  <!-- Center: Current Streak with animated golden flame -->
  <circle cx="247.5" cy="74" r="38" fill="none" stroke="{ring_track}" stroke-width="4.5"/>
  <circle cx="247.5" cy="74" r="38" fill="none" stroke="{ring_col}" stroke-width="4.5" stroke-dasharray="205 240" stroke-linecap="round" transform="rotate(-70 247.5 74)">
    <animate attributeName="stroke-opacity" values="0.7;1;0.7" dur="1.6s" repeatCount="indefinite"/>
  </circle>
  <g transform="translate(239.5, 25)">
    <rect x="-2" y="-2" width="20" height="22" rx="10" fill="{bg}"/>
    <path d="M8 1 C10.4 4.4 13.5 6.4 13.5 10 A5.5 5.5 0 1 1 2.5 10 C2.5 7.2 4.2 5.4 5.4 3.9 C5.7 5.5 6.6 6.4 7.3 6.6 C6.8 4.5 7.1 2.4 8 1 Z" fill="url(#ringFire)">
      <animateTransform attributeName="transform" type="scale" values="1 1;1.07 0.93;0.95 1.08;1 1" dur="1.3s" repeatCount="indefinite"/>
    </path>
    <path d="M8 5.5 C9.2 7.3 10.4 8.3 10.4 10.2 A2.4 2.4 0 1 1 5.6 10.2 C5.6 8.5 6.8 7.1 8 5.5 Z" fill="#fef9c3"/>
  </g>
  <text x="247.5" y="84" class="cnum">{cur_streak}</text>
  <text x="247.5" y="138" class="lbl" fill="{ring_col}">Current Streak</text>
  <text x="247.5" y="160" class="sub">{cur_range}</text>

  <!-- Right: Longest Streak -->
  <text x="412.5" y="88" class="num">{long_streak}</text>
  <text x="412.5" y="122" class="lbl">Longest Streak</text>
  <text x="412.5" y="145" class="sub">{long_range}</text>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate animated golden fire contribution and streak SVGs")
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
        render_fire_svg(calendar, "light", args.user), encoding="utf-8"
    )
    (out_dir / "fire-graph-dark.svg").write_text(
        render_fire_svg(calendar, "dark", args.user), encoding="utf-8"
    )
    (out_dir / "streak-card.svg").write_text(
        render_streak_card_svg(calendar, "light", args.user), encoding="utf-8"
    )
    (out_dir / "streak-card-dark.svg").write_text(
        render_streak_card_svg(calendar, "dark", args.user), encoding="utf-8"
    )
    print(f"Generated golden fire-graph and streak-card SVGs in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
