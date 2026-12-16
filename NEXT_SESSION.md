# Where things stand (2026-12-17 ~01:00 IST)

> 2026-12-17: rules have run on all three years (results in docs/fault_taxonomy.md); the AQI calculator is in engine/aqi. Next: look into the 2025 R04 drop and the 2023 Diwali CO/NO2 flags, then R05/R07/R09.

Committed and pushed to origin/main: Phase 0 (profile, fault taxonomy, stations), Phase 1 code
(scope, Bronze, Silver transforms, GX contract, Windows Spark fixes: docs/adr/0001), Phase 2 rules
R01–R04 + R06 with tests (26 tests, all green on local[2]).

In flight: first full `python -m jobs.bronze_to_silver` (Delhi NCR 2023–25), started 00:37 with
AIRTRUST_SPARK_MASTER=local[4], AIRTRUST_DRIVER_MEMORY=6g, log in data/silver_run2.log.
That run predates the contract wiring; validate it afterwards or re-run.

Next:
1. Check the Silver run (row counts, gold.pipeline_health). Then `python -m jobs.run_rules`
   (try one month first: --year 2024 --month 11) and record flag counts per rule.
2. Phase 2 leftovers: R05 Hampel, R07 drift (de-seasonalised), R09 diurnal.
3. Phase 3: trust score + validation (Diwali must raise no R06 flags).
Laptop rule: cap Spark (local[2–4], ≤ 6g) and ask before long runs when the user is around.
