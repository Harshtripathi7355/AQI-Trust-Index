"""Build seeds/stations.csv: coordinates for every station in scope (config/scope.yaml).

india-cpcb-aqi has no latitude/longitude, and CPCB's station-list endpoint is gone (404).
data.gov.in's "Real time Air Quality Index from various locations" resource does carry
coordinates, but only for stations live today and under today's names. So:

1. exact match on the trimmed station name, then the same ignoring whitespace;
2. otherwise an explicit, reviewed rename from seeds/station_aliases.csv;
3. anything still unmatched is reported and written with empty coordinates (never guessed).

The raw API response is kept under data/raw/stations/ so the seed can be rebuilt offline.

Usage:
  python scripts/build_stations.py --fetch      # call the API once per state in scope
                                                # (needs DATA_GOV_IN_API_KEY in .env)
  python scripts/build_stations.py              # rebuild from the newest saved responses
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import duckdb

from engine.scope import load_scope

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "stations"
VONTER = ROOT / "data" / "raw" / "vonter"
ALIASES = ROOT / "seeds" / "station_aliases.csv"
OUT = ROOT / "seeds" / "stations.csv"
RESOURCE = "3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69"
SOURCE = f"data.gov.in resource {RESOURCE} (Real time Air Quality Index from various locations)"


def api_key() -> str:
    if key := os.environ.get("DATA_GOV_IN_API_KEY"):
        return key
    env = ROOT / ".env"
    for line in env.read_text(encoding="utf-8").splitlines() if env.exists() else []:
        if line.startswith("DATA_GOV_IN_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("DATA_GOV_IN_API_KEY not set (environment or .env)")


def fetch_payload(state: str) -> dict:
    """One API call (with retries) for one state's live snapshot."""
    query = urllib.parse.urlencode(
        {"api-key": api_key(), "format": "json", "limit": 1000, "filters[state]": state}
    )
    url = f"https://api.data.gov.in/resource/{RESOURCE}?{query}"
    # data.gov.in tends to stall requests with Python's default urllib User-Agent.
    req = urllib.request.Request(url, headers={"User-Agent": "airtrust/0.1", "Accept": "*/*"})
    for attempt in range(1, 4):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.load(resp)
            break
        except (TimeoutError, OSError) as exc:  # URLError subclasses OSError
            print(f"  {state}: attempt {attempt} failed ({exc})")
            if attempt == 3:
                raise
            time.sleep(5 * attempt)
    return payload


def fetch(state: str) -> Path:
    payload = fetch_payload(state)
    RAW.mkdir(parents=True, exist_ok=True)
    slug = state.lower().replace(" ", "_")
    path = RAW / f"realtime_aqi_{slug}_{date.today().isoformat()}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"saved {payload.get('count')} records to {path.name}")
    return path


def newest_response(state: str) -> Path:
    slug = state.lower().replace(" ", "_")
    found = sorted(RAW.glob(f"realtime_aqi_{slug}_*.json"))
    if not found:
        raise SystemExit(f"no saved response for {state}: run with --fetch")
    return found[-1]


def compact(name: str) -> str:
    return "".join(name.lower().split())


def operator(name: str) -> str:
    return name.rsplit("-", 1)[-1].strip()


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(
        (lon2 - lon1) / 2
    ) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true", help="call the API instead of reusing")
    args = parser.parse_args()
    scope = load_scope()

    live: dict[str, tuple[float, float]] = {}
    live_file: dict[str, str] = {}
    for state in scope.states:
        if args.fetch:
            try:
                raw_path = fetch(state)
            except OSError as exc:
                print(f"  {state}: fetch failed ({exc}); using the newest saved response")
                raw_path = newest_response(state)
        else:
            raw_path = newest_response(state)
        for r in json.loads(raw_path.read_text(encoding="utf-8"))["records"]:
            if r.get("latitude") not in (None, "", "NA"):
                name = r["station"].strip()
                live[name] = (float(r["latitude"]), float(r["longitude"]))
                live_file[name] = raw_path.name
    # "Sector - 125, Noida" in the archive is "Sector-125, Noida" in the live feed.
    live_compact = {compact(n): n for n in live}
    with ALIASES.open(encoding="utf-8") as f:
        aliases = {row["historical_name"]: row["current_name"] for row in csv.DictReader(f)}

    files = [(VONTER / f"cpcb-air-quality-{y}.parquet").as_posix() for y in scope.years]
    ours = duckdb.sql(
        f"""SELECT DISTINCT "Station ID", trim("Station Name"), trim("State"), trim("City")
            FROM read_parquet({files!r}, union_by_name = true)
            WHERE {scope.sql_filter()} ORDER BY 3 DESC, 4, 2"""
    ).fetchall()

    rows, unmatched = [], []
    for station_id, name, state, city in ours:
        if name in live:
            current, method = name, "exact"
        elif compact(name) in live_compact:
            current, method = live_compact[compact(name)], "exact_ignoring_spaces"
        elif aliases.get(name) in live:
            current, method = aliases[name], "alias"
        else:
            current, method = "", "unmatched"
            unmatched.append(name)
        lat, lon = live.get(current, (None, None))
        rows.append(
            {
                "station_id": station_id,
                "station_name": name,
                "state": state,
                "city": city,
                "operator": operator(name),
                "current_name": current,
                "lat": lat,
                "lon": lon,
                "match_method": method,
                "source": f"{SOURCE}, {live_file[current]}" if current else "",
            }
        )

    with OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    located = [r for r in rows if r["lat"] is not None]
    print(f"wrote {OUT.relative_to(ROOT)}: {len(rows)} stations, "
          f"{sum(r['match_method'].startswith('exact') for r in rows)} exact, "
          f"{sum(r['match_method'] == 'alias' for r in rows)} alias, {len(unmatched)} unmatched")
    for name in unmatched:
        print(f"  unmatched: {name}")

    # Sanity for R06: neighbours within 10 km, and suspiciously close pairs.
    for radius in (5, 10, 15):
        counts = [
            sum(
                haversine_km((a["lat"], a["lon"]), (b["lat"], b["lon"])) <= radius
                for b in located
                if b is not a
            )
            for a in located
        ]
        print(f"neighbours within {radius:>2} km: min {min(counts)}, median "
              f"{sorted(counts)[len(counts) // 2]}, stations with < 3: "
              f"{sum(c < 3 for c in counts)}")
    close = sorted(
        (haversine_km((a["lat"], a["lon"]), (b["lat"], b["lon"])), a["station_name"],
         b["station_name"])
        for i, a in enumerate(located)
        for b in located[i + 1:]
    )[:3]
    for d, a, b in close:
        print(f"  closest pair: {a} <-> {b}: {d * 1000:.0f} m")


if __name__ == "__main__":
    main()
