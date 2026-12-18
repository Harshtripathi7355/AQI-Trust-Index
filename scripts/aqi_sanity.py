"""Does our recomputed daily AQI agree with the AQI CPCB published?

The source's AQI file is wide: one row per station × date, one column per hour, holding the
*instantaneous* hour-ending AQI (docs/domain_notes.md §7) — not the 24-hour National AQI. So
exact agreement is not expected. What we check is that our recomputation from all readings
tracks it: correlation, median difference, and how often the category differs.

If our "raw" AQI did not track the published one, the raw-vs-clean headline would be measuring
our own arithmetic rather than the effect of cleaning.

Needs gold/aqi_raw_vs_clean (python -m jobs.aqi_compare). Writes docs/aqi_sanity.md.
Usage: python scripts/aqi_sanity.py
"""

from __future__ import annotations

import glob
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.scope import load_scope  # noqa: E402

OURS = ROOT / "data" / "lake" / "gold" / "aqi_raw_vs_clean" / "part-0.parquet"
HOURS = [f"{h:02d}:00:00" for h in range(24)]
CATS = [(50, "Good"), (100, "Satisfactory"), (200, "Moderate"), (300, "Poor"),
        (400, "Very Poor")]


def category_sql(col: str) -> str:
    whens = " ".join(f"WHEN {col} <= {hi} THEN '{name}'" for hi, name in CATS)
    return f"CASE WHEN {col} IS NULL THEN NULL {whens} ELSE 'Severe' END"


def main() -> int:
    if not OURS.exists():
        print("run `python -m jobs.aqi_compare` first")
        return 1
    src = sorted(glob.glob(str(ROOT / "data/lake/bronze/cpcb/source=vonter/ingest_date=*"
                                "/cpcb-aqi.parquet")))[-1]
    c = duckdb.connect(config={"threads": 2, "memory_limit": "2GB"})
    unpivot = ", ".join(f'"{h}"' for h in HOURS)
    c.execute(f"""
        CREATE VIEW published AS
        WITH long AS (
          SELECT "Station ID" AS station_id, cast("Date" AS date) AS service_date_ist,
                 cast(replace(hour, ':00:00', '') AS int) AS h, aqi
          FROM (UNPIVOT (SELECT * FROM read_parquet('{src}')
                         WHERE {load_scope().sql_filter("duckdb")})
                ON {unpivot} INTO NAME hour VALUE aqi)
          WHERE aqi IS NOT NULL AND aqi > 0)
        SELECT station_id, service_date_ist,
               count(*) AS hours_published,
               max(aqi) AS aqi_pub_max,
               round(avg(aqi)) AS aqi_pub_mean,
               max(aqi) FILTER (WHERE h = 16) AS aqi_pub_1600
        FROM long GROUP BY 1, 2""")
    c.execute(f"CREATE VIEW ours AS SELECT * FROM '{OURS.as_posix()}'")
    j = c.execute(f"""
        SELECT count(*) AS n,
               round(corr(aqi_raw, aqi_pub_mean), 3) AS corr_mean,
               round(corr(aqi_raw, aqi_pub_max), 3) AS corr_max,
               round(median(aqi_raw - aqi_pub_mean), 1) AS median_diff_mean,
               round(median(aqi_raw - aqi_pub_max), 1) AS median_diff_max,
               round(100 * avg(CASE WHEN category_raw = {category_sql('aqi_pub_mean')}
                                    THEN 1 ELSE 0 END), 1) AS pct_same_category_mean
        FROM ours JOIN published USING (station_id, service_date_ist)
        WHERE aqi_raw IS NOT NULL AND hours_published >= 16""").df().iloc[0]
    lines = [
        "# Does our AQI match the published one?", "",
        "Our daily National AQI (recomputed from all readings) against the source's published",
        "hourly AQI aggregated per station-day. The published series is *instantaneous* hour-",
        "ending AQI, so it is a tracking check, not an equality check. Days with at least 16",
        "published hours only.", "",
        f"- Station-days compared: **{int(j.n):,}**",
        f"- Correlation with the day's mean published AQI: **{j.corr_mean}**; with the day's "
        f"max: **{j.corr_max}**",
        f"- Median difference (ours − published mean): **{j.median_diff_mean}**; "
        f"vs published max: **{j.median_diff_max}**",
        f"- Same AQI category as the published daily mean: **{j.pct_same_category_mean}%**", "",
        "A high correlation with a positive median difference against the mean, and a negative",
        "one against the max, is what a 24-hour average should look like beside an",
        "instantaneous series.",
    ]
    (ROOT / "docs" / "aqi_sanity.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
