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

<!-- pending: jobs.build_trust after the 2025 rebuild -->

## 5. Does cleaning change the headline AQI?

<!-- pending: jobs.aqi_compare -->

## 6. Validation against the eye

<!-- pending: scripts/validation_sample.py then validation_score.py -->

## Caveats

- **A spatial disagreement is not proof of a fault.** ITO is one of Delhi's busiest junctions,
  so its high NO2 is plausibly real. Persistent station-level offsets are reported as `info`
  and never dominate the trust score.
- **No ground truth.** There is no reference-grade co-located instrument to check against. The
  validation in section 6 is a human reading plots, which measures plausibility, not accuracy.
- **Absence is not a fault.** 32 of the live stations have no history in the archive files at
  all; they are missing from the source, not broken.
- **The index ranks, it does not certify.** A low score means "look at this station", not
  "these numbers are wrong".
