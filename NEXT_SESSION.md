# Where things stand (2026-12-18 12:00 IST)

A rebuild of gold/quality_flags for 2023–2025 is RUNNING (started 11:41, about 3 h). Everything else is committed and pushed. Do not start a second Spark job or pytest while it runs — that is what killed the previous attempt.

Code review before the run found and fixed three defects worth knowing about: R05's regional guard discarded downward excursions (now v3, log-space), the trust score gave unchecked parameters and nearly-empty days good marks, and the clean AQI dropped ceiling-censored readings (which would have inflated the headline).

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

**gold/quality_flags is being rebuilt now.** If the run was interrupted, the table is mixed again (R01–R04 new, the rest stale) and the rebuild must be repeated from scratch. `data/rules_<year>.log` shows how far each year got; the logs are block-buffered unless PYTHONUNBUFFERED=1 is set, so an empty log does not mean a stuck job — check CPU time instead.

## Resume in this order (local[4], 6g)
1. When the rebuild finishes: `python -m pytest -q` (the whole suite, including the new trust,
   AQI, event, config and neighbour tests written while it ran — several have never run), then
   `python scripts/event_check.py`. R05 on Diwali should fall from 3–4% to near the 0.28%
   baseline. Record the before/after in docs/fault_taxonomy.md.
   Then `python -m jobs.maintain_lake` once: quality_flags holds 12,373 tiny files (116 MB).
2. `python -m jobs.build_trust`, then check that site_111 (2023), site_5395 (2024) and site_1429 CO score low.
3. `python -m jobs.aqi_compare` gives the headline flip %. Write it in docs/findings.md with caveats.
4. Benchmark Delhi done (docs/benchmark.md). All-India year needs user OK.
5. `python scripts/validation_sample.py`, label the plots in docs/validation/labels.csv, then compute precision and recall in docs/validation.md. Also make the Diwali check a formal test.
6. `python -m jobs.export_serve`, then `streamlit run dashboard/app.py`, then screenshot for the README.
7. Ask the user before: the all-India download and backfill (heavy), and running Airflow in Docker.
