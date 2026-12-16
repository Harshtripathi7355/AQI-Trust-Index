"""Cut the Delhi subset out of the all-India india-cpcb-aqi files with DuckDB.

Phase 0 profiling works on Delhi only (~40 stations). DuckDB reads the yearly parquet
files with predicate pushdown, so the 1.5 GB of all-India data never has to fit in memory.

Outputs (data/interim/):
  delhi_readings.parquet    15-minute readings, wide, timestamps still UTC as published
  delhi_aqi_hourly.parquet  hourly AQI, wide (00:00:00 ... 23:00:00), as published

Usage: python scripts/extract_delhi.py [--years 2023 2024 2025] [--state Delhi]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "vonter"
OUT = ROOT / "data" / "interim"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", type=int, nargs="+", default=[2023, 2024, 2025])
    parser.add_argument("--state", default="Delhi")
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    files = [str(RAW / f"cpcb-air-quality-{y}.parquet").replace("\\", "/") for y in args.years]
    con = duckdb.connect()
    con.execute("SET preserve_insertion_order = false")

    readings = OUT / "delhi_readings.parquet"
    con.execute(
        f"""
        COPY (
            SELECT * FROM read_parquet({files!r}, union_by_name = true)
            WHERE "State" = ?
            ORDER BY "Station ID", "Timestamp"
        ) TO '{readings.as_posix()}' (FORMAT parquet, COMPRESSION zstd)
        """,
        [args.state],
    )

    hourly = OUT / "delhi_aqi_hourly.parquet"
    years = ", ".join(str(y) for y in args.years)
    con.execute(
        f"""
        COPY (
            SELECT * FROM read_parquet('{(RAW / "cpcb-aqi.parquet").as_posix()}')
            WHERE "State" = ? AND year(CAST("Date" AS DATE)) IN ({years})
            ORDER BY "Station ID", "Date"
        ) TO '{hourly.as_posix()}' (FORMAT parquet, COMPRESSION zstd)
        """,
        [args.state],
    )

    for path in (readings, hourly):
        n, stations = con.execute(
            f"SELECT count(*), count(DISTINCT \"Station ID\") FROM '{path.as_posix()}'"
        ).fetchone()
        print(f"{path.name}: {n:,} rows, {stations} stations")


if __name__ == "__main__":
    main()
