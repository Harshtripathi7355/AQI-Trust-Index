"""One place to build the local SparkSession (Delta enabled) for every AirTrust job and test.

Windows workarounds, all needed only because of how Spark launches on Windows:

* Spark's own launcher (bin/spark-class2.cmd) builds a temp-file path from %TEMP% without
  quotes, so a user name with a space ("C:\\Users\\First Last\\...") breaks it. The JVM child
  gets a space-free TEMP (AIRTRUST_SPARK_TMP, default D:\\tmp\\airtrust or C:\\tmp\\airtrust).
* Hadoop's local file system calls winutils.exe for chmod. There is no official Windows build,
  so we use BareLocalFileSystem (pure Java) and put the jars on the driver classpath instead
  of `spark.jars.packages` / `spark.jars` (whose copy steps also chmod).
  `scripts/setup_spark.py` fetches the jars.
* PySpark 3.5's Python worker never flushes its final output; on Python 3.12 / Windows the
  socket closes first and every Python-side task "crashes". engine/spark_worker.py is the same
  worker with an explicit flush (spark.python.worker.module).

Always: session time zone is UTC, so Spark never converts timestamps through the machine's
zone. IST is derived explicitly in the jobs (see docs/domain_notes.md section 7).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JARS_DIR = ROOT / ".tools" / "jars"
REQUIRED_JARS = [
    "delta-spark_2.12-3.3.2.jar",
    "delta-storage-3.3.2.jar",
    "antlr4-runtime-4.9.3.jar",
    "hadoop-bare-naked-local-fs-0.1.0.jar",
]


def _space_free_tmp() -> str:
    explicit = os.environ.get("AIRTRUST_SPARK_TMP")
    if explicit:
        return explicit
    drive = Path(ROOT.drive + "\\") if ROOT.drive else Path("C:\\")
    return str(drive / "tmp" / "airtrust")


def _prepare_windows_env() -> str | None:
    if os.name != "nt":
        return None
    import pyspark

    os.environ.setdefault("SPARK_HOME", str(Path(pyspark.__file__).parent))
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)
    tmp = _space_free_tmp()
    if " " in tmp:
        raise RuntimeError(f"AIRTRUST_SPARK_TMP must not contain spaces: {tmp!r}")
    Path(tmp).mkdir(parents=True, exist_ok=True)
    os.environ["TEMP"] = os.environ["TMP"] = tmp
    return tmp


def get_spark(app_name: str = "airtrust", shuffle_partitions: int = 8, ui: bool = True):
    """Return a local SparkSession with Delta Lake enabled."""
    from pyspark.sql import SparkSession

    missing = [j for j in REQUIRED_JARS if not (JARS_DIR / j).exists()]
    if missing:
        raise RuntimeError(f"missing jars {missing}: run `python scripts/setup_spark.py`")
    tmp = _prepare_windows_env()

    # Local mode: driver and executor share one JVM, so the driver classpath is enough.
    # (spark.jars would make the executor copy and chmod them: winutils again.)
    builder = (
        SparkSession.builder.master(os.environ.get("AIRTRUST_SPARK_MASTER", "local[*]"))
        .appName(app_name)
        .config("spark.driver.extraClassPath", os.pathsep.join(
            str(JARS_DIR / j) for j in REQUIRED_JARS))
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog",
                "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", str(shuffle_partitions))
        .config("spark.default.parallelism", str(shuffle_partitions))
        .config("spark.driver.memory", os.environ.get("AIRTRUST_DRIVER_MEMORY", "4g"))
        .config("spark.ui.enabled", str(ui).lower())
        .config("spark.ui.showConsoleProgress", "false")
        # PySpark 3.5 worker relies on GC to flush its last bytes; ours flushes explicitly.
        .config("spark.python.worker.module", "engine.spark_worker")
        # Spawning a Python worker on Windows is slow, and slower when the machine is busy
        # (another Spark job, a test run). The default 15 s connect-back timeout then fails the
        # stage with "Python worker failed to connect back"; 120 s rides it out.
        .config("spark.python.authenticate.socketTimeout",
                os.environ.get("AIRTRUST_WORKER_TIMEOUT", "120s"))
        .config("spark.python.worker.faulthandler.enabled", "true")
    )
    if os.name == "nt":
        builder = (
            builder.config("spark.hadoop.fs.file.impl",
                           "com.globalmentor.apache.hadoop.fs.BareLocalFileSystem")
            # Delta's default HDFSLogStore writes through FileContext, which bypasses the bare
            # file system; LocalLogStore uses the FileSystem API and is meant for local disks.
            .config("spark.delta.logStore.file.impl", "io.delta.storage.LocalLogStore")
            .config("spark.local.dir", tmp)
        )
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark
