# AirTrust. On Windows use Git Bash with make, or run the commands directly.
# Spark settings for a 16 GB laptop; override: make rules YEAR=2023 MASTER=local[2]
PY ?= .venv/Scripts/python
YEAR ?= 2024
MASTER ?= local[4]
MEM ?= 6g
# PYTHONUNBUFFERED: without it a job redirected to a log file shows nothing until its buffer
# fills, which looks like a hang.
SPARK_ENV = AIRTRUST_SPARK_MASTER=$(MASTER) AIRTRUST_DRIVER_MEMORY=$(MEM) PYTHONIOENCODING=utf-8 PYTHONUNBUFFERED=1

.PHONY: setup lint test ingest silver contract rules maintain drift trust aqi serve dashboard live events benchmark validate all clean-bench

setup:            ## install the package and fetch the Spark jars
	$(PY) -m pip install -e ".[dev,dashboard]"
	$(PY) scripts/setup_spark.py

lint:
	$(PY) -m ruff check .

test:
	$(PY) -m pytest -q

ingest:           ## raw files -> Bronze (hard links + manifest)
	$(PY) -m jobs.bronze_ingest

silver:           ## Bronze -> Silver, data contract first
	$(SPARK_ENV) $(PY) -m jobs.bronze_to_silver

contract:         ## run the data contract against the stored Silver table
	$(SPARK_ENV) $(PY) -m jobs.check_contract $(if $(YEAR),--year $(YEAR),)

rules:            ## rules for one year (YEAR=2024) or add MONTH=11
	$(SPARK_ENV) $(PY) -m jobs.run_rules --year $(YEAR) $(if $(MONTH),--month $(MONTH),)

drift:            ## R07 over the whole history
	$(SPARK_ENV) $(PY) -m jobs.run_drift

trust:            ## daily trust scores
	$(SPARK_ENV) $(PY) -m jobs.build_trust $(if $(YEAR),--year $(YEAR),)

aqi:              ## daily AQI from all readings vs trusted only
	$(SPARK_ENV) $(PY) -m jobs.aqi_compare

serve:            ## export the dashboard's Parquet files
	$(PY) -m jobs.export_serve

dashboard: serve
	$(PY) -m streamlit run dashboard/app.py

live:             ## one live snapshot (needs DATA_GOV_IN_API_KEY in .env)
	$(PY) -m jobs.live_ingest

events:           ## region-wide events must not read as faults
	$(PY) scripts/event_check.py

validate:         ## sample station-days to label, then score the labels
	$(PY) scripts/validation_sample.py
	$(PY) scripts/validation_score.py

benchmark:        ## Spark vs DuckDB on the same Silver build
	$(SPARK_ENV) $(PY) scripts/benchmark_silver.py --engine spark --scope delhi --year $(YEAR)
	$(PY) scripts/benchmark_silver.py --engine duckdb --scope delhi --year $(YEAR)

all: rules drift trust aqi serve   ## one year end to end

maintain:         ## compact Delta files (add VACUUM=1 to drop old versions)
	$(SPARK_ENV) $(PY) -m jobs.maintain_lake $(if $(VACUUM),--vacuum,)

clean-bench:
	rm -rf data/bench
