# ADR 0003: Rule-based faults and score over a learned model

**Status:** accepted (2026-12-17)

**Context:** The trust score is meant for people who will argue with it: station operators, regulators, journalists. There are no labelled sensor faults for Indian CPCB data. The validation set is about 100 station-days labelled by hand.

**Decision:** faults are detected by named, versioned rules (`config/rules.yaml`). The score is a fixed weighted sum of three components (`config/trust.yaml`, docs/trust_score.md). No anomaly-detection model is used.

**Why:**
- **Every point lost is traceable.** For example: "−20: 24 of 48 readings were a zero run (R02 v1)". An isolation forest gives a number nobody can contest or fix.
- **No labels to train on.** About 100 labels can check rules (precision and recall), but they are far too few to fit and validate a model without overfitting.
- **Domain knowledge transfers.** Instrument ceilings, the PM2.5 ≤ PM10 relation, resolution-aware flatlines and regional events are known physics or known operations. A model would have to rediscover them from data that contains the faults.
- **Rules fail visibly.** When R05 flagged Diwali, the event check showed it and a targeted v2 fixed it. A model's failure on Diwali would show up only as an unexplained score drop.

**Cost:** thresholds are tuned by hand, against real data, and every change is logged in docs/fault_taxonomy.md. Rules miss fault types nobody has named. R07 (drift) and R09 (shape) narrow that gap but do not close it.
