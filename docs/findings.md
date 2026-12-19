# Findings

What three years of Delhi NCR CPCB data say about the network's own reliability.
Scope: 62 stations, 2023-01-01 to 2025-12-31, 93.4 M readings.

Every number here is reproducible from the repo: `make silver`, `make rules`, `make trust`.
Where a finding rests on a judgement call, the call is stated.

## 1. The published timestamps are not UTC

The source labels its timestamps UTC. They are IST wall clock. A reading labelled
`2024-11-01T18:00:00Z` is 18:00 in Delhi, not 23:30. The evidence is the diurnal cycle: traffic
peaks land at 09:00 and 19:00 in the raw labels, and PM2.5 bottoms out mid-afternoon. Shifting
by 5h30m moves rush hour to 03:30 and 13:30, which no city does.

This matters beyond tidiness. Anyone joining this data to genuinely-UTC sources — satellite
overpasses, reanalysis winds, flight data — silently misaligns everything by five and a half
hours. See `docs/domain_notes.md` section 1.

## 2. The official hourly AQI is not the AQI people quote

CPCB's hourly AQI file is an instantaneous, hour-ending sub-index. The AQI in the news is the
24-hour National AQI, computed from 24-hour averages with a 16-of-24 completeness rule. The two
differ by a lot on a spiking day. AirTrust computes the daily NAQI itself
(`engine/aqi/calculator.py`), tested against CPCB's own worked examples.

## 3. Fault rates are low, and falling

Across 93.4 M readings, every rule flags well under 1%, and every rule flags a smaller share
each year.

| Rule | 2023 | 2024 | 2025 |
|---|---|---|---|
| Readings | 31.5 M | 32.6 M | 29.3 M |
| R01 completeness (info) | 0.050% | 0.041% | 0.034% |
| R02 zero run (critical) | 0.028% | 0.021% | 0.017% |
| R03 flatline (warning) | 0.079% | 0.066% | 0.047% |
| R04 PM2.5 > PM10 (critical) | 0.010% | 0.013% | 0.001% |
| R05 spike (warning) | 0.051% | 0.058% | 0.040% |
| R06 spatial (warning) | 0.274% | 0.191% | 0.149% |

Two things to be careful about before reading this as "the network is improving":

- **R04's 10x fall in 2025 is one station leaving, not a fleet-wide fix.** site_111 produced
  1,636 of 2023's 3,181 flags and site_5395 1,876 of 2024's 4,275. In 2025 the worst station
  has 129. A single bad instrument dominates the rate, so the rate is a poor summary.
- **The 2025 archive holds only 40 Delhi stations**, and lacks Nangloi, JNU and Chhawla. Fewer
  stations means fewer flags regardless of quality.

A third caution, from the rule side rather than the data: **these rates are only as meaningful
as the rules' own validity.** R05's spike rule went through four versions, and version 3 looked
fine at the year level — it reduced flags by a uniform ~8% across all three years — while
failing completely on the citywide events it had been written for. A year-level flag rate cannot
show that. It took an event-window check to expose it. Treat every number in this table as a
measurement of the rule as much as of the network.

The faults are also concentrated, not spread. R07 drift flags come as long runs at a handful of
stations — site_1429 CO on 314 days, site_1423 NO2 on 294, site_1420 O3 on 278 — which is what
calibration drift should look like. Gas analysers drift far more often than PM monitors, which
matches field experience.

## 4. What the trust score finds

360,942 station-parameter-days over 2023–2025 (NH3 is no longer scored — see below). Mean
score 95.3. Grades: A 329,001 (91.1%), B 26,427, C 624, D 188, F 4,702.

**Most of the network is fine, and the index's job is to find the exceptions.** That 92% grade A
is not a calibration failure so much as the finding itself: flags touch well under 1% of
readings, so validity is 1.00 on 95% of the days it is defined. F is almost entirely "too little
data to judge" — those days average 0.194 completeness, with validity and consistency null.

**The lens matters more than the score.** Of the known-bad stations, site_5395 PM2.5 (1,876
impossible-reading flags in 2024) is obvious at an annual mean of 80.5 against the network's
95.3. But site_111, which produced 1,636 of 2023's impossible-reading flags, has an annual mean
of 94.5 — indistinguishable from the network. Its flags sit on 41 of its 337 days, and **no
per-day scoring rule can surface a 41-day fault through a 337-day average.**

Looked at correctly it is unmissable:

| Lens on site_111 PM2.5 2023 | Value |
|---|---|
| Annual mean score | 94.5 (network 95.3) — invisible |
| Share of days graded C/D/F | 6.5%, 7th worst of 2023's PM2.5 stations |
| **Worst rolling 30-day mean** | **60.9** — grade C/D |

So the index is reported over a rolling 30 days and by each station's *worst* parameter, not as
an annual average. That is a reporting decision, and it is doing more work here than any weight
in the formula.

**One weight did need fixing.** A critical flag means a reading that cannot be true. With
critical weighted 1:1 against the flagged share, grade A required only `validity >= 0.625`, so a
day could have 37.5% of its readings flagged physically impossible and still grade A — and the
worst validity among all A-graded days was exactly 0.625, the algebraic bound. 770 station-days
carrying a critical flag graded A. Weighting critical at 3x moved 365 of them out
(770 -> 405); after NH3 was dropped from scoring as well (its validity was pinned at 1.0000 on
all 50,695 of its station-days, so it could never lose a point), **no A-graded day lists a
critical flag among its top three reasons at all.** The current run grades 624 C and 188 D. The
network mean barely moved (95.5 -> 95.3), which is the intended shape: the change bites exactly
where a sensor is producing impossible values and nowhere else.

## 5. Does cleaning change the headline AQI?

Yes, for about one day in thirty, and **almost always downward**.

Across 62,587 station-days, 59,738 have a valid daily NAQI both before and after dropping
flagged readings. Of those, **1,576 (2.64%) change category**. A further 221 raw-valid days lose
validity entirely once flagged readings are removed, falling below the 16-of-24-hour
completeness rule.

The direction is lopsided: **1,539 of the 1,576 flips are to a *better* category, and only 37 to
a worse one.** The faults this project detects are overwhelmingly high-biased — spikes, stuck
ceilings, impossible values — so removing them lowers the headline.

| Raw → clean | Days |
|---|---:|
| Moderate → Satisfactory | 570 |
| Poor → Moderate | 344 |
| Very Poor → Poor | 225 |
| Very Poor → Moderate | 111 |
| Severe → Very Poor | 94 |
| Satisfactory → Good | 83 |
| all other downward | 112 |
| **all upward** | **37** |

Nearly every flip is one category, and the flips are concentrated in the middle and upper bands
where Delhi actually spends its year.

**What this does and does not mean.** It does not mean the official AQI is overstated by 2.6%: our
"raw" figure is our own recomputation from every reading, not CPCB's published number, and the
published hourly AQI is a different quantity (section 2). What it does mean is that **sensor
faults in this network are not direction-neutral.** Anyone averaging the raw feed inherits a
small upward bias concentrated on exactly the days that matter most — the Severe and Very Poor
ones, where a category boundary can trigger a public health response.

## 6. Validation against the eye

106 station-days were sampled with a fixed seed — 10 per rule plus 30 carrying no flag at all —
plotted blind, and labelled `fault` / `ok` / `unsure` without the labeller knowing which rule
picked each day. Result: 53 fault, 44 ok, 9 unsure.

**Read the caveat first.** These labels were produced by a model, not a person. A human label is
worth having because it is *independent* of the rules; a model works from the same heuristics
the rules encode, so where a rule's premise is wrong both tend to fail the same way and the
error shows up as agreement. See the warning at the top of
[validation.md](validation.md). Treat what follows as a smoke test, not a certification.

| Rule | Precision | 95% CI |
|---|---:|---|
| R03 flatline | 100% | 72–100% |
| R02 zero run | 100% | 70–100% |
| R02 ceiling | 90% | 60–98% |
| R04 PM2.5 > PM10 | 80% | 49–94% |
| R09 diurnal | 62% | 31–86% |
| R05 spike | 56% | 27–81% |
| R06 spatial | 56% | 27–81% |
| R07 drift | 22% | 6–55% |
| **all flagged days** | **71%** | **60–81%** (n = 70) |

Miss rate on the 30 unflagged days: **11%** (4–28%).

Ten days per rule is a small sample and the intervals say so: nothing here distinguishes 56%
from 80%. What the numbers do support is a ranking, and the ranking is informative.

**The rules that look at one reading are reliable.** R02 and R03 ask a self-contained question —
is this value stuck, zero, or pinned at a ceiling — and showed no errors across ten sampled
days each. Ten days cannot support more than that.
R04 is close behind, and its two errors are both the known low-concentration case where PM2.5
and PM10 are near enough for noise to invert them harmlessly.

**The rules that compare against neighbours are not.** R05 and R06 both land at 56%, and the
labeller's own notes explain R06 without prompting: a large group of days sit 2–5x above or
below their neighbours for 72 hours straight while keeping a perfectly normal, noisy, diurnal
shape. It called them `ok`. That is exactly the microsite population identified independently
from the flag counts — kerbside CO and NO2 at ITO, Anand Vihar, IGI. A model-labelled sample and a concentration analysis point the same way. They are **not
independent** evidence — both read the same flag population — but the agreement is what a
microsite effect would produce.

**R07's 22% is not a measure of R07.** It is an artifact of the protocol. Each plot shows three
days; R07 detects calibration drift across *months*. Inside a 3-day window a drifting sensor
looks exactly like a steady offset, so the labeller called 7 of 10 R07 days `ok` — correctly,
on the evidence it was given. Checking one of them directly settles it: site_118's NO2, labelled
`ok` as "a constant ~5x offset", has a monthly ratio to its neighbours of 0.33, then 3.02, then
0.27, then 2.20, then 2.69. That is a tenfold swing in its relationship to its neighbours. The protocol could not see what R07 is looking
for. One re-checked day does not prove the rule correct; it does show the test was incapable. **A month-scale rule needs a month-scale plot**;
until the protocol provides one, R07's precision here should be disregarded rather than quoted.

**What the misses point at.** All three missed days are NO2, and all three show the same shape:
a smooth, low-amplitude, almost perfectly repeating oscillation, or a square-wave plateau with
flat tops, while the neighbours swing freely. The labeller described it as "a sensor outputting
a canned pattern". No rule catches it: R03 does not fire because the value is not constant, and
R06 does not fire because the level is plausible. A rule for *implausibly regular* behaviour was the
clearest gap this exercise found, and it is **now built as R10** (see
[fault_taxonomy.md](fault_taxonomy.md)), measuring the day's variability against the
neighbours'. Two honest consequences: its threshold was chosen from these very three days, so
this sample cannot validate it, and the 11% miss rate cannot be re-used to credit it.

## Caveats

- **A spatial disagreement is not proof of a fault.** ITO is one of Delhi's busiest junctions,
  so its high NO2 is plausibly real. Persistent station-level offsets are reported as `info`
  and never dominate the trust score.
- **No ground truth.** There is no reference-grade co-located instrument to check against. The
  validation in section 6 is a *model* reading plots, which measures plausibility, not accuracy.
- **Absence is not a fault.** 32 of the live stations have no history in the archive files at
  all; they are missing from the source, not broken.
- **The index ranks, it does not certify.** A low score means "look at this station", not
  "these numbers are wrong".
