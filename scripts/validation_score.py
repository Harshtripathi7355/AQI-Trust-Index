"""Score the hand labels: per-rule precision and a miss-rate estimate.

Inputs: docs/validation/sample.csv (id, station_id, parameter, day, rule) and
docs/validation/labels.csv (id, label in {fault, ok, unsure}, note).
* Precision for a rule = fault / (fault + ok) over the days that rule picked.
* Unflagged days ("none") labelled fault are misses. The miss rate on clean days, times the
  share of station-days that are clean, estimates how many faulty days no rule sees.
'unsure' labels are reported but left out of both ratios.
Writes docs/validation/scores.md.
"""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
V = ROOT / "docs" / "validation"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval: honest bounds for the small n here."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def main() -> None:
    s = pd.read_csv(V / "sample.csv")
    lab = pd.read_csv(V / "labels.csv")
    d = s.merge(lab, on="id", how="left")
    missing = d.label.isna().sum()
    # A day flagged by several rules was labelled once; credit it to each of them.
    per_rule = d.assign(rule=d.rule.str.split("+")).explode("rule")
    rows = []
    for rule, g in per_rule.groupby("rule"):
        f, o, u = (g.label == "fault").sum(), (g.label == "ok").sum(), (g.label == "unsure").sum()
        n = f + o
        if rule == "none":
            lo, hi = wilson(f, n)
            rows.append((rule, len(g), f, o, u, "miss rate", f / n if n else math.nan, lo, hi))
        else:
            lo, hi = wilson(f, n)
            rows.append((rule, len(g), f, o, u, "precision", f / n if n else math.nan, lo, hi))
    t = pd.DataFrame(rows, columns=["rule", "sampled", "fault", "ok", "unsure", "metric",
                                    "value", "ci_low", "ci_high"])
    flagged = d[d.rule != "none"]   # whole days, not rule-credits: no double counting
    fk, fn = (flagged.label == "fault").sum(), flagged.label.isin(["fault", "ok"]).sum()
    lo, hi = wilson(fk, fn)
    # This file is the most quotable artifact in the repo, so its provenance travels with it
    # rather than living one document away.
    lines = ["# Validation scores", "",
             "> **These labels were produced by a model, not a person.** A model works from the",
             "> same heuristics the rules encode, so where a rule's premise is wrong both tend to",
             "> fail the same way and it shows up as agreement rather than disagreement. Treat",
             "> these as a smoke test, not a certification, and read the caveat at the top of",
             "> [../validation.md](../validation.md) before quoting any figure here.",
             "",
             f"{len(d)} station-days sampled, {missing} unlabelled.", "",
             "| Rule | Sampled | Fault | OK | Unsure | Metric | Value | 95% CI |",
             "|---|---|---|---|---|---|---|---|"]
    for r in t.itertuples():
        lines.append(f"| {r.rule} | {r.sampled} | {r.fault} | {r.ok} | {r.unsure} | {r.metric} "
                     f"| {r.value:.0%} | {r.ci_low:.0%}–{r.ci_high:.0%} |")
    lines += ["", f"All flagged days together: precision {fk / fn:.0%} "
                  f"(95% CI {lo:.0%}–{hi:.0%}, n = {fn})."]
    (V / "scores.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
