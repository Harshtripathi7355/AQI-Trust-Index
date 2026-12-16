from __future__ import annotations

import pytest


@pytest.fixture(scope="session")
def spark():
    import os

    from engine.spark import get_spark

    # Tiny frames: 2 cores, 2 partitions. On Windows each Python task starts a new worker
    # process, so local[*] (12 tasks per stage) makes the suite several times slower.
    os.environ.setdefault("AIRTRUST_SPARK_MASTER", "local[2]")
    session = get_spark("airtrust-tests", shuffle_partitions=2, ui=False)
    yield session
    session.stop()
