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
- **Severity weights:** critical 3.0, warning 0.5. Critical is weighted above a warning, and
  above 1.0, because at 1:1 a day could have 37.5% of its readings flagged physically
  impossible and still grade A. See the dated section below. R01 has weight 0 inside validity because completeness already counts missing data, and counting it twice would punish gaps double.

## Why not a machine-learning score

Each point lost can be traced to a rule and a reading: "−20 because 24 of 48 readings were a zero run." A regulator or a station operator can check that against the raw data. A model score cannot be checked that way. There are also no ground-truth labels to train on; the validation set in `docs/validation.md` is small and is used to check the rules, not to fit them.

## First run on real data, and a grading problem it exposed (2026-12-18)

411,637 station-parameter-days across 2023–2025. Mean score 95.5. Grades: A 379,348 (92.2%),
B 26,444, C 453, D 108, F 5,284. *(Numbers in this dated section are the first run's, kept as
written. The current run, after critical was reweighted to 3x and NH3 dropped from scoring, is
360,942 station-parameter-days, mean 95.3: A 329,001, B 26,427, C 624, D 188, F 4,702.)*

**The distribution is bimodal, and that is a clue, not a feature.** F is almost entirely
"too little data to judge": those days average 0.194 completeness with validity and consistency
both null, so they are scored on completeness alone. C and D together are 561 days out of
411,637. So the index mostly separates *stations that reported* from *stations that did not*,
and barely ranks anything in between.

The reason is that validity carries almost no signal: it is 1.00 on 386,363 of the days where
it is defined, because flags touch well under 1% of readings. A component that is 1.00 in 95%
of cases cannot discriminate.

**The concrete failure.** Of the three known-bad cases, the index surfaces one clearly and
misses one entirely:

| Case | Mean score | Verdict |
|---|---:|---|
| site_5395 PM2.5 2024 (1,876 R04 flags) | 81.6 | surfaced — 53 graded C/D/F, 2nd worst in the network |
| site_1429 CO (314 R07 drift days) | 88.8–92.2 | mildly surfaced |
| site_111 PM2.5 2023 (1,636 R04 flags) | **94.5** | **missed — the network mean is 95.3** |

site_111's flags are concentrated on 41 of its 337 days, so an annual average hides them. But the
deeper issue shows up when the days themselves are examined: **770 station-days that contain a
`critical` flag are still graded A**, averaging 92.9. A critical flag means a reading that cannot
be true — R04 is PM2.5 exceeding PM10, which is physically impossible.

**Why, exactly.** With completeness and consistency at 1.0, the score is
`0.3 + 0.4 × validity + 0.3`, so grade A (≥ 85) holds as long as `validity ≥ 0.625`. Validity is
`1 − (share of readings flagged)`, weighting critical at 1.0. So **a day may have 37.5% of its
readings flagged as physically impossible and still grade A.** This is not a rounding artifact:
the worst validity among all 379,348 A-graded days is exactly 0.625, the algebraic bound.

A few inversions a day can be benign — at low concentrations PM2.5 and PM10 are close and noise
can invert them — so a share-based penalty is right in kind. But its *scale* is wrong: a linear
penalty worth 0.4 of the total cannot express "this sensor is producing impossible values".

Two honest options, both judgement calls about what a grade should mean rather than bugs to fix:
weight critical flags above 1.0 so they bite sooner, or raise the grade thresholds, which are
currently loose enough that A spans most of the achievable range. Deciding this changes the
headline number, so it is recorded here rather than changed unilaterally.
