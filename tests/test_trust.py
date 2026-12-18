from datetime import date, datetime, timedelta

from engine.trust import trust_daily

FLAG_SCHEMA = ("station_id string, ts_ist timestamp_ntz, parameter string, rule_id string, "
               "severity string, rule_version int, details string")


def _readings(spark, station, n, parameter="PM2.5"):
    t0 = datetime(2024, 1, 1)
    rows = [(station, t0 + timedelta(minutes=15 * i), parameter, date(2024, 1, 1))
            for i in range(n)]
    return spark.createDataFrame(rows, "station_id string, ts_ist timestamp_ntz, "
                                       "parameter string, service_date_ist date")


def _score(spark, readings, flags, drift=(), nb=("A", "B")):
    f = spark.createDataFrame(list(flags), FLAG_SCHEMA)
    d = spark.createDataFrame(list(drift), FLAG_SCHEMA)
    nbs = spark.createDataFrame([(s,) for s in nb], "station_id string")
    return {r.station_id: r for r in trust_daily(readings, f, d, nbs).collect()}


def test_clean_full_day_scores_100(spark):
    r = _score(spark, _readings(spark, "A", 96), [])["A"]
    assert r.trust_score == 100.0 and r.grade == "A" and r.top_reasons == []


def test_components_and_reasons(spark):
    t0 = datetime(2024, 1, 1)
    flags = ([("A", t0 + timedelta(minutes=15 * i), "PM2.5", "R02_zero_run", "critical", 1, "{}")
              for i in range(24)]
             + [("A", t0 + timedelta(minutes=15 * i), "PM2.5", "R06_spatial", "warning", 1,
                 "{}") for i in range(48)])
    drift = [("A", t0, "PM2.5", "R07_drift", "warning", 2, "{}")]
    r = _score(spark, _readings(spark, "A", 48), flags, drift)["A"]
    assert r.completeness == 0.5
    # 24 of 48 readings critical, weighted 3x, saturates the penalty: 24*3/48 = 1.5, clamped to 0.
    assert r.validity == 0.0
    assert r.consistency == 0.0                   # all 48 R06 → 0, × drift
    assert r.top_reasons[0] == "R06_spatial"
    assert r.trust_score == round(100 * (0.3 * 0.5) / 1.0, 1)


def test_critical_weight_costs_grade_a(spark):
    """At weight 1.0 a day could have 37.5% of its readings flagged physically impossible and
    still grade A, because grade A only needs validity >= 0.625. At 3x the same share fails."""
    t0 = datetime(2024, 1, 1)

    def score_with(share: float):
        k = int(96 * share)
        score_with.k = k
        flags = [("A", t0 + timedelta(minutes=15 * i), "PM2.5", "R04_pm25_gt_pm10", "critical",
                  1, "{}") for i in range(k)]
        return _score(spark, _readings(spark, "A", 96), flags)["A"]

    low = score_with(0.02)                 # a couple of inversions an hour: benign
    assert low.grade == "A", "a handful of inversions must not cost a grade"
    high = score_with(0.20)                # a fifth of the day impossible
    assert high.grade != "A", "20% impossible readings must not grade A"
    assert high.validity == round(1 - score_with.k / 96 * 3, 3)


def test_no_neighbours_reweights(spark):
    r = _score(spark, _readings(spark, "C", 96), [], nb=("A",))["C"]
    assert r.consistency is None and r.trust_score == 100.0


def test_unchecked_parameters_are_not_scored(spark):
    # No rule looks at relative humidity, so it must not appear with a perfect score.
    assert _score(spark, _readings(spark, "A", 96, "RH"), []) == {}


def test_parameter_without_neighbour_rules_has_no_consistency(spark):
    # SO2 has no R06/R07/R09, so consistency is null even though the station has neighbours.
    r = _score(spark, _readings(spark, "A", 96, "SO2"), [])["A"]
    assert r.consistency is None and r.trust_score == 100.0


def test_a_nearly_silent_day_cannot_score_well(spark):
    """4 readings and no flags once scored 71 (grade B): validity and consistency were being
    judged on almost no data. Below min_readings_for_checks only completeness is scored."""
    r = _score(spark, _readings(spark, "A", 4), [])["A"]
    assert r.validity is None and r.consistency is None
    assert r.trust_score == round(100 * 4 / 96, 1) and r.grade == "F"


def test_just_enough_readings_restores_the_checks(spark):
    r = _score(spark, _readings(spark, "A", 32), [])["A"]
    assert r.validity == 1.0 and r.consistency == 1.0
