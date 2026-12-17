"""A month run with its context window gives the same flags as a run over everything."""

from datetime import datetime, timedelta

from engine.rules import load_rules
from jobs.run_rules import CONTEXT_HOURS, compute_flags, ntz, partitions, period


def test_period_and_partitions():
    assert period(2024, 12) == (datetime(2024, 12, 1), datetime(2025, 1, 1))
    assert partitions(datetime(2024, 11, 30), datetime(2025, 1, 1)) == (
        "((year = 2024 AND month = 11) OR (year = 2024 AND month = 12))")


def test_month_run_with_context_matches_full_run(spark):
    from pyspark.sql import functions as F

    t0 = datetime(2024, 1, 31, 20)
    rows = []
    for i in range(40):                       # 20:00 Jan 31 → 05:45 Feb 1
        ts = t0 + timedelta(minutes=15 * i)
        v = 0.0 if datetime(2024, 1, 31, 23) <= ts < datetime(2024, 2, 1, 1) else 40.0 + i % 3
        rows.append(("A", ts, "PM2.5", v, ts.date(), ts.year, ts.month))
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double, service_date_ist date, "
                                     "year int, month int")
    edges = spark.createDataFrame([], "station_id string, neighbour_id string, "
                                      "distance_km double")
    cfg = load_rules()
    feb = datetime(2024, 2, 1)

    def zero(outputs):
        f = dict(outputs)["R02_zero_run"]
        return sorted(r.ts_ist for r in f.where(F.col("ts_ist") >= ntz(feb)).collect())

    full = zero(compute_flags(df, cfg, edges))
    ctx = df.where(F.col("ts_ist") >= ntz(feb - timedelta(hours=CONTEXT_HOURS)))
    with_context = zero(compute_flags(ctx, cfg, edges, feb))
    no_context = zero(compute_flags(df.where(F.col("ts_ist") >= ntz(feb)), cfg, edges, feb))
    assert full == with_context and len(full) == 4      # 00:00–00:45 of a 2-h zero run
    assert no_context == []                             # a cut run is only 1 h: missed
