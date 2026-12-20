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


def test_a_month_run_also_needs_the_context_after_it(spark):
    """R05's Hampel window is centred, so the last hours of a period need what follows.

    A level step at 23:00 on the 31st is not a spike. Seen with only January's data the
    window ahead is empty, the median stays at the old level, and the step reads as a
    5-sigma outlier. Seen with February's first hours the median has moved with the level
    and nothing fires. The flags a month run writes must match the full run, so the job
    reads CONTEXT_HOURS on both sides.
    """
    from pyspark.sql import functions as F

    from engine.rules.basic import r05_hampel

    step = datetime(2024, 1, 31, 23)
    rows = []
    for i in range(144):                      # 20:00 Jan 30 → 07:45 Feb 1
        ts = datetime(2024, 1, 30, 20) + timedelta(minutes=15 * i)
        v = (300.0 if ts >= step else 40.0) + (i % 2) * 2.0   # jitter keeps MAD > 0
        rows.append(("A", ts, "PM2.5", v, ts.date(), ts.year, ts.month))
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double, service_date_ist date, "
                                     "year int, month int")
    cfg = load_rules()["R05_hampel"]
    feb = datetime(2024, 2, 1)

    def at_step(frame):
        return frame.where(F.col("ts_ist") == ntz(step)).count()

    full = at_step(r05_hampel(df, cfg, None))
    with_context = at_step(r05_hampel(
        df.where(F.col("ts_ist") < ntz(feb + timedelta(hours=CONTEXT_HOURS))), cfg, None))
    no_context = at_step(r05_hampel(df.where(F.col("ts_ist") < ntz(feb)), cfg, None))

    assert full == with_context == 0      # a step is not a spike
    assert no_context == 1                # ... unless the window ahead is missing
