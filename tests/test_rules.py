"""Rules on synthetic series: each flags exactly its planted fault, and nothing on clean data."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from engine.rules import FLAG_COLUMNS, load_rules
from engine.rules.basic import RULES

T0 = dt.datetime(2024, 3, 1, 0, 0)
CFG = load_rules()


def series(values, parameter="PM2.5", station="s1", start=T0):
    return [(station, start + dt.timedelta(minutes=15 * i), parameter, float(v))
            for i, v in enumerate(values) if v is not None]


def frame(spark, rows):
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double")
    return df.selectExpr("*", "to_date(ts_ist) AS service_date_ist")


def run(spark, rule, rows):
    out = RULES[rule](frame(spark, rows), CFG[rule])
    assert out.columns == FLAG_COLUMNS
    return out.collect()


def wiggle(n, base=50.0):
    return [base + (i % 7) * 1.3 for i in range(n)]


def test_config_loads_every_implemented_rule():
    assert set(RULES) <= set(CFG)


def test_r01_flags_only_the_sparse_day(spark):
    day1 = wiggle(96)
    day2 = wiggle(40)          # 40/96 < 75%
    rows = series(day1) + series(day2, start=T0 + dt.timedelta(days=1))
    flags = run(spark, "R01_completeness", rows)
    assert [f.ts_ist.date() for f in flags] == [dt.date(2024, 3, 2)]
    assert json.loads(flags[0].details)["readings"] == 40


def test_r02_zero_run_needs_two_hours(spark):
    vals = wiggle(20) + [0] * 8 + wiggle(10) + [0] * 3 + wiggle(5)   # 2 h zero, then 45 min
    flags = run(spark, "R02_zero_run", series(vals, "CO"))
    assert len(flags) == 8 and all(f.severity == "critical" for f in flags)


def test_r02_ceiling(spark):
    flags = run(spark, "R02_ceiling", series(wiggle(10) + [1000, 1000] + wiggle(3), "PM10"))
    assert len(flags) == 2 and flags[0].severity == "warning"


def test_r03_flags_stuck_sensor(spark):
    vals = wiggle(20) + [43.9] * 30 + wiggle(20)                      # 7.5 h flat
    flags = run(spark, "R03_flatline", series(vals))
    assert len(flags) == 30
    assert json.loads(flags[0].details)["run_hours"] == pytest.approx(7.5)


def test_r03_ignores_hourly_values_repeated_into_quarter_hours(spark):
    hourly = [40 + (h % 5) * 3.1 for h in range(48)]
    vals = [v for v in hourly for _ in range(4)]                      # DPCC pattern
    assert run(spark, "R03_flatline", series(vals)) == []


def test_r03_hourly_repeats_at_fine_resolution_are_not_one_long_run(spark):
    # Regression: "equal to a neighbour" held through 40,40,40,40,41.3,41.3,... so a whole
    # month became one run. Runs must break whenever the value changes.
    hourly = [40.0 + (h % 9) * 0.7 + h * 0.01 for h in range(48)]
    vals = [v for v in hourly for _ in range(4)]
    assert run(spark, "R03_flatline", series(vals)) == []


def test_r03_skips_coarse_resolution_months(spark):
    # CO at 0.1 mg/m³ around 1.0 → resolution 10% of median: a 7 h run is not evidence.
    vals = [1.0, 1.1, 0.9] * 10 + [1.0] * 28 + [1.1, 0.9] * 10
    assert run(spark, "R03_flatline", series(vals, "CO")) == []


def test_r04_needs_sustained_pm25_above_pm10(spark):
    pm10 = [100.0] * 20
    pm25 = [50.0] * 5 + [120.0] * 6 + [50.0] * 4 + [120.0] * 2 + [50.0] * 3
    rows = series(pm25, "PM2.5") + series(pm10, "PM10")
    flags = run(spark, "R04_pm25_gt_pm10", rows)
    assert len(flags) == 6                         # the 2-reading blip is below the minimum


def test_clean_series_raises_nothing(spark):
    rows = series(wiggle(96 * 2), "PM2.5") + series(wiggle(96 * 2, 120), "PM10") \
        + series(wiggle(96 * 2, 1.2), "CO")
    for rule in RULES:
        assert run(spark, rule, rows) == [], rule


def test_r05_hampel_flags_isolated_spike_only(spark):
    from datetime import datetime, timedelta

    from engine.rules import load_rules
    from engine.rules.basic import r05_hampel

    t0 = datetime(2024, 1, 1)
    vals = [50.0 + (i % 5) for i in range(40)]
    vals[20] = 600.0                         # spike
    rows = [("S1", t0 + timedelta(minutes=15 * i), "PM2.5", v) for i, v in enumerate(vals)]
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double")
    flags = r05_hampel(df, load_rules()["R05_hampel"]).collect()
    assert [f.ts_ist for f in flags] == [t0 + timedelta(minutes=300)]


def test_r05_v2_ignores_citywide_spike(spark):
    from datetime import datetime, timedelta

    from engine.rules import load_rules
    from engine.rules.basic import r05_hampel

    t0 = datetime(2024, 1, 1)
    rows = []
    for s in ["A", "B", "C", "D"]:
        for i in range(40):
            v = 50.0 + (i % 5)
            if i == 20:
                v = 600.0 if s != "D" else v      # A, B, C spike together; D stays flat
            rows.append((s, t0 + timedelta(minutes=15 * i), "PM2.5", v))
    rows += [("E", t0 + timedelta(minutes=15 * i), "PM2.5",
              600.0 if i == 20 else 50.0 + (i % 5)) for i in range(40)]
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double")
    edges = spark.createDataFrame(
        [(a, b, 1.0) for a in "ABCD" for b in "ABCD" if a != b]
        + [("E", "D", 1.0), ("E", "F", 1.0)],
        "station_id string, neighbour_id string, distance_km double")
    flags = r05_hampel(df, load_rules()["R05_hampel"], edges).collect()
    # A, B, C: neighbours spiked too → regional, dropped. E: its neighbour D stayed flat → kept.
    assert sorted({f.station_id for f in flags}) == ["E"]


def test_r05_v2_still_flags_a_station_that_falls_alone(spark):
    """The regional guard must not swallow downward excursions: comparing plain ratios made
    a station dropping to a tenth of normal look like a shared event."""
    from datetime import datetime, timedelta

    from engine.rules import load_rules
    from engine.rules.basic import r05_hampel

    t0 = datetime(2024, 1, 1)
    rows = []
    for s in ["A", "B", "C", "D"]:
        for i in range(40):
            v = 300.0 + (i % 5)
            if i == 20 and s == "A":
                v = 20.0                       # A alone collapses; neighbours hold steady
            rows.append((s, t0 + timedelta(minutes=15 * i), "PM2.5", v))
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double")
    edges = spark.createDataFrame([(a, b, 1.0) for a in "ABCD" for b in "ABCD" if a != b],
                                  "station_id string, neighbour_id string, distance_km double")
    flags = r05_hampel(df, load_rules()["R05_hampel"], edges).collect()
    assert [(f.station_id, f.ts_ist) for f in flags] == [("A", t0 + timedelta(minutes=300))]


def test_r05_v4_drops_a_burst_riding_on_a_citywide_rise(spark):
    """The v3 bug this fixes: the guard judged neighbours against the same +/-3 h median used to
    pick candidates. During a slow citywide rise every neighbour's short median tracks the rise,
    so the neighbours look unmoved and the guard never fires. Judged against a +/-12 h median the
    rise is plainly visible in the neighbours too, and the candidate is dropped as regional.
    """
    import copy
    from datetime import datetime, timedelta

    from engine.rules import load_rules
    from engine.rules.basic import r05_hampel

    t0 = datetime(2024, 1, 1)
    n = 240                                   # 60 h at 15 min, so +/-12 h has room

    def level(i: int) -> float:
        # A 10 h citywide plateau: flat on top, so the +/-3 h MAD stays small and the burst is
        # still a candidate, but short enough that a +/-12 h median sits well below it.
        if 110 <= i < 150:
            return 400.0 + (i % 3)
        return 60.0 + (i % 3)

    rows = []
    for s in ["A", "B", "C", "D"]:
        for i in range(n):
            v = level(i)
            if i == 130 and s == "A":
                v = 1500.0                    # A bursts on top of the shared peak
            rows.append((s, t0 + timedelta(minutes=15 * i), "PM2.5", v))
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double")
    edges = spark.createDataFrame([(a, b, 1.0) for a in "ABCD" for b in "ABCD" if a != b],
                                  "station_id string, neighbour_id string, distance_km double")

    cfg = load_rules()["R05_hampel"]
    assert cfg.params["regional_baseline_hours"] == 12
    v4 = {f.station_id for f in r05_hampel(df, cfg, edges).collect()}

    short = copy.deepcopy(cfg)
    short.params["regional_baseline_hours"] = short.params["half_window_hours"]
    v3 = {f.station_id for f in r05_hampel(df, short, edges).collect()}

    assert "A" in v3, "the v3 guard should fail to drop this, which is the bug"
    assert "A" not in v4, "v4 judges the neighbours against a long baseline and drops it"
