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

<!-- filled from docs/fault_taxonomy.md; see the all-years table -->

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
