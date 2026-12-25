"""Export one season of readings and flags as plain Parquet, for the hosted dashboard.

The station tab reads Silver and gold/quality_flags directly through DuckDB's delta_scan.
That is 900 MB of Delta and cannot be deployed, so the hosted copy carries one season for
every station instead: October 2024 to January 2025, which holds Diwali and the worst of
the winter, so the flagged readings are there to see. The lake stays authoritative; when it
is present the dashboard reads it and ignores these files.

Run: .venv/Scripts/python scripts/export_demo.py [--from 2024-10-01] [--to 2025-02-01]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.paths import gold, silver  # noqa: E402

# The parameters the dashboard's station tab offers.
PARAMS = ("PM2.5", "PM10", "NO2", "O3", "CO")
DEMO = ROOT / "data" / "demo"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="lo", default="2024-10-01", help="first date, YYYY-MM-DD")
    ap.add_argument("--to", dest="hi", default="2025-02-01", help="end date, exclusive")
    args = ap.parse_args()
    lo, hi = args.lo, args.hi

    DEMO.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("LOAD delta")
    params = ", ".join(f"'{p}'" for p in PARAMS)
    window = f"ts_ist >= timestamp '{lo}' and ts_ist < timestamp '{hi}'"

    con.execute(f"""
        copy (
            select station_id, parameter, ts_ist, value
            from delta_scan('{silver("readings_long").as_posix()}')
            where parameter in ({params}) and {window}
            order by station_id, parameter, ts_ist
        ) to '{(DEMO / "readings.parquet").as_posix()}' (format parquet, compression zstd)
    """)
    con.execute(f"""
        copy (
            select distinct station_id, parameter, ts_ist, rule_id
            from delta_scan('{gold("quality_flags").as_posix()}')
            where parameter in ({params}) and rule_id <> 'R09_diurnal' and {window}
            order by station_id, parameter, ts_ist
        ) to '{(DEMO / "flags.parquet").as_posix()}' (format parquet, compression zstd)
    """)
    (DEMO / "WINDOW").write_text(f"{lo} {hi}", encoding="utf-8")

    for name in ("readings", "flags"):
        p = DEMO / f"{name}.parquet"
        n = con.sql(f"select count(*) from '{p.as_posix()}'").fetchall()[0][0]
        print(f"{name:9s} {n:>9,} rows  {p.stat().st_size / 1e6:6.2f} MB  {p}")


if __name__ == "__main__":
    main()
