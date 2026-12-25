# AirTrust — project record

**Status: complete (2026-12-25).**

Every phase in the plan is built, run on the full 2023-2025 Delhi NCR history, validated and
documented. The scope is deliberately closed here: one sufficient extract, finished properly,
rather than a pipeline that keeps chasing new data.

| | |
|---|---|
| Readings | 93.4 M, 62 stations, 2023-2025 |
| Rules | R01-R07, R09, R10; 262,167 flags (0.28%) |
| Trust | 360,942 station-parameter-days, mean 95.3 |
| Headline | 2.64% of station-days change AQI category when cleaned, 1,539 down against 37 up |
| Validation | 116 blind-labelled station-days; 85% precision on day/reading-scale rules, 20% miss rate |
| Tests | 75, green; `ruff` clean |

### Known limits, stated rather than fixed

These are documented in README and docs/findings.md. They are limits of the finished work, not
unfinished work.

1. **The validation labels are a model's, not a person's.** A model shares the heuristics the
   rules encode, so it cannot catch a rule whose premise is wrong — only a gross failure. The
   sample is fixed-seed, so if a person ever labels the same 116 plots the two can be compared
   directly. Every figure derived from it is marked model-labelled at its source.
2. **R07 and R09 are unmeasured, not poor.** Both claim something about a month and the plots
   show three days, so `scripts/validation_score.py` reports them apart from the headline
   instead of letting a meaningless number travel.
3. **Six misses point at a rule that was deliberately not built.** They are texture faults —
   sample-to-sample hash, and implausible smoothness — that a lag-1 difference statistic would
   catch. Building it from the six days that found the gap is exactly how R10 ended up unable
   to be validated by the sample that motivated it, so it is left as a documented gap.
4. **R05 on Diwali runs 4-7x baseline.** Gated at 8x as a regression guard, not a target.

### Housekeeping, if the repo is ever picked up again

- `python -m jobs.maintain_lake --vacuum` would reclaim ~158 MB (gold/quality_flags holds
  14,023 files and 162 MB on disk against 4.2 MB active). Checked 2026-12-20: every file was
  under 7 days old, and Delta deletes only what is unreferenced *and* past the retention
  window, which the job refuses to set under 168 h. Safe to run from 2026-12-27. Irreversible:
  it ends time travel past the window, so ask first.
- Flag markers became hollow rings after round two was labelled; the change applies to the
  next sample, if there ever is one.
- Never run without asking: the all-India download and backfill, and Airflow in Docker. Both
  are heavy on 16 GB with no GPU, and both are out of the closed scope above.

---

## How it got here

The rest of this file is the working log, kept because the reasoning in it is worth more than
the conclusions. It starts from 2026-12-18, when the rules rebuild was part-done.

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

## State of the flags table — rebuilt and verified (2026-12-18 18:40)

The 2024 and 2025 rebuilds both finished with exit 0. Audited straight from the Delta log with
`delta_scan`, all three years now hold all eight rules:

| Year | Rules | Flags |
|---|---|---|
| 2023 | 8 | 156,814 |
| 2024 | 8 | 129,705 |
| 2025 | 8 | 85,866 |

2024's non-R05 counts came out identical to the earlier partial run, so the pipeline is
reproducible. R05 v3 lands at 0.064% (2024) and 0.045% (2025), against v1's 0.070% and 0.050%
— the same ~8% reduction seen on 2023.

The earlier failure mode, for the record: the first rule of a run overwrites the whole year with
`replaceWhere`, so an interrupted run leaves only the rules written before it died. That is why
2024 and 2025 had to be re-run whole rather than topped up.

## Done since (2026-12-19)
R06 v3 (per-station-parameter-month-and-hour neighbour baseline) and the new R10 (damped
variance) are built and the whole 2023-2025 history was rebuilt on them, then the full
downstream chain re-ran via `scripts/refresh_all.sh`. Current state:

| | |
|---|---|
| Flags | 262,167 total. R06 83,089 (was 192,227 under v2, -57%), R03 60,059, R05 46,671, R01 39,118, R02_zero_run 20,726, R04 7,893, R10 3,832, R02_ceiling 709, R09 70 |
| Trust | 360,942 station-parameter-days (NH3 no longer scored), mean 95.3; A 329,001 / B 26,427 / C 624 / D 188 / F 4,702 |
| AQI flips | 1,576 of 59,738 (2.64%), 1,539 down / 37 up; 221 days lose validity |
| Event check | all five events PASS; baseline R06 0.114%, R05 0.224% |
| Lake | quality_flags compacted 306 -> 36 active files (4.2 MB) |

Earlier numbers (3.16% flips, 411,637 trust rows, mean 95.5) are superseded; docs are updated.

**Validation redone (2026-12-20).** 116 plots, blind, two labellers on separate halves. Day-
and reading-scale precision **85%** (74-91%, n=65); R06 v3 **70%** against v2's 56%; R10 10/10;
R05 the weakest at 50%. Miss rate 11% -> **20%**, which is the plot fix working rather than a
regression. R07 and R09 are now reported apart from the headline: both claim something about a
month while the plots show three days.

Round one was thrown away. Two labellers independently reported the same three rendering
defects - PM10 drawn only on R04 days (so the sample was not blind for R04, and R04 misses in
the unflagged stratum were undetectable), gaps bridged by a straight line (an outage looked
like a drifting instrument; one labeller called six such days `fault`), and no-neighbour
stations saying nothing. **The plotting code was part of the instrument and no test could have
caught any of it.**

## Hard-won operational notes
- Run ONE Spark job at a time. Never pytest alongside a job: a Python worker spawn times out
  ("Failed to connect back") and the job dies after writing some rules.
- An interrupted `run_rules` leaves a PARTIAL year that looks complete, because the first rule
  overwrites the whole year with `replaceWhere`. Always audit with
  `select year, rule_id, count(*) ... group by 1,2` through `delta_scan`, not the job log.
- Count files with DESCRIBE DETAIL, never `rglob('*.parquet')`: the latter counts tombstoned
  files and can only rise.
- `PYTHONUNBUFFERED=1` when redirecting a job log, or it looks hung.
- On `Failed to delete: D:\tmp\airtrust\blockmgr-...`, `rm -rf /d/tmp/airtrust/blockmgr-*`
  and retry that year.
- Three defects this session were invisible to the test suite and found only by looking at
  output: a README figure of 61 identical dots, a station graded F for having no data, and
  validation plots drawn as unsorted spaghetti. Look at what you generate.

## The original step list, for reference
## Resume in this order (local[4], 6g)
1. ~~Finish the rebuild.~~ **Done**, see above. If a year ever needs re-running it is
   `AIRTRUST_SPARK_MASTER=local[4] AIRTRUST_DRIVER_MEMORY=6g PYTHONUNBUFFERED=1 \
    .venv/Scripts/python -m jobs.run_rules --year YYYY > data/rules_YYYY.log 2>&1`,
   about 30 min, R06 the slow one (~18 min). On `Failed to delete: D:\tmp\airtrust\blockmgr-...`
   — a transient Windows lock on shuffle cleanup — `rm -rf /d/tmp/airtrust/blockmgr-*` and retry.
2. `python -m pytest -q` — the whole suite, including the trust, AQI, event, config, neighbour
   and dashboard tests written on 18 Dec; several have never been run.
3. `python scripts/event_check.py`. R05 on Diwali should fall from 3–4% of PM readings to near
   the 0.28% baseline. Record the before/after in docs/fault_taxonomy.md.
4. ~~`python -m jobs.maintain_lake`~~ **Done.** quality_flags compacted to 36 active files
   holding 6.1 MB. Note that the often-quoted "12,373 files for 116 MB" was the count of
   *.parquet on disk, which includes files tombstoned by earlier overwrites; the live table was
   always far smaller. The job now reports active files from DESCRIBE DETAIL. Run with
   `--vacuum` to actually reclaim the disk, which is still holding ~13,600 dead files.
   New runs already write one file per month per rule; this compacts what is there.
5. `python -m jobs.build_trust`, then check that site_111 (2023), site_5395 (2024) and site_1429 CO score low.
6. `python -m jobs.aqi_compare` gives the headline flip %. Write it in docs/findings.md with caveats.
7. `python scripts/aqi_sanity.py`, `python scripts/key_numbers.py`, `python scripts/make_readme_figure.py`.
8. `python scripts/validation_sample.py`, label the plots in docs/validation/labels.csv (the
   file is written pre-filled; the plots are gitignored), then `python
   scripts/validation_score.py` for precision and the miss rate.
9. `python -m jobs.export_serve`, then `streamlit run dashboard/app.py`, then screenshot for the README.
10. Ask the user before: the all-India download and backfill (heavy), and running Airflow in Docker.
