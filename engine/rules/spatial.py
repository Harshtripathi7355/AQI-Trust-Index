"""R06: a reading far from its neighbours at the same timestamp."""

from __future__ import annotations

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from engine.rules import RuleConfig, to_flags


def _param_map(d: dict | None, default: float = 0.0):
    """{parameter: number} -> a Spark expression keyed on the parameter column."""
    out = F.lit(default)
    for k, v in (d or {}).items():
        out = F.when(F.col("parameter") == k, F.lit(float(v))).otherwise(out)
    return out


def r06_spatial(df: DataFrame, cfg: RuleConfig, edges: DataFrame) -> DataFrame:
    """edges: station_id, neighbour_id, distance_km (small → broadcast).

    v3: the comparison is against each station's *usual* relation to its neighbours that month,
    not against parity. Measured against parity, R06 mostly detected siting: 62% of its flags
    were CO and NO2, the two gases with the steepest kerbside gradients, and the worst offenders
    (ITO, Anand Vihar, IGI, CRRI Mathura Road) fired on hundreds of separate days while their
    own data was internally clean — validity 0.999 against a network mean of 0.94. A hand
    labelled sample independently called that population `ok`, putting R06's precision at 56%.
    A monitor beside a trunk road genuinely sees different air from one 10 km away; that is a
    fact about the city, not a fault.

    So the baseline is the median log-ratio to the neighbours over the station-parameter-month,
    and a reading is flagged when it departs from *that*. A kerbside station reliably at 2x is
    unremarkable; the same station at 6x, or suddenly at parity, is not. This splits the work
    cleanly with R07, which asks whether the baseline itself is moving month to month.
    """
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

    # "Expected" = what this station usually reads when its neighbours read nmed.
    if p.get("offset"):
        k = _param_map(p["offset"])
        lr = F.log(F.col("value") + k) - F.log(F.col("nmed") + k)
        # Keyed by hour of day as well as month: a kerbside station is not uniformly 3x its
        # neighbours, it is 3x in the morning peak and near parity at 03:00. A single monthly
        # scalar cannot express that, and the residual kept flagging the peaks -- ITO's NO2
        # only fell 26% with a flat baseline against 55% for NO2 overall. The diurnal *shape*
        # disagreement is still R09's question; this only stops R06 re-asking it.
        bkeys = ["station_id", "parameter", "_m"] + (["_h"] if p.get("baseline_by_hour") else [])
        s = (s.withColumn("_m", F.date_trunc("month", F.col("ts_ist").cast("timestamp")))
             .withColumn("_h", F.hour("ts_ist")))
        base = (s.withColumn("_lr", lr).groupBy(*bkeys)
                .agg(F.percentile_approx("_lr", 0.5).alias("_blr"),
                     F.count("*").alias("_bn")))
        base = base.where(F.col("_bn") >= p.get("min_baseline_points", 1))
        s = s.join(base, bkeys, "left")
        # No baseline (too few points that month) falls back to parity, i.e. v2 behaviour.
        blr = F.coalesce(F.col("_blr"), F.lit(0.0))
        expected = F.greatest((F.col("nmed") + k) * F.exp(blr) - k, F.lit(0.0))
    else:
        expected = F.col("nmed")
    s = s.withColumn("expected", expected)

    scale = F.greatest(1.4826 * F.col("nmad"), F.lit(1e-6))
    s = s.withColumn("z", (F.col("value") - F.col("expected")) / scale)
    ratio = (F.greatest(F.col("value"), F.lit(1e-6))
             / F.greatest(F.col("expected"), F.lit(1e-6)))
    min_diff = F.lit(None).cast("double")
    for param, diff in (p.get("min_abs_diff") or {}).items():
        min_diff = F.when(F.col("parameter") == param, F.lit(float(diff))).otherwise(min_diff)
    s = s.where(F.abs(F.col("value") - F.col("expected")) >= F.coalesce(min_diff, F.lit(0.0)))
    s = s.where((F.abs("z") >= p["z_threshold"])
                & ((ratio >= p["min_ratio"]) | (ratio <= 1 / p["min_ratio"])))
    return to_flags(s, cfg, F.struct(F.col("value"), F.col("nmed").alias("neighbour_median"),
                                     F.round("expected", 1).alias("expected"),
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


def r10_damped(df: DataFrame, cfg: RuleConfig, edges: DataFrame) -> DataFrame:
    """R10: a station-day that barely moves while its neighbours do.

    Found by the hand-labelled validation sample, which missed nothing else: all three
    unflagged days a labeller called faulty were NO2 series with a smooth, low-amplitude,
    almost repeating shape while the neighbours swung freely. No existing rule sees them.
    R03 needs the value to actually repeat, and these drift by a few tenths; R06 needs the
    *level* to be implausible, and the level is fine. What is wrong is the amplitude.

    The measure is the day's standard deviation over the median of the neighbours' same-day
    standard deviations. Across November 2024 that ratio has a median of ~1.0 for every
    parameter, so it is naturally centred and a small value means a real loss of response:
    site_5345's NO2 reads 0.04 against neighbours at 27.8, a ratio of 0.001.

    O3 is excluded. Near traffic, NO titration genuinely flattens ozone, so 17% of O3
    station-days fall under a 0.25 ratio and most of them are chemistry, not instruments.

    One flag per station x parameter x day, at the day's start.
    """
    p = cfg.params
    sub = df.where(F.col("parameter").isin(list(cfg.applies_to))) if cfg.applies_to else df
    d = (sub.withColumn("day", F.to_date("ts_ist"))
         .groupBy("station_id", "parameter", "day")
         .agg(F.stddev("value").alias("sd"), F.count("*").alias("n"))
         .where(F.col("n") >= p["min_slots"]))
    nb = d.select(F.col("station_id").alias("neighbour_id"), "parameter", "day",
                  F.col("sd").alias("_nsd"))
    j = (d.join(F.broadcast(edges), "station_id")
         .join(nb, ["neighbour_id", "parameter", "day"])
         .groupBy("station_id", "parameter", "day", "sd", "n")
         .agg(F.percentile_approx("_nsd", 0.5).alias("nsd"), F.count("*").alias("n_nb"))
         .where(F.col("n_nb") >= p["min_neighbours"]))
    # The neighbours must actually be moving, or a calm day everywhere would flag everyone.
    s = j.where((F.col("nsd") >= _param_map(p["min_neighbour_sd"]))
                & (F.col("sd") < p["max_damping"] * F.col("nsd")))
    s = s.withColumn("ts_ist", F.col("day").cast("timestamp_ntz"))
    return to_flags(s, cfg, F.struct(F.round("sd", 2).alias("sd"),
                                     F.round("nsd", 2).alias("neighbour_sd"),
                                     F.round(F.col("sd") / F.col("nsd"), 3).alias("damping"),
                                     "n_nb"))
