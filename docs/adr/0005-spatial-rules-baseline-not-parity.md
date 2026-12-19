# ADR 0005: Spatial rules compare against a station's own baseline, not parity

**Status:** accepted (2026-12-19)

**Context:** R06 v2 compared every reading with the median of its neighbours at the same timestamp and flagged the difference. That measures *siting*, not faults. Three independent lines of evidence say so:

- **Composition.** 62% of R06's flags were CO and NO2, the two gases with the steepest kerbside gradients — short-lived, emitted at the kerb, falling off sharply within a few hundred metres of a road. Both PM channels together were 23.5%. A monitor beside a trunk road genuinely sees different air from one 10 km away.
- **Persistence.** The worst station-parameters fired on hundreds of distinct days, and the named sites are the ones a Delhi commuter would predict: ITO, Anand Vihar, IGI Airport T3, CRRI Mathura Road. An instrument that breaks on half the days of three years and is otherwise perfect is not a plausible failure mode; a permanently busier location is. Their own data is internally clean — validity 0.999 against a network mean of 0.94 — so they lost trust *only* for disagreeing with their neighbours.
- **Labels.** A blind labelled sample put R06 v2's precision at 56%, and the labeller called the steady-offset population `ok` without being prompted, describing days sitting 2–5x above or below their neighbours for 72 hours with a normal, noisy, diurnal shape.

**Decision:** R06 v3 baselines each station-parameter's own typical log-ratio to its neighbours, per **month and hour of day**, and flags departures from that baseline rather than from parity (`engine/rules/spatial.py`, `config/rules.yaml`). A kerbside station reliably at 2x is unremarkable; the same station at 6x, or suddenly at parity, is not.

The hour-of-day key is not optional. A kerbside station is not uniformly 3x its neighbours — it is about 3x at the morning peak and near parity at 03:00, and a single monthly scalar cannot express that. With a flat monthly baseline ITO's NO2 fell only 26%, against 55% for NO2 overall; the residual kept flagging the peaks.

**Measured on Nov 2024:** 7,245 → 3,144 flags (−57%). NO2 −72%. ITO NO2 349 → 141.

**Consequences:**

- **The work divides cleanly with the other spatial rules.** R06 asks whether a station departed from its own relation to its neighbours; R07 asks whether that relation is itself moving across months; R09 asks whether the diurnal *shape* is wrong. R06 v2 was answering all three badly at once.
- **A station that is wrong in the same way for a whole month is invisible to R06, by construction.** The offset is absorbed into that month's baseline. That is R07's responsibility, and it is a real hole in the one-month-at-a-time case where R07 has too little history.
- **The baseline needs data.** A bucket needs `min_baseline_points: 40` (about 10 days of that hour of day) before it is trusted; below that the rule **falls back to parity**, i.e. v2 behaviour, with v2's defect. Sparse station-parameter-months are therefore still measuring siting.
- **The 56% precision figure no longer describes a shipped rule.** It was measured against v2 and must be re-measured against v3 (ADR 0006).
