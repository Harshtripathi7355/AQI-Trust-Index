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

## What is actually open
1. **Validation is still model-labelled, not human-labelled.** This is the project's weakest
   claim and the one place a person is worth most; see the warning at the top of
   docs/validation.md before quoting any precision figure. The sample is fixed-seed, so a human
   pass over the same 116 plots could be compared directly against the model's labels.
   Roughly 40 minutes of looking at pictures.
2. **The rule the misses ask for is not built.** A lag-1 difference statistic would catch both
   families of texture fault the labellers found (hash, and implausible smoothness). Build it
   from a *fresh* sample, not from the six days that found the gap - R10 was built that way and
   as a result its own sample cannot credit it.
3. **A month-scale validation plot.** R07 and R09 cannot be assessed by a 3-day plot, so their
   precision is currently unmeasured rather than low.
4. **Flag markers are now hollow rings** (solid dots hid the series under a long flagged run).
   The change landed after round two was labelled, so it takes effect on the next sample.
5. ~~**R06 measures traffic, not faults.**~~ **Fixed** as R06 v3 (2026-12-19): the rule now
   baselines each station-parameter's median log-ratio to its neighbours by month *and* hour of
   day and flags departures from that, not from parity. Flags fell 61% / 57% / 49% across the
   three years; NO2 fell 72%. See ADR 0005 and docs/fault_taxonomy.md. What is still open is
   **validating it** — the labelled sample describes v2.
6. **R05 on Diwali is still 4-7x baseline.** Gated at 8x as a regression guard, not a target.
   The better fix, not built: weight a flag by how far it exceeds what the whole network is
   doing that hour.
7. **Dashboard screenshot** for the README (`streamlit run dashboard/app.py`). The app is
   covered by a smoke test but has not been looked at since the rebuild.
8. `python -m jobs.maintain_lake --vacuum` — **not yet worth running, and the reason is not
   the obvious one.** gold/quality_flags holds 14,023 parquet files and 162 MB on disk against
   4.2 MB active, so there is ~158 MB of tombstone to reclaim. But checked on 2026-12-20,
   *every one of those files is under 7 days old*: they are all from this week's rebuilds.
   Delta only deletes files that are both unreferenced and older than the retention window,
   the job refuses a window under 168 h (Delta's safety threshold, since a running reader may
   still be holding them), so a vacuum today walks the whole tree and frees nothing. Worth
   running after 2026-12-27, or after the next rebuild cycle. **Still ask first** — it is
   irreversible and ends time travel past the window.
9. **Ask the user before** the all-India download and backfill (heavy on 16 GB, no GPU) and
   before running Airflow in Docker.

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
