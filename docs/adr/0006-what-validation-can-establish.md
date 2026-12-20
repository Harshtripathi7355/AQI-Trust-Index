# ADR 0006: What the validation protocol can and cannot establish

**Status:** accepted (2026-12-19)

**Context:** 106 station-days — 10 per rule plus 30 carrying no flag at all — sampled with a fixed seed, plotted blind with three days of context, and labelled `fault` / `ok` / `unsure` without the labeller knowing which rule picked each day. Result: 53 fault, 44 ok, 9 unsure; 71% precision over all flagged days, 11% miss rate. Working through the per-rule numbers surfaced two facts about the *protocol*, not about the rules.

## 1. The labels were produced by a model, not a person

The value of a hand label is that it is independent evidence: a person looking at a plot does not share the assumptions baked into the rules. A model works from the same written heuristics the rules encode — flat means stuck, a lone spike means fault, moving with the neighbours means real — so where a rule's premise is wrong, the labeller is wrong in the same direction and the error shows up as **agreement, not disagreement**. That is the one thing a validation set exists to catch, and this one cannot.

It still catches gross failures, still gives a rough ranking of which rules are noisiest, and the 30 unflagged days still test for misses — that part is less assumption-bound, since something visibly wrong is either there or it is not.

## 2. The plot window is three days; some rules work on months

R07 detects calibration drift across months. Inside a 3-day window a drifting sensor is indistinguishable from a steady offset, so the labeller called 7 of 10 R07 days `ok` — correctly, on the evidence it was given. The resulting 22% precision is an artifact of the protocol, not a property of R07.

The proof is site_118's NO2, labelled `ok` as "a constant ~5x offset". Its monthly ratio to its neighbours is 0.33, then 3.02, then 0.27, then 2.20, then 2.69 — a tenfold swing in its relationship to its neighbours. R07 is right and the validation could not see it.

**Decision:** report a per-rule precision only where the plot window can show the phenomenon the rule detects. A month-scale rule needs a month-scale plot. Always record label provenance in `docs/validation/labels.csv`, and quote any figure derived from it as model-labelled, never as human validation.

**Consequences:**

- **R07's number is withheld, not quoted.** Until the sample provides month-scale plots there is no measured precision for R07, and "no number" is the honest state — better than a 22% that measures the plot width.
- **R06's 56% describes a rule that is no longer shipped.** v3 (ADR 0005) changed the premise the labeller was disagreeing with, so the figure must be re-measured against v3 before it is used again. Meanwhile R06 has no current precision figure either.
- **R10 ships with a provisional threshold and no validation at all.** `max_damping: 0.15` was chosen from the November 2024 distribution and three known cases. That is not validation: R10 needs its own sample of ten labelled days like every other rule.
- **The two spatial rules and R10 therefore ship without a usable precision figure.** The 71% overall number is carried by the single-reading rules (R02, R03, R04), which are exactly the ones least in need of checking.
- **Re-labelling by hand remains the fix for (1).** The sample is fixed-seed, so a human pass can be compared directly against the model's.

---

**Follow-up (2026-12-20).** The sample was redrawn against R06 v3 and R10 and re-labelled.
The decision above held up and was applied: `scripts/validation_score.py` now reports R07 and
R09 apart from the headline instead of letting their numbers travel, R06 v3 was re-measured
(70%, 40–89%, against v2's 56%), and R10 was sampled (10 of 10 called faults, which this ADR's
own reasoning says cannot be quoted as precision, since R10's threshold came from the misses of
the round before).

Two things this ADR did not anticipate.

**The plotting code is part of the instrument.** Round one of the new sample was discarded:
two labellers working independently on different halves reported the same three rendering
defects, each of which could change a label. PM10 was drawn only on R04 days, which both told
the labeller which rule was in play and made R04 misses undetectable in the unflagged stratum.
Gaps were bridged by a straight line, so an outage looked like a drifting instrument — one
labeller called six such days `fault`. Stations with no neighbours drew no grey line and said
nothing. The test suite could not have caught any of this, and neither could reading the code;
it took someone looking at the pictures. Add to the decision: **a change to the plotting code
invalidates existing labels**, exactly as a change to a rule does.

**A protocol can flatter as well as understate.** The miss rate rose from 11% to 20% once PM10
was drawn on every PM2.5 day. The old figure was not noise around the new one; it was an
undercount with a cause. ADR 0006 was written about protocols that cannot *see* a fault class
(R07, R09). This is the same failure on the recall side, and it is harder to notice, because a
protocol that misses misses looks like a pipeline that does not miss.
