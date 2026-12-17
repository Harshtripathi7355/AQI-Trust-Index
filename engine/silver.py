"""Bronze → Silver transformations as pure DataFrame functions (unit-tested in tests/).

Silver grain: one row per station × IST timestamp × parameter, non-null values only.
Missing readings are absent rows; R01 measures completeness against the 15-minute grid.

Time handling (docs/domain_notes.md section 7): the source stores timestamps as UTC instants,
but the clock values are IST wall-clock time. With the session time zone forced to UTC:

    ts_ist  = published timestamp read as a wall clock (TIMESTAMP_NTZ, no zone attached)
    ts_utc  = ts_ist interpreted in Asia/Kolkata, converted to a true UTC instant
    service_date_ist = calendar date of ts_ist (the day the NAQI is computed for)
"""

from __future__ import annotations

from pyspark.sql import Column, DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from engine.scope import Scope
from engine.units import PARAMETERS

ID_COLUMNS = ["Station ID", "State", "City", "Station Name", "Timestamp"]

# Explicit source schema: never inferSchema. Column names exactly as published.
SOURCE_SCHEMA = T.StructType(
    [
        T.StructField("Station ID", T.StringType(), True),
        T.StructField("State", T.StringType(), True),
        T.StructField("City", T.StringType(), True),
        T.StructField("Station Name", T.StringType(), True),
        T.StructField("Timestamp", T.TimestampType(), True),
    ]
    + [T.StructField(p.source_column, T.DoubleType(), True) for p in PARAMETERS]
)

SILVER_COLUMNS = [
    "station_id", "ts_ist", "ts_utc", "service_date_ist", "parameter", "value",
    "unit_original", "value_std", "unit_std", "source", "source_file", "ingest_date",
    "year", "month",
]
KEY = ["station_id", "ts_ist", "parameter"]


def require_utc_session(spark: SparkSession) -> None:
    tz = spark.conf.get("spark.sql.session.timeZone")
    if tz != "UTC":
        raise RuntimeError(
            f"spark.sql.session.timeZone is {tz!r}; Silver's time logic assumes UTC "
            "(use engine.spark.get_spark)"
        )


def with_bronze_lineage(df: DataFrame) -> DataFrame:
    """Add source_file and ingest_date from the Bronze path (…/ingest_date=YYYY-MM-DD/f)."""
    path = F.input_file_name()
    return df.withColumn("source_file", F.regexp_extract(path, r"([^/]+)$", 1)).withColumn(
        "ingest_date", F.to_date(F.regexp_extract(path, r"ingest_date=(\d{4}-\d{2}-\d{2})", 1))
    )


def in_scope(df: DataFrame, scope: Scope) -> DataFrame:
    return df.where(F.expr(scope.sql_filter(dialect="spark")))


def add_time_columns(df: DataFrame, ts_col: str = "Timestamp") -> DataFrame:
    ts_ist = F.col(ts_col).cast("timestamp_ntz")
    return (
        df.withColumn("ts_ist", ts_ist)
        .withColumn("ts_utc", F.to_utc_timestamp(ts_ist.cast("timestamp"), "Asia/Kolkata"))
        .withColumn("service_date_ist", F.to_date(ts_ist))
        .withColumn("year", F.year("service_date_ist"))
        .withColumn("month", F.month("service_date_ist"))
    )


def _catalogue(spark: SparkSession) -> DataFrame:
    """The parameter catalogue as a 24-row frame.

    Built with spark.sql, not createDataFrame(list): a local Python list is shipped through a
    Python worker process, whose spawn can time out on a busy machine (see engine/health.py).
    """
    def lit(x: str) -> str:
        return "'" + x.replace("'", "''") + "'"

    values = ", ".join(
        f"({lit(p.source_column)}, {lit(p.code)}, {lit(p.unit_original)}, {lit(p.unit_std)})"
        for p in PARAMETERS)
    return spark.sql(
        f"SELECT * FROM (VALUES {values}) AS t(source_column, parameter, unit_original, "
        "unit_std)")


def _col(name: str) -> Column:
    return F.col("`" + name.replace("`", "``") + "`")


def to_long(df: DataFrame, source: str = "vonter") -> DataFrame:
    """Wide (one column per parameter) → long (one row per non-null reading)."""
    present = [p.source_column for p in PARAMETERS if p.source_column in df.columns]
    keep = [c for c in df.columns if c not in present]
    # Backtick-quote: "PM2.5 (µg/m³)" would otherwise be parsed as struct field `PM2`.`5 ...`.
    long = df.unpivot(
        [_col(c) for c in keep], [_col(c) for c in present], "source_column", "value"
    ).where(F.col("value").isNotNull())
    cat = F.broadcast(_catalogue(df.sparkSession))
    return (
        long.join(cat, "source_column")
        .drop("source_column")
        .withColumnRenamed("Station ID", "station_id")
        .withColumn("value_std", F.col("value"))
        .withColumn("source", F.lit(source))
    )


def dedupe_latest(df: DataFrame) -> DataFrame:
    """Keep one row per key: the most recent ingest (then the latest file name)."""
    w = Window.partitionBy(*KEY).orderBy(F.col("ingest_date").desc(), F.col("source_file").desc())
    return df.withColumn("_rn", F.row_number().over(w)).where("_rn = 1").drop("_rn")


def stations_from(df: DataFrame) -> DataFrame:
    """station_id → trimmed name/state/city as published (one row per distinct combination)."""
    return df.select(
        F.col("Station ID").alias("station_id"),
        F.trim("Station Name").alias("station_name"),
        F.trim("State").alias("state"),
        F.trim("City").alias("city"),
    ).distinct()


def silver_readings(raw: DataFrame, scope: Scope, source: str = "vonter") -> DataFrame:
    require_utc_session(raw.sparkSession)
    df = add_time_columns(in_scope(raw, scope))
    long = to_long(df.drop("State", "City", "Station Name", "Timestamp"), source)
    return dedupe_latest(long).select(*SILVER_COLUMNS)


def merge_condition(keys: list[str] = KEY) -> str:
    return " AND ".join(f"t.{k} = s.{k}" for k in keys)
