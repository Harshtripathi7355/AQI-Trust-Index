"""Lake layout. Override the root with AIRTRUST_LAKE (tests point it at a temp directory)."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def lake() -> Path:
    return Path(os.environ.get("AIRTRUST_LAKE", ROOT / "data" / "lake"))


def bronze(source: str = "vonter") -> Path:
    return lake() / "bronze" / "cpcb" / f"source={source}"


def silver(table: str) -> Path:
    return lake() / "silver" / table


def gold(table: str) -> Path:
    return lake() / "gold" / table


def uri(path: Path) -> str:
    """Path string Spark accepts on every OS (forward slashes, no file:// needed)."""
    return path.resolve().as_posix()
