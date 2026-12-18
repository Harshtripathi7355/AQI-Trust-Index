# Where things stand (2026-12-18 12:40 IST)

Stopped by the user at 12:40 with the rebuild part-done. Nothing is running, nothing is
scheduled, the working tree is clean and everything is pushed to origin/main.

Code review before and during the run found three defects, all fixed and committed: R05's
regional guard discarded downward excursions (now v3, compared in log space), the trust score
gave unchecked parameters and nearly-empty days good marks, and the clean AQI dropped
ceiling-censored readings (which would have inflated the headline flip rate).

## Done
- Phases 0–2. Rules R01–R06 and R09 write to gold/quality_flags; R07 writes to gold/drift_flags (`jobs/run_drift`).
- Per-year results and spot checks: docs/fault_taxonomy.md.
- Trust score: engine/trust.py, config/trust.yaml, docs/trust_score.md, tests. Job: jobs/build_trust.py. **Not run yet.**
- AQI: engine/aqi/calculator.py and engine/aqi/daily.py, tested. Job: jobs/aqi_compare.py. **Not run yet.**
- Benchmark: scripts/benchmark_silver.py. DuckDB Delhi 2024 took 44.8 s (docs/benchmark.csv). **Spark side not run.**
- Incremental month runs with a 24-h context window (jobs/run_rules.py, tests/test_incremental.py).
- Live ingest: jobs/live_ingest.py, tested twice and idempotent. Airflow DAG file: dags/airtrust.py (Airflow not installed).
- Dashboard: dashboard/app.py, and jobs/export_serve.py for the serving files. **Not launched yet.**
- CI: .github/workflows/ci.yml, green.

## State of the flags table — read this before trusting any flag counts
The 22:13 re-run of all three years FAILED, in the same place each time: R01–R04 were written, then R05 crashed with "Python worker failed to connect back" (Accept timed out). Cause: every `spark.createDataFrame(python_list)` needs a Python worker process, and spawning one times out when the laptop is busy — I was running pytest alongside the job. Fixed in a5d0a55: the neighbour edge list is now silver/station_neighbours.parquet (pyarrow write, spark.read) and the parameter catalogue is a SQL VALUES frame, so no job depends on a Python worker spawn.

Audited at 12:38 (`select year, rule_id, count(*) ... group by 1, 2`):

| Year | Rules present | State |
|---|---|---|
| 2023 | all 8 | **complete and current** (R05 v3: 17,606 flags, 0.056%) |
| 2024 | 6 — R01, R02 ×2, R03, R04, R05 | **R06_spatial and R09_diurnal are MISSING** |
| 2025 | 5 — R01, R02 ×2, R03, R04 | **R05, R06 and R09 are MISSING** |

Missing, not stale: the first rule of each run overwrites the whole year with `replaceWhere`,
so an interrupted run leaves only the rules that had been written. 2023 needs nothing; 2024 and
2025 must be re-run whole.

## Resume in this order (local[4], 6g)
1. Finish the rebuild, one year at a time, nothing else running:
   `AIRTRUST_SPARK_MASTER=local[4] AIRTRUST_DRIVER_MEMORY=6g PYTHONUNBUFFERED=1 \
    .venv/Scripts/python -m jobs.run_rules --year 2024 > data/rules_2024.log 2>&1`
   then the same for 2025. About 30 min each; R06 is the slow one (~18 min).
   If it dies with `Failed to delete: D:\tmp\airtrust\blockmgr-...`, that is a transient
   Windows lock on shuffle cleanup: `rm -rf /d/tmp/airtrust/blockmgr-*` and re-run that year.
2. `python -m pytest -q` — the whole suite, including the trust, AQI, event, config, neighbour
   and dashboard tests written on 18 Dec; several have never been run.
3. `python scripts/event_check.py`. R05 on Diwali should fall from 3–4% of PM readings to near
   the 0.28% baseline. Record the before/after in docs/fault_taxonomy.md.
4. `python -m jobs.maintain_lake` once: quality_flags is 12,373 files for 116 MB (~9 KB each).
   New runs already write one file per month per rule; this compacts what is there.
5. `python -m jobs.build_trust`, then check that site_111 (2023), site_5395 (2024) and site_1429 CO score low.
6. `python -m jobs.aqi_compare` gives the headline flip %. Write it in docs/findings.md with caveats.
7. `python scripts/aqi_sanity.py`, `python scripts/key_numbers.py`, `python scripts/make_readme_figure.py`.
8. `python scripts/validation_sample.py`, label the plots in docs/validation/labels.csv (the
   file is written pre-filled; the plots are gitignored), then `python
   scripts/validation_score.py` for precision and the miss rate.
9. `python -m jobs.export_serve`, then `streamlit run dashboard/app.py`, then screenshot for the README.
10. Ask the user before: the all-India download and backfill (heavy), and running Airflow in Docker.
