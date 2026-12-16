"""The processing region, from config/scope.yaml.

One definition used by DuckDB scripts and Spark jobs alike: `sql_filter()` returns a WHERE
clause that works in both engines. City names in the source sometimes carry trailing spaces
("Palwal "), so comparisons trim them.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "config" / "scope.yaml"


@dataclass(frozen=True)
class Area:
    state: str
    cities: tuple[str, ...] = ()  # empty = every city in the state


@dataclass(frozen=True)
class Scope:
    region: str
    years: tuple[int, ...]
    areas: tuple[Area, ...]

    @property
    def states(self) -> list[str]:
        return [a.state for a in self.areas]

    def sql_filter(self, dialect: str = "duckdb") -> str:
        """WHERE clause over the source's "State"/"City" columns.

        DuckDB quotes identifiers with double quotes; Spark SQL with backticks (in Spark a
        double-quoted token is a string literal, which would silently match nothing).
        """
        q = {"duckdb": '"', "spark": "`"}[dialect]
        state_col, city_col = f"{q}State{q}", f"{q}City{q}"
        parts = []
        for a in self.areas:
            cond = f"trim({state_col}) = {_lit(a.state)}"
            if a.cities:
                cond += f" AND trim({city_col}) IN ({', '.join(_lit(c) for c in a.cities)})"
            parts.append(f"({cond})")
        return "(" + " OR ".join(parts) + ")"


def _lit(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def load_scope(path: Path = DEFAULT) -> Scope:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    areas = tuple(Area(a["state"], tuple(a.get("cities") or ())) for a in raw["areas"])
    if not areas:
        raise ValueError(f"{path}: no areas")
    return Scope(region=raw["region"], years=tuple(raw["years"]), areas=areas)
