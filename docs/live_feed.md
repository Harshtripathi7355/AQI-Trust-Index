# Live feed coverage (data.gov.in real-time AQI)

`jobs/live_ingest.py` pulls the hourly snapshot for every state in scope and upserts it into `silver/live_readings.parquet` on (station_name, ts_ist, parameter), so re-fetching an unchanged hour adds nothing.

## The two sources do not cover the same stations

The 2026-12-17 snapshot for Delhi NCR carried 644 rows: 420 from the 60 stations we score, and 224 from 32 stations with no `station_id`.

They are stored with `station_id = null` and counted on every run; no id is invented for them.

**These are absent from the history itself, not just from our seed.** Checked against the source's own 2025 file: it holds 40 distinct Delhi stations, and contains no Nangloi, JNU or Chhawla. The live API lists around 59 for Delhi. Burari is a useful trap — the live feed's "Burari, Delhi-DPCC" is a different station from the history's "Burari Crossing, Delhi - IMD", which we do score as site_104.

Whether the 32 started reporting after 2025 or the india-cpcb-aqi scrape simply does not cover them is **not yet established**. It matters for Phase 5: if the gap is coverage rather than age, the live pipeline will always see stations the history cannot score.

| City | Stations | Names |
|---|---|---|
| Delhi | 19 | Badarpur, Delhi-DPCC; Burari, Delhi-DPCC; Cantonment Area, Delhi - DPCC; Chhawla, Delhi-DPCC; Commonwealth Sports Complex, Delhi - DPCC; Ghoga, Delhi-DPCC; Ghummanhera, Delhi-DPCC; IGNOU_Maidan Garhi, Delhi - DPCC; JNU, Delhi - DPCC; Jharoda Kalan, Delhi-DPCC; Karala, Delhi-DPCC; Maidan Garhi, Delhi-DPCC; NIH Narela, Delhi - DPCC; NSUT Jaffarpur, Delhi - DPCC; Nangloi, Delhi-DPCC; Talkatora Garden, Delhi - DPCC; Tikri Kalan, Delhi-DPCC; Uttam Nagar, Delhi-DPCC; Vasundhara Enclave, Delhi - DPCC |
| Ghaziabad | 5 | Dasna Dehat, Ghaziabad-UPPCB; Govindpuram, Ghaziabad - UPPCB; New Tehsil-Loni, Ghaziabad-UPPCB; Ved Vihar-Loni, Ghaziabad - UPPCB; Wave City, Ghaziabad - UPPCB |
| Greater Noida | 5 | Gaur Yamuna City, Greater Noida-UPPCB; Gautam Buddha University, Greater Noida-UPPCB; Ghodi Bachheda, Greater Noida-UPPCB; Rauni, Greater Noida-UPPCB; Shiv Nadar University, Greater Noida-UPPCB |
| Noida | 3 | Sector-110, Noida-UPPCB; Sector-143, Noida-UPPCB; Sector-150, Noida-UPPCB |

To score them, the history would have to include them (a wider source or a longer download) and `seeds/stations.csv` be rebuilt with `python scripts/build_stations.py --fetch`.
