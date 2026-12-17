"""R07 drift over the whole Silver history → gold/drift_flags (overwritten each run).

Kept out of gold/quality_flags because run_rules overwrites by year and R07 needs all years.
"""

from __future__ import annotations

from pyspark.sql import functions as F

from engine.neighbours import load_edges
from engine.paths import gold, silver, uri
from engine.rules import load_rules
from engine.rules.drift import r07_drift
from engine.spark import get_spark


def main() -> None:
    spark = get_spark("run_drift", shuffle_partitions=48)
    df = spark.read.format("delta").load(uri(silver("readings_long"))).select(
        "station_id", "ts_ist", "parameter", "value", "service_date_ist")
    edges = spark.createDataFrame(load_edges(), "station_id string, neighbour_id string, "
                                                "distance_km double")
    flags = r07_drift(df, load_rules()["R07_drift"], edges).cache()
    flags.write.format("delta").mode("overwrite").option("overwriteSchema", "true") \
        .save(uri(gold("drift_flags")))
    print(f"R07 flags: {flags.count():,} station-days")
    flags.groupBy("parameter").count().orderBy("parameter").show()
    (flags.groupBy("station_id", "parameter").count().orderBy(F.desc("count")).show(10))


if __name__ == "__main__":
    main()
