#!/usr/bin/env python3
"""Generate an optical-feed style contribution matrix SVG.

Fetches the public GitHub contribution calendar for a user and renders it
as a dark, terminal-style panel: a 52-week grid over dithered eye artwork,
with a scan line, intensity legend, and live-sync footer.

Standard library only. Run by .github/workflows/contribution-matrix.yml
once a day; can also be run locally:

    python3 generate_contribution_matrix.py --user mkaif232646 \
        --output assets/contribution-matrix.svg
"""

import argparse
import json
import re
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

BG = "#090B0F"
PANEL = "#10141D"
INK = "#F2F3EE"
MUTED = "#9AA5B5"
DIM = "#7E8898"
LINE = "#343B48"
BLUE = "#72A4E0"
CYAN = "#6EE7D8"
MONO = "ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace"

# Contribution intensity colours, level 0 (none) to 4 (most).
LEVEL_FILL = ["#131A26", "#1D3A5F", "#2F5F9E", "#72A4E0", "#EAF3FF"]
LEVEL_OPACITY = [0.72, 0.92, 0.95, 0.98, 1.0]

W, H = 1200, 360
CELL, GAP = 15, 4
STEP = CELL + GAP
GRID_X, GRID_Y = 104, 122


def fetch_calendar(user: str) -> dict[date, int]:
    """Return {date: level} from the public contributions page."""
    url = f"https://github.com/users/{user}/contributions"
    request = urllib.request.Request(
        url, headers={"User-Agent": "contribution-matrix-generator"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", "replace")

    calendar: dict[date, int] = {}
    for tag in re.findall(r"<td[^>]*>", html):
        date_match = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        level_match = re.search(r'data-level="(\d)"', tag)
        if date_match and level_match:
            day = date.fromisoformat(date_match.group(1))
            calendar[day] = int(level_match.group(1))
    if len(calendar) < 300:
        raise RuntimeError(f"only parsed {len(calendar)} days from {url}")
    return calendar


def seed_calendar(path: Path) -> dict[date, int]:
    """Build a calendar from a {iso-date: level} JSON file (for testing)."""
    raw = json.loads(path.read_text())
    levels = {date.fromisoformat(k): int(v) for k, v in raw.items()}
    end = max(levels) if levels else date.today()
    # Align to the Sunday on/before (end - 52 weeks), like GitHub does.
    start = end - timedelta(weeks=52)
    start -= timedelta(days=(start.weekday() + 1) % 7)
    calendar = {}
    day = start
    while day <= end + timedelta(days=6 - ((end.weekday() + 1) % 7)):
        calendar[day] = levels.get(day, 0)
        day += timedelta(days=1)
    return calendar


def frame(w: int, h: int) -> str:
    return f"""
  <rect x="1" y="1" width="{w-2}" height="{h-2}" fill="none" stroke="{LINE}" stroke-width="1.5" stroke-dasharray="10 6"/>
  <path d="M 1 16 L 1 1 L 16 1 M {w-16} 1 L {w-1} 1 L {w-1} 16 M 1 {h-16} L 1 {h-1} L 16 {h-1} M {w-16} {h-1} L {w-1} {h-1} L {w-1} {h-16}" fill="none" stroke="{INK}" stroke-width="2.2"/>"""


def barcode(x: int, y: int, h: int = 20) -> str:
    out, cx = [], x
    for wd in [3, 1, 5, 2, 3, 1, 2, 4, 1, 3]:
        out.append(
            f'<rect x="{cx}" y="{y}" width="{wd}" height="{h}" fill="{INK}" opacity="0.65"/>'
        )
        cx += wd + 4
    return "".join(out)


def eye(cx: int, cy: int, flip: bool = False) -> str:
    """One dithered eye: almond outline, iris, pupil, brow arc."""
    w, h = 440, 196
    x0, x1 = cx - w // 2, cx + w // 2
    pupil_dx = -26 if flip else 26
    return f"""
  <g>
    <path d="M {x0} {cy} Q {cx} {cy-h} {x1} {cy} Q {cx} {cy+h} {x0} {cy} Z"
          fill="#0D1521" fill-opacity="0.88" stroke="{INK}" stroke-opacity="0.34" stroke-width="2"/>
    <path d="M {x0} {cy} Q {cx} {cy-h} {x1} {cy} Q {cx} {cy+h} {x0} {cy} Z" fill="url(#dither)"/>
    <path d="M {x0+18} {cy-h//2-34} Q {cx} {cy-h-58} {x1-18} {cy-h//2-34}"
          fill="none" stroke="{INK}" stroke-opacity="0.28" stroke-width="7" stroke-linecap="round"/>
    <circle cx="{cx+pupil_dx}" cy="{cy}" r="62" fill="#0A1019" stroke="{BLUE}" stroke-opacity="0.75" stroke-width="3"/>
    <circle cx="{cx+pupil_dx}" cy="{cy}" r="62" fill="url(#dither)"/>
    <circle cx="{cx+pupil_dx}" cy="{cy}" r="27" fill="#04070B" stroke="{CYAN}" stroke-opacity="0.8" stroke-width="2"/>
    <circle cx="{cx+pupil_dx+13}" cy="{cy-14}" r="6" fill="{INK}" fill-opacity="0.9"/>
    <path d="M {x0+30} {cy+52} Q {cx} {cy+h-18} {x1-30} {cy+52}"
          fill="none" stroke="{BLUE}" stroke-opacity="0.22" stroke-width="2"/>
  </g>"""


def render(user: str, calendar: dict[date, int]) -> str:
    days = sorted(calendar)
    first = days[0]
    # GitHub calendars start on a Sunday; column = whole weeks from there.
    first -= timedelta(days=(first.weekday() + 1) % 7)
    total_active = sum(1 for level in calendar.values() if level > 0)
    latest_active = max((d for d, lv in calendar.items() if lv > 0), default=None)

    cells = []
    month_labels = []
    seen_months = set()
    for day in days:
        col = (day - first).days // 7
        row = (day.weekday() + 1) % 7  # Sunday = 0
        x = GRID_X + col * STEP
        y = GRID_Y + row * STEP
        level = max(0, min(4, calendar[day]))
        stroke = ' stroke="#FFFFFF" stroke-width="1.6"' if day == latest_active else ""
        pulse = ""
        if day == latest_active:
            pulse = (
                '<animate attributeName="opacity" values="1;0.45;1" '
                'dur="2.2s" repeatCount="indefinite"/>'
            )
        cells.append(
            f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" '
            f'fill="{LEVEL_FILL[level]}" fill-opacity="{LEVEL_OPACITY[level]}"{stroke}>'
            f"<title>{day.isoformat()} — level {level}</title>{pulse}</rect>"
        )
        if day.day <= 7 and (day.year, day.month) not in seen_months and col < 51:
            seen_months.add((day.year, day.month))
            month_labels.append(
                f'<text x="{x}" y="{GRID_Y-12}" font-family="{MONO}" font-size="10.5" '
                f'letter-spacing="1" fill="{DIM}">{day.strftime("%b").upper()}</text>'
            )

    grid_w = 53 * STEP - GAP
    legend = "".join(
        f'<rect x="{196 + i*22}" y="306" width="14" height="14" fill="{LEVEL_FILL[i+1]}"/>'
        for i in range(4)
    )
    weekday_labels = "".join(
        f'<text x="{GRID_X-14}" y="{GRID_Y + row*STEP + 12}" text-anchor="end" '
        f'font-family="{MONO}" font-size="10" fill="{DIM}">{label}</text>'
        for row, label in [(1, "MON"), (3, "WED"), (5, "FRI")]
    )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{user} GitHub contribution matrix, last 52 weeks">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#0B1019"/>
      <stop offset="0.55" stop-color="{BG}"/>
      <stop offset="1" stop-color="#0A141F"/>
    </linearGradient>
    <pattern id="dither" width="9" height="9" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1.35" fill="{INK}" fill-opacity="0.20"/>
      <circle cx="6.5" cy="6.5" r="1" fill="{BLUE}" fill-opacity="0.24"/>
    </pattern>
    <pattern id="scanlines" width="4" height="4" patternUnits="userSpaceOnUse">
      <rect width="4" height="1" fill="#FFFFFF" fill-opacity="0.025"/>
    </pattern>
  </defs>
  <rect width="{W}" height="{H}" fill="url(#bg)"/>
  {eye(348, 186)}
  {eye(852, 186, flip=True)}
  <rect width="{W}" height="{H}" fill="url(#scanlines)"/>
  {frame(W, H)}

  <rect x="24" y="22" width="{W-48}" height="34" fill="{PANEL}" fill-opacity="0.92"/>
  <circle cx="44" cy="39" r="4" fill="{INK}"/><circle cx="60" cy="39" r="4" fill="{BLUE}"/><circle cx="76" cy="39" r="4" fill="#4B5565"/>
  <text x="96" y="44" font-family="{MONO}" font-size="13" letter-spacing="2.2" fill="{MUTED}">CONTRIBUTION MATRIX // 52 WKS — OPTICAL FEED</text>
  <circle cx="1046" cy="39" r="4.5" fill="{CYAN}">
    <animate attributeName="opacity" values="1;0.25;1" dur="1.6s" repeatCount="indefinite"/>
  </circle>
  <text x="1062" y="44" font-family="{MONO}" font-size="12" letter-spacing="1.8" fill="{CYAN}">SCAN // LIVE</text>

  {''.join(month_labels)}
  {weekday_labels}
  {''.join(cells)}
  <rect y="{GRID_Y-6}" width="2.5" height="{7*STEP+8}" fill="{CYAN}" opacity="0.55">
    <animate attributeName="x" values="{GRID_X-8};{GRID_X+grid_w+6};{GRID_X-8}" dur="11s" repeatCount="indefinite"/>
  </rect>

  <text x="44" y="318" font-family="{MONO}" font-size="11.5" letter-spacing="1.8" fill="{MUTED}">INTENSITY:</text>
  {legend}
  <text x="318" y="318" font-family="{MONO}" font-size="11.5" letter-spacing="1.6" fill="{BLUE}">TARGET: @{user.upper()} // LIVE SYNC</text>
  <text x="812" y="318" font-family="{MONO}" font-size="11.5" letter-spacing="1.6" fill="{DIM}">ACTIVE DAYS: {total_active}</text>
  {barcode(1078, 300, 22)}
</svg>
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", default="mkaif232646")
    parser.add_argument("--output", default="assets/contribution-matrix.svg")
    parser.add_argument("--seed-json", help="JSON {date: level} file instead of fetching")
    args = parser.parse_args()

    try:
        calendar = (
            seed_calendar(Path(args.seed_json))
            if args.seed_json
            else fetch_calendar(args.user)
        )
    except Exception as exc:  # keep the previous SVG if the fetch fails
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(args.user, calendar))
    active = sum(1 for lv in calendar.values() if lv > 0)
    print(f"wrote {output} ({len(calendar)} days, {active} active)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
