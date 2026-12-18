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
MUTED = "#C3CCD8"
DIM = "#7E8898"
LINE = "#343B48"
BLUE = "#72A4E0"
CYAN = "#6EE7D8"
MONO = "ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace"

# Contribution intensity colours, level 0 (none) to 4 (most).
LEVEL_FILL = ["#334155", "#274B73", "#3D6EA8", "#7FB0E6", "#F2F7FF"]
LEVEL_OPACITY = [0.34, 0.88, 0.92, 0.97, 1.0]

W, H = 1200, 330
CELL, GAP = 16, 4
STEP = CELL + GAP
GRID_X, GRID_Y = 72, 88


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



def barcode(x: int, y: int, h: int = 20) -> str:
    out, cx = [], x
    for wd in [3, 1, 5, 2, 3, 1, 2, 4, 1, 3]:
        out.append(
            f'<rect x="{cx}" y="{y}" width="{wd}" height="{h}" fill="{INK}" opacity="0.65"/>'
        )
        cx += wd + 4
    return "".join(out)



def shade(luminance: float) -> str:
    """Duotone shade for an empty cell, from the artwork brightness under it."""
    t = min(1.0, (luminance * 1.9) ** 0.85)
    stops = [(14, 20, 29), (70, 88, 110), (199, 213, 228)]
    if t < 0.55:
        a, b, u = stops[0], stops[1], t / 0.55
    else:
        a, b, u = stops[1], stops[2], (t - 0.55) / 0.45
    rgb = tuple(int(a[i] + (b[i] - a[i]) * u) for i in range(3))
    return "#%02x%02x%02x" % rgb


def render(user: str, calendar: dict[date, int], eyes_b64: str,
           luminance: list[float]) -> str:
    days = sorted(calendar)
    first = days[0]
    # GitHub calendars start on a Sunday; column = whole weeks from there.
    first -= timedelta(days=(first.weekday() + 1) % 7)
    latest_active = max((d for d, lv in calendar.items() if lv > 0), default=None)

    cells = []
    for day in days:
        col = (day - first).days // 7
        row = (day.weekday() + 1) % 7  # Sunday = 0
        x = GRID_X + col * STEP
        y = GRID_Y + row * STEP
        level = max(0, min(4, calendar[day]))
        stroke = (
            ' stroke="#FFFFFF" stroke-width="1.6"'
            if day == latest_active
            else ' stroke="#B4C8E1" stroke-opacity="0.5" stroke-width="0.7"'
        )
        pulse = ""
        if day == latest_active:
            pulse = (
                '<animate attributeName="opacity" values="1;0.45;1" '
                'dur="2.2s" repeatCount="indefinite"/>'
            )
        if level == 0 and col < 53:
            fill, opacity = shade(luminance[row * 53 + col]), 0.92
        else:
            fill, opacity = LEVEL_FILL[level], LEVEL_OPACITY[level]
        cells.append(
            f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" '
            f'fill="{fill}" fill-opacity="{opacity}"{stroke}>'
            f"<title>{day.isoformat()} — level {level}</title>{pulse}</rect>"
        )
    grid_w = 53 * STEP - GAP
    legend = "".join(
        f'<rect x="{196 + i*20}" y="282" width="13" height="13" '
        f'fill="{LEVEL_FILL[i+1]}" fill-opacity="{LEVEL_OPACITY[i+1]}"/>'
        for i in range(4)
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{user} GitHub contribution matrix, last 52 weeks">
  <defs>
    <linearGradient id="shade" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#04070C" stop-opacity="0.72"/>
      <stop offset="0.22" stop-color="#04070C" stop-opacity="0.08"/>
      <stop offset="0.78" stop-color="#04070C" stop-opacity="0.10"/>
      <stop offset="1" stop-color="#04070C" stop-opacity="0.78"/>
    </linearGradient>
    <linearGradient id="vignette" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#04070C" stop-opacity="0.66"/>
      <stop offset="0.14" stop-color="#04070C" stop-opacity="0"/>
      <stop offset="0.86" stop-color="#04070C" stop-opacity="0"/>
      <stop offset="1" stop-color="#04070C" stop-opacity="0.66"/>
    </linearGradient>
    <pattern id="dither" width="7" height="7" patternUnits="userSpaceOnUse">
      <circle cx="1.6" cy="1.6" r="1.05" fill="#FFFFFF" fill-opacity="0.10"/>
      <circle cx="5.2" cy="5.2" r="0.8" fill="{BLUE}" fill-opacity="0.12"/>
    </pattern>
  </defs>

  <rect width="{W}" height="{H}" fill="#070B11"/>
  <image x="0" y="0" width="{W}" height="{H}" preserveAspectRatio="xMidYMid slice"
         xlink:href="data:image/jpeg;base64,{eyes_b64}"/>
  <rect width="{W}" height="{H}" fill="url(#dither)"/>
  <rect width="{W}" height="{H}" fill="url(#shade)"/>
  <rect width="{W}" height="{H}" fill="url(#vignette)"/>

  {''.join(cells)}
  <rect y="{GRID_Y-8}" width="2.5" height="{7*STEP+12}" fill="{CYAN}" opacity="0.5">
    <animate attributeName="x" values="{GRID_X-10};{GRID_X+grid_w+8};{GRID_X-10}" dur="11s" repeatCount="indefinite"/>
  </rect>

  <rect x="18" y="16" width="{W-36}" height="30" fill="#05080E" fill-opacity="0.78"/>
  <circle cx="36" cy="31" r="3.6" fill="{INK}"/><circle cx="50" cy="31" r="3.6" fill="{BLUE}"/><circle cx="64" cy="31" r="3.6" fill="#4B5565"/>
  <text x="82" y="36" font-family="{MONO}" font-size="12" letter-spacing="2" fill="{MUTED}">CONTRIBUTION MATRIX // 52 WKS — OPTICAL FEED</text>
  <circle cx="1052" cy="31" r="4" fill="{CYAN}">
    <animate attributeName="opacity" values="1;0.25;1" dur="1.6s" repeatCount="indefinite"/>
  </circle>
  <text x="1066" y="36" font-family="{MONO}" font-size="11.5" letter-spacing="1.8" fill="{CYAN}">SCAN // LIVE</text>

  <text x="92" y="293" font-family="{MONO}" font-size="11" letter-spacing="1.8" fill="{MUTED}">INTENSITY:</text>
  {legend}
  <text x="302" y="293" font-family="{MONO}" font-size="11" letter-spacing="1.6" fill="{BLUE}">TARGET: @{user.upper()} // LIVE SYNC</text>
  {barcode(1078, 278, 20)}

  <rect x="0.75" y="0.75" width="{W-1.5}" height="{H-1.5}" fill="none" stroke="#2A3444" stroke-width="1.5"/>
</svg>
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", default="mkaif232646")
    parser.add_argument("--output", default="assets/contribution-matrix.svg")
    parser.add_argument("--seed-json", help="JSON {date: level} file instead of fetching")
    parser.add_argument("--eyes", default="assets/eyes.b64",
                        help="Base64 JPEG artwork embedded behind the grid")
    parser.add_argument("--luminance", default="assets/eyes-luminance.json",
                        help="Per-cell artwork brightness (53x7 JSON list)")
    args = parser.parse_args()

    try:
        calendar = (
            seed_calendar(Path(args.seed_json))
            if args.seed_json
            else fetch_calendar(args.user)
        )
        eyes_b64 = Path(args.eyes).read_text().strip()
        luminance = json.loads(Path(args.luminance).read_text())
    except Exception as exc:  # keep the previous SVG if the fetch fails
        print(f"error: {exc}", file=sys.stderr)
        return 1

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(args.user, calendar, eyes_b64, luminance))
    active = sum(1 for lv in calendar.values() if lv > 0)
    print(f"wrote {output} ({len(calendar)} days, {active} active)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
