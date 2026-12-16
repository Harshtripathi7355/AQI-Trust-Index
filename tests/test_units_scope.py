from __future__ import annotations

from pathlib import Path

import pytest

from engine.scope import load_scope
from engine.units import BY_CODE, PARAMETER_CODES, ppb_to_ugm3, ugm3_to_ppb


def test_ugm3_to_ppb_uses_molar_volume_over_molecular_weight():
    assert ugm3_to_ppb(46.01, "NO2") == pytest.approx(24.45)
    assert ugm3_to_ppb(30.01, "NO") == pytest.approx(24.45)


def test_ppb_round_trip():
    assert ppb_to_ugm3(ugm3_to_ppb(123.4, "SO2"), "SO2") == pytest.approx(123.4)


def test_catalogue_covers_naqi_pollutants_with_breakpoint_units():
    for code in ["PM2.5", "PM10", "NO2", "SO2", "CO", "O3", "NH3"]:
        assert code in PARAMETER_CODES
    assert BY_CODE["CO"].unit_std == "mg/m3"   # NAQI CO breakpoints are in mg/m³
    assert BY_CODE["NOx"].unit_std == "ppb"


def test_scope_filter_quotes_identifiers_per_dialect(tmp_path: Path):
    cfg = tmp_path / "scope.yaml"
    cfg.write_text(
        "region: t\nyears: [2024]\nareas:\n  - state: Delhi\n"
        "  - state: Haryana\n    cities: [Gurugram]\n",
        encoding="utf-8",
    )
    scope = load_scope(cfg)
    assert '"State"' in scope.sql_filter("duckdb")
    spark_sql = scope.sql_filter("spark")
    assert "`State`" in spark_sql and '"State"' not in spark_sql
    assert "trim(`City`) IN ('Gurugram')" in spark_sql
