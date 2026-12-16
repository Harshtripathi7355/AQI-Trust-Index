"""Silver transformations on tiny synthetic frames. Each test pins one Phase 0 finding."""

from __future__ import annotations

import datetime as dt

import pytest
from chispa import assert_df_equality
from pyspark.sql import Row
from pyspark.sql import functions as F

from engine.scope import Area, Scope
from engine.silver import (
    SOURCE_SCHEMA,
    add_time_columns,
    dedupe_latest,
    in_scope,
    require_utc_session,
    silver_readings,
    to_long,
)

UTC = dt.timezone.utc


def wide_row(**overrides):
    base = {f.name: None for f in SOURCE_SCHEMA.fields}
    base.update({"Station ID": "site_1", "State": "Delhi", "City": "Delhi",
                 "Station Name": "Test, Delhi - DPCC",
                 "Timestamp": dt.datetime(2024, 1, 1, 0, 0, tzinfo=UTC)})
    base.update(overrides)
    return base


def wide_df(spark, rows):
    return spark.createDataFrame([wide_row(**r) for r in rows], SOURCE_SCHEMA)


def test_published_clock_is_ist_wall_time_and_never_shifts_the_day(spark):
    # Labelled 23:45 "UTC" is 23:45 IST (domain_notes §7). Adding +5:30 would move it to
    # 05:15 next day, which is exactly the bug this guards against.
    df = add_time_columns(wide_df(spark, [
        {"Timestamp": dt.datetime(2024, 1, 1, 0, 0, tzinfo=UTC)},
        {"Timestamp": dt.datetime(2024, 1, 1, 23, 45, tzinfo=UTC)},
    ]))
    got = df.select("ts_ist", "ts_utc", "service_date_ist", "year", "month").orderBy("ts_ist")
    rows = got.collect()
    assert rows[0].ts_ist == dt.datetime(2024, 1, 1, 0, 0)
    assert rows[1].ts_ist == dt.datetime(2024, 1, 1, 23, 45)
    assert [r.service_date_ist for r in rows] == [dt.date(2024, 1, 1)] * 2
    # true UTC instant = IST - 5:30 (collected as naive datetime in the driver's zone, so
    # compare via a UTC-formatted string instead)
    utc = df.orderBy("ts_ist").select(
        F.date_format("ts_utc", "yyyy-MM-dd HH:mm").alias("u")).collect()
    assert [r.u for r in utc] == ["2023-12-31 18:30", "2024-01-01 18:15"]
    assert (rows[0].year, rows[0].month) == (2024, 1)


def test_ts_ist_is_timezone_free(spark):
    df = add_time_columns(wide_df(spark, [{}]))
    assert dict(df.dtypes)["ts_ist"] == "timestamp_ntz"


def test_to_long_drops_nulls_and_attaches_canonical_units(spark):
    df = wide_df(spark, [{"PM2.5 (µg/m³)": 50.0, "CO (mg/m³)": 1.2, "NOx (ppb)": 30.0}])
    long = to_long(df.drop("State", "City", "Station Name"))
    got = {r.parameter: (r.value, r.unit_original, r.unit_std, r.value_std)
           for r in long.collect()}
    assert got == {
        "PM2.5": (50.0, "µg/m³", "ug/m3", 50.0),
        "CO": (1.2, "mg/m³", "mg/m3", 1.2),
        "NOx": (30.0, "ppb", "ppb", 30.0),
    }


def test_dedupe_keeps_most_recent_ingest(spark):
    rows = [
        Row(station_id="s", ts_ist=dt.datetime(2024, 1, 1), parameter="PM2.5", value=10.0,
            ingest_date=dt.date(2026, 1, 1), source_file="a.parquet"),
        Row(station_id="s", ts_ist=dt.datetime(2024, 1, 1), parameter="PM2.5", value=12.0,
            ingest_date=dt.date(2026, 2, 1), source_file="a.parquet"),
        Row(station_id="s", ts_ist=dt.datetime(2024, 1, 1), parameter="PM10", value=20.0,
            ingest_date=dt.date(2026, 1, 1), source_file="a.parquet"),
    ]
    df = spark.createDataFrame(rows)
    got = dedupe_latest(df).orderBy("parameter")
    expected = spark.createDataFrame([rows[2], rows[1]]).orderBy("parameter")
    assert_df_equality(got, expected, ignore_nullable=True)


def test_scope_trims_padded_city_names_and_excludes_others(spark):
    scope = Scope("t", (2024,), (Area("Delhi"), Area("Haryana", ("Gurugram", "Palwal"))))
    df = wide_df(spark, [
        {"Station ID": "d", "State": "Delhi", "City": "Delhi"},
        {"Station ID": "g", "State": "Haryana", "City": "Gurugram"},
        {"Station ID": "p", "State": "Haryana", "City": "Palwal "},   # as published
        {"Station ID": "h", "State": "Haryana", "City": "Hisar"},
        {"Station ID": "n", "State": "Uttar Pradesh", "City": "Gurugram"},
    ])
    got = sorted(r["Station ID"] for r in in_scope(df, scope).collect())
    assert got == ["d", "g", "p"]


def test_silver_readings_end_to_end_shape(spark):
    scope = Scope("t", (2024,), (Area("Delhi"),))
    raw = wide_df(spark, [
        {"PM2.5 (µg/m³)": 40.0, "PM10 (µg/m³)": 90.0},
        {"Station ID": "x", "State": "Punjab", "City": "Amritsar", "PM2.5 (µg/m³)": 1.0},
    ]).withColumn("source_file", F.lit("f.parquet")).withColumn(
        "ingest_date", F.lit(dt.date(2026, 12, 14)))
    out = silver_readings(raw, scope)
    assert out.count() == 2
    assert {r.parameter for r in out.collect()} == {"PM2.5", "PM10"}
    assert out.where("station_id = 'x'").count() == 0


def test_non_utc_session_is_refused(spark):
    spark.conf.set("spark.sql.session.timeZone", "Asia/Kolkata")
    try:
        with pytest.raises(RuntimeError, match="UTC"):
            require_utc_session(spark)
    finally:
        spark.conf.set("spark.sql.session.timeZone", "UTC")
