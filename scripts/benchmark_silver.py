"""Phase 4 benchmark: the same Bronze → Silver transform in Spark and in DuckDB.

Transform: scope filter → IST time columns → wide-to-long unpivot of the 24 parameters
(nulls dropped) → keep one row per (station, ts, parameter) → Parquet.
Both engines get the same budget: 4 threads, 6 GB.

Usage: python scripts/benchmark_silver.py --year 2024 --scope delhi|india --engine spark|duckdb
Appends one line to docs/benchmark.csv.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from engine.scope import load_scope  # noqa: E402
from engine.units import PARAMETERS  # noqa: E402

BRONZE = ROOT / "data" / "lake" / "bronze" / "cpcb" / "source=vonter"
OUT = ROOT / "data" / "bench"


def bronze_file(year: int) -> Path:
    return sorted(BRONZE.glob(f"ingest_date=*/cpcb-air-quality-{year}.parquet"))[-1]


def run_duckdb(src: Path, where: str, out: Path) -> int:
    import duckdb

    c = duckdb.connect(config={"threads": 4, "memory_limit": "6GB"})
    cols = c.execute(f"DESCRIBE SELECT * FROM '{src.as_posix()}'").df().column_name.tolist()
    present = [p for p in PARAMETERS if p.source_column in cols]
    cat = ", ".join(f"('{p.source_column}', '{p.code}', '{p.unit_original}', '{p.unit_std}')"
                    for p in present)
    on = ", ".join('"' + p.source_column + '"' for p in present)
    c.execute(f"""
        COPY (
          WITH w AS (
            SELECT * EXCLUDE ("State", "City", "Station Name"),
                   timezone('UTC', "Timestamp") AS ts_ist
            FROM '{src.as_posix()}' WHERE {where}),
          l AS (UNPIVOT w ON {on} INTO NAME source_column VALUE value)
          SELECT "Station ID" AS station_id, ts_ist,
                 timezone('Asia/Kolkata', ts_ist) AS ts_utc,
                 cast(ts_ist AS date) AS service_date_ist, cat.parameter, value,
                 cat.unit_original, value AS value_std, cat.unit_std, 'vonter' AS source,
                 year(ts_ist) AS year, month(ts_ist) AS month
          FROM l JOIN (VALUES {cat}) cat(source_column, parameter, unit_original, unit_std)
            USING (source_column)
          QUALIFY row_number() OVER (PARTITION BY "Station ID", ts_ist, cat.parameter) = 1
        ) TO '{out.as_posix()}' (FORMAT parquet, PER_THREAD_OUTPUT)""")
    return c.execute(f"SELECT count(*) FROM '{out.as_posix()}/*.parquet'").fetchone()[0]


def run_spark(src: Path, all_india: bool, out: Path) -> int:
    from engine.paths import uri
    from engine.silver import (
        SILVER_COLUMNS,
        add_time_columns,
        dedupe_latest,
        silver_readings,
        to_long,
        with_bronze_lineage,
    )
    from engine.spark import get_spark

    spark = get_spark("bench_silver", shuffle_partitions=48, ui=False)
    raw = with_bronze_lineage(spark.read.parquet(uri(src)))
    if all_india:
        long = to_long(add_time_columns(raw).drop("State", "City", "Station Name",
                                                  "Timestamp"))
        silver = dedupe_latest(long).select(*SILVER_COLUMNS)
    else:
        silver = silver_readings(raw, load_scope())
    silver.write.mode("overwrite").parquet(uri(out))
    return spark.read.parquet(uri(out)).count()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2024)
    ap.add_argument("--scope", choices=["delhi", "india"], default="delhi")
    ap.add_argument("--engine", choices=["spark", "duckdb"], required=True)
    a = ap.parse_args()
    src = bronze_file(a.year)
    out = OUT / f"{a.engine}_{a.scope}_{a.year}"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    t = time.perf_counter()
    if a.engine == "duckdb":
        where = load_scope().sql_filter("duckdb") if a.scope == "delhi" else "true"
        rows = run_duckdb(src, where, out)
    else:
        rows = run_spark(src, a.scope == "india", out)
    secs = time.perf_counter() - t
    size_mb = sum(f.stat().st_size for f in out.rglob("*.parquet")) / 2**20
    line = {"when": datetime.now().isoformat(timespec="seconds"), "engine": a.engine,
            "scope": a.scope, "year": a.year, "rows_out": rows, "seconds": round(secs, 1),
            "output_mb": round(size_mb, 1), "threads": 4, "memory": "6g"}
    path = ROOT / "docs" / "benchmark.csv"
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(line))
        if new:
            w.writeheader()
        w.writerow(line)
    print(line)


if __name__ == "__main__":
    main()
