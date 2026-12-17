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

SCHEMA = ("run_id string, stage string, finished_at timestamp, rows_in long, rows_out long, "
          "rows_rejected long, duration_s double")


@dataclass
class Run:
    stage: str
    rows_in: int = 0
    rows_out: int = 0
    rows_rejected: int = 0
    failed: bool = False


def write_health(spark: SparkSession, run: Run, seconds: float) -> None:
    run_id = f"{run.stage}-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"
    stage = run.stage + (" (failed)" if run.failed else "")
    df = spark.createDataFrame(
        [(run_id, stage, datetime.now(timezone.utc), int(run.rows_in), int(run.rows_out),
          int(run.rows_rejected), round(seconds, 1))], SCHEMA)
    df.write.format("delta").mode("append").save(uri(gold("pipeline_health")))


@contextmanager
def health(spark: SparkSession, stage: str, rows_in: int = 0):
    run = Run(stage, rows_in=rows_in)
    t = time.time()
    try:
        yield run
    except Exception:
        run.failed = True
        write_health(spark, run, time.time() - t)
        raise
    else:
        write_health(spark, run, time.time() - t)
