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
