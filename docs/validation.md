# Validation

How well do the rules actually find faults? Two checks the plan asks for: hand labelling, and an event sanity check.

## 1. Hand-labelled station-days

`scripts/validation_sample.py` samples 110 station-days with a fixed seed: 10 per rule, plus 30 with no flag at all (to catch misses). It plots each with three days of context, the neighbour median in grey, and flagged readings as red dots, then writes `docs/validation/sample.csv`.

The sample does not say which rule picked a day, so the labeller is not anchored by it.

Labels go in `docs/validation/labels.csv` as `id,label,note`, with label one of `fault`, `ok` or `unsure`. `scripts/validation_score.py` then computes per-rule precision, a miss-rate estimate from the unflagged days, and 95% Wilson intervals, into `docs/validation/scores.md`.

**Status: not yet labelled.** Blocked on the rules re-run with R05 v2, since labelling against flags that are about to change would waste the effort.

### What counts as a fault

- **fault:** the instrument is wrong. A flat line at a repeated value, a run of exact zeros while neighbours report normally, PM2.5 above PM10 beyond tolerance, a spike at one station that no neighbour sees, a sustained offset against all neighbours.
- **ok:** the reading is plausible. A citywide event (Diwali, a dust storm, stubble burning), a real local source such as traffic or construction, or an instrument stopping cleanly (missing data, not wrong data).
- **unsure:** the plot does not settle it. Too few neighbours reporting, or an ambiguous shape.

## 2. Event sanity check

`scripts/event_check.py` tests the rule the plan calls essential: a region-wide event must not read as a sensor fault. It compares the share of PM readings flagged on Diwali nights and stubble-burning peaks with ordinary late-November nights, and exits non-zero on failure.

Results and the R05 v2 fix it triggered are in [fault_taxonomy.md](fault_taxonomy.md).
