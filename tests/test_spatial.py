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


def test_r06_v3_ignores_a_steady_offset_but_catches_a_departure(spark):
    """A kerbside station reliably reading 3x its neighbours is a siting fact, not a fault, and
    v2 flagged it every time. v3 compares against the station's own usual relation, so the
    steady offset is unremarkable and only a departure from it fires."""
    from datetime import datetime, timedelta

    from engine.rules import load_rules
    from engine.rules.spatial import r06_spatial

    t0 = datetime(2024, 1, 1)
    n = 96 * 20            # 20 days, so every hour-of-day bucket clears min_baseline_points
    spike_at = 96 * 10
    rows = []
    for i in range(n):
        base = 40.0 + (i % 7)
        for s_id in ["B", "C", "D"]:                  # neighbours sit at the background
            rows.append((s_id, t0 + timedelta(minutes=15 * i), "NO2", base))
        mult = 3.0 if i != spike_at else 12.0         # A is always 3x; once it jumps to 12x
        rows.append(("A", t0 + timedelta(minutes=15 * i), "NO2", base * mult))
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double")
    edges = spark.createDataFrame([(a, b, 1.0) for a in "ABCD" for b in "ABCD" if a != b],
                                  "station_id string, neighbour_id string, distance_km double")

    cfg = load_rules()["R06_spatial"]
    assert cfg.params["offset"]["NO2"] == 10
    flags = r06_spatial(df, cfg, edges).collect()
    hits = {(f.station_id, f.ts_ist) for f in flags}
    assert hits == {("A", t0 + timedelta(minutes=15 * spike_at))}, (
        "only the departure from A's own 3x baseline should flag, not the baseline itself")


def test_r10_flags_a_damped_station_but_not_a_calm_neighbourhood(spark):
    """The gap the validation sample found: a station whose level is plausible and whose value
    keeps changing, so neither R06 nor R03 fires, but which barely responds while its
    neighbours swing. And the converse: when nobody moves, nobody is at fault."""
    import math
    from datetime import datetime, timedelta

    from engine.rules import load_rules
    from engine.rules.spatial import r10_damped

    t0 = datetime(2024, 1, 1)

    def rows_for(day_offset: int, station_amp: float, neighbour_amp: float):
        out = []
        for i in range(96):
            t = t0 + timedelta(days=day_offset, minutes=15 * i)
            wave = math.sin(2 * math.pi * i / 96)
            out.append(("A", t, "NO2", 40.0 + station_amp * wave))
            for s_id in ["B", "C", "D"]:
                out.append((s_id, t, "NO2", 40.0 + neighbour_amp * wave * (1 + 0.05 * ord(s_id))))
        return out

    rows = rows_for(0, 1.0, 30.0)      # day 0: A barely moves, neighbours swing
    rows += rows_for(1, 1.0, 1.2)      # day 1: nobody moves -- a calm day, not a fault
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                     "parameter string, value double")
    edges = spark.createDataFrame([(a, b, 1.0) for a in "ABCD" for b in "ABCD" if a != b],
                                  "station_id string, neighbour_id string, distance_km double")
    flags = r10_damped(df, load_rules()["R10_damped"], edges).collect()
    assert [(f.station_id, f.ts_ist.date()) for f in flags] == [("A", t0.date())]
