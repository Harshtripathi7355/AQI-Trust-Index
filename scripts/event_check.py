"""Phase 3 event sanity check: region-wide pollution events must not read as sensor faults.

On a Diwali night or a stubble-burning peak every station goes up together. R05 (spike vs its
own recent past) may fire on the steep rise; R06 (vs neighbours) should not, because the
neighbours rise too. The check: in each event window, the share of PM readings flagged by R06
must stay below MAX_R06_SHARE, and below a typical November night's share × MAX_RATIO.
Prints a table and exits 1 on failure, so it can gate CI on the real data.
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
        passed = s06 <= MAX_R06_SHARE and s06 <= max(base06, 1e-4) * MAX_RATIO
        ok &= passed
        print(f"{name:18s} PM readings {n:>7,}  R06 {s06:.3%}  R05 {s05:.3%}  "
              f"{'PASS' if passed else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
