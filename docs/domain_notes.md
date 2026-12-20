# Domain notes: India's National Air Quality Index (NAQI)

Source documents (downloaded 2026-12-13, kept locally under `data/reference/`, not committed):

- CPCB, *About National Air Quality Index* — `https://airquality.cpcb.gov.in/ccr_docs/About_AQI.pdf`
- CPCB, *National Air Quality Index* final report (Control of Urban Pollution Series CUPS/82/2014-15) — `https://airquality.cpcb.gov.in/ccr_docs/FINAL-REPORT_AQI_.pdf`

Everything below is taken from those two documents. Where they leave a gap, it is listed under **Open questions** rather than filled in.

## 1. What the AQI is

- Six categories: **Good, Satisfactory, Moderately polluted, Poor, Very Poor, Severe**.
- Eight pollutants with short-term (≤ 24 h) national standards: **PM10, PM2.5, NO2, SO2, CO, O3, NH3, Pb**.
- A **sub-index** is computed per pollutant; **the worst (highest) sub-index is the AQI**, and that pollutant is the "responsible" (dominant) pollutant.

## 2. Breakpoints (report Table 3.11)

Units: µg/m³, except CO in mg/m³.

| Category (AQI) | PM10 24-h | PM2.5 24-h | NO2 24-h | O3 8-h | CO 8-h | SO2 24-h | NH3 24-h | Pb 24-h |
|---|---|---|---|---|---|---|---|---|
| Good (0–50) | 0–50 | 0–30 | 0–40 | 0–50 | 0–1.0 | 0–40 | 0–200 | 0–0.5 |
| Satisfactory (51–100) | 51–100 | 31–60 | 41–80 | 51–100 | 1.1–2.0 | 41–80 | 201–400 | 0.6–1.0 |
| Moderately polluted (101–200) | 101–250 | 61–90 | 81–180 | 101–168 | 2.1–10 | 81–380 | 401–800 | 1.1–2.0 |
| Poor (201–300) | 251–350 | 91–120 | 181–280 | 169–208 | 10.1–17 | 381–800 | 801–1200 | 2.1–3.0 |
| Very Poor (301–400) | 351–430 | 121–250 | 281–400 | 209–748* | 17.1–34 | 801–1600 | 1201–1800 | 3.1–3.5 |
| Severe (401–500) | 430+ | 250+ | 400+ | 748+* | 34+ | 1600+ | 1800+ | 3.5+ |

\* O3 above 208: "one hourly monitoring (for mathematical calculation only)".

The short *About_AQI* note prints the Pb Satisfactory band as 0.5–1.0; the full report prints 0.6–1.0. Pb is not in our dataset, so this does not affect the project.

These values will become `seeds/aqi_breakpoints.csv` in Phase 4, typed in from the report and unit-tested against the worked example below.

## 3. Sub-index formula (report, eq. [4])

```
I_p = ((I_HI − I_LO) / (B_HI − B_LO)) × (C_p − B_LO) + I_LO
```

- `C_p` = concentration of pollutant p (averaged over its period)
- `B_HI` / `B_LO` = breakpoint concentrations ≥ / ≤ `C_p`
- `I_HI` / `I_LO` = AQI values at `B_HI` / `B_LO`

Worked check from *About_AQI*: PM2.5 sub-index is **51 at 31 µg/m³, 100 at 60 µg/m³, 75 at 45 µg/m³**. Phase 4's calculator must reproduce these three numbers.

## 4. Minimum-data rules (report §3.7)

> "Overall AQI is calculated only if data are available for minimum three pollutants out of which one should necessarily be either PM2.5 or PM10. Else, data are considered insufficient for calculating AQI. Similarly, a minimum of 16 hours' data is considered necessary for calculating subindex."

So, per station-day:

1. A 24-h sub-index needs **≥ 16 hours** of data.
2. AQI needs **≥ 3 pollutant sub-indices**, **at least one of them PM2.5 or PM10**.
3. Averaging periods: **24-h** for PM10, PM2.5, NO2, SO2, NH3, Pb; **8-h** for CO and O3.

## 5. Why this matters for AirTrust

- The **16-hour rule** means a station with many flagged (untrusted) hours can *lose* its AQI for that day once faults are removed. "AQI no longer computable" is therefore a third outcome next to "same category" and "category flipped", and Phase 4 must report it separately rather than hide it.
- Because AQI = max(sub-indices), a single bad PM sensor (stuck high, or the 999-type placeholder) can drive the whole AQI. PM2.5 and PM10 are the pollutants to watch first.
- PM2.5 is a subset of PM10 by definition, so sustained **PM2.5 > PM10** at the same station and time is physically impossible (rule R04).

## 6. Dataset facts that affect processing (from india-cpcb-aqi DATA.md)

- 15-minute readings, **timestamps in UTC**. Indian daily AQI is computed on IST days (UTC+5:30), so every timestamp must be converted before daily grouping.
- Mixed units: **NOx in ppb**, **CO in mg/m³**, everything else in µg/m³.
- Hourly AQI is published wide (columns `00:00:00` … `23:00:00`); it needs unpivoting before comparison.
- Licence **ODbL-1.0**: any public derived database must be attributed and shared alike.

## 7. Settled with data (2026-12-13, Delhi 2023–2025)

- **15-min timestamps are IST wall-clock, mislabelled UTC.** DATA.md says UTC, but by labelled clock hour solar radiation peaks at 12:00, O3 and temperature at 14:00 (Delhi solar noon ≈ 12:15 IST ≈ 06:45 UTC). Diwali PM2.5 peaks then land at 00:00–02:30 IST (2023–25), and several day-long flatlines run 00:00–23:45 local (not all of them: some run 03:00–02:00). **Rule: `ts_ist = timezone('UTC', "Timestamp")`, never +5:30.** Never `CAST` a TIMESTAMPTZ to TIMESTAMP in DuckDB: it converts through the session zone. Evidence: `docs/profile/` section 0.
- **Hourly AQI file is instantaneous, hour-ending, same IST clock.** The value in column `HH:00` matches the breakpoint AQI of the 1-hour mean of readings in [HH−1:00, HH:00) (PM2.5/PM10 only: corr 0.981, median |diff| 2.1, 26% exact, 48% within ±2). It is *not* the 24-h NAQI. The per-day NAQI for Phase 4's official-vs-clean comparison must therefore be computed by us; the hourly file is a cross-check only. The remaining mismatch (rounding, other pollutants, Severe band) is still open.
- **Hourly AQI `Station ID` is not a station key.** 248 IDs cover 529 names across India (all 39 Delhi stations are `site_115`). Join on the normalised name (`lower`, keep `[a-z0-9]`): all 39 Delhi names match the readings file; IIT Delhi (`site_6060`) has no hourly AQI.
- **NOx regimes.** (NO + NO2 in ppb) / NOx is exactly 1.00 at most DPCC stations (NOx derived, check uninformative), but ≈ 0.65 at some IMD/CPCB stations until a switch to 1.00 (Pusa IMD Nov 2024). DTU is at ≈ 1.30 in Feb–May 2025, which is impossible. R04's NOx check must work per station-month regime.
- **Native resolution differs.** At most DPCC stations, 76–85% of PM2.5 readings equal the previous one (hourly values repeated into 15-min slots). At IMD stations it is ~0.2%. In 2023 DPCC also reported CO at 0.1 mg/m³ (Bawana: 49 distinct values in 2023, 460 in 2024), which alone explains most of the 1,353 CO runs of 4 h or more that year. R03 thresholds must allow for both.
- **PM ceiling at exactly 1000 µg/m³** (2023–25: PM10 648×, mostly DTU; PM2.5 47×). This is analyser saturation (censored), not a placeholder: R02 `warning`, not `critical`.
- No duplicate (station, ts) rows and no off-grid timestamps in 2023–25. 99.9% of consecutive rows are 15 min apart (4,258 are 30 min): missing data shows up as **null values in rows that exist**, not as missing rows.
- **Scope is Delhi NCR core** (`config/scope.yaml`, read by `engine/scope.py`): Delhi plus Gurugram, Faridabad, Ballabgarh, Manesar, Bahadurgarh, Sonipat, Noida, Greater Noida and Ghaziabad. That is **62 stations** in 2023–25. Four different station counts appear in these docs; see
"How many stations?" below. Source city names can carry trailing spaces ("Palwal "), so the filter trims them.
- **Station coordinates** come from data.gov.in's real-time AQI resource (`seeds/stations.csv`, built by `scripts/build_stations.py`; raw responses per state in `data/raw/stations/`). 61 of 62 are located: 52 by exact name (some only after ignoring whitespace: "Sector - 125" vs "Sector-125"), 9 through reviewed renames in `seeds/station_aliases.csv` (the live feed lists IMD-operated stations under IITM). **Sector-16A, Faridabad (HSPCB)** reported in 2023–24 but is gone from the live feed; it has no coordinates, and is never guessed. "Pusa, Delhi - IMD" sits **83 m** from Pusa DPCC: a co-located instrument pair, useful as a reference for R07 drift and for validation. data.gov.in stalls Python's default `urllib` User-Agent; send a generic one.
- **R06 neighbours.** Within 10 km the median station has 10 neighbours, but 10 of 61 have fewer than 3. Adding NCR fixed Aya Nagar (Gurugram is next door). Najafgarh (nearest 10.6 km) and Dwarka Sector 8 remain short because south-west Delhi is thinly monitored, and Murthal (Sonipat) has nothing within 23 km. Neighbour rule for Phase 3: **all stations within 10 km, topped up to the 3 nearest within 15 km**; anything still below 3 is marked "insufficient neighbours", not checked. A global wider radius would dilute the check in the dense centre.
- **Station/city ratios are seasonal.** Drift (R07) must be judged on de-seasonalised residuals; see `docs/fault_taxonomy.md` R07.

## 7a. How many stations? (four numbers, all correct)

Four different counts appear in these docs and in the code's output. They are not
inconsistent; they answer different questions.

| Count | What it is | Where it comes from |
|---:|---|---|
| **62** | stations in scope — the headline figure | `config/scope.yaml`, Delhi NCR core, 2023–2025 |
| **61** | of those with coordinates, so eligible for the spatial rules | `seeds/stations.csv`; Sector-16A, Faridabad left 2023–24 and has no location |
| **60** | still reporting in the live feed | `docs/live_feed.md`, 2026-12-17 snapshot |
| **40** | stations inside **Delhi city** alone | `docs/profile/`, written before NCR was added to scope; `docs/fault_taxonomy.md`'s header is the same extract |

So: a spatial rule can reach 61 stations, a trust grade today can be shown for 60,
and any sentence that says "40" is about Delhi city, not the NCR scope.


## 8. Open questions (to settle with data, not assumptions)

- **Year coverage mismatch (found 2026-12-13).** The hourly AQI file (`cpcb-aqi.parquet`) covers only **2017-01-01 to 2023-12-31**, while 15-minute readings go up to 2025. The official-vs-clean AQI comparison (Phase 4) is only possible for years in both files, so the Delhi MVP should use **2022–2023** (or add 2023 to the 2024–2025 extract). **Done 2026-12-13:** 2023 downloaded, extract defaults now 2023–2025. 2024–2025 can still be profiled for faults.
- **Station coordinates.** The dataset has no lat/lon, and the CPCB `all_india_stationlist` endpoint used by the dataset's `fetch.py` now returns 404. Candidates: data.gov.in real-time AQI resource (has latitude/longitude, needs an API key) or OpenAQ locations.

- ~~Timezone of the hourly AQI file~~: settled in section 7 (IST, hour-ending).
- **Upper end of the Severe band.** The table gives open-ended "430+", "250+" etc. How CPCB maps concentrations above the last breakpoint to 401–500 is not stated in these documents.
- **8-h O3/CO definition.** "8-hourly values" — rolling 8-h maximum over the day, or fixed blocks? The report does not spell it out; decide in Phase 4 and document the choice.
- **Hours with partial data.** How many 15-min readings make a valid hour is not specified.

## 9. AQI calculator choices (engine/aqi/calculator.py)

The CPCB report leaves three things open; the choices made here:

1. **Gaps between bands.** Published bands are integer ranges (PM2.5 0–30, 31–60 …), so 30.5 falls in no band. It is interpolated linearly from the lower band's top to the upper band's bottom. This keeps the sub-index continuous and monotonic; taking the lower band's formula overshoots (90.5 gave 201.7, above 91's 201).
2. **Severe band.** It is open-ended. The Very Poor slope is extended and capped at 500.
3. **Rounding.** Round half up.

4. **8-hour windows do not cross midnight.** For O3 and CO the daily sub-index uses the
   largest 8-hour running mean *within* the IST day (windows with at least 6 hours of data).
   CPCB's running mean would also cover windows starting the previous evening. Both peaks are
   afternoon phenomena, so the difference is small, but a late-evening CO peak is understated.

Validity rules: a sub-index needs at least 16 hours of data; an AQI needs at least 3 sub-indices, one of them PM2.5 or PM10. Breakpoints are in `seeds/aqi_breakpoints.csv`.
