"""Regenerate the README's rule table from config/rules.yaml, between the HTML markers.

Keeps the showcase table from drifting away from the thresholds the code actually uses.
Usage: python scripts/update_readme_rules.py   (run after changing config/rules.yaml)
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.rules import load_rules  # noqa: E402

START, END = "<!-- rules:start -->", "<!-- rules:end -->"
CATCHES = {
    "R01_completeness": "a day with too few readings",
    "R02_zero_run": "a run of exact zeros (a dead channel, not clean air)",
    "R02_ceiling": "readings pinned at the analyser's 1000 µg/m³ ceiling",
    "R03_flatline": "a value repeated for hours (stuck sensor), resolution-aware",
    "R04_pm25_gt_pm10": "PM2.5 above PM10, which is physically impossible",
    "R05_hampel": "a spike its own neighbours did not see",
    "R06_spatial": ("a reading further from its neighbours than that station usually is, "
                    "for that month and hour"),
    "R07_drift": "a sustained offset from neighbours, with the season removed",
    "R09_diurnal": "a daily shape inverted against its neighbours'",
    "R10_damped": "a day that barely moves while its neighbours do",
}
# Every rule in config/rules.yaml must appear here; test_config checks the table is current,
# but a rule missing from ORDER is skipped silently, which is how R10 went unlisted at first.
ORDER = ["R01_completeness", "R02_zero_run", "R02_ceiling", "R03_flatline",
         "R04_pm25_gt_pm10", "R05_hampel", "R06_spatial", "R07_drift", "R09_diurnal",
         "R10_damped"]


def table() -> str:
    rules = load_rules()
    rows = ["| Rule | Severity | Catches | Key thresholds |", "|---|---|---|---|"]
    missing = sorted(set(rules) - set(ORDER))
    if missing:                      # fail loudly rather than quietly omit a shipped rule
        raise SystemExit(f"rules missing from ORDER/CATCHES in {__file__}: {missing}")
    for rid in ORDER:
        r = rules[rid]
        keys = [k for k in ("min_hours", "ceiling", "tolerance", "n_sigmas", "z_threshold",
                            "min_ratio", "max_corr", "min_share", "max_damping",
                            "regional_baseline_hours") if k in r.params]
        thresholds = ", ".join(f"{k} {r.params[k]}" for k in keys) or "see config"
        rows.append(f"| `{rid}` v{r.version} | {r.severity} | {CATCHES[rid]} | {thresholds} |")
    rows.append("")
    rows.append("R08 (timestamps) is not a flag: the source labels IST as UTC, and Silver fixes "
                "it once, with the evidence in [docs/fault_taxonomy.md](docs/fault_taxonomy.md).")
    return "\n".join(rows)


def main() -> None:
    p = ROOT / "README.md"
    s = p.read_text(encoding="utf-8")
    if START not in s:
        raise SystemExit(f"{START} marker not found in README.md")
    head, rest = s.split(START, 1)
    _, tail = rest.split(END, 1)
    p.write_text(f"{head}{START}\n{table()}\n{END}{tail}", encoding="utf-8")
    print("README rule table updated")


if __name__ == "__main__":
    main()
