"""The Parquet edge list must carry exactly the same graph as the in-memory one."""

from engine.neighbours import load_edges, load_edges_spark


def test_parquet_edges_match_the_computed_graph(spark):
    rows = load_edges_spark(spark, rebuild=True).collect()
    assert len(rows) == len(load_edges())
    assert {(r.station_id, r.neighbour_id) for r in rows} == {(a, b) for a, b, _ in load_edges()}
    assert all(r.distance_km >= 0 for r in rows)
    assert all(r.station_id != r.neighbour_id for r in rows)
