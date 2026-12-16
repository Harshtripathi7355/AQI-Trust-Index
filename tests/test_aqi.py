import pytest

from engine.aqi.calculator import category, daily_aqi, sub_index


@pytest.mark.parametrize("conc, expected", [(31, 51), (45, 75), (60, 100)])
def test_cpcb_worked_example_pm25(conc, expected):
    # About_AQI.pdf: PM2.5 sub-index 51 at 31, 75 at 45, 100 at 60 µg/m³.
    assert round(sub_index("PM2.5", conc)) == expected


def test_band_edges_and_monotonic():
    assert sub_index("PM10", 0) == 0
    assert sub_index("PM10", 100) == 100
    assert sub_index("PM10", 250) == 200
    xs = [x / 2 for x in range(0, 900)]
    ys = [sub_index("PM2.5", x) for x in xs]
    assert all(b >= a for a, b in zip(ys, ys[1:], strict=False))


def test_open_severe_band_is_capped():
    assert 400 < sub_index("PM2.5", 300) <= 500
    assert sub_index("PM2.5", 5000) == 500


def test_co_in_mg():
    assert round(sub_index("CO", 2.0)) == 100


def test_categories():
    assert [category(x) for x in (50, 51, 201, 401)] == ["Good", "Satisfactory", "Poor",
                                                        "Severe"]


def test_daily_aqi_takes_max_and_names_dominant():
    r = daily_aqi({"PM2.5": 100, "PM10": 180, "NO2": 50},
                  {"PM2.5": 24, "PM10": 24, "NO2": 20})
    assert r.dominant == "PM2.5" and r.aqi == r.sub_indices["PM2.5"] and r.category == "Poor"


def test_sixteen_hour_rule_and_three_pollutants():
    r = daily_aqi({"PM2.5": 100, "PM10": 180, "NO2": 50},
                  {"PM2.5": 24, "PM10": 24, "NO2": 15})
    assert r.aqi is None and "need 3" in r.reason


def test_needs_pm():
    r = daily_aqi({"NO2": 50, "O3": 60, "CO": 1.5}, {"NO2": 24, "O3": 24, "CO": 24})
    assert r.aqi is None and "PM2.5 or PM10" in r.reason
