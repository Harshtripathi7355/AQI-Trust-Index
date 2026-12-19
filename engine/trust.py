"""Daily trust score from flags. Explainable by construction: three components in [0, 1].

completeness = readings / 96
validity     = max(0, 1 − Σ_reading weight(worst non-consistency severity) / readings)
               (null below min_readings_for_checks: too little data to judge; critical is
               weighted above 1.0, so the sum can exceed the reading count)
consistency  = (1 − R06-flagged share) × drift_penalty^[R07 day] × diurnal_penalty^[R09 month]
               (null, and its weight redistributed, when the station has too few neighbours or
                the parameter has no neighbour-based rule)
trust_score  = 100 × weighted mean of the components present
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parents[1]
DAY = ["station_id", "parameter", "service_date_ist"]


def load_trust_config(path: Path = ROOT / "config" / "trust.yaml") -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def grade(score, cfg: dict | None = None):
    g = F.lit("F")
    cfg = cfg or load_trust_config()
    for name, lo in sorted(cfg["grades"].items(), key=lambda kv: kv[1]):
        g = F.when(score >= lo, F.lit(name)).otherwise(g)
    return F.when(score.isNull(), F.lit(None)).otherwise(g)


def trust_daily(readings: DataFrame, flags: DataFrame, drift: DataFrame,
                with_neighbours: DataFrame, cfg: dict | None = None) -> DataFrame:
    """readings: station_id, ts_ist, parameter, service_date_ist.
    flags: gold.quality_flags rows. drift: gold.drift_flags rows (station-day).
    with_neighbours: station_id of stations with enough neighbours for R06/R07/R09; others
    get consistency = null and are scored on the other two components."""
    cfg = cfg or load_trust_config()
    w = cfg["weights"]
    readings = readings.where(F.col("parameter").isin(cfg["scored_parameters"]))
    flags = flags.withColumn("service_date_ist", F.to_date("ts_ist"))
    counts = readings.groupBy(*DAY).agg(F.count("*").alias("n"))

    sev = F.create_map(*[x for k, v in cfg["severity_weight"].items()
                         for x in (F.lit(k), F.lit(float(v)))])[F.col("severity")]
    # R10 is excluded here for the same reason as R07 and R09: it is a verdict on a whole
    # station-day, not on one reading. Left in the per-reading sum it was worth 0.5/96 of
    # validity -- 0.2 points of trust for a sensor that had stopped responding entirely -- and
    # because it is stamped at midnight, which is a real 15-minute slot, F.max(sev) silently
    # absorbed it whenever another rule also flagged 00:00. It is applied to consistency below.
    per_reading = (flags.where(~F.col("rule_id").isin(*cfg["consistency_rules"], "R09_diurnal",
                                                      "R01_completeness", "R10_damped"))
                   .groupBy(*DAY, "ts_ist").agg(F.max(sev).alias("w")))
    validity = per_reading.groupBy(*DAY).agg(F.sum("w").alias("bad_w"))

    spatial = (flags.where(F.col("rule_id").isin(*cfg["consistency_rules"]))
               .select(*DAY, "ts_ist").distinct()
               .groupBy(*DAY).agg(F.count("*").alias("n_spatial")))
    damped = (flags.where(F.col("rule_id") == "R10_damped")
              .select("station_id", "parameter", F.to_date("ts_ist").alias("service_date_ist"))
              .distinct().withColumn("damped", F.lit(True)))
    drift_days = drift.select("station_id", "parameter",
                              F.to_date("ts_ist").alias("service_date_ist")).distinct() \
        .withColumn("drift", F.lit(True))
    diurnal = (flags.where(F.col("rule_id") == "R09_diurnal")
               .select("station_id", "parameter",
                       F.date_trunc("month", F.col("ts_ist").cast("timestamp")).alias("m"))
               .distinct().withColumn("diurnal", F.lit(True)))
    reasons = (flags.groupBy(*DAY, "rule_id").agg(F.count("*").alias("c"))
               .groupBy(*DAY).agg(F.slice(F.transform(
                   F.sort_array(F.collect_list(F.struct(-F.col("c"), F.col("rule_id")))),
                   lambda s: s["rule_id"]), 1, 3).alias("top_reasons")))

    d = (counts.join(validity, DAY, "left").join(spatial, DAY, "left")
         .join(drift_days, DAY, "left").join(damped, DAY, "left")
         .withColumn("m", F.date_trunc("month", F.col("service_date_ist").cast("timestamp")))
         .join(diurnal, ["station_id", "parameter", "m"], "left")
         .join(reasons, DAY, "left")
         .join(with_neighbours.select("station_id").distinct()
               .withColumn("has_nb", F.lit(True)), "station_id", "left"))
    n = F.col("n")
    enough = n >= cfg["min_readings_for_checks"]
    d = d.withColumn("completeness", F.least(n / cfg["expected_readings"], F.lit(1.0)))
    # Clamped at 0: with critical weighted above 1.0, bad_w can exceed the reading count, and a
    # negative validity would make the weighted mean meaningless rather than merely bad.
    d = d.withColumn("validity",
                     F.when(enough, F.greatest(
                         F.lit(0.0), 1 - F.coalesce(F.col("bad_w"), F.lit(0.0)) / n)))
    cons = 1 - F.coalesce(F.col("n_spatial"), F.lit(0)) / n
    cons = cons * F.when(F.col("drift"), cfg["drift_penalty"]).otherwise(1.0)
    cons = cons * F.when(F.col("damped"), cfg["damped_penalty"]).otherwise(1.0)
    cons = cons * F.when(F.col("diurnal"), cfg["diurnal_penalty"]).otherwise(1.0)
    checked = F.col("parameter").isin(cfg["consistency_parameters"])
    d = d.withColumn("consistency", F.when(F.col("has_nb") & checked & enough, cons))
    num = (w["completeness"] * F.col("completeness")
           + w["validity"] * F.coalesce(F.col("validity"), F.lit(0.0))
           + w["consistency"] * F.coalesce(F.col("consistency"), F.lit(0.0)))
    den = (w["completeness"]
           + F.when(F.col("validity").isNotNull(), F.lit(w["validity"])).otherwise(0.0)
           + F.when(F.col("consistency").isNotNull(), F.lit(w["consistency"])).otherwise(0.0))
    d = d.withColumn("trust_score", F.round(100 * num / den, 1))
    d = d.withColumn("grade", grade(F.col("trust_score"), cfg))
    return d.select(*DAY, "n", F.round("completeness", 3).alias("completeness"),
                    F.round("validity", 3).alias("validity"),
                    F.round("consistency", 3).alias("consistency"), "trust_score", "grade",
                    F.coalesce("top_reasons", F.array().cast("array<string>"))
                    .alias("top_reasons"))
