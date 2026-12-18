"""Config and docs must not drift apart. No Spark: these run in a second."""

from pathlib import Path

import yaml

from engine.rules import load_rules
from engine.trust import load_trust_config

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = (ROOT / "docs" / "fault_taxonomy.md").read_text(encoding="utf-8")
RULES_YAML = yaml.safe_load((ROOT / "config" / "rules.yaml").read_text(encoding="utf-8"))


def test_every_rule_is_documented():
    for rule_id in load_rules():
        assert rule_id.split("_")[0] in TAXONOMY, f"{rule_id} missing from fault_taxonomy.md"


def test_severities_are_known():
    weights = load_trust_config()["severity_weight"]
    for cfg in load_rules().values():
        assert cfg.severity in weights, f"{cfg.id}: severity {cfg.severity} has no weight"


def test_trust_parameters_are_covered_by_rules():
    cfg = load_trust_config()
    covered = {p for r in load_rules().values() for p in r.applies_to}
    assert set(cfg["scored_parameters"]) <= covered
    consistency_rules = {"R06_spatial", "R07_drift", "R09_diurnal"}
    by_consistency = {p for rid, r in load_rules().items() if rid in consistency_rules
                      for p in r.applies_to}
    assert set(cfg["consistency_parameters"]) == by_consistency


def test_weights_and_grades_are_sane():
    cfg = load_trust_config()
    assert abs(sum(cfg["weights"].values()) - 1.0) < 1e-9
    grades = cfg["grades"]
    assert sorted(grades, key=lambda g: -grades[g]) == ["A", "B", "C", "D"]
    assert all(0 < v < 100 for v in grades.values())


def test_rule_versions_are_positive_ints():
    for r in RULES_YAML["rules"]:
        assert isinstance(r["version"], int) and r["version"] >= 1


def test_neighbour_settings_are_consistent():
    n = RULES_YAML["neighbours"]
    assert n["radius_km"] <= n["top_up_max_km"]
    assert n["top_up_to"] >= load_rules()["R06_spatial"].params["min_neighbours"]


def test_readme_rule_table_is_current():
    """scripts/update_readme_rules.py must have been re-run after a threshold change."""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from update_readme_rules import END, START, table

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    current = readme.split(START, 1)[1].split(END, 1)[0].strip()
    assert current == table().strip(), "run python scripts/update_readme_rules.py"
