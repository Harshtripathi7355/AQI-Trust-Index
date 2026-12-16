"""The Silver contract passes clean batches and names each broken rule in bad ones."""

from __future__ import annotations

import datetime as dt

from pyspark.sql import functions as F

from engine.contract import validate_silver
from engine.scope import Area, Scope
from engine.silver import SOURCE_SCHEMA, silver_readings

UTC = dt.timezone.utc
NOW_IST = dt.datetime(2026, 12, 14, 12, 0)


def clean_silver(spark):
    base = {f.name: None for f in SOURCE_SCHEMA.fields}
    rows = []
    for minute in (0, 15):
        r = dict(base)
        r.update({"Station ID": "site_1", "State": "Delhi", "City": "Delhi",
                  "Station Name": "Test, Delhi - DPCC",
                  "Timestamp": dt.datetime(2024, 1, 1, 10, minute, tzinfo=UTC),
                  "PM2.5 (µg/m³)": 40.0, "CO (mg/m³)": 1.1})
        rows.append(r)
    raw = (spark.createDataFrame(rows, SOURCE_SCHEMA)
           .withColumn("source_file", F.lit("f.parquet"))
           .withColumn("ingest_date", F.lit(dt.date(2026, 12, 14))))
    return silver_readings(raw, Scope("t", (2024,), (Area("Delhi"),)))


def test_clean_batch_passes(spark):
    result = validate_silver(clean_silver(spark), NOW_IST)
    assert result.success, result.failed
    assert result.checked >= 15


def test_broken_batch_names_each_violation(spark):
    good = clean_silver(spark)
    dup = good.limit(1)
    off_grid = good.limit(1).withColumn("ts_ist", F.col("ts_ist") + F.expr("INTERVAL 7 MINUTES"))
    wrong_unit = (good.where("parameter = 'CO'").limit(1)
                  .withColumn("unit_std", F.lit("ug/m3"))
                  .withColumn("ts_ist", F.col("ts_ist") + F.expr("INTERVAL 30 MINUTES"))
                  .withColumn("service_date_ist", F.to_date("ts_ist")))
    future_ts = F.lit(dt.datetime(2030, 1, 1)).cast("timestamp_ntz")
    future = (good.limit(1).withColumn("ts_ist", future_ts)
              .withColumn("service_date_ist", F.to_date("ts_ist")))
    bad = good.unionByName(dup).unionByName(off_grid).unionByName(wrong_unit).unionByName(future)

    result = validate_silver(bad, NOW_IST)
    assert not result.success
    joined = " ".join(result.failed)
    assert "expect_compound_columns_to_be_unique" in joined
    assert "_minute" in joined
    assert "_unit_ok" in joined
    assert "_ts_ist_epoch" in joined
