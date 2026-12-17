# Where things stand (2026-12-17 07:30 IST)

Stopped at 07:45 because the user left for college. Everything is committed and pushed (origin/main).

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

## State of the flags table
2023 and 2024 were re-run with R09. The 2025 re-run may have been stopped at 07:45. If it was, 2025 still holds the earlier flags: no R09, and R05 included. That state is consistent, because Delta writes are atomic.

## Resume in this order (local[4], 6g)
1. R05 v2 (regional-event guard) is coded and tested but the data still holds R05 v1. Re-run
   `python -m jobs.run_rules --year Y` for 2023, 2024 and 2025 (about 1 h each), then
   `python scripts/event_check.py`. R05 on Diwali should drop from 3–4% to near baseline;
   record the before/after in docs/fault_taxonomy.md.
2. `python -m jobs.build_trust`, then check that site_111 (2023), site_5395 (2024) and site_1429 CO score low.
3. `python -m jobs.aqi_compare` gives the headline flip %. Write it in docs/findings.md with caveats.
4. `python scripts/benchmark_silver.py --engine spark --scope delhi --year 2024`.
5. `python scripts/validation_sample.py`, label the plots in docs/validation/labels.csv, then compute precision and recall in docs/validation.md. Also make the Diwali check a formal test.
6. `python -m jobs.export_serve`, then `streamlit run dashboard/app.py`, then screenshot for the README.
7. Ask the user before: the all-India download and backfill (heavy), and running Airflow in Docker.
