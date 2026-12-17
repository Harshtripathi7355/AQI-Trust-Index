from datetime import date, datetime, timedelta

from engine.rules import load_rules
from engine.rules.drift import r07_drift


def test_r07_flags_sustained_bias_not_seasonal_ratio(spark):
    # 4 stations, each with 3 neighbours. A reads 2× its neighbours for the last 60 days of a
    # 400-day series. B reads 1.3× all the time, which is a stable bias, so it is not flagged.
    rows = []
    start = date(2023, 1, 1)
    for day in range(400):
        d = start + timedelta(days=day)
        for s, mult in [("A", 2.0 if day >= 340 else 1.0), ("B", 1.3), ("C", 1.0), ("D", 1.0)]:
            for slot in range(64):
                ts = datetime(d.year, d.month, d.day) + timedelta(minutes=15 * slot)
                rows.append((s, ts, "PM2.5", 50.0 * mult, d))
    df = spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, parameter string,"
                                     " value double, service_date_ist date")
    names = ["A", "B", "C", "D"]
    edges = spark.createDataFrame([(a, b, 1.0) for a in names for b in names if a != b],
                                  "station_id string, neighbour_id string, distance_km double")
    flags = r07_drift(df, load_rules()["R07_drift"], edges).collect()
    stations = {f.station_id for f in flags}
    assert stations == {"A"}
    assert min(f.ts_ist for f in flags) >= datetime(2023, 12, 1)
