from engine.health import Run


def test_health_row_written_and_failure_marked(spark, tmp_path, monkeypatch):
    monkeypatch.setenv("AIRTRUST_LAKE", str(tmp_path / "lake"))
    import importlib

    import engine.health as h
    import engine.paths as paths
    importlib.reload(paths)
    importlib.reload(h)

    h.write_health(spark, Run("trust", rows_in=10, rows_out=9, rows_rejected=1), 2.5)
    try:
        with h.health(spark, "aqi", rows_in=3):
            raise ValueError("boom")
    except ValueError:
        pass

    rows = spark.read.format("delta").load(
        paths.uri(paths.gold("pipeline_health"))).collect()
    stages = sorted(r.stage for r in rows)
    assert stages == ["aqi (failed)", "trust"]
    trust = next(r for r in rows if r.stage == "trust")
    assert (trust.rows_in, trust.rows_out, trust.rows_rejected) == (10, 9, 1)
    assert trust.duration_s == 2.5
    assert len({r.run_id for r in rows}) == 2
