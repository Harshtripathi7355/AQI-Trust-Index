"""Airflow DAGs for AirTrust (plan Phase 5).

aqi_hourly: live snapshot → silver live_readings (DuckDB, seconds).
aqi_daily:  the current month through rules → trust → AQI comparison → serving export →
            Delta compaction and vacuum.
            Month-level runs are incremental: run_rules reads a 24-h context window before
            the month (jobs/run_rules.py), and every write replaces only its own partitions,
            so a retry or a re-run is safe.

Each task is a `python -m jobs.…` call, so the same steps run without Airflow:
  python -m jobs.live_ingest
  python -m jobs.run_rules --year 2026 --month 12 && python -m jobs.build_trust --year 2026 …
"""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

PROJECT = "/opt/airtrust"           # mount point of this repo in the Airflow image
ENV = {"AIRTRUST_SPARK_MASTER": "local[4]", "AIRTRUST_DRIVER_MEMORY": "6g"}
DEFAULTS = {"retries": 2, "retry_delay": timedelta(minutes=10)}


def step(task_id: str, cmd: str) -> BashOperator:
    return BashOperator(task_id=task_id, bash_command=f"cd {PROJECT} && {cmd}", env=ENV,
                        append_env=True)


with DAG("aqi_hourly", start_date=datetime(2026, 12, 1), schedule="15 * * * *",
         catchup=False, default_args=DEFAULTS, max_active_runs=1, tags=["airtrust"]):
    step("live_ingest", "python -m jobs.live_ingest")

YM = "--year {{ data_interval_end.year }}"
with DAG("aqi_daily", start_date=datetime(2026, 12, 1), schedule="30 2 * * *",
         catchup=False, default_args=DEFAULTS, max_active_runs=1, tags=["airtrust"]):
    rules = step("rules_current_month",
                 f"python -m jobs.run_rules {YM} --month {{{{ data_interval_end.month }}}}")
    drift = step("drift", "python -m jobs.run_drift")
    trust = step("trust", f"python -m jobs.build_trust {YM}")
    aqi = step("aqi_compare", "python -m jobs.aqi_compare")
    export = step("export_serve", "python -m jobs.export_serve")
    maintain = step("maintain_lake", "python -m jobs.maintain_lake --vacuum")
    rules >> drift >> trust >> aqi >> export >> maintain
