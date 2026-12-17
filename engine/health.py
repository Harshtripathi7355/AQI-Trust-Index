"""One place to append a run's outcome to gold/pipeline_health.

Every job records: run_id (stage + UTC timestamp), stage, rows in and out, rows rejected and
duration. The dashboard's health tab and `docs/findings.md` read this table, so a stage that
silently did nothing is visible.

Use the context manager so a crash is recorded too:

    with health("trust", rows_in=n) as h:
        ...
        h.rows_out = written
"""

from __future__ import annotations

import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from pyspark.sql import SparkSession

from engine.paths import gold, uri


@dataclass
class Run:
    stage: str
    rows_in: int = 0
    rows_out: int = 0
    rows_rejected: int = 0
    failed: bool = False
    run_id: str | None = None      # share one id across the stages of a single job


def write_health(spark: SparkSession, run: Run, seconds: float) -> None:
    """Append one row. Built with spark.sql, not createDataFrame(list): a local Python list
    goes through a Python worker process, and that spawn can fail on a loaded Windows laptop
    — losing the log of a job that otherwise succeeded."""
    now = datetime.now(timezone.utc)
    run_id = run.run_id or f"{run.stage}-{now:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"
    stage = run.stage + (" (failed)" if run.failed else "")
    df = spark.sql(
        "SELECT :run_id AS run_id, :stage AS stage, "
        "cast(:finished_at AS timestamp) AS finished_at, "
        "cast(:rows_in AS long) AS rows_in, cast(:rows_out AS long) AS rows_out, "
        "cast(:rows_rejected AS long) AS rows_rejected, "
        "cast(:duration_s AS double) AS duration_s",
        args={"run_id": run_id, "stage": stage,
              "finished_at": now.strftime("%Y-%m-%d %H:%M:%S"),
              "rows_in": int(run.rows_in), "rows_out": int(run.rows_out),
              "rows_rejected": int(run.rows_rejected), "duration_s": round(seconds, 1)})
    df.write.format("delta").mode("append").save(uri(gold("pipeline_health")))


@contextmanager
def health(spark: SparkSession, stage: str, rows_in: int = 0, run_id: str | None = None):
    run = Run(stage, rows_in=rows_in, run_id=run_id)
    t = time.time()
    try:
        yield run
    except Exception:
        run.failed = True
        write_health(spark, run, time.time() - t)
        raise
    else:
        write_health(spark, run, time.time() - t)
