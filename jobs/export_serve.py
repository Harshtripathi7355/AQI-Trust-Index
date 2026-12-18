"""Export small serving tables for the dashboard (data/serve/*.parquet), with DuckDB.

The dashboard never touches Spark: it reads these files, plus Silver for one station's
time series at a time.
Usage: python -m jobs.export_serve
"""

from __future__ import annotations

import duckdb

from engine.paths import gold, lake, silver

SERVE = lake().parent / "serve"
def grade_sql(expr: str) -> str:
    """Grade an expression, keeping NULL as NULL.

    The NULL check is not optional: a bare `ELSE 'F'` grades a station that has no recent data
    as the worst in the network. site_263 stopped reporting and came out F with a null score,
    which reads as "this sensor is broken" when the truth is "this sensor is silent". Those are
    different findings and the dashboard must not merge them.
    """
    return (f"CASE WHEN {expr} IS NULL THEN NULL "
            f"WHEN {expr} >= 85 THEN 'A' WHEN {expr} >= 70 THEN 'B' "
            f"WHEN {expr} >= 55 THEN 'C' WHEN {expr} >= 40 THEN 'D' ELSE 'F' END")


def main() -> None:
    SERVE.mkdir(parents=True, exist_ok=True)
    c = duckdb.connect(config={"threads": 4, "memory_limit": "4GB"})
    c.execute("LOAD delta")
    t, q = gold("trust_score_daily").as_posix(), gold("quality_flags").as_posix()
    c.execute(f"CREATE VIEW trust AS SELECT * FROM delta_scan('{t}')")
    c.execute(f"CREATE VIEW flags AS SELECT * FROM delta_scan('{q}')")
    c.execute(f"CREATE VIEW dim AS SELECT * FROM delta_scan("
              f"'{silver('station_dim').as_posix()}')")

    def out(name: str, sql: str) -> None:
        c.execute(f"COPY ({sql}) TO '{(SERVE / name).as_posix()}.parquet' (FORMAT parquet)")
        print(name, c.execute(f"SELECT count(*) FROM '{(SERVE / name).as_posix()}.parquet'")
              .fetchone()[0])

    out("trust_daily", "SELECT * EXCLUDE (year) FROM trust")
    # Per parameter first, then across parameters: a parameter with more days must not
    # dominate. Also keep the worst parameter, since a station with fine PM and a dead CO
    # sensor is not trustworthy, and a mean across parameters hides exactly that.
    out("station_summary", f"""
        WITH last AS (SELECT max(service_date_ist) AS d FROM trust),
        per AS (
          SELECT station_id, parameter,
                 avg(trust_score) AS s_all,
                 avg(trust_score) FILTER (WHERE service_date_ist > (SELECT d FROM last)
                                          - INTERVAL 30 DAY) AS s_30,
                 count(*) AS days
          FROM trust GROUP BY 1, 2),
        agg AS (
          SELECT station_id, avg(s_all) AS s, avg(s_30) AS s30,
                 min(s_30) AS s30_worst, arg_min(parameter, s_30) AS worst_parameter,
                 sum(days) AS station_param_days
          FROM per GROUP BY 1)
        SELECT d.station_id, d.station_name, d.city, d.state, d.operator, d.lat, d.lon,
               round(agg.s, 1) AS trust_all, round(agg.s30, 1) AS trust_30d,
               round(agg.s30_worst, 1) AS trust_worst_30d, agg.worst_parameter,
               {grade_sql('coalesce(agg.s30, agg.s)')} AS grade_30d,
               {grade_sql('agg.s30_worst')} AS grade_worst_30d,
               agg.station_param_days
        FROM dim d LEFT JOIN agg USING (station_id)""")
    out("flag_counts", """
        SELECT station_id, parameter, rule_id, severity, year, month, count(*) AS n
        FROM flags GROUP BY ALL""")
    out("trust_monthly", """
        SELECT station_id, parameter, date_trunc('month', service_date_ist) AS month,
               round(avg(trust_score), 1) AS trust, round(avg(completeness), 3) AS completeness,
               round(avg(validity), 3) AS validity, round(avg(consistency), 3) AS consistency
        FROM trust GROUP BY ALL""")
    aqi = gold("aqi_raw_vs_clean") / "part-0.parquet"
    if aqi.exists():
        out("aqi_raw_vs_clean", f"SELECT * FROM '{aqi.as_posix()}'")
    out("pipeline_health", f"SELECT * FROM delta_scan('{gold('pipeline_health').as_posix()}')")


if __name__ == "__main__":
    main()
