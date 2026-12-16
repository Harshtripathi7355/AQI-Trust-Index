# ADR 0001: Running Spark + Delta locally on Windows without winutils

**Status:** accepted (2026-12-14)
**Context:** Phase 1 runs PySpark 3.5.5 + Delta 3.3.2 in local mode on a Windows 11 laptop
(Python 3.12, Java 8/17), from a project path with spaces, under a user name with a space.
Docker is not installed. Out of the box, nothing worked. The three failures were independent,
and each fix is kept in `engine/spark.py` so jobs and tests share it.

## 1. The launcher breaks on a space in %TEMP%

`bin/spark-class2.cmd` builds `%temp%\spark-class-launcher-output-%RANDOM%.txt` without quotes,
so with `TEMP=C:\Users\First Last\...` the JVM never starts (`JAVA_GATEWAY_EXITED`, "The system
cannot find the file C:\Users\First."). 8.3 short names are disabled on this machine, so they
can't hide the space.

**Decision:** before launching, set `TEMP`/`TMP` for the Spark process to a space-free directory
(`AIRTRUST_SPARK_TMP`, default `<project drive>:\tmp\airtrust`), and set `SPARK_HOME` and
`PYSPARK_PYTHON` explicitly.

## 2. Hadoop wants winutils.exe

Hadoop's local file system calls `winutils.exe` for every chmod: when Spark copies
`--packages` / `spark.jars`, and when it creates any output file. There is no official Apache
build of winutils for Windows. The usual advice is to download one from a third-party GitHub
repository.

**Decision:** don't run unofficial native binaries. Instead:

- `com.globalmentor:hadoop-bare-naked-local-fs` (pure Java, Maven Central) as `fs.file.impl`,
  which implements the local file system without permission calls;
- Delta's `io.delta.storage.LocalLogStore` for the `file` scheme (the default `HDFSLogStore`
  writes through `FileContext`, which bypasses `fs.file.impl`);
- jars on `spark.driver.extraClassPath` only (local mode has one JVM), fetched by
  `scripts/setup_spark.py` with their SHA-1 checked against Maven Central.

**Consequence:** local Delta writes, reads, `MERGE` and `DESCRIBE HISTORY` work. File permissions
on the lake are not managed, which doesn't matter for a single-user local lake. On Linux/CI none
of this applies; the Windows-only settings are behind `os.name == "nt"`.

## 3. Every Python-side task "crashed"

Any operation that needs a Python worker (`createDataFrame` from rows, RDD lambdas, UDFs)
failed with `Python worker exited unexpectedly (crashed)` / `EOFException`. This happened with
the base interpreter as well as the venv, with Java 8 and Java 17, and with a bare
`SparkSession`.

**How it was found:** a `sitecustomize.py` on the worker's `PYTHONPATH` logged every socket
send. The worker connected, authenticated, received the task, ran it to completion and exited
with code 0. Its **final 101 bytes** (results, accumulators, `END_OF_STREAM`) were only sent
*after* `atexit`, during interpreter shutdown, and failed with `WinError 10038` ("not a
socket").

**Cause:** `pyspark/worker.py` (3.5.5) ends `main()` with writes into a buffered socket file
and never calls `flush()`. It relies on garbage collection to flush that file before the socket
is closed. On Python 3.12 / Windows the shutdown order is the other way round, so the bytes are
lost and the JVM sees EOF.

**Decision:** `engine/spark_worker.py` is the same entry point (`pyspark.worker.main`,
unchanged) followed by an explicit `flush()` and `close()`. It is selected with Spark's own
`spark.python.worker.module` setting. Nothing in site-packages is patched.

## Alternatives considered

- **Docker / WSL:** the cleanest isolation, but neither is installed. The plan keeps a Docker
  image for CI (Phase 6).
- **Downgrade Python to 3.11:** would probably avoid #3, but not #1 or #2. It would also mean a
  second interpreter for one project.
- **Patch `pyspark/worker.py` in the venv:** lost on reinstall and invisible in review.
