# AirTrust: can you trust this AQI?

[![ci](https://github.com/Harshtripathi7355/AQI-Trust-Index/actions/workflows/ci.yml/badge.svg)](https://github.com/Harshtripathi7355/AQI-Trust-Index/actions/workflows/ci.yml)

A transparent **reliability score for India's air-quality monitoring stations**. AirTrust automatically detects stuck sensors, physically impossible readings, gaps and calibration drift in CPCB data, scores each station, and re-computes AQI on trusted data only to measure **how often the official AQI category changes**.

> AirTrust does not claim that CPCB is wrong. It publishes reproducible data-quality signals, and every flag carries its rule, reason and evidence.

**Status (2026-12-17):** Phases 0–2 done; Phase 3 trust score built and tested (run pending);
Phase 4 AQI comparison, Phase 5 incremental + live ingestion, and Phase 6 dashboard + CI built.
Headline numbers come next. Resume notes: `NEXT_SESSION.md`.

## Key numbers so far

| | |
|---|---|
| Readings processed (long format, Delhi NCR 2023–2025) | 93.4 M |
| Stations | 62 (61 with coordinates) |
| Rules | R01–R07, R09 as flags; R08 (timestamps) fixed in Silver. Thresholds in `config/rules.yaml` |
| Tests | 45 + incremental, green in GitHub Actions |
| Bronze→Silver, Delhi 2024 | DuckDB 45 s (Spark timing pending) |

## Architecture

```
india-cpcb-aqi (15-min readings) ─► Bronze (raw files, hard-linked, manifest)
data.gov.in live snapshot (hourly) ─► Bronze JSON ─► silver.live_readings (DuckDB upsert)
        ─► Spark: silver.readings_long (typed, long, IST, deduped; Delta, by year/month)
        ─► Great Expectations data contract (blocks the write on failure)
        ─► Spark rules engine ─► gold.quality_flags (R01–R06, R09) + gold.drift_flags (R07)
        ─► gold.trust_score_daily ─► gold.aqi_raw_vs_clean
        ─► DuckDB export (data/serve) ─► Streamlit dashboard
```

## Fault taxonomy

<!-- rules:start -->
| Rule | Severity | Catches | Key thresholds |
|---|---|---|---|
| `R01_completeness` v1 | info | a day with too few readings | min_share 0.75 |
| `R02_zero_run` v1 | critical | a run of exact zeros (a dead channel, not clean air) | min_hours 2.0 |
| `R02_ceiling` v1 | warning | readings pinned at the analyser's 1000 µg/m³ ceiling | ceiling 1000.0 |
| `R03_flatline` v2 | warning | a value repeated for hours (stuck sensor), resolution-aware | min_hours 6.0 |
| `R04_pm25_gt_pm10` v1 | critical | PM2.5 above PM10, which is physically impossible | tolerance 0.1 |
| `R05_hampel` v3 | warning | a spike its own neighbours did not see | n_sigmas 5.0 |
| `R06_spatial` v2 | warning | a reading far from its neighbours at the same minute | z_threshold 5.0, min_ratio 3.0 |
| `R07_drift` v2 | warning | a sustained offset from neighbours, with the season removed | min_ratio 1.5 |
| `R09_diurnal` v2 | warning | a daily shape inverted against its neighbours' | min_hours 20, max_corr -0.2 |

R08 (timestamps) is not a flag: the source labels IST as UTC, and Silver fixes it once, with the evidence in [docs/fault_taxonomy.md](docs/fault_taxonomy.md).
<!-- rules:end -->

Thresholds live in `config/rules.yaml`; this table is generated from it by `scripts/update_readme_rules.py`. Every flag carries its rule id and version, so a flag raised under an old threshold stays traceable.

## Phase 0 findings

- **The source's "UTC" timestamps are IST.** Solar radiation peaks at a labelled 12:00 and ozone
  at 14:00; true UTC would put the solar peak near 06:45. Converting would have moved ~23% of
  readings onto the wrong day. Evidence: [docs/profile](docs/profile/README.md), section 0.
- **No 999-type placeholders.** The real sentinels are long runs of exact zero and PM pinned at
  the 1000 µg/m³ instrument ceiling.
- **Stuck-sensor detection must know each station's resolution.** DPCC stations repeat hourly
  values into 15-minute slots.
- **The published hourly AQI is instantaneous**, not the 24-hour National AQI, so the AQI
  comparison computes the daily NAQI itself (`engine/aqi`).

## Docs

| Doc | What |
|---|---|
| [docs/fault_taxonomy.md](docs/fault_taxonomy.md) | Each rule, its versions, real examples and per-year results |
| [docs/trust_score.md](docs/trust_score.md) | Score formula, weights and why rules over ML |
| [docs/domain_notes.md](docs/domain_notes.md) | NAQI methodology, data facts, calculator choices |
| [docs/validation.md](docs/validation.md) | How the rules are checked: labelling protocol and the event test |
| [docs/benchmark.md](docs/benchmark.md) | Spark vs DuckDB on the same transform |
| [docs/live_feed.md](docs/live_feed.md) | Live-feed coverage, and the stations the history cannot score |
| [docs/adr/](docs/adr/) | Architecture decisions: Windows Spark, Delta over Parquet, rules over ML, partitioning |

## How to run

Python 3.12, Java 17.

```bash
pip install -e ".[dev,dashboard]"
python scripts/setup_spark.py                  # Delta + helper jars, SHA-1 checked
python scripts/download_data.py                # 2023–2025 source files
python -m jobs.bronze_ingest
python -m jobs.bronze_to_silver                # runs the data contract first
python -m jobs.check_contract --year 2024      # re-check the contract against what is stored
python -m jobs.run_rules --year 2024           # or --year 2024 --month 11 (incremental)
python -m jobs.run_drift
python -m jobs.build_trust --year 2024
python -m jobs.aqi_compare
python -m jobs.export_serve
streamlit run dashboard/app.py
python -m jobs.live_ingest                     # hourly; needs DATA_GOV_IN_API_KEY in .env
```

On a laptop: `AIRTRUST_SPARK_MASTER=local[4] AIRTRUST_DRIVER_MEMORY=6g`. Add `PYTHONUNBUFFERED=1` when redirecting a job to a log file, or its progress sits in the buffer and the run looks stuck. Run one Spark job at a time: two at once starve each other's Python workers (`docs/adr/0001-local-spark-on-windows.md`).

## Limitations

What this project does **not** establish:

- **Scope.** Delhi NCR's 62 stations, 2023–2025. Nothing here generalises to all of India yet; the all-India backfill is Phase 5 work.
- **No ground truth.** Nobody publishes a list of when a CPCB analyser was broken. The labels in `docs/validation/` are a reading of plots by the author, so precision and recall come with wide confidence intervals on about 100 station-days.
- **Rules only see faults someone named.** Known blind spots: R05 cannot see a spike lasting more than its ±3 h window; R07's seasonal baseline absorbs a drift that lasts most of the record; R09 needs 20 of 24 hours in a month.
- **Neighbours are assumed independent.** A calibration error shared across a whole region, or a region-wide siting problem, passes every neighbour-based check.
- **Station identity and coverage.** Coordinates come from the live data.gov.in feed, which lists stations under today's names; renames are handled by a reviewed alias list (`seeds/station_aliases.csv`) and one station still has no coordinates. The live feed also carries 32 Delhi NCR stations that the 2023–2025 source does not contain at all, so they are recorded but never scored ([docs/live_feed.md](docs/live_feed.md)).
- **"Official" AQI is our own recomputation.** The dataset's hourly AQI is instantaneous, not the 24-hour National AQI, so the comparison is recomputed-from-all-readings vs recomputed-from-trusted-readings — not against CPCB's published bulletin.
- **The weights are a judgement.** 0.3 / 0.4 / 0.3 is argued in `docs/trust_score.md`, not learned from data, precisely because there is no labelled data to learn from.
- **One laptop.** Everything runs in Spark local mode on 4 cores. At this scale DuckDB is about 5× faster (`docs/benchmark.md`); Spark earns its place only at the all-India size, which has not been measured yet.

## Data licence and attribution

Code: MIT ([LICENSE](LICENSE)). Air-quality data comes from the [india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi) dataset by Vonter, sourced from the Central Pollution Control Board (CPCB) and made available under the [Open Database License (ODbL) 1.0](http://opendatacommons.org/licenses/odbl/1.0/). Some individual contents are under copyright by CPCB. Any derived database published by this project is offered under the same ODbL terms.
