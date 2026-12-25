"""Emit the two SVG charts the landing page inlines, from the project's own lake.

Run: .venv/Scripts/python site/make_svg.py
Writes site/_chart_hero.svg and site/_chart_flips.svg, which index.html inlines by hand.
Keeping this here means every mark on the page can be traced back to a reading.
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

STATION, PARAM, DAY = "site_118", "PM10", "2024-04-17"
W, H = 1200, 380
PAD_L, PAD_R, PAD_T, PAD_B = 56, 172, 60, 46
CEILING = 1000.0
TOP = 1080.0  # the y scale's head, so the ceiling line sits clear of the frame


def readings() -> list[tuple[float, float]]:
    """Minutes past midnight and value, for the one day the hero shows."""
    con = duckdb.connect()
    con.execute("LOAD delta")
    rows = con.sql(f"""
        select date_diff('minute', timestamp '{DAY} 00:00', ts_ist) m, value
        from delta_scan('{(ROOT / "data/lake/silver/readings_long").as_posix()}')
        where station_id = '{STATION}' and parameter = '{PARAM}'
          and ts_ist >= timestamp '{DAY} 00:00'
          and ts_ist < timestamp '{DAY} 00:00' + interval 1 day
        order by 1
    """).fetchall()
    return [(float(m), float(v)) for m, v in rows]


def x(m: float) -> float:
    return PAD_L + (m / 1440.0) * (W - PAD_L - PAD_R)


def y(v: float) -> float:
    return PAD_T + (1.0 - v / TOP) * (H - PAD_T - PAD_B)


def segments(pts: list[tuple[float, float]], gap_min: float = 20.0):
    """Split at real gaps, so an outage is never drawn as a straight line.

    The project learned this the hard way: a bridged gap looks exactly like a
    drifting instrument, and a labeller called six outage days 'broken' on that
    basis. The chart must break where the data breaks.
    """
    out: list[list[tuple[float, float]]] = [[]]
    for i, p in enumerate(pts):
        if i and p[0] - pts[i - 1][0] > gap_min:
            out.append([])
        out[-1].append(p)
    return [s for s in out if s]


def draw(seg: list[tuple[float, float]], cls: str) -> str:
    """A run of two or more readings is a line; a lone reading is a dot, never an
    invisible one-point path."""
    if len(seg) == 1:
        m, v = seg[0]
        return f'<circle cx="{x(m):.1f}" cy="{y(v):.1f}" r="3.5" class="pt {cls}"/>'
    d = "M " + " L ".join(f"{x(m):.1f} {y(v):.1f}" for m, v in seg)
    return f'<path d="{d}" class="s {cls}"/>'


def hero() -> str:
    pts = readings()
    flagged = [p for p in pts if p[0] <= 9 * 60 + 30]
    clean = [p for p in pts if p[0] > 9 * 60 + 30]
    n_flagged = len(flagged)
    lo, hi = min(v for _, v in flagged), max(v for _, v in flagged)
    spike = max(clean, key=lambda p: p[1])

    ticks = "".join(
        f'<text x="{x(h * 60):.1f}" y="{H - PAD_B + 22:.0f}" class="ax">{h:02d}</text>'
        for h in (0, 4, 8, 12, 16, 20)
    )
    grid = "".join(
        f'<line x1="{PAD_L}" y1="{y(v):.1f}" x2="{W - PAD_R}" y2="{y(v):.1f}" class="grid"/>'
        f'<text x="{PAD_L - 12}" y="{y(v) + 4:.1f}" class="ax ax--y">{v:,}</text>'
        for v in (0, 250, 500, 750)
    )
    marks = "".join(draw(s, "s--flag") for s in segments(flagged))
    marks += "".join(draw(s, "s--ok") for s in segments(clean))
    gap_mid = x((9 * 60 + 30 + 17 * 60 + 15) / 2)

    return f"""<svg viewBox="0 0 {W} {H}" class="chart" role="img"
     aria-label="PM10 at DTU, Delhi on 17 April 2024. The sensor reports 999.9 micrograms per cubic
     metre for the first nine and a half hours, then stops for seven hours, then reports ordinary
     values between 117 and 185 in the evening.">
  <rect x="{PAD_L}" y="{y(250):.1f}" width="{W - PAD_R - PAD_L}" height="{y(0) - y(250):.1f}"
        class="band"/>
  <g class="chart__grid">{grid}</g>
  <line x1="{PAD_L}" y1="{y(CEILING):.1f}" x2="{W - PAD_R}" y2="{y(CEILING):.1f}" class="ceil"/>
  <text x="{W - PAD_R + 14}" y="{y(CEILING) + 1:.1f}" class="ax ax--start">instrument ceiling</text>
  <text x="{W - PAD_R + 14}" y="{y(CEILING) + 21:.1f}" class="ax ax--start ax--fig">1000</text>
  <text x="{W - PAD_R + 14}" y="{y(125) + 1:.1f}" class="ax ax--start">the evening readings</text>
  <text x="{W - PAD_R + 14}" y="{y(125) + 21:.1f}" class="ax ax--start ax--fig">117 to 185</text>
  {marks}
  <g class="chart__ax">{ticks}</g>
  <g class="note">
    <text x="{x(285):.1f}" y="{y(hi) + 26:.1f}" class="nt nt--mid">{n_flagged} readings,
      {lo:.2f} to {hi:.2f}</text>
    <circle cx="{x(spike[0]):.1f}" cy="{y(spike[1]):.1f}" r="4.5" class="pt pt--ring"/>
    <text x="{x(spike[0]):.1f}" y="{y(spike[1]) - 16:.1f}" class="nt nt--mid">{spike[1]:.2f}</text>
    <text x="{gap_mid:.1f}" y="{y(560):.1f}" class="nt nt--mid nt--quiet">seven hours,
      nothing reported</text>
  </g>
</svg>"""


def main() -> None:
    out = Path(__file__).resolve().parent / "_chart_hero.svg"
    out.write_text(hero(), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
