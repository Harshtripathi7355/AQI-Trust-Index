"""Phase 5 live feed: data.gov.in real-time AQI snapshot → Bronze JSON → silver live_readings.

The resource is an hourly snapshot: per station × pollutant a min, max and avg with the
station's last_update time (IST). Each call is saved untouched under
bronze/cpcb/source=datagov_live/ingest_date=YYYY-MM-DD/HHMMSS_<state>.json, then parsed and
merged into silver/live_readings.parquet on (station_id, ts_ist, parameter): re-fetching an
hour that has not changed adds nothing, and a corrected value replaces the old one.

Station names map to our station_id through seeds/stations.csv (current_name, the live name).
Unmatched stations are kept with station_id = null and counted, never guessed.

Light by design (DuckDB, no Spark) so it can run every hour on a laptop.
Usage: python -m jobs.live_ingest            # fetch every state in scope once
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

from engine.paths import bronze, silver
from engine.scope import load_scope

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_stations import fetch_payload  # noqa: E402

PARAM = {"PM2.5": "PM2.5", "PM10": "PM10", "NO2": "NO2", "SO2": "SO2", "CO": "CO",
         "OZONE": "O3", "NH3": "NH3"}
LIVE = silver("live_readings.parquet")


def compact(name: str) -> str:
    return "".join(name.lower().split())


def station_ids() -> dict[str, str]:
    with (ROOT / "seeds" / "stations.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = {}
    for r in rows:
        for n in (r["current_name"], r["station_name"]):
            if n:
                out[compact(n)] = r["station_id"]
    return out


def parse(payload: dict, fetched_at: datetime) -> pd.DataFrame:
    ids = station_ids()
    rows = []
    for r in payload.get("records", []):
        p = PARAM.get(r.get("pollutant_id", ""))
        if not p:
            continue
        rows.append({
            "station_id": ids.get(compact(r["station"])),
            "station_name": r["station"].strip(),
            "city": (r.get("city") or "").strip(),
            "ts_ist": datetime.strptime(r["last_update"], "%d-%m-%Y %H:%M:%S"),
            "parameter": p,
            "avg_value": pd.to_numeric(r.get("avg_value"), errors="coerce"),
            "min_value": pd.to_numeric(r.get("min_value"), errors="coerce"),
            "max_value": pd.to_numeric(r.get("max_value"), errors="coerce"),
            "fetched_at": fetched_at,
        })
    return pd.DataFrame(rows)


def merge(new: pd.DataFrame, path: Path = LIVE) -> tuple[int, int]:
    """Upsert on (station_name, ts_ist, parameter); the latest fetch wins. → (before, after)."""
    c = duckdb.connect()
    c.register("new", new)
    old = f"SELECT * FROM '{path.as_posix()}'" if path.exists() else "SELECT * FROM new LIMIT 0"
    before = c.execute(f"SELECT count(*) FROM ({old})").fetchone()[0]
    merged = c.execute(f"""
        SELECT * FROM (({old}) UNION ALL BY NAME (SELECT * FROM new))
        QUALIFY row_number() OVER (PARTITION BY station_name, ts_ist, parameter
                                   ORDER BY fetched_at DESC) = 1
        ORDER BY ts_ist, station_name, parameter""").df()
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(path, index=False)
    return before, len(merged)


def main() -> None:
    now = datetime.now()
    out = bronze("datagov_live") / f"ingest_date={now:%Y-%m-%d}"
    out.mkdir(parents=True, exist_ok=True)
    frames = []
    for area in load_scope().areas:
        payload = fetch_payload(area.state)
        (out / f"{now:%H%M%S}_{area.state.lower().replace(' ', '_')}.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        df = parse(payload, now)
        if area.cities and len(df):
            df = df[df.city.isin(area.cities)]
        frames.append(df)
    new = pd.concat(frames, ignore_index=True)
    before, after = merge(new)
    print(f"fetched {len(new)} rows ({new.station_id.isna().sum()} unmatched); "
          f"live_readings {before:,} -> {after:,}; newest {new.ts_ist.max()}")


if __name__ == "__main__":
    main()
