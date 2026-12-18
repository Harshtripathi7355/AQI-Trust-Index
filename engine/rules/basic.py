"""R01–R04: single-station rules. Windows are per station × parameter, ordered by ts_ist."""

from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

from engine.rules import RuleConfig, to_flags

SLOT_SECONDS = 15 * 60


def _subset(df: DataFrame, cfg: RuleConfig) -> DataFrame:
    return df.where(F.col("parameter").isin(list(cfg.applies_to))) if cfg.applies_to else df


def runs(df: DataFrame, same: str, break_on_change: bool = False) -> DataFrame:
    """Gaps-and-islands: label consecutive readings (no missing slot) where `same` holds.

    Adds run_id; a run breaks when the condition is false, a 15-min slot is missing, or
    (break_on_change) the value differs from the previous reading.
    """
    w = Window.partitionBy("station_id", "parameter").orderBy("ts_ist")
    secs = F.unix_timestamp(F.col("ts_ist").cast("timestamp"))
    prev_secs = F.lag(secs).over(w)
    cond = F.expr(same)
    df = df.withColumn("_cond", cond).withColumn(
        "_new", ~F.col("_cond")
        | F.lag("_cond").over(w).isNull() | ~F.lag("_cond").over(w)
        | (secs - prev_secs != SLOT_SECONDS)
        | (F.lit(break_on_change) & (F.col("value") != F.lag("value").over(w))))
    return df.withColumn("run_id", F.sum(F.col("_new").cast("int")).over(
        w.rowsBetween(Window.unboundedPreceding, 0)))


def r01_completeness(df: DataFrame, cfg: RuleConfig) -> DataFrame:
    p = cfg.params
    daily = (_subset(df, cfg).groupBy("station_id", "parameter", "service_date_ist")
             .agg(F.count("*").alias("n")))
    low = daily.where(F.col("n") < p["min_share"] * p["expected_per_day"])
    low = low.withColumn("ts_ist", F.col("service_date_ist").cast("timestamp_ntz"))
    return to_flags(low, cfg, F.struct(F.col("n").alias("readings"),
                                       F.lit(p["expected_per_day"]).alias("expected")))


def _flag_long_runs(df: DataFrame, cfg: RuleConfig, same: str, min_hours: float,
                    extra=None) -> DataFrame:
    r = runs(df, same, break_on_change=True).where("_cond")
    per_run = Window.partitionBy("station_id", "parameter", "run_id")
    r = (r.withColumn("_hours", (F.count("*").over(per_run)) * SLOT_SECONDS / 3600.0)
         .withColumn("_start", F.min("ts_ist").over(per_run)))
    if extra is not None:
        r = extra(r)
    r = r.where(F.col("_hours") >= min_hours)
    return to_flags(r, cfg, F.struct(F.col("value"), F.col("_hours").alias("run_hours"),
                                     F.col("_start").cast("string").alias("run_start")))


def r02_zero_run(df: DataFrame, cfg: RuleConfig) -> DataFrame:
    return _flag_long_runs(_subset(df, cfg), cfg, "value = 0", cfg.params["min_hours"])


def r02_ceiling(df: DataFrame, cfg: RuleConfig) -> DataFrame:
    hit = _subset(df, cfg).where(F.col("value") >= cfg.params["ceiling"])
    return to_flags(hit, cfg, F.struct(F.col("value"),
                                       F.lit(cfg.params["ceiling"]).alias("ceiling")))


def value_resolution(df: DataFrame) -> DataFrame:
    """Per station × parameter × month: smallest step between distinct values, and median."""
    month = F.date_trunc("month", F.col("ts_ist").cast("timestamp"))
    d = df.withColumn("_month", month)
    vals = d.select("station_id", "parameter", "_month", "value").distinct()
    w = Window.partitionBy("station_id", "parameter", "_month").orderBy("value")
    step = vals.withColumn("_step", F.col("value") - F.lag("value").over(w))
    res = step.groupBy("station_id", "parameter", "_month").agg(
        F.min(F.when(F.col("_step") > 0, F.col("_step"))).alias("resolution"))
    med = d.groupBy("station_id", "parameter", "_month").agg(
        F.percentile_approx("value", 0.5).alias("median_value"))
    return res.join(med, ["station_id", "parameter", "_month"])


def r03_flatline(df: DataFrame, cfg: RuleConfig) -> DataFrame:
    p = cfg.params
    sub = _subset(df, cfg)
    w = Window.partitionBy("station_id", "parameter").orderBy("ts_ist")
    # "same as previous" (zeros are R02's job)
    sub = sub.withColumn("_prev", F.lag("value").over(w))
    res = value_resolution(sub)

    def coarse_filter(r):
        r = r.withColumn("_month", F.date_trunc("month", F.col("ts_ist").cast("timestamp")))
        r = r.join(F.broadcast(res), ["station_id", "parameter", "_month"], "left")
        rel = F.col("resolution") / F.greatest(F.col("median_value"), F.lit(1e-9))
        return r.where(F.col("resolution").isNull() | (rel <= p["max_relative_resolution"]))

    # A run starts at the first reading of a flat stretch: include it by testing equality
    # with either neighbour.
    sub = sub.withColumn("_next", F.lead("value").over(w))
    same = "value <> 0 AND (value = _prev OR value = _next)"
    return _flag_long_runs(sub, cfg, same, p["min_hours"], extra=coarse_filter)


def r04_pm25_gt_pm10(df: DataFrame, cfg: RuleConfig) -> DataFrame:
    p = cfg.params
    pm = (df.where(F.col("parameter").isin("PM2.5", "PM10"))
          .groupBy("station_id", "ts_ist").pivot("parameter", ["PM2.5", "PM10"]).agg(
              F.first("value")))
    pm = pm.withColumnRenamed("PM2.5", "pm25").withColumnRenamed("PM10", "pm10")
    pm = pm.where(F.col("pm25").isNotNull() & F.col("pm10").isNotNull())
    pm = pm.withColumn("parameter", F.lit("PM2.5")).withColumn("value", F.col("pm25"))
    same = f"pm25 > pm10 * (1 + {float(p['tolerance'])})"
    r = runs(pm, same).where("_cond")
    per_run = Window.partitionBy("station_id", "parameter", "run_id")
    r = r.withColumn("_n", F.count("*").over(per_run)).where(
        F.col("_n") >= p["min_consecutive_readings"])
    return to_flags(r, cfg, F.struct("pm25", "pm10", F.col("_n").alias("run_readings")))


def r05_hampel(df: DataFrame, cfg: RuleConfig, edges: DataFrame | None = None) -> DataFrame:
    """Hampel filter: a reading far from the median of its own ±half_window_hours neighbourhood.

    Flags when |x − median| > n_sigmas × 1.4826 × MAD and the gap exceeds min_abs_diff, so a
    quiet series (tiny MAD) does not flag noise. MAD = 0 (flat neighbourhood) is left to R03.

    Regional guard (with edges): a citywide event (Diwali) moves every station at once, so a
    candidate is dropped when its neighbours departed in the same direction by at least
    regional_share as much. Compared in log space, so a station falling to a tenth of normal
    while its neighbours hold steady is still flagged — a plain ratio comparison silently
    dropped those (the v2 bug).

    v4: the guard measures that departure against a *long* baseline median
    (regional_baseline_hours), not the same ±half_window_hours median used to pick candidates.
    With the short median a citywide spike sits inside every neighbour's own window and lifts
    the very median it is compared against, so the neighbours looked unmoved and the guard
    almost never fired: on Diwali 2024 it dropped 24% of candidates against 9% on an ordinary
    night. Measured against a ±12 h median, which a 2–3 h event cannot contaminate, it drops
    81% on Diwali against 22% on an ordinary night.
    """
    p = cfg.params
    secs = int(p["half_window_hours"] * 3600)
    sub = _subset(df, cfg).withColumn("_t", F.col("ts_ist").cast("timestamp").cast("long"))
    w = (Window.partitionBy("station_id", "parameter").orderBy("_t")
         .rangeBetween(-secs, secs))
    med = sub.withColumn("_med", F.percentile_approx("value", 0.5, 200).over(w)) \
             .withColumn("_n", F.count("value").over(w)) \
             .withColumn("_dev", F.abs(F.col("value") - F.col("_med")))
    mad = med.withColumn("_mad", F.percentile_approx("_dev", 0.5, 200).over(w))
    min_abs = F.create_map(*[x for k, v in p["min_abs_diff"].items()
                             for x in (F.lit(k), F.lit(float(v)))])[F.col("parameter")]
    hit = mad.where(
        (F.col("_n") >= p["min_points"]) & (F.col("_mad") > 0)
        & (F.col("_dev") > p["n_sigmas"] * 1.4826 * F.col("_mad"))
        & (F.col("_dev") > F.coalesce(min_abs, F.lit(0.0))))
    if edges is not None and p.get("regional_share"):
        floor = F.lit(1e-6)
        bsecs = int(p.get("regional_baseline_hours", p["half_window_hours"]) * 3600)
        wb = (Window.partitionBy("station_id", "parameter").orderBy("_t")
              .rangeBetween(-bsecs, bsecs))
        base = mad.withColumn("_bmed", F.percentile_approx("value", 0.5, 200).over(wb))
        lr = F.log(F.greatest(F.col("value"), floor)) - F.log(F.greatest(F.col("_bmed"), floor))
        nb = base.select(F.col("station_id").alias("neighbour_id"), "ts_ist", "parameter",
                         lr.alias("_nlr"))
        keys = ["station_id", "ts_ist", "parameter"]
        regional = (hit.select(*keys).join(F.broadcast(edges), "station_id")
                    .join(nb, ["neighbour_id", "ts_ist", "parameter"])
                    .groupBy(*keys).agg(F.percentile_approx("_nlr", 0.5).alias("_rlr")))
        own = base.select(*keys, lr.alias("_slr"))
        hit = hit.join(regional, keys, "left").join(own, keys, "left")
        same_way = F.signum("_rlr") == F.signum("_slr")
        regional_event = same_way & (F.abs("_rlr") >= p["regional_share"] * F.abs("_slr"))
        hit = hit.where(F.col("_rlr").isNull() | ~regional_event)
    return to_flags(hit, cfg, F.struct(F.col("value"), F.col("_med").alias("median"),
                                       F.col("_mad").alias("mad")))


RULES = {
    "R01_completeness": r01_completeness,
    "R02_zero_run": r02_zero_run,
    "R02_ceiling": r02_ceiling,
    "R03_flatline": r03_flatline,
    "R04_pm25_gt_pm10": r04_pm25_gt_pm10,
}
