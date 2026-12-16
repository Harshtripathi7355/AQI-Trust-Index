"""Silver: Bronze files → silver.readings_long (Delta), plus silver.station_dim.

    python -m jobs.bronze_to_silver [--full-refresh]

* Reads every Bronze partition with an explicit schema; lineage (source file, ingest date)
  comes from the path, and the newest ingest wins per (station_id, ts_ist, parameter).
* First run (or --full-refresh) writes the table partitioned by year/month. Later runs MERGE:
  new keys are inserted, keys whose value changed are updated (late corrections), unchanged
  keys are left alone. The MERGE is pruned to the year/months present in the source.
* station_dim: station attributes as published, joined to seeds/stations.csv coordinates.
* Each stage appends a row to gold.pipeline_health (rows in/out, duration).

Partitioned by year and month of the IST service date, not by station: 62 stations × 36
months would be 2,000+ small directories, and every rule reads whole months across stations.
"""

from __future__ import annotations

import argparse
import time
import uuid
from datetime import datetime, timedelta, timezone

from delta.tables import DeltaTable
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from engine.contract import validate_silver
from engine.paths import ROOT, bronze, gold, silver, uri
from engine.scope import load_scope
from engine.silver import (
    KEY,
    SOURCE_SCHEMA,
    in_scope,
    merge_condition,
    silver_readings,
    stations_from,
    with_bronze_lineage,
)
from engine.spark import get_spark

READINGS_GLOB = "ingest_date=*/cpcb-air-quality-*.parquet"


def write_readings(spark: SparkSession, df: DataFrame, full_refresh: bool) -> str:
    target = uri(silver("readings_long"))
    if full_refresh or not DeltaTable.isDeltaTable(spark, target):
        (df.repartition("year", "month")
           .write.format("delta").mode("overwrite")
           .option("overwriteSchema", "true")
           .partitionBy("year", "month")
           .save(target))
        return "overwrite"

    months = [(r.year, r.month) for r in df.select("year", "month").distinct().collect()]
    prune = " OR ".join(f"(t.year = {y} AND t.month = {m})" for y, m in months) or "false"
    (DeltaTable.forPath(spark, target).alias("t")
        .merge(df.alias("s"), f"({prune}) AND {merge_condition(KEY)}")
        .whenMatchedUpdateAll(condition="t.value <> s.value")
        .whenNotMatchedInsertAll()
        .execute())
    return "merge"


def station_dim(spark: SparkSession, raw: DataFrame) -> DataFrame:
    published = stations_from(in_scope(raw, load_scope()))
    seed = (spark.read.option("header", True).csv(uri(ROOT / "seeds" / "stations.csv"))
            .select("station_id", "operator", "current_name",
                    F.col("lat").cast("double"), F.col("lon").cast("double"), "match_method"))
    return published.join(seed, "station_id", "left")


def record_health(spark: SparkSession, run_id: str, stage: str, rows_in: int, rows_out: int,
                  started: float) -> None:
    row = [(run_id, stage, datetime.now(timezone.utc), rows_in, rows_out,
            rows_in - rows_out if stage == "silver_readings" else 0,
            round(time.time() - started, 1))]
    df = spark.createDataFrame(
        row, "run_id string, stage string, finished_at timestamp, rows_in long, "
             "rows_out long, rows_rejected long, duration_s double")
    df.write.format("delta").mode("append").save(uri(gold("pipeline_health")))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--full-refresh", action="store_true")
    parser.add_argument("--skip-contract", action="store_true",
                        help="debugging only: write without the Great Expectations contract")
    args = parser.parse_args()

    spark = get_spark("bronze_to_silver", shuffle_partitions=48)
    run_id = uuid.uuid4().hex[:12]
    scope = load_scope()

    t0 = time.time()
    raw = with_bronze_lineage(
        spark.read.schema(SOURCE_SCHEMA).parquet(uri(bronze()) + "/" + READINGS_GLOB))
    wide_in_scope = in_scope(raw, scope).count()
    readings = silver_readings(raw, scope).cache()
    n_long = readings.count()
    if not args.skip_contract:
        now_ist = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5, minutes=30)
        contract = validate_silver(readings, now_ist)
        print(f"contract: {contract.checked - len(contract.failed)}/{contract.checked} passed")
        contract.raise_if_failed()   # nothing is written if the batch breaks the contract
    mode = write_readings(spark, readings, args.full_refresh)
    readings.unpersist()
    record_health(spark, run_id, "silver_readings", wide_in_scope, n_long, t0)
    print(f"silver.readings_long: {wide_in_scope:,} wide rows in scope -> {n_long:,} long rows "
          f"({mode}, {time.time() - t0:.0f}s)")

    t1 = time.time()
    dim = station_dim(spark, raw).cache()
    n_dim = dim.count()
    dim.write.format("delta").mode("overwrite").option("overwriteSchema", "true") \
        .save(uri(silver("station_dim")))
    record_health(spark, run_id, "silver_station_dim", n_dim, n_dim, t1)
    no_coords = dim.where("lat IS NULL").select("station_name").collect()
    print(f"silver.station_dim: {n_dim} stations, {len(no_coords)} without coordinates "
          f"{[r.station_name for r in no_coords]}")
    spark.stop()


if __name__ == "__main__":
    main()
