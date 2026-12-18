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


def test_ceiling_readings_stay_in_the_clean_series(spark):
    """A censored PM reading is a lower bound, not an error: dropping it would delete the
    worst days' highest values and inflate the category-flip headline."""
    from datetime import date as d

    from engine.aqi.daily import trusted

    t0 = datetime(2024, 1, 1)
    rows = [("A", t0, "PM2.5", 1000.0, d(2024, 1, 1)),
            ("A", t0 + timedelta(minutes=15), "PM2.5", 0.0, d(2024, 1, 1))]
    readings = spark.createDataFrame(rows, SCHEMA)
    flags = spark.createDataFrame(
        [("A", t0, "PM2.5", "R02_ceiling", "warning", 1, "{}"),
         ("A", t0 + timedelta(minutes=15), "PM2.5", "R02_zero_run", "critical", 1, "{}")],
        "station_id string, ts_ist timestamp_ntz, parameter string, rule_id string, "
        "severity string, rule_version int, details string")
    drift = spark.createDataFrame([], "station_id string, ts_ist timestamp_ntz, "
                                      "parameter string")
    kept = trusted(readings, flags, drift).collect()
    assert [r.value for r in kept] == [1000.0]
