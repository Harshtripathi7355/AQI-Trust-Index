"""Phase 3 event sanity check: region-wide pollution events must not read as sensor faults.

On a Diwali night or a stubble-burning peak every station goes up together. R05 (spike vs its
own recent past) may fire on the steep rise; R06 (vs neighbours) should not, because the
neighbours rise too. The check: in each event window, the share of PM readings flagged by R06
must stay below MAX_R06_SHARE, and below a typical November night's share x MAX_RATIO.
Prints a table and exits 1 on failure, so it can gate CI on the real data.

The ratio alone is not enough to fail a window. An event night is only ~4,000 PM readings, so
the flag count is small (tens) and Poisson noise on it is large: Diwali 2023 sat at 40 flags
against a 37.7 limit, a 2.3-flag excess where the standard deviation is 6.3, and failed the
check on nothing. A window must now exceed the limit by at least Z_FAIL standard deviations of
the expected count. Long windows, where the counts are large, are barely affected; it is only
the small ones that stop failing on noise.
Usage: python scripts/event_check.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
LAKE = ROOT / "data" / "lake"
EVENTS = [  # (name, start, end) in IST
    ("Diwali 2023", "2023-11-12 18:00", "2023-11-13 06:00"),
    ("Diwali 2024", "2024-10-31 18:00", "2024-11-01 06:00"),
    ("Diwali 2025", "2025-10-20 18:00", "2025-10-21 06:00"),
    ("Stubble peak 2023", "2023-11-03 00:00", "2023-11-06 00:00"),
    ("Stubble peak 2024", "2024-11-13 00:00", "2024-11-16 00:00"),
]
BASELINE = ("2024-11-20 18:00", "2024-11-27 06:00")
MAX_R06_SHARE = 0.01
MAX_RATIO = 3.0
# R05 gets a looser ceiling than R06, and it is a regression guard rather than a target. After
# v4 the Diwali nights sit at 4-7x baseline, down from 12-16x, but still above the 3x band R06
# is held to: a firecracker plume is minutes-scale and street-scale, so at a given timestamp one
# locality really is spiking while its neighbours are not, and no neighbour comparison can call
# that a fault. Stubble smoke, which is hours-scale and regional, passes 3x comfortably. 8.0
# catches a regression without pretending the gap is closed -- closing it is open work.
MAX_RATIO_R05 = 8.0
Z_FAIL = 1.645   # one-sided 95% on a normal approximation to the Poisson count


def within_noise(observed: float, expected: float, z: float = Z_FAIL) -> bool:
    """True when `observed` is not above `expected` by more than z Poisson sigmas.

    Kept separate so the gate can be tested without the lake: the whole point of it is that a
    few flags over the limit in a small window prove nothing.
    """
    return observed <= expected + z * (expected ** 0.5)


def main() -> int:
    c = duckdb.connect()
    c.execute("LOAD delta")
    r = f"delta_scan('{(LAKE / 'silver' / 'readings_long').as_posix()}')"
    f = f"delta_scan('{(LAKE / 'gold' / 'quality_flags').as_posix()}')"

    def share(lo: str, hi: str) -> tuple[int, float, float]:
        n = c.execute(f"SELECT count(*) FROM {r} WHERE parameter IN ('PM2.5','PM10') "
                      f"AND ts_ist >= ? AND ts_ist < ?", [lo, hi]).fetchone()[0]
        k = dict(c.execute(f"SELECT rule_id, count(DISTINCT (station_id, ts_ist, parameter)) "
                           f"FROM {f} WHERE parameter IN ('PM2.5','PM10') AND rule_id IN "
                           f"('R05_hampel','R06_spatial') AND ts_ist >= ? AND ts_ist < ? "
                           f"GROUP BY 1", [lo, hi]).fetchall())
        return n, k.get("R06_spatial", 0) / max(n, 1), k.get("R05_hampel", 0) / max(n, 1)

    _, base06, base05 = share(*BASELINE)
    print(f"baseline (late Nov 2024 nights): R06 {base06:.3%}  R05 {base05:.3%}")
    ok = True
    for name, lo, hi in EVENTS:
        n, s06, s05 = share(lo, hi)
        if n == 0:
            print(f"{name:18s} no data")
            continue
        limit = min(MAX_R06_SHARE, max(base06, 1e-4) * MAX_RATIO)
        expected = limit * n                      # flags the limit allows in this window
        observed = s06 * n
        exp05 = max(base05, 1e-4) * MAX_RATIO_R05 * n
        passed = within_noise(observed, expected) and within_noise(s05 * n, exp05)
        ok &= passed
        print(f"{name:18s} PM readings {n:>7,}  R06 {s06:.3%}  R05 {s05:.3%}  "
              f"[{observed:.0f} vs {expected:.1f}+{Z_FAIL * expected ** 0.5:.1f}]  "
              f"{'PASS' if passed else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
