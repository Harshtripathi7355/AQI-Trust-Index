"""Rules: silver.readings_long → gold.quality_flags (Delta), plus a per-rule summary.

    python -m jobs.run_rules [--year 2024] [--month 11]

Each rule reads Silver independently and appends its flags; the table is rewritten for the
year/months processed (replaceWhere), so a re-run with changed thresholds replaces old flags
instead of stacking them. rule_version on every row keeps flags traceable.
"""

from __future__ import annotations

import argparse
import time

from pyspark.sql import functions as F

from engine.neighbours import load_edges
from engine.paths import gold, silver, uri
from engine.rules import load_rules
from engine.rules.basic import RULES
from engine.rules.spatial import r06_spatial, r09_diurnal
from engine.spark import get_spark


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int)
    parser.add_argument("--month", type=int)
    args = parser.parse_args()

    spark = get_spark("run_rules", shuffle_partitions=48)
    df = spark.read.format("delta").load(uri(silver("readings_long")))
    where = "true"
    if args.year:
        where = f"year = {args.year}" + (f" AND month = {args.month}" if args.month else "")
    df = df.where(where).select("station_id", "ts_ist", "parameter", "value",
                                "service_date_ist", "year", "month").cache()
    n = df.count()
    print(f"readings: {n:,} ({where})")

    cfg = load_rules()
    edges = spark.createDataFrame(load_edges(), "station_id string, neighbour_id string, "
                                                "distance_km double")
    outputs = [(rid, fn(df, cfg[rid])) for rid, fn in RULES.items()]
    outputs.append(("R06_spatial", r06_spatial(df, cfg["R06_spatial"], edges)))
    outputs.append(("R09_diurnal", r09_diurnal(df, cfg["R09_diurnal"], edges)))

    target = uri(gold("quality_flags"))
    first = True
    for rid, flags in outputs:
        t = time.time()
        flags = (flags.withColumn("year", F.year("ts_ist"))
                 .withColumn("month", F.month("ts_ist")))
        writer = flags.write.format("delta").partitionBy("year", "month")
        if first:
            writer = writer.mode("overwrite").option("replaceWhere", where) \
                if where != "true" else writer.mode("overwrite")
            first = False
        else:
            writer = writer.mode("append")
        writer.save(target)
        print(f"{rid}: written in {time.time() - t:.0f}s")

    summary = (spark.read.format("delta").load(target).where(where)
               .groupBy("rule_id", "severity").count().orderBy("rule_id"))
    for r in summary.collect():
        print(f"  {r.rule_id:20s} {r.severity:9s} {r['count']:>12,}  "
              f"({100 * r['count'] / n:.3f}% of readings)")
    spark.stop()


if __name__ == "__main__":
    main()
