"""Run the Great Expectations contract against the STORED Silver table.

bronze_to_silver validates the batch it is about to write; this validates what is actually on
disk, which also catches a bad partial overwrite or a hand-edited partition.

    python -m jobs.check_contract [--year 2024]

Exits non-zero when an expectation fails, so it can gate anything downstream. The compound-key
uniqueness check is a full shuffle, so a whole-table run is the expensive one: prefer --year.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone

from engine.contract import validate_silver
from engine.health import health
from engine.paths import silver, uri
from engine.spark import get_spark


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int)
    args = ap.parse_args()
    where = f"year = {args.year}" if args.year else "true"

    spark = get_spark("check_contract", shuffle_partitions=48)
    df = spark.read.format("delta").load(uri(silver("readings_long"))).where(where)
    now_ist = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=30)

    with health(spark, f"contract_check ({where})") as run:
        run.rows_in = df.count()
        result = validate_silver(df, now_ist)
        run.rows_out = run.rows_in
        run.rows_rejected = len(result.failed)
        print(f"{where}: {run.rows_in:,} rows, "
              f"{result.checked - len(result.failed)}/{result.checked} expectations passed")
        for f in result.failed:
            print(f"  FAILED: {f}")
        run.failed = bool(result.failed)
    return 1 if result.failed else 0


if __name__ == "__main__":
    sys.exit(main())
