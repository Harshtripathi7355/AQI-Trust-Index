"""R06: a reading far from its neighbours at the same timestamp."""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from engine.rules import RuleConfig, to_flags


def r06_spatial(df: DataFrame, cfg: RuleConfig, edges: DataFrame) -> DataFrame:
    """edges: station_id, neighbour_id, distance_km (small → broadcast)."""
    p = cfg.params
    sub = df.where(F.col("parameter").isin(list(cfg.applies_to))) if cfg.applies_to else df
    nb = sub.select(F.col("station_id").alias("neighbour_id"), "ts_ist", "parameter",
                    F.col("value").alias("nv"))
    pairs = (sub.join(F.broadcast(edges), "station_id")
             .join(nb, ["neighbour_id", "ts_ist", "parameter"]))
    keys = ["station_id", "ts_ist", "parameter"]
    med = pairs.groupBy(*keys, "value").agg(
        F.percentile_approx("nv", 0.5).alias("nmed"), F.count("*").alias("n_nb"))
    mad = (pairs.join(med.select(*keys, "nmed"), keys)
           .groupBy(*keys).agg(F.percentile_approx(F.abs(F.col("nv") - F.col("nmed")), 0.5)
                               .alias("nmad")))
    s = med.join(mad, keys).where(F.col("n_nb") >= p["min_neighbours"])
    scale = F.greatest(1.4826 * F.col("nmad"), F.lit(1e-6))
    s = s.withColumn("z", (F.col("value") - F.col("nmed")) / scale)
    ratio = F.greatest(F.col("value"), F.lit(1e-6)) / F.greatest(F.col("nmed"), F.lit(1e-6))
    min_diff = F.lit(None).cast("double")
    for param, diff in (p.get("min_abs_diff") or {}).items():
        min_diff = F.when(F.col("parameter") == param, F.lit(float(diff))).otherwise(min_diff)
    s = s.where(F.abs(F.col("value") - F.col("nmed")) >= F.coalesce(min_diff, F.lit(0.0)))
    s = s.where((F.abs("z") >= p["z_threshold"])
                & ((ratio >= p["min_ratio"]) | (ratio <= 1 / p["min_ratio"])))
    return to_flags(s, cfg, F.struct(F.col("value"), F.col("nmed").alias("neighbour_median"),
                                     F.round("z", 1).alias("z"), "n_nb"))


def r09_diurnal(df: DataFrame, cfg: RuleConfig, edges: DataFrame) -> DataFrame:
    """R09: a station-month whose 24-h shape disagrees with its neighbours' shape.

    Profile = median value per hour of day in the month (hours with ≥ min_days readings).
    Compared to the hour-wise median of the neighbours' profiles by Pearson correlation;
    flagged when corr < max_corr and both profiles have a real shape (coefficient of
    variation ≥ min_cv), since a flat profile correlates with nothing. A clock shift or a
    mislabelled channel breaks the shape even
    when levels look fine. One flag per station × parameter × month (ts_ist = month start).
    """
    p = cfg.params
    sub = df.where(F.col("parameter").isin(list(cfg.applies_to))) if cfg.applies_to else df
    sub = sub.withColumn("m", F.date_trunc("month", F.col("ts_ist").cast("timestamp"))) \
             .withColumn("h", F.hour("ts_ist"))
    prof = (sub.groupBy("station_id", "parameter", "m", "h")
            .agg(F.percentile_approx("value", 0.5).alias("v"),
                 F.countDistinct(F.to_date("ts_ist")).alias("days"))
            .where(F.col("days") >= p["min_days"]).drop("days"))
    nb = prof.select(F.col("station_id").alias("neighbour_id"), "parameter", "m", "h",
                     F.col("v").alias("nv"))
    nprof = (prof.join(F.broadcast(edges), "station_id")
             .join(nb, ["neighbour_id", "parameter", "m", "h"])
             .groupBy("station_id", "parameter", "m", "h", "v")
             .agg(F.percentile_approx("nv", 0.5).alias("nmed"), F.count("*").alias("n_nb"))
             .where(F.col("n_nb") >= p["min_neighbours"]))
    s = (nprof.groupBy("station_id", "parameter", "m")
         .agg(F.corr("v", "nmed").alias("corr"), F.count("*").alias("hours"),
              (F.stddev("nmed") / F.mean("nmed")).alias("ncv"),
              (F.stddev("v") / F.mean("v")).alias("scv"))
         .where((F.col("hours") >= p["min_hours"])
                & (F.col("ncv") >= p["min_cv"]) & (F.col("scv") >= p["min_cv"])
                & (F.col("corr") < p["max_corr"])))
    s = s.withColumn("ts_ist", F.col("m").cast("timestamp_ntz"))
    return to_flags(s, cfg, F.struct(F.round("corr", 2).alias("corr"), "hours"))
