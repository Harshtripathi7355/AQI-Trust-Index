"""Parameter catalogue and unit handling.

The source publishes one wide column per parameter, with the unit inside the column name
("PM2.5 (µg/m³)", "NOx (ppb)", "CO (mg/m³)"). Silver stores one row per reading with a canonical
parameter code, the unit exactly as published (`unit_original`) and a canonical ASCII unit
(`unit_std`).

`value_std` equals the published value: every parameter is already in the unit its standard
or rule uses (CO in mg/m³ for the NAQI breakpoints, NOx in ppb because a mass concentration of
"NOx" depends on an assumed molecular weight). Conversions needed by rules, such as NO/NO2 to
ppb for the R04 NOx check, live here as functions, not as silently rewritten columns.
"""

from __future__ import annotations

from dataclasses import dataclass

# Molar volume at 25 °C and 1 atm (L/mol); CPCB reports at these reference conditions.
MOLAR_VOLUME_25C = 24.45
MOLECULAR_WEIGHT = {"NO": 30.01, "NO2": 46.01, "SO2": 64.07, "O3": 48.00, "NH3": 17.03,
                    "CO": 28.01}


@dataclass(frozen=True)
class Parameter:
    code: str            # canonical parameter code used everywhere downstream
    source_column: str   # wide column name in india-cpcb-aqi
    unit_original: str   # unit as published
    unit_std: str        # canonical ASCII unit
    kind: str            # pollutant | met


PARAMETERS: tuple[Parameter, ...] = (
    Parameter("PM2.5", "PM2.5 (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("PM10", "PM10 (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("NO", "NO (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("NO2", "NO2 (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("NOx", "NOx (ppb)", "ppb", "ppb", "pollutant"),
    Parameter("NH3", "NH3 (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("SO2", "SO2 (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("CO", "CO (mg/m³)", "mg/m³", "mg/m3", "pollutant"),
    Parameter("O3", "Ozone (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("Benzene", "Benzene (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("Toluene", "Toluene (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("Xylene", "Xylene (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("O-Xylene", "O Xylene (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("Eth-Benzene", "Eth-Benzene (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("MP-Xylene", "MP-Xylene (µg/m³)", "µg/m³", "ug/m3", "pollutant"),
    Parameter("AT", "AT (°C)", "°C", "degC", "met"),
    Parameter("RH", "RH (%)", "%", "pct", "met"),
    Parameter("WS", "WS (m/s)", "m/s", "m/s", "met"),
    Parameter("WD", "WD (deg)", "deg", "deg", "met"),
    Parameter("RF", "RF (mm)", "mm", "mm", "met"),
    Parameter("TOT-RF", "TOT-RF (mm)", "mm", "mm", "met"),
    Parameter("SR", "SR (W/mt2)", "W/mt2", "W/m2", "met"),
    Parameter("BP", "BP (mmHg)", "mmHg", "mmHg", "met"),
    Parameter("VWS", "VWS (m/s)", "m/s", "m/s", "met"),
)

BY_CODE = {p.code: p for p in PARAMETERS}
BY_SOURCE_COLUMN = {p.source_column: p for p in PARAMETERS}
PARAMETER_CODES = frozenset(BY_CODE)


def ugm3_to_ppb(value: float, gas: str) -> float:
    """µg/m³ → ppb at 25 °C, 1 atm: ppb = µg/m³ × 24.45 / MW."""
    return value * MOLAR_VOLUME_25C / MOLECULAR_WEIGHT[gas]


def ppb_to_ugm3(value: float, gas: str) -> float:
    """ppb → µg/m³ at 25 °C, 1 atm."""
    return value * MOLECULAR_WEIGHT[gas] / MOLAR_VOLUME_25C
