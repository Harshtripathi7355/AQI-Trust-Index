"""R06 + neighbour graph: lone spikes fire, region-wide events don't."""

from __future__ import annotations

import datetime as dt

from engine.neighbours import build_edges
from engine.rules import load_rules
from engine.rules.spatial import r06_spatial

CFG = load_rules()["R06_spatial"]
T = [dt.datetime(2024, 11, 1, h) for h in range(6)]


def test_top_up_adds_nearest_within_max_distance_only():
    st = [{"station_id": "a", "lat": "28.60", "lon": "77.20"},
          {"station_id": "b", "lat": "28.65", "lon": "77.20"},    # ~5.6 km
          {"station_id": "c", "lat": "28.71", "lon": "77.20"},    # ~12 km
          {"station_id": "d", "lat": "28.90", "lon": "77.20"}]    # ~33 km
    nb = {n for s, n, _ in build_edges(st, 10, 3, 15) if s == "a"}
    assert nb == {"b", "c"}


def frame(spark, values_by_station):
    rows = [(sid, T[i], "PM2.5", float(v))
            for sid, vals in values_by_station.items() for i, v in enumerate(vals)]
    return spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                       "parameter string, value double")


def edges(spark, ids):
    return spark.createDataFrame([(a, b, 1.0) for a in ids for b in ids if a != b],
                                 "station_id string, neighbour_id string, distance_km double")


def test_lone_spike_is_flagged(spark):
    base = [60, 62, 61, 63, 60, 62]
    data = {"s1": [60, 62, 900, 63, 60, 62], "s2": base, "s3": [58, 61, 64, 60, 59, 63],
            "s4": [61, 60, 62, 64, 61, 60]}
    flags = r06_spatial(frame(spark, data), CFG, edges(spark, list(data))).collect()
    assert [(f.station_id, f.ts_ist) for f in flags] == [("s1", T[2])]


def test_region_wide_event_is_not_flagged(spark):
    data = {s: [60, 62, 800 + k * 40, 300, 120, 80] for k, s in enumerate(["s1", "s2", "s3",
                                                                        "s4"])}
    assert r06_spatial(frame(spark, data), CFG, edges(spark, list(data))).collect() == []


def test_too_few_neighbours_is_not_judged(spark):
    data = {"s1": [60, 62, 900, 63, 60, 62], "s2": [60] * 6, "s3": [61] * 6}
    assert r06_spatial(frame(spark, data), CFG, edges(spark, list(data))).collect() == []


def test_small_absolute_differences_at_low_levels_are_not_flagged(spark):
    # O3 at a park vs roadside: 50 vs ~12 is a 4x ratio but routine chemistry, not a fault.
    data = {"s1": [12, 13, 50, 12, 11, 12], "s2": [12, 12, 12, 13, 12, 12],
            "s3": [11, 12, 13, 12, 12, 11], "s4": [12, 11, 12, 12, 13, 12]}
    rows = [(sid, T[i], "O3", float(v)) for sid, vals in data.items() for i, v in enumerate(vals)]
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, parameter string, "
                                     "value double")
    assert r06_spatial(df, CFG, edges(spark, list(data))).collect() == []


def test_r09_flags_shifted_diurnal_shape(spark):
    import math
    from datetime import datetime, timedelta

    from engine.rules import load_rules
    from engine.rules.spatial import r09_diurnal

    rows = []
    for day in range(28):
        for h in range(24):
            ts = datetime(2024, 2, 1) + timedelta(days=day, hours=h)
            base = 50 + 30 * math.sin(2 * math.pi * h / 24)
            for s in ["B", "C", "D"]:
                rows.append((s, ts, "O3", base))
            rows.append(("A", ts, "O3", 50 + 30 * math.sin(2 * math.pi * (h + 12) / 24)))
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double")
    names = ["A", "B", "C", "D"]
    edges = spark.createDataFrame([(a, b, 1.0) for a in names for b in names if a != b],
                                  "station_id string, neighbour_id string, distance_km double")
    flags = r09_diurnal(df, load_rules()["R09_diurnal"], edges).collect()
    assert [f.station_id for f in flags] == ["A"]
