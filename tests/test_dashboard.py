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
