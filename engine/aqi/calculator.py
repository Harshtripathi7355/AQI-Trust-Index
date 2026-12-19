"""CPCB National AQI (report CUPS/82/2014-15), from seeds/aqi_breakpoints.csv.

Choices where the documents are silent (docs/domain_notes.md §9), stated once here:
* Concentrations in the gap between two published bands (e.g. PM2.5 30.5) are interpolated
  linearly from the lower band's top to the upper band's bottom, so the sub-index is
  continuous and monotonic.
* Above the last published breakpoint (the open "Severe" band) the sub-index is reported as
  "401+" capped at 500 by extending the Very Poor slope. (seeds/aqi_breakpoints.csv has no
  Severe row for any pollutant, so this is the last-band branch; for PM2.5 the extrapolated
  slope is within 1% of CPCB's published Severe slope. There is deliberately no marker on the
  result saying the value was extrapolated -- a consumer cannot tell a real 500 from an
  extension, which is a known gap.)
* Integer AQI by rounding half up.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATEGORIES = [(50, "Good"), (100, "Satisfactory"), (200, "Moderate"), (300, "Poor"),
              (400, "Very Poor"), (500, "Severe")]
MIN_HOURS = 16                 # sub-index needs ≥ 16 hours of data (report §3.7)
MIN_POLLUTANTS = 3             # AQI needs ≥ 3 sub-indices ...
REQUIRED_ANY = {"PM2.5", "PM10"}   # ... one of them PM2.5 or PM10


@dataclass(frozen=True)
class Band:
    aqi_lo: int
    aqi_hi: int
    conc_lo: float
    conc_hi: float


def load_breakpoints(path: Path = ROOT / "seeds" / "aqi_breakpoints.csv") -> dict[str, list[Band]]:
    out: dict[str, list[Band]] = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.setdefault(r["pollutant"], []).append(
                Band(int(r["aqi_lo"]), int(r["aqi_hi"]), float(r["conc_lo"]), float(r["conc_hi"])))
    for bands in out.values():
        bands.sort(key=lambda b: b.conc_lo)
    return out


BREAKPOINTS = load_breakpoints()


def sub_index(pollutant: str, conc: float) -> float:
    """I = (I_hi − I_lo)/(B_hi − B_lo) × (C − B_lo) + I_lo, capped at 500."""
    if conc is None or math.isnan(conc) or conc < 0:
        raise ValueError(f"invalid concentration {conc!r}")
    bands = BREAKPOINTS[pollutant]
    for i, b in enumerate(bands):
        nxt = bands[i + 1].conc_lo if i + 1 < len(bands) else math.inf
        if conc < nxt or i == len(bands) - 1:
            value = (b.aqi_hi - b.aqi_lo) / (b.conc_hi - b.conc_lo) * (conc - b.conc_lo) + b.aqi_lo
            if conc > b.conc_hi and i + 1 < len(bands):   # gap between published bands
                up = bands[i + 1]
                value = b.aqi_hi + (up.aqi_lo - b.aqi_hi) * (conc - b.conc_hi) / (
                    up.conc_lo - b.conc_hi)
            return min(max(value, 0.0), 500.0)
    raise AssertionError("unreachable")


def category(aqi: float) -> str:
    for hi, name in CATEGORIES:
        if aqi <= hi:
            return name
    return "Severe"


def round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


@dataclass(frozen=True)
class DailyAQI:
    aqi: int | None
    category: str | None
    dominant: str | None
    sub_indices: dict[str, int]
    reason: str | None = None     # why no AQI, when aqi is None


def daily_aqi(concentrations: dict[str, float], hours: dict[str, int]) -> DailyAQI:
    """concentrations: averaged per pollutant (24-h mean, or 8-h max for O3/CO).
    hours: hours of data behind each average; < 16 h → that sub-index is not computed."""
    subs = {p: round_half_up(sub_index(p, c)) for p, c in concentrations.items()
            if c is not None and not math.isnan(c)
            and hours.get(p, 0) >= MIN_HOURS and p in BREAKPOINTS}
    if len(subs) < MIN_POLLUTANTS:
        return DailyAQI(None, None, None, subs, f"only {len(subs)} sub-indices (need 3)")
    if not REQUIRED_ANY & subs.keys():
        return DailyAQI(None, None, None, subs, "no PM2.5 or PM10 sub-index")
    dominant = max(subs, key=lambda p: (subs[p], p))
    return DailyAQI(subs[dominant], category(subs[dominant]), dominant, subs)
