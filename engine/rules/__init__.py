"""Config-driven rules. Every rule: (readings_long, RuleConfig) -> flags DataFrame.

Flags schema (FLAG_COLUMNS): one row per reading (or station-day for R01) × rule fired.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pyspark.sql import Column, DataFrame
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parents[2]
FLAG_COLUMNS = ["station_id", "ts_ist", "parameter", "rule_id", "severity", "rule_version",
                "details"]


@dataclass(frozen=True)
class RuleConfig:
    id: str
    version: int
    severity: str
    applies_to: tuple[str, ...] = ()
    params: dict[str, Any] = field(default_factory=dict)


def load_rules(path: Path = ROOT / "config" / "rules.yaml") -> dict[str, RuleConfig]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))["rules"]
    return {r["id"]: RuleConfig(r["id"], int(r["version"]), r["severity"],
                                tuple(r.get("applies_to") or ()), dict(r.get("params") or {}))
            for r in raw}


def to_flags(df: DataFrame, cfg: RuleConfig, details: Column) -> DataFrame:
    return df.select(
        "station_id", "ts_ist", "parameter",
        F.lit(cfg.id).alias("rule_id"), F.lit(cfg.severity).alias("severity"),
        F.lit(cfg.version).alias("rule_version"), F.to_json(details).alias("details"),
    )
