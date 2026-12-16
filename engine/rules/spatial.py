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
