# Spark vs DuckDB: Bronze → Silver

Same transform in both engines (scripts/benchmark_silver.py): scope filter, IST time columns, unpivot of 24 parameters, de-duplication, written to Parquet. Same budget for both: 4 threads, 6 GB. Raw rows are in docs/benchmark.csv.

| Scope | Engine | Rows out | Time | Output |
|---|---|---|---|---|
| Delhi NCR, 2024 | DuckDB | 32,616,535 | 44.8 s | 623 MB |
| Delhi NCR, 2024 | Spark (local[4]) | 32,616,535 | 231.8 s | 323 MB |

At Delhi scale on one laptop, DuckDB is about 5× faster. Spark pays for JVM start-up, a shuffle for the de-duplication window, and Python↔JVM overhead, none of which buys anything on a single machine. The identical row counts cross-check the two implementations.

The output-size gap comes from different defaults: DuckDB writes one file per thread with its own compression. It does not reflect how well the data compresses.

Still to measure: the all-India year (about 10× the rows). That is where single-node DuckDB has to spill to disk and Spark's partitioned execution should close the gap. It needs the user's go-ahead because the run is heavy.
