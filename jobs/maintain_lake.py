"""Delta housekeeping: compact small files, then drop old versions.

Every rules re-run rewrites partitions, so the tables accumulate small files and obsolete
versions. OPTIMIZE compacts; VACUUM deletes files no longer referenced by a version newer than
the retention window.

    python -m jobs.maintain_lake [--vacuum] [--retention-hours 168]

VACUUM is opt-in and never goes below Delta's 7-day safety threshold: a shorter window can
delete files that a reader still open on an older snapshot is using. Time travel is lost for
anything older than the window, which is the point.
"""

from __future__ import annotations

import argparse
import time

from delta.tables import DeltaTable

from engine.paths import gold, silver, uri
from engine.spark import get_spark

TABLES = [silver("readings_long"), silver("station_dim"), gold("quality_flags"),
          gold("drift_flags"), gold("trust_score_daily"), gold("pipeline_health")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vacuum", action="store_true", help="also delete old versions")
    ap.add_argument("--retention-hours", type=int, default=168)
    args = ap.parse_args()
    if args.retention_hours < 168:
        raise SystemExit("refusing a retention window under Delta's 7-day safety threshold")

    spark = get_spark("maintain_lake", shuffle_partitions=48)
    for path in TABLES:
        if not path.exists():
            print(f"{path.name}: not built yet, skipped")
            continue
        t = time.time()
        before = sum(1 for f in path.rglob("*.parquet"))
        table = DeltaTable.forPath(spark, uri(path))
        table.optimize().executeCompaction()
        after = sum(1 for f in path.rglob("*.parquet"))
        msg = f"{path.name}: {before} -> {after} files, {time.time() - t:.0f}s"
        if args.vacuum:
            table.vacuum(args.retention_hours)
            msg += f", vacuumed to {sum(1 for f in path.rglob('*.parquet'))} files"
        print(msg)


if __name__ == "__main__":
    main()
