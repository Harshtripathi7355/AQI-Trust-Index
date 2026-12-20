# Validation scores

106 station-days sampled, 0 unlabelled.

| Rule | Sampled | Fault | OK | Unsure | Metric | Value | 95% CI |
|---|---|---|---|---|---|---|---|
| R02_ceiling | 10 | 9 | 1 | 0 | precision | 90% | 60%–98% |
| R02_zero_run | 10 | 9 | 0 | 1 | precision | 100% | 70%–100% |
| R03_flatline | 10 | 10 | 0 | 0 | precision | 100% | 72%–100% |
| R04_pm25_gt_pm10 | 10 | 8 | 2 | 0 | precision | 80% | 49%–94% |
| R05_hampel | 10 | 5 | 4 | 1 | precision | 56% | 27%–81% |
| R06_spatial **(v2 — superseded)** | 10 | 5 | 4 | 1 | precision | 56% | 27%–81% |
| R07_drift | 10 | 2 | 7 | 1 | precision | 22% | 6%–55% |
| R09_diurnal | 10 | 5 | 3 | 2 | precision | 62% | 31%–86% |
| none | 30 | 3 | 24 | 3 | miss rate | 11% | 4%–28% |

All flagged days together: precision 71% (95% CI 60%–81%, n = 70).

**Superseded rows.** This sample was drawn against R06 v2. R06 v3 (2026-12-19) baselines
each station-parameter's neighbour ratio by month and hour instead of comparing to parity, and
cut R06's flags by 57%; the 56% above describes a flag population that no longer exists. R10
(damped variance) is not in this sample at all. Both need a fresh sample and fresh labels
before either is quoted.
