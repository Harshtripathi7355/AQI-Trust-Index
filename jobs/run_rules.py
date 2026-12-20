"""Rules: silver.readings_long → gold.quality_flags (Delta), plus a per-rule summary.

    python -m jobs.run_rules [--year 2024] [--month 11]

Each rule reads Silver independently and appends its flags; the table is rewritten for the
year/months processed (replaceWhere), so a re-run with changed thresholds replaces old flags
instead of stacking them. rule_version on every row keeps flags traceable.

Incremental by month: a month's flags depend on readings on *either* side of it — a zero run
or flatline that starts on the 31st needs what came before, and R05's Hampel window and
regional baseline are centred, so a slot near midnight on the last day needs what comes after.
The job therefore reads CONTEXT_HOURS on both sides of the period and keeps only the flags
inside it. That makes month-by-month runs give the same flags as one run over the whole year
(checked by tests/test_incremental.py).
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime, timedelta

from pyspark.sql import functions as F

from engine.health import health
from engine.neighbours import load_edges_spark
from engine.paths import gold, silver, uri
from engine.rules import load_rules
from engine.rules.basic import RULES, r05_hampel
from engine.rules.spatial import r06_spatial, r09_diurnal, r10_damped
from engine.spark import get_spark

CONTEXT_HOURS = 24      # ≥ the longest window reach of any reading-level rule, in EITHER
                        # direction. The binding one is now R05 v4, whose regional guard reads
                        # a ±12 h baseline median, so it needs 12 h on each side.


def period(year: int | None, month: int | None) -> tuple[datetime, datetime] | None:
    if not year:
        return None
    if month:
        start = datetime(year, month, 1)
        end = datetime(year + (month == 12), month % 12 + 1, 1)
    else:
        start, end = datetime(year, 1, 1), datetime(year + 1, 1, 1)
    return start, end


def ntz(d: datetime):
    """A wall-clock literal. F.lit(datetime) would go through the machine's local zone."""
    return F.lit(d.strftime("%Y-%m-%d %H:%M:%S")).cast("timestamp_ntz")


def compute_flags(df, cfg, edges, start: datetime | None = None,
                  end: datetime | None = None):
    """All rules over df; with start/end, keep only flags inside [start, end) — df holds
    context on both sides of that window."""
    outputs = [(rid, fn(df, cfg[rid])) for rid, fn in RULES.items()]
    outputs.append(("R05_hampel", r05_hampel(df, cfg["R05_hampel"], edges)))
    outputs.append(("R06_spatial", r06_spatial(df, cfg["R06_spatial"], edges)))
    outputs.append(("R09_diurnal", r09_diurnal(df, cfg["R09_diurnal"], edges)))
    outputs.append(("R10_damped", r10_damped(df, cfg["R10_damped"], edges)))
    if start:
        outputs = [(rid, f.where(F.col("ts_ist") >= ntz(start))) for rid, f in outputs]
    if end:
        outputs = [(rid, f.where(F.col("ts_ist") < ntz(end))) for rid, f in outputs]
    return outputs


def partitions(start: datetime, end: datetime) -> str:
    """year/month predicate covering [start, end) so Delta prunes partitions."""
    months, d = [], datetime(start.year, start.month, 1)
    while d < end:
        months.append(f"(year = {d.year} AND month = {d.month})")
        d = datetime(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return "(" + " OR ".join(months) + ")"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int)
    parser.add_argument("--month", type=int)
    args = parser.parse_args()
    if args.month and not args.year:
        # Without --year the period is None and `where` stays "true", so the first rule's
        # mode("overwrite") replaces all three years. A typo must not cost the whole table.
        raise SystemExit("--month requires --year")

    spark = get_spark("run_rules", shuffle_partitions=48)
    df = spark.read.format("delta").load(uri(silver("readings_long")))
    where = "true"
    if args.year:
        where = f"year = {args.year}" + (f" AND month = {args.month}" if args.month else "")
    span = period(args.year, args.month)
    if span:
        lo = span[0] - timedelta(hours=CONTEXT_HOURS)
        hi = span[1] + timedelta(hours=CONTEXT_HOURS)
        df = df.where(partitions(lo, hi)).where(
            (F.col("ts_ist") >= ntz(lo)) & (F.col("ts_ist") < ntz(hi)))
    df = df.select("station_id", "ts_ist", "parameter", "value",
                   "service_date_ist", "year", "month").cache()
    n = df.where(where).count()
    print(f"readings: {n:,} ({where})")

    cfg = load_rules()
    edges = load_edges_spark(spark)
    outputs = compute_flags(df, cfg, edges,
                            span[0] if span else None, span[1] if span else None)

    target = uri(gold("quality_flags"))
    # One health row for the whole job, not one per rule: a run that dies halfway leaves the
    # table holding only the rules written before it died (the first rule overwrites the
    # period), so "some rules succeeded" is not a useful thing to record. Either the period
    # was rebuilt or it was not.
    with health(spark, f"quality_flags ({where})", rows_in=n) as run:
        first = True
        for rid, flags in outputs:
            t = time.time()
            flags = (flags.withColumn("year", F.year("ts_ist"))
                     .withColumn("month", F.month("ts_ist")))
            # One file per month per rule instead of one per shuffle partition: 48 partitions
            # × 36 months × 9 rules had grown gold/quality_flags to 12,373 tiny parquet files,
            # which slows every read. jobs/maintain_lake.py compacts what is already there.
            writer = (flags.repartition("year", "month").write.format("delta")
                      .partitionBy("year", "month"))
            if first:
                writer = writer.mode("overwrite").option("replaceWhere", where) \
                    if where != "true" else writer.mode("overwrite")
                first = False
            else:
                writer = writer.mode("append")
            writer.save(target)
            print(f"{rid}: written in {time.time() - t:.0f}s")
        run.rows_out = spark.read.format("delta").load(target).where(where).count()

    summary = (spark.read.format("delta").load(target).where(where)
               .groupBy("rule_id", "severity").count().orderBy("rule_id"))
    for r in summary.collect():
        print(f"  {r.rule_id:20s} {r.severity:9s} {r['count']:>12,}  "
              f"({100 * r['count'] / n:.3f}% of readings)")
    spark.stop()


if __name__ == "__main__":
    main()
