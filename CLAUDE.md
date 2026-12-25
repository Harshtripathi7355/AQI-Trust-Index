# AirTrust — notes for Claude

A reliability index for CPCB air-quality monitoring stations in Delhi NCR. It reads three
years of 15-minute readings, flags sensor malfunctions with ten explicit rules, scores every
station-parameter-day out of 100, and recomputes the daily AQI twice — once on all readings,
once on trusted readings only — to measure how often the published category would change.

**The project is complete (2026-12-25) and its scope is deliberately closed.** Do not propose
ingesting more data, extending to more cities, or adding rules unless the user asks. Enhancement
ideas are not remaining work; if you mention one, say plainly that it is a suggestion.

## Read these first, in this order

| | |
|---|---|
| `explainer/AirTrust_explained.pdf` | The whole project in plain words, 17 pages. Start here. |
| `README.md` | Summary, architecture, headline numbers |
| `NEXT_SESSION.md` | Completion record, known limits, and the full working log |
| `docs/findings.md` | Every result with its caveats |
| `docs/fault_taxonomy.md` | Each rule: why it exists, how it was tuned, what it got wrong |
| `docs/adr/` | The reasoning behind each major decision, written at the time |
| `config/rules.yaml` | Every threshold, each with a comment explaining the value |

`AQI_Trust_Index_Plan.md` is the user's personal plan, in Hinglish. It is gitignored.

## Layout

```
engine/      rules, scoring, AQI, Spark session, paths        seeds/    station list, AQI breakpoints
jobs/        the pipeline steps, each runnable as -m          config/   rules.yaml, thresholds
scripts/     one-off analysis, validation, figures            dashboard/ Streamlit app
tests/       75 tests, mostly tiny hand-built fake sensors    dags/     Airflow DAG (never deployed)
data/        the lake — gitignored, see HANDOVER.md           explainer/ the plain-words PDF
```

`Makefile` has a target for every pipeline step. On Windows run it from Git Bash, or run the
commands inside it directly.

## Operational rules, learned the hard way

- **One Spark job at a time.** Two at once starve each other of Python workers and both die.
  **Never run pytest while a Spark job is running** — same failure.
- **An interrupted `run_rules` leaves a PARTIAL year that looks complete**, because the first
  rule overwrites the year with `replaceWhere`. Audit with
  `select year, rule_id, count(*) ... group by 1,2` through DuckDB's `delta_scan` — never
  trust the job log.
- **Count Delta files with `DESCRIBE DETAIL`, never `rglob('*.parquet')`.** The latter counts
  tombstones and can only ever rise.
- Set `PYTHONUNBUFFERED=1` when redirecting a job log, or it looks like a hang.
- The venv has **no setuptools**, so `distutils` is absent and PySpark's `toPandas()` fails.
  Go through DuckDB, or write Parquet and read it back.
- Cap Spark for a 16 GB laptop with no GPU: `AIRTRUST_SPARK_MASTER=local[4]`,
  `AIRTRUST_DRIVER_MEMORY=6g`.

## Data facts that are easy to get wrong

- The source's "UTC" timestamps are really **IST wall clock**. Silver fixes this (R08).
- CPCB's published hourly AQI is **instantaneous hour-ending**, not a 24-hour NAQI. Any
  comparison against it must say so.
- DPCC repeats one hourly value into all four 15-minute slots.
- PM is **censored at a 1000 ceiling** — "1000" means "1000 or more", unknown, not wrong.
- Station counts differ on purpose: 62 in scope, 61 with coordinates, 60 still reporting,
  40 in the older Delhi-city-only profile. `docs/domain_notes.md` §7a explains each.

## Never do these without asking

- `python -m jobs.maintain_lake --vacuum` — irreversible, ends time travel past the window.
- The all-India download or backfill, and Airflow in Docker — both heavy, both out of scope.
- Commit `data/`, `.env`, `.tools/` or `AQI_Trust_Index_Plan.md`. **The data.gov.in API key
  lives in `.env`. Never print it or commit it.**

## Style

- The user writes in Hinglish and expects Hinglish replies.
- Commit and push to `origin/main` after each finished step; that is standing approval.
- Every number in the docs is measured, not estimated. If you change a number, regenerate it
  and propagate it everywhere — `scripts/key_numbers.py` is the source for most of them.
- The project's own hardest lesson, from `docs/findings.md`: a passing test says your code does
  what you wrote, not that what you wrote measures what you think. Three of the four real
  problems were invisible to 75 green tests and were found only by looking at the output and
  asking whether it could be true.
