from datetime import date, datetime, timedelta

from engine.aqi.daily import daily_concentrations

SCHEMA = "station_id string, ts_ist timestamp_ntz, parameter string, value double, " \
         "service_date_ist date"


def test_24h_mean_and_8h_max(spark):
    t0 = datetime(2024, 1, 1)
    rows = []
    for h in range(24):
        for q in range(4):
            ts = t0 + timedelta(hours=h, minutes=15 * q)
            rows.append(("A", ts, "PM2.5", 100.0 if h < 12 else 50.0, date(2024, 1, 1)))
            rows.append(("A", ts, "O3", 200.0 if 10 <= h < 18 else 20.0, date(2024, 1, 1)))
    out = {r.parameter: r for r in daily_concentrations(
        spark.createDataFrame(rows, SCHEMA)).collect()}
    assert out["PM2.5"].conc == 75.0 and out["PM2.5"].hours == 24
    assert out["O3"].conc == 200.0                 # the 10:00–17:00 window
