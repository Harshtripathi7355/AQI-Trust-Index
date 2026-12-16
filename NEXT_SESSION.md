# Where things stand (2026-12-14), local handoff note

Phase 0 is complete (all uncommitted, ready to commit as one "Phase 0" commit):
- Delhi 2023–2025 profile (`docs/profile/`), one example figure per fault (`docs/fault_examples/`).
- `docs/fault_taxonomy.md`: R01–R09 with real examples and the design consequences.
- `seeds/stations.csv`: 40/40 stations located (33 exact, 7 reviewed renames in `seeds/station_aliases.csv`).
- Data findings in `docs/domain_notes.md` section 7 (timezone, hourly AQI semantics, resolution, NOx regimes, seasonality, neighbours).
- `.env` holds the data.gov.in key (gitignored; copied from the Mandi project with the user's approval).

Next:
1. Commit + push Phase 0 (waiting for the user's go-ahead).
2. Decide the NCR scope: add Gurugram/Faridabad/Noida/Ghaziabad stations so the border stations (Aya Nagar, Najafgarh,
   Dwarka Sec 8) get ≥ 3 neighbours within 10 km. Needs extract_delhi.py → a state/city list, plus their coordinates.
3. Phase 1: Spark Bronze → Silver. Silver uses ts_ist = timezone('UTC', ts) wall-clock (domain_notes §7);
   R01 counts nulls, not missing rows.
