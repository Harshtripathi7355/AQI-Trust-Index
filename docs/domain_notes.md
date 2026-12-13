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

## 7. Open questions (to settle with data, not assumptions)

- **Year coverage mismatch (found 2026-12-13).** The hourly AQI file (`cpcb-aqi.parquet`) covers only **2017-01-01 to 2023-12-31**, while 15-minute readings go up to 2025. The official-vs-clean AQI comparison (Phase 4) is only possible for years in both files, so the Delhi MVP should use **2022–2023** (or add 2023 to the 2024–2025 extract). 2024–2025 can still be profiled for faults.
- **Station coordinates.** The dataset has no lat/lon, and the CPCB `all_india_stationlist` endpoint used by the dataset's `fetch.py` now returns 404. Candidates: data.gov.in real-time AQI resource (has latitude/longitude, needs an API key) or OpenAQ locations.

- **Timezone of the hourly AQI file.** DATA.md says the 15-minute file is UTC but does not say what the hourly AQI columns are. Check by lining up a known Diwali-night peak in both files.
- **Upper end of the Severe band.** The table gives open-ended "430+", "250+" etc. How CPCB maps concentrations above the last breakpoint to 401–500 is not stated in these documents.
- **8-h O3/CO definition.** "8-hourly values" — rolling 8-h maximum over the day, or fixed blocks? The report does not spell it out; decide in Phase 4 and document the choice.
- **Hours with partial data.** How many 15-min readings make a valid hour is not specified.
