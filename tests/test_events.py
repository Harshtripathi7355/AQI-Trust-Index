"""A citywide event must not read as a sensor fault; one station going wrong must.

Synthetic Diwali: every station triples for 4 hours, so R05 v2's regional guard and R06's
neighbour comparison should both stay quiet. Then one station alone triples, and both fire.
Keeps the plan's "event test must pass" honest inside CI, where the real lake is absent;
scripts/event_check.py runs the same idea on the real data.

The frames are built with spark.sql, not spark.createDataFrame(list): a local Python list is
shipped through a Python worker process, and spawning one fails on a busy Windows laptop
("Python worker failed to connect back"). Pure SQL stays inside the JVM.
"""

from engine.rules import load_rules
from engine.rules.basic import r05_hampel
from engine.rules.spatial import r06_spatial

STATIONS = ("A", "B", "C", "D", "E")
SLOTS = 192                      # 2 days at 15 min
EVENT_LO, EVENT_HI = 80, 84      # 20:00–21:00 on day 1. One hour, not four: a plateau longer
                                 # than R05's ±3 h window sits inside its own median, so Hampel
                                 # cannot see it (that is what R03 and R06 are for).


def _df(spark, who):
    inside = " OR ".join(f"s = '{x}'" for x in who)
    return spark.sql(f"""
        SELECT s AS station_id,
               cast(timestamp_ntz'2024-11-01 00:00:00' + make_interval(0,0,0,0,0,15*i,0)
                    AS timestamp_ntz) AS ts_ist,
               'PM2.5' AS parameter,
               (80.0 + (i % 7)) * CASE WHEN i >= {EVENT_LO} AND i < {EVENT_HI} AND ({inside})
                                       THEN 3 ELSE 1 END AS value
        FROM range({SLOTS}) t(i)
        CROSS JOIN (SELECT explode(array({', '.join(repr(s) for s in STATIONS)})) AS s)""")


def _edges(spark):
    names = ", ".join(repr(s) for s in STATIONS)
    return spark.sql(f"""
        SELECT a AS station_id, b AS neighbour_id, 2.0 AS distance_km
        FROM (SELECT explode(array({names})) AS a) CROSS JOIN
             (SELECT explode(array({names})) AS b) WHERE a <> b""")


def _flags(spark, who):
    df, edges, cfg = _df(spark, who), _edges(spark), load_rules()
    return (r05_hampel(df, cfg["R05_hampel"], edges).count(),
            r06_spatial(df, cfg["R06_spatial"], edges).count())


def test_citywide_event_is_not_a_fault(spark):
    assert _flags(spark, STATIONS) == (0, 0)


def test_single_station_spike_is_a_fault(spark):
    n5, n6 = _flags(spark, ("A",))
    assert n5 > 0 and n6 > 0


def test_event_check_thresholds_are_sane():
    from scripts.event_check import MAX_R06_SHARE, MAX_RATIO
    assert 0 < MAX_R06_SHARE <= 0.05 and 1 < MAX_RATIO <= 5


def test_event_gate_ignores_a_small_excess_but_catches_a_real_one():
    """Diwali 2023 sat 2.3 flags over a 37.6 limit and failed the check on noise alone. The gate
    must tolerate that while still failing a window that is genuinely far over."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from event_check import within_noise

    assert within_noise(40, 37.6)        # the real Diwali 2023 case: well inside Poisson noise
    assert not within_noise(60, 37.6)    # a genuine excursion in the same small window
    # A long window has tight bounds, so a modest relative excess still fails there.
    assert not within_noise(330, 284.2)
    assert within_noise(295, 284.2)
