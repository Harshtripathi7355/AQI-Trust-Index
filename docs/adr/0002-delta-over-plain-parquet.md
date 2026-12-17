# ADR 0002: Delta Lake over plain Parquet for Silver and Gold

**Status:** accepted (2026-12-17)

**Context:** Silver (93 M rows) and the Gold flag tables are rewritten often. Rules change version and get re-run per year or month, late source corrections must replace old readings, and the dashboard and DuckDB read the same files while jobs write them.

**Decision:** store Silver and Gold as Delta tables, partitioned by year/month. Small serving extracts stay as plain Parquet in `data/serve/`.

**Why, by what we actually used:**
- **`replaceWhere` overwrites.** `run_rules --year 2024` replaces exactly the 2024 partitions of `gold/quality_flags`. With plain Parquet, a crash mid-write leaves some months deleted and others not.
- **Atomic commits.** On 2026-12-17 a year-long rules run was stopped mid-write. The table still read as the previous version, with no clean-up needed.
- **`MERGE`.** `bronze_to_silver` upserts on (station_id, ts_ist, parameter), which is how a corrected source file replaces old values without duplicates.
- **Readable by DuckDB** (`delta_scan`), so the dashboard and analysis scripts need no Spark.

**Cost:** Delta needs extra jars on Windows (ADR 0001) and a `_delta_log` per table. Old files stay on disk until `VACUUM`. That is acceptable for a laptop lake of about 1 GB.
