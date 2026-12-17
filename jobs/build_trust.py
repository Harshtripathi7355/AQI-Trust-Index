"""gold/trust_score_daily from Silver + gold/quality_flags + gold/drift_flags.

Usage: python -m jobs.build_trust [--year 2024]
"""

from __future__ import annotations

import argparse

from pyspark.sql import functions as F

from engine.health import health
from engine.neighbours import load_edges_spark
from engine.paths import gold, silver, uri
from engine.spark import get_spark
from engine.trust import trust_daily

MIN_NEIGHBOURS = 3


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int)
    args = ap.parse_args()
    where = f"year = {args.year}" if args.year else "true"

    spark = get_spark("build_trust", shuffle_partitions=48)
    readings = (spark.read.format("delta").load(uri(silver("readings_long"))).where(where)
                .select("station_id", "ts_ist", "parameter", "service_date_ist"))
    flags = spark.read.format("delta").load(uri(gold("quality_flags"))).where(where)
    drift = spark.read.format("delta").load(uri(gold("drift_flags")))
    with_nb = (load_edges_spark(spark).groupBy("station_id").count()
               .where(F.col("count") >= MIN_NEIGHBOURS).select("station_id"))

    out = (trust_daily(readings, flags, drift, with_nb)
           .withColumn("year", F.year("service_date_ist")))
    with health(spark, "trust_score_daily", rows_in=readings.count()) as run:
        w = out.write.format("delta").partitionBy("year").mode("overwrite")
        if args.year:
            w = w.option("replaceWhere", where)
        w.save(uri(gold("trust_score_daily")))
        t = spark.read.format("delta").load(uri(gold("trust_score_daily"))).where(where)
        run.rows_out = t.count()
    print(f"station-param-days: {run.rows_out:,}")
    t.groupBy("grade").count().orderBy("grade").show()
    (t.groupBy("parameter").agg(F.round(F.avg("trust_score"), 1).alias("mean"),
                                F.round(F.expr("percentile(trust_score, 0.1)"), 1).alias("p10"))
     .orderBy("parameter").show())


if __name__ == "__main__":
    main()
