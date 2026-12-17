"""gold/aqi_raw_vs_clean: daily CPCB AQI from all readings vs from trusted readings only.

"raw" is our own recomputation from every reading, which stands in for the official AQI; the
dataset's published hourly AQI is a different (instantaneous) quantity, see domain_notes §7.
Usage: python -m jobs.aqi_compare
"""

from __future__ import annotations

import pandas as pd

from engine.aqi.calculator import daily_aqi
from engine.aqi.daily import daily_concentrations, trusted
from engine.health import health
from engine.paths import gold, silver, uri
from engine.spark import get_spark

CATS = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"]


def to_aqi(conc: pd.DataFrame, tag: str) -> pd.DataFrame:
    rows = []
    for (sid, day), g in conc.groupby(["station_id", "service_date_ist"]):
        c = dict(zip(g.parameter, g.conc, strict=True))
        h = dict(zip(g.parameter, g.hours, strict=True))
        r = daily_aqi(c, h)
        rows.append({"station_id": sid, "service_date_ist": day, f"aqi_{tag}": r.aqi,
                     f"category_{tag}": r.category, f"dominant_{tag}": r.dominant,
                     f"n_pollutants_{tag}": len(r.sub_indices)})
    return pd.DataFrame(rows)


def main() -> None:
    spark = get_spark("aqi_compare", shuffle_partitions=48)
    readings = spark.read.format("delta").load(uri(silver("readings_long"))).select(
        "station_id", "ts_ist", "parameter", "value", "service_date_ist")
    flags = spark.read.format("delta").load(uri(gold("quality_flags")))
    drift = spark.read.format("delta").load(uri(gold("drift_flags")))

    with health(spark, "aqi_raw_vs_clean") as run:
        raw = daily_concentrations(readings).toPandas()
        clean = daily_concentrations(trusted(readings, flags, drift)).toPandas()
        run.rows_in = len(raw)
        run.rows_rejected = len(raw) - len(clean)
        out = to_aqi(raw, "raw").merge(to_aqi(clean, "clean"),
                                       on=["station_id", "service_date_ist"], how="left")
        out["category_flipped"] = (out.category_raw.notna() & out.category_clean.notna()
                                   & (out.category_raw != out.category_clean))
        out["lost_validity"] = out.aqi_raw.notna() & out.aqi_clean.isna()
        out["service_date_ist"] = pd.to_datetime(out.service_date_ist)
        path = gold("aqi_raw_vs_clean")
        path.mkdir(parents=True, exist_ok=True)
        out.to_parquet(path / "part-0.parquet", index=False)
        run.rows_out = len(out)

    both = out[out.aqi_raw.notna() & out.aqi_clean.notna()]
    print(f"station-days: {len(out):,}; valid raw AQI: {out.aqi_raw.notna().sum():,}; "
          f"valid both: {len(both):,}")
    print(f"category flips: {both.category_flipped.sum():,} "
          f"({100 * both.category_flipped.mean():.2f}% of days valid in both)")
    print(f"raw-valid days that lose validity when cleaned: {out.lost_validity.sum():,}")
    print(pd.crosstab(both.category_raw, both.category_clean).reindex(
        index=CATS, columns=CATS, fill_value=0))


if __name__ == "__main__":
    main()
