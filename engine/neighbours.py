"""Station neighbour graph from seeds/stations.csv (haversine distances).

Rule (docs/domain_notes.md §7): every station within radius_km, topped up to top_up_to
nearest stations within top_up_max_km. Stations still short of R06's minimum are simply
checked less (R06 marks them "insufficient neighbours" by producing no z-score).
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, l1, p2, l2 = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin((l2 - l1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def build_edges(stations: list[dict], radius_km: float, top_up_to: int,
                top_up_max_km: float) -> list[tuple[str, str, float]]:
    # Both, not just lat: a row with one coordinate would reach float("") and crash the
    # whole build. No seed row is half-located today, so this is a guard, not a fix.
    located = [s for s in stations
               if s.get("lat") not in (None, "") and s.get("lon") not in (None, "")]
    edges = []
    for a in located:
        dists = sorted(
            (haversine_km(float(a["lat"]), float(a["lon"]), float(b["lat"]), float(b["lon"])),
             b["station_id"])
            for b in located if b["station_id"] != a["station_id"]
        )
        chosen = {(d, sid) for d, sid in dists if d <= radius_km}
        if len(chosen) < top_up_to:
            chosen |= {(d, sid) for d, sid in dists[:top_up_to] if d <= top_up_max_km}
        chosen = sorted(chosen)
        edges += [(a["station_id"], sid, round(d, 3)) for d, sid in chosen]
    return edges


def load_edges() -> list[tuple[str, str, float]]:
    cfg = yaml.safe_load((ROOT / "config" / "rules.yaml").read_text(encoding="utf-8"))
    n = cfg["neighbours"]
    with (ROOT / "seeds" / "stations.csv").open(encoding="utf-8") as f:
        stations = list(csv.DictReader(f))
    return build_edges(stations, n["radius_km"], n["top_up_to"], n["top_up_max_km"])


EDGES_SCHEMA = "station_id string, neighbour_id string, distance_km double"


def edges_parquet(rebuild: bool = False) -> Path:
    """Materialise the edge list as silver/station_neighbours.parquet and return its path.

    Written with pyarrow, not Spark: `spark.createDataFrame(list)` ships the rows through a
    Python worker process, and spawning one can time out when the machine is busy, which
    killed three year-long rules runs on 2026-12-17. Reading a Parquet file stays in the JVM.
    """
    import pyarrow as pa
    import pyarrow.parquet as pq

    from engine.paths import silver

    path = silver("station_neighbours.parquet")
    if path.exists() and not rebuild:
        return path
    rows = load_edges()
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({
        "station_id": [r[0] for r in rows],
        "neighbour_id": [r[1] for r in rows],
        "distance_km": [float(r[2]) for r in rows]}), path)
    return path


def load_edges_spark(spark, rebuild: bool = False):
    """The edge list as a Spark DataFrame, read from Parquet (no Python worker)."""
    from engine.paths import uri

    return spark.read.parquet(uri(edges_parquet(rebuild)))
