# Trust score

One score per station × parameter × day, 0–100, in `gold/trust_score_daily`. Code: `engine/trust.py`. Settings: `config/trust.yaml`.

## Components (each 0–1)

| Component | Formula | Question it answers |
|---|---|---|
| completeness | readings / 96 | Did the station report? |
| validity | 1 − Σ worst-severity weight per reading / readings | Are the readings physically plausible on their own? (R02, R03, R04, R05) |
| consistency | (1 − R06-flagged share) × 0.5 on an R07 drift day × 0.7 in an R09 month | Does the station agree with its neighbours, in level and in shape? |

The score is `100 × (0.3·completeness + 0.4·validity + 0.3·consistency)`.

**Only what is actually checked gets scored.** Silver holds 24 parameters, but the rules cover seven: PM2.5, PM10, NO2, O3, CO, SO2 and NH3. Met channels and VOCs (RH, WS, AT, Benzene, …) are not scored at all, because a parameter no rule looks at would otherwise score 100 for never being checked, and the dashboard averages trust across parameters.

For the same reason, consistency is null — and its weight redistributed over completeness and validity — when either the station has fewer than 3 neighbours, or the parameter has no neighbour-based rule (SO2 and NH3).

**Too little data is "unknown", not "fine".** Below 32 readings (8 hours) both validity and consistency are null, so the day is scored on completeness alone. Otherwise a day with 4 readings and no flags scored 71 — a B — because nothing had a chance to go wrong.

Grades: A ≥ 85, B ≥ 70, C ≥ 55, D ≥ 40, F below that. `top_reasons` lists the three rules with the most flags that day.

## Why these weights

- **Validity has the largest weight (0.4).** A critical fault such as a zero run or PM2.5 > PM10 means the number is wrong, whatever the neighbours say.
- **Completeness has less (0.3).** Missing data makes a day less useful, but it does not make the readings that exist wrong.
- **Consistency (0.3)** catches what a single series cannot show: bias and drift. It is capped below validity because a neighbour disagreement can be a real local source, such as ITO traffic or a firecracker plume.
- **Severity weights:** critical 1.0, warning 0.5. R01 has weight 0 inside validity because completeness already counts missing data, and counting it twice would punish gaps double.

## Why not a machine-learning score

Each point lost can be traced to a rule and a reading: "−20 because 24 of 48 readings were a zero run." A regulator or a station operator can check that against the raw data. A model score cannot be checked that way. There are also no ground-truth labels to train on; the validation set in `docs/validation.md` is small and is used to check the rules, not to fit them.
