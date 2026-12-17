# ADR 0004: Partition by year/month, not by station

**Status:** accepted (2026-12-17)

**Context:** Silver holds about 93 M readings for 62 stations over 36 months.

**Decision:** partition Silver and `gold/quality_flags` by `year, month`. Do not partition by station.

**Why:**
- **The unit of work is time.** Incremental runs process a month with a 24-h context window (jobs/run_rules.py), and the live feed adds the newest hours. Both prune to one or two partitions.
- **Spatial rules need all stations at once.** R06 and R09 compare a station with its neighbours at the same timestamp. A station partition layout would make every spatial rule read the whole table.
- **File sizes.** By month, Delhi NCR gives about 2.6 M rows (roughly 22 MB) per partition. By station × month it would be 2,232 partitions of about 40 k rows each, which is the small-files problem.

**Cost:** one station's full history touches every partition. The dashboard reads one station at a time, but over a short window, so it scans few partitions. At all-India scale a Z-order or liquid clustering on station_id would be the next step.
