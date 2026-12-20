# Validation scores

> **These labels were produced by a model, not a person.** A model works from the
> same heuristics the rules encode, so where a rule's premise is wrong both tend to
> fail the same way and it shows up as agreement rather than disagreement. Treat
> these as a smoke test, not a certification, and read the caveat at the top of
> [../validation.md](../validation.md) before quoting any figure here.

116 station-days sampled, 0 unlabelled.

Rule versions this sample was drawn against: R01_completeness v1, R02_ceiling v1, R02_zero_run v1, R03_flatline v2, R04_pm25_gt_pm10 v1, R05_hampel v4, R06_spatial v3, R07_drift v2, R09_diurnal v2, R10_damped v1.

| Rule | Sampled | Fault | OK | Unsure | Metric | Value | 95% CI |
|---|---|---|---|---|---|---|---|
| R02_ceiling | 10 | 9 | 1 | 0 | precision | 90% | 60%–98% |
| R02_zero_run | 10 | 10 | 0 | 0 | precision | 100% | 72%–100% |
| R03_flatline | 10 | 10 | 0 | 0 | precision | 100% | 72%–100% |
| R04_pm25_gt_pm10 | 10 | 7 | 1 | 2 | precision | 88% | 53%–98% |
| R05_hampel | 10 | 5 | 5 | 0 | precision | 50% | 24%–76% |
| R06_spatial | 10 | 7 | 3 | 0 | precision | 70% | 40%–89% |
| R07_drift | 10 | 1 | 8 | 1 | precision | 11% | 2%–44% |
| R09_diurnal | 10 | 4 | 4 | 2 | precision | 50% | 22%–78% |
| R10_damped | 10 | 10 | 0 | 0 | precision | 100% | 72%–100% |
| none | 30 | 6 | 24 | 0 | miss rate | 20% | 10%–37% |

Day- and reading-scale rules together: precision 85% (95% CI 74%–91%, n = 65).

**R07_drift and R09_diurnal are excluded from that figure.**
Both make a claim about a whole month — a drifting ratio to neighbours, a
diurnal profile — and the plots show three days. A labeller cannot see a
monthly pattern in three days, so their rows above measure the plot format
rather than the rule, and their precision should not be quoted as if it were
comparable. Validating them needs a month-scale view that does not exist yet.
