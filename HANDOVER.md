# Handover — running this on another machine

The folder is self-contained **except for three things that cannot live inside a folder**:
Python, a Java runtime, and a virtual environment that must be rebuilt locally. Everything
else — the data, the API key, the Spark jars, the results — is already here.

## What you must install first

| | Why | Check |
|---|---|---|
| **Python 3.10–3.12** (built on 3.12.3) | Everything | `python --version` |
| **Java 17** (JDK or JRE) | PySpark will not start without it | `java -version` |
| Git Bash | Only to use the `Makefile`; otherwise run the commands directly | |

Nothing else needs downloading. The Spark/Delta jars are fetched once by
`scripts/setup_spark.py`, which needs internet on first run.

## Setup

```bash
cd "AQI Trust Index"
rm -rf .venv                                   # the shipped one is hard-wired to another path
python -m venv .venv
source .venv/Scripts/activate                  # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev,dashboard]"
python scripts/setup_spark.py                  # downloads the Spark + Delta jars
```

Then the fastest proof that it works:

```bash
python -m jobs.export_serve                    # rebuilds data/serve from the lake
python -m streamlit run dashboard/app.py       # the dashboard, on real data
python -m pytest -q                            # 75 tests, ~12 min, no Spark job running alongside
```

Nothing above recomputes the pipeline — the lake already holds every result.

## What is in the folder, and what each part is for

| Path | Size | Needed for |
|---|---|---|
| `data/raw/` | 2.1 GB | Rebuilding Bronze from scratch. Bronze hard-links to it, so on disk the two share bytes. |
| `data/lake/bronze/` | hard links | — |
| `data/lake/silver/` | 792 MB | Re-running any rule or score |
| `data/lake/gold/` | 124 MB | The flags, trust scores and AQI comparison — the actual results |
| `data/serve/` | 2.7 MB | **The dashboard. This alone is enough to see the project working.** |
| `data/bench/` | 948 MB | Nothing. A one-off Spark-vs-DuckDB benchmark. `make clean-bench` deletes it. |
| `.venv/` | 1.1 GB | Delete it — it points at a path that no longer exists. Rebuild as above. |
| `.tools/` | 1.0 GB | Only Playwright/Chromium, used to screenshot the dashboard and render the PDF. Delete unless you want to rebuild those. |
| `.env` | — | The data.gov.in API key, for the live hourly snapshot only. **Keep it out of git.** |
| `.git/` | 5 MB | Full history |

**Total as shipped: about 8.4 GB.** Deleting `data/bench`, `.venv` and `.tools` brings it to
roughly **5.3 GB** and loses nothing that matters.

### If you want a small copy instead

`data/serve/` (2.7 MB) plus the repo runs the dashboard and every document. You lose the
ability to re-run the pipeline, which needs `data/lake/silver/` and `data/lake/gold/`.

## What needs the API key

Only `python -m jobs.live_ingest`, which pulls one live hourly snapshot from data.gov.in. The
whole historical pipeline, every published number and the dashboard run without it. The key is
in `.env`, which is gitignored on purpose — if you ever publish this folder, check that `.env`
is not in it.

## What will not work, and why that is fine

- **Airflow** (`dags/`) — the DAG is written but was never deployed. Running it needs Docker.
- **The all-India backfill** — the pipeline scales to it, but it was never run. Out of scope.
- **`jobs.maintain_lake --vacuum`** — safe to run from 2026-12-27, irreversible, and frees
  about 158 MB. See `NEXT_SESSION.md`.

## Where to start reading

`explainer/AirTrust_explained.pdf` — the whole project in plain words, 17 pages, no background
assumed. `CLAUDE.md` orients an AI assistant on the same material in one page.
