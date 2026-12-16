# AirTrust: can you trust this AQI?

A transparent **reliability score for India's air-quality monitoring stations**. AirTrust automatically detects stuck sensors, physically impossible readings, gaps and calibration drift in CPCB data, scores each station, and re-computes AQI on trusted data only to measure **how often the official AQI category changes**.

> AirTrust does not claim that CPCB is wrong. It publishes reproducible data-quality signals, and every flag carries its rule, reason and evidence.

**Status:** Phase 0 (domain learning and data recon) nearly complete: Delhi 2023–2025 profiled,
fault taxonomy documented with real examples, station coordinates seeded. Next: Phase 1 (Spark Silver).

## Phase 0 findings so far

- **The source's "UTC" timestamps are IST.** Solar radiation peaks at a labelled 12:00 and ozone
  at 14:00; true UTC would put the solar peak near 06:45. Converting would have moved ~23% of
  readings onto the wrong day. Evidence: [docs/profile](docs/profile/README.md), section 0.
- **No 999-type placeholders.** The real sentinels are long runs of exact zero (CO at Pusa IMD
  for 379 h) and PM pinned at the 1000 µg/m³ instrument ceiling.
- **Stuck-sensor detection must know each station's resolution.** DPCC stations repeat hourly
  values into 15-minute slots, and reported CO at 0.1 mg/m³ in 2023; a naive 4-hour flatline
  rule would flag thousands of normal hours.
- **The published hourly AQI is an instantaneous, hour-ending AQI**, not the 24-hour National
  AQI, so the official-vs-clean comparison must compute the daily NAQI itself.

Full write-up with plots: [docs/fault_taxonomy.md](docs/fault_taxonomy.md).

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
| `docs/domain_notes.md` | NAQI methodology: breakpoints, formula, minimum-data rules, data findings, open questions |
| `docs/fault_taxonomy.md` | Fault types R01–R09 with real Delhi examples and the design consequences |
| `docs/profile/` | Generated profile of the Delhi data (numbers and figures) |
| `docs/fault_examples/` | Generated example figure per fault type |
| `config/scope.yaml` | Processing region (Delhi NCR core, 62 stations) shared by scripts and jobs via `engine/scope.py` |
| `seeds/stations.csv` | Station coordinates (data.gov.in real-time AQI), with reviewed renames in `seeds/station_aliases.csv` |
| `scripts/` | Phase 0 helpers: data download, Delhi extract, profiling, fault examples |
| `docs/` | Notes, fault taxonomy, findings |

## Running Phase 0

Requires Python 3.12 and Java 8+ (for Spark in later phases).

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"          # Windows; use .venv/bin on Linux/macOS
.venv/Scripts/python scripts/download_data.py   # ~2.2 GB (2023–2025) into data/raw/
.venv/Scripts/python scripts/extract_delhi.py   # Delhi subset into data/interim/
.venv/Scripts/python scripts/profile_delhi.py   # figures + stats into docs/profile/
.venv/Scripts/python scripts/fault_examples.py  # one figure per fault type into docs/fault_examples/
.venv/Scripts/python scripts/build_stations.py --fetch   # station coordinates; needs DATA_GOV_IN_API_KEY in .env
```

## Data licence and attribution

Air-quality data comes from the [india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi) dataset by Vonter, sourced from the Central Pollution Control Board (CPCB) and made available under the [Open Database License (ODbL) 1.0](http://opendatacommons.org/licenses/odbl/1.0/). Some individual contents are under copyright by CPCB. Any derived database published by this project is offered under the same ODbL terms.
