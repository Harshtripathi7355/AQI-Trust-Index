"""R07: slow drift or bias against neighbours, with the season taken out.

The station/neighbour ratio is seasonal (docs/domain_notes.md §7), so a raw ratio trend is
not drift. Steps, at daily resolution:
1. Daily median per station × parameter, for days with ≥ min_slots readings.
2. Neighbour median of those daily medians (≥ min_neighbours).
3. lr = ln((station + k) / (neighbours + k)), k a per-parameter offset so near-zero
   concentrations (night O3, clean-day NO2) do not make huge ratios;
   clim = the station's median lr for that calendar month
   over all years; d = lr − clim.
4. Rolling median of d over a centred window of window_days//2 on each side (so 31 days
   for window_days: 30); a day is flagged when |rolling| ≥ ln(min_ratio)
   with ≥ min_valid_days in the window.
Limit (v1): the climatology includes any drift itself, so a drift lasting most of the record
is damped. Needs ≥ 2 years of history to mean anything.
"""

from __future__ import annotations

import math

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from engine.rules import RuleConfig, to_flags

FLOOR = 1e-3


def daily_medians(df: DataFrame, min_slots: int) -> DataFrame:
    return (df.groupBy("station_id", "parameter", "service_date_ist")
            .agg(F.percentile_approx("value", 0.5).alias("dmed"), F.count("*").alias("n"))
            .where(F.col("n") >= min_slots).drop("n"))


def r07_drift(df: DataFrame, cfg: RuleConfig, edges: DataFrame) -> DataFrame:
    p = cfg.params
    sub = df.where(F.col("parameter").isin(list(cfg.applies_to))) if cfg.applies_to else df
    d = daily_medians(sub, p["min_slots"])
    keys = ["station_id", "parameter", "service_date_ist"]
    nb = d.select(F.col("station_id").alias("neighbour_id"), "parameter", "service_date_ist",
                  F.col("dmed").alias("nv"))
    nmed = (d.join(F.broadcast(edges), "station_id")
            .join(nb, ["neighbour_id", "parameter", "service_date_ist"])
            .groupBy(*keys).agg(F.percentile_approx("nv", 0.5).alias("nmed"),
                                F.count("*").alias("n_nb"))
            .where(F.col("n_nb") >= p["min_neighbours"]))
    k = F.create_map(*[x for kk, v in p["offset"].items()
                       for x in (F.lit(kk), F.lit(float(v)))])[F.col("parameter")]
    k = F.coalesce(k, F.lit(FLOOR))
    x = (d.join(nmed, keys)
         .withColumn("lr", F.log(F.greatest(F.col("dmed") + k, F.lit(FLOOR)))
                     - F.log(F.greatest(F.col("nmed") + k, F.lit(FLOOR))))
         .withColumn("mon", F.month("service_date_ist")))
    clim = Window.partitionBy("station_id", "parameter", "mon")
    x = x.withColumn("dev", F.col("lr") - F.percentile_approx("lr", 0.5).over(clim))
    # Centred, so the window spans 2*half+1 days: window_days 30 gives 31. Kept as is --
    # a centred window of an even width has no honest centre -- but said plainly, because
    # "window_days: 30" reads like 30 and the extra day is real.
    half = int(p["window_days"]) // 2
    roll = (Window.partitionBy("station_id", "parameter")
            .orderBy(F.col("service_date_ist").cast("timestamp").cast("long"))
            .rangeBetween(-half * 86400, half * 86400))
    x = (x.withColumn("rdev", F.percentile_approx("dev", 0.5).over(roll))
         .withColumn("nwin", F.count("dev").over(roll)))
    hit = x.where((F.col("nwin") >= p["min_valid_days"])
                  & (F.abs("rdev") >= math.log(p["min_ratio"])))
    hit = hit.withColumn("ts_ist", F.col("service_date_ist").cast("timestamp_ntz"))
    return to_flags(hit, cfg, F.struct(F.round(F.exp("rdev"), 2).alias("deseasonal_ratio"),
                                       F.round("dmed", 2).alias("daily_median"),
                                       F.round("nmed", 2).alias("neighbour_median"), "n_nb"))
