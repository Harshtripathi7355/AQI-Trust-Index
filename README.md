# AirTrust: can you trust this AQI?

A transparent **reliability score for India's air-quality monitoring stations**. AirTrust automatically detects stuck sensors, physically impossible readings, gaps and calibration drift in CPCB data, scores each station, and re-computes AQI on trusted data only to measure **how often the official AQI category changes**.

> AirTrust does not claim that CPCB is wrong. It publishes reproducible data-quality signals, and every flag carries its rule, reason and evidence.

**Status:** Phase 0 (domain learning and data recon) in progress.

## Planned architecture

```
india-cpcb-aqi (15-min readings, hourly AQI) ─► Bronze (raw files, untouched)
        ─► Spark: Silver (typed, long format, units standardised, UTC→IST, deduped)
        ─► Great Expectations data contract
        ─► Spark rules engine (rules.yaml) ─► quality_flags
        ─► Gold: trust scores, clean readings, official-vs-clean AQI
        ─► DuckDB ─► dashboard
```

## Project layout

| Path | What |
|---|---|
| `docs/domain_notes.md` | NAQI methodology: breakpoints, formula, minimum-data rules, open questions |
| `scripts/` | Phase 0 helpers: data download, Delhi extract, profiling |
| `docs/` | Notes, fault taxonomy, findings |

## Running Phase 0

Requires Python 3.12 and Java 8+ (for Spark in later phases).

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"          # Windows; use .venv/bin on Linux/macOS
.venv/Scripts/python scripts/download_data.py   # ~1.6 GB into data/raw/
.venv/Scripts/python scripts/extract_delhi.py   # Delhi subset into data/interim/
.venv/Scripts/python scripts/profile_delhi.py   # figures + stats into docs/profile/
```

## Data licence and attribution

Air-quality data comes from the [india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi) dataset by Vonter, sourced from the Central Pollution Control Board (CPCB) and made available under the [Open Database License (ODbL) 1.0](http://opendatacommons.org/licenses/odbl/1.0/). Some individual contents are under copyright by CPCB. Any derived database published by this project is offered under the same ODbL terms.
