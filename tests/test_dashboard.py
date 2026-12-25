"""The dashboard must at least import, run, and fail legibly without serving data.

Streamlit's AppTest runs the script in-process: no browser, no server. This catches a typo or
a renamed column, which otherwise only shows up when someone opens the page.
"""

import pytest

pytest.importorskip("streamlit")

from pathlib import Path  # noqa: E402

from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py")


def test_app_tells_the_user_what_to_run_when_there_is_no_serving_data(tmp_path, monkeypatch):
    monkeypatch.setenv("AIRTRUST_LAKE", str(tmp_path / "lake"))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("export_serve" in e.value for e in at.error)


SERVE = Path(__file__).resolve().parents[1] / "data" / "serve"


@pytest.mark.skipif(not (SERVE / "station_summary.parquet").exists(),
                    reason="no exported serving files; run jobs.export_serve")
def test_app_renders_against_the_real_serving_files():
    """The test above only exercises the empty-data path.

    Everything that actually breaks after a rebuild - a renamed grade column, a parameter
    dropped from scoring, a null where a number is formatted - lives on the path where data
    is present, and nothing covered it. Skipped in CI, where data/ does not exist.
    """
    # serve() is @st.cache_data keyed on the table name alone, so the empty-lake test above
    # leaves an empty frame cached under "station_summary" and this one would read it. Harmless
    # in the app, where the path never changes; fatal to running both tests in one process.
    import streamlit as st

    st.cache_data.clear()
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]


DEMO = Path(__file__).resolve().parents[1] / "data" / "demo"


@pytest.mark.skipif(not (SERVE / "station_summary.parquet").exists()
                    or not (DEMO / "readings.parquet").exists(),
                    reason="no serving or demo files; run jobs.export_serve and "
                           "scripts/export_demo.py")
def test_app_runs_in_its_hosted_shape_without_the_lake(tmp_path, monkeypatch):
    """The deployed copy has no Delta lake, only data/serve and data/demo.

    That path has its own query builders and its own date bounds, so it can break while the
    local app stays green. Building a root with the two small sets and no lake is the only
    way to exercise it before it is live.
    """
    import shutil

    import streamlit as st

    for src in (SERVE, DEMO):
        shutil.copytree(src, tmp_path / src.name)
    monkeypatch.setenv("AIRTRUST_LAKE", str(tmp_path / "lake"))  # deliberately absent
    st.cache_data.clear()
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=120).run()
    assert not at.exception, at.exception
    assert not at.error, [e.value for e in at.error]
