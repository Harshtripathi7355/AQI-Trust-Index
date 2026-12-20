# Validation

How well do the rules actually find faults? Two checks the plan asks for: hand labelling, and an event sanity check.

## 1. Hand-labelled station-days

`scripts/validation_sample.py` samples 116 station-days with a fixed seed: 10 per rule, plus 30 with no flag at all (to catch misses). It plots each with three days of context, the neighbour median in grey, PM10 alongside on every PM2.5 day, and flagged readings as red rings, then writes `docs/validation/sample.csv`. Gaps break the line rather than being bridged, and a station with no neighbours says so on the plot.

The sample does not say which rule picked a day, so the labeller is not anchored by it.

Labels go in `docs/validation/labels.csv` as `id,label,note`, with label one of `fault`, `ok` or `unsure`. `scripts/validation_score.py` then computes per-rule precision, a miss-rate estimate from the unflagged days, and 95% Wilson intervals, into `docs/validation/scores.md`.

**Status (2026-12-20): labelled by a model, not by a person.** The sample was redrawn after
R06 reached v3 and R10 was added — the previous sample described R06 v2, a rule that no longer
exists — and 116 plots were labelled.

**Round one of this sample was discarded.** Two labellers working independently on different
halves reported the same three rendering defects, and all three could change a label: PM10 was
drawn only on R04 days (so the sample was not blind for R04, and R04 misses were undetectable
in the unflagged stratum), gaps were bridged by a straight line (so an outage looked like a
drifting instrument — one labeller called six such days `fault`), and a station with no
neighbours drew no grey line and said nothing. Fixed, re-rendered, re-labelled from scratch.
The lesson worth keeping: the plotting code is part of the instrument, and nothing in the test
suite could have caught any of this.

**This matters for what the precision and miss-rate numbers can claim, so read it before
quoting them.** The protocol above was written for a human labeller, and the value of a human
label is that it is *independent evidence*: a person looking at a plot does not share the
assumptions baked into the rules. A model labelling the same plots is not independent in that
way. It is working from the same written heuristics the rules encode — flat means stuck, a lone
spike means fault, moving with the neighbours means real — so where a rule's premise is wrong,
the labeller is likely to be wrong in the same direction and the error will not show up as
disagreement.

What the exercise still buys, and it is not nothing:

- It catches **gross** failures: a rule firing on plainly normal data, or missing something
  obvious, will still show up.
- It gives a **rough** precision figure and a sense of which rules are noisiest.
- The 30 unflagged days still test for misses, and that part is less assumption-bound: either
  something visibly wrong is there or it is not.

What it cannot do is settle whether the rules' *premises* are right. For that the plots need a
person, ideally one who knows these instruments. The labels file records its provenance, and
any precision figure derived from it should be reported as model-labelled, never as human
validation. Re-labelling by hand later would strengthen the claim, and the sample is fixed-seed,
so the two could be compared directly.

### What counts as a fault

- **fault:** the instrument is wrong. A flat line at a repeated value, a run of exact zeros while neighbours report normally, PM2.5 above PM10 beyond tolerance, a spike at one station that no neighbour sees, a sustained offset against all neighbours.
- **ok:** the reading is plausible. A citywide event (Diwali, a dust storm, stubble burning), a real local source such as traffic or construction, or an instrument stopping cleanly (missing data, not wrong data).
- **unsure:** the plot does not settle it. Too few neighbours reporting, or an ambiguous shape.

## 2. Event sanity check

`scripts/event_check.py` tests the rule the plan calls essential: a region-wide event must not read as a sensor fault. It compares the share of PM readings flagged on Diwali nights and stubble-burning peaks with ordinary late-November nights, and exits non-zero on failure.

Results and the R05 v2 fix it triggered are in [fault_taxonomy.md](fault_taxonomy.md).
