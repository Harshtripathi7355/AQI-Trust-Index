"""Phase 0 profiling of the Delhi subset: evidence for the fault taxonomy.

Reads data/interim/delhi_readings.parquet (from extract_delhi.py) and writes figures and
tables to docs/profile/. Every number in docs/fault_taxonomy.md comes from this script.

Sections:
  0. timezone       diurnal solar / O3 / temperature cycle: are the timestamps really UTC?
  1. completeness   share of expected 15-min slots with a PM2.5 value, station x month
  2. heaping        most frequent exact values per pollutant (placeholder / ceiling hunt)
  3. sentinels      zero, negative and >= 999 counts per pollutant
  4. pm_ratio       PM2.5 / PM10 ratio distribution, share of readings with ratio > 1
  5. flatlines      longest run of identical consecutive values per station and pollutant
  6. diwali         all-station PM2.5 around Diwali night (region-wide real event)

Usage: python scripts/profile_delhi.py
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "data" / "interim" / "delhi_readings.parquet").as_posix()
OUT = ROOT / "docs" / "profile"

# Column names as published in india-cpcb-aqi DATA.md
POLLUTANTS = {
    "PM2.5": "PM2.5 (µg/m³)",
    "PM10": "PM10 (µg/m³)",
    "NO2": "NO2 (µg/m³)",
    "O3": "Ozone (µg/m³)",
    "CO": "CO (mg/m³)",
}
MET = {"SR": "SR (W/mt2)", "AT": "AT (°C)"}
# Diwali (Lakshmi Puja) night, IST. Sources: Government of India holiday lists.
DIWALI = {2023: "2023-11-12", 2024: "2024-10-31", 2025: "2025-10-20"}

# View with IST timestamps; all daily/monthly grouping is on Indian local time.
#
# "Timestamp" is stored as TIMESTAMPTZ labelled UTC, but the clock values are IST wall-clock
# time: solar radiation peaks at a labelled 12:00 and O3 at 14:00 (section 0 below). True UTC
# would put the solar peak near 06:45. So IST = the labelled UTC clock time, taken as-is.
# timezone('UTC', ts) returns that wall-clock value as a naive TIMESTAMP regardless of the
# DuckDB session TimeZone (a plain CAST would silently convert to the machine's zone).
VIEW = f"""
CREATE OR REPLACE VIEW r AS
SELECT *, timezone('UTC', "Timestamp") AS ts_ist
FROM read_parquet('{SRC}')
"""


def q(con: duckdb.DuckDBPyConnection, sql: str) -> pd.DataFrame:
    return con.execute(sql).df()


def md_table(df: pd.DataFrame) -> str:
    return df.to_markdown(index=False) if len(df) else "_none_"


def timezone_check(con) -> str:
    """Diurnal means by the timestamp's clock hour. Sun-driven variables fix the true zone."""
    df = q(
        con,
        f"""
        SELECT hour(ts_ist) AS hour,
               avg("{MET['SR']}") AS solar_w_m2,
               avg("{POLLUTANTS['O3']}") AS o3,
               avg("{MET['AT']}") AS temp_c
        FROM r GROUP BY 1 ORDER BY 1
        """,
    )
    peaks = {c: int(df.loc[df[c].idxmax(), "hour"]) for c in ["solar_w_m2", "o3", "temp_c"]}

    fig, axes = plt.subplots(1, 3, figsize=(13, 3.5))
    for ax, (c, label) in zip(
        axes, [("solar_w_m2", "Solar radiation (W/m²)"), ("o3", "O3 (µg/m³)"),
               ("temp_c", "Air temperature (°C)")], strict=True
    ):
        ax.plot(df["hour"], df[c], marker="o", ms=3)
        ax.axvline(12.25, color="red", ls="--", lw=1)
        ax.set_title(label, fontsize=10)
        ax.set_xlabel("clock hour of timestamp")
        ax.set_xticks(range(0, 24, 3))
    fig.suptitle("Delhi diurnal means by timestamp hour (red: Delhi solar noon ≈ 12:15 IST)")
    fig.tight_layout()
    fig.savefig(OUT / "timezone_check.png", dpi=120)
    plt.close(fig)
    return (
        "The source labels timestamps UTC. Sun-driven variables peak at clock hours "
        f"**solar {peaks['solar_w_m2']}:00, O3 {peaks['o3']}:00, temperature "
        f"{peaks['temp_c']}:00**. Delhi solar noon is ≈ 12:15 IST (≈ 06:45 UTC), so the clock "
        "values are **IST wall-clock time**, not UTC. Every view below uses them as IST "
        "unchanged; adding +5:30 would shift ~23% of readings into the wrong IST day.\n\n"
        "![timezone check](timezone_check.png)\n"
    )


def completeness(con) -> str:
    col = POLLUTANTS["PM2.5"]
    df = q(
        con,
        f"""
        SELECT "Station Name" AS station,
               strftime(ts_ist, '%Y-%m') AS month,
               count("{col}") AS valid,
               -- expected slots = days in month x 96
               96 * day(last_day(min(ts_ist))) AS expected
        FROM r GROUP BY 1, 2
        """,
    )
    df["pct"] = 100 * df["valid"] / df["expected"]
    grid = df.pivot(index="station", columns="month", values="pct").fillna(0).sort_index()

    fig, ax = plt.subplots(figsize=(14, max(6, len(grid) * 0.28)))
    im = ax.imshow(grid.values, aspect="auto", cmap="RdYlGn", vmin=0, vmax=100)
    ax.set_xticks(range(len(grid.columns)), grid.columns, rotation=90, fontsize=7)
    ax.set_yticks(range(len(grid.index)), grid.index, fontsize=7)
    ax.set_title("PM2.5 completeness (% of expected 15-min readings), Delhi, IST months")
    fig.colorbar(im, ax=ax, label="%")
    fig.tight_layout()
    fig.savefig(OUT / "completeness_pm25.png", dpi=120)
    plt.close(fig)

    per_station = grid.mean(axis=1).sort_values().round(1).reset_index()
    per_station.columns = ["station", "mean_monthly_pct"]
    overall = 100 * df["valid"].sum() / df["expected"].sum()
    return (
        f"Overall PM2.5 completeness: **{overall:.1f}%**\n\n"
        "Worst 10 stations (mean of monthly %):\n\n"
        + md_table(per_station.head(10))
        + "\n\n![completeness](completeness_pm25.png)\n"
    )


def heaping(con) -> str:
    parts = []
    for name, col in POLLUTANTS.items():
        df = q(
            con,
            f"""
            SELECT "{col}" AS value, count(*) AS n,
                   round(100.0 * count(*) / sum(count(*)) OVER (), 3) AS pct
            FROM r WHERE "{col}" IS NOT NULL
            GROUP BY 1 ORDER BY n DESC LIMIT 15
            """,
        )
        df.to_csv(OUT / f"heaping_{name}.csv", index=False)
        parts.append(f"#### {name}\n\n" + md_table(df))
    return "\n\n".join(parts) + "\n"


def sentinels(con) -> str:
    rows = []
    for name, col in POLLUTANTS.items():
        row = q(
            con,
            f"""
            SELECT '{name}' AS pollutant,
                   count("{col}") AS non_null,
                   count(*) FILTER (WHERE "{col}" = 0) AS zero,
                   count(*) FILTER (WHERE "{col}" < 0) AS negative,
                   count(*) FILTER (WHERE "{col}" >= 999) AS ge_999,
                   count(*) FILTER (WHERE "{col}" = 1000) AS eq_1000,
                   max("{col}") AS max_value
            FROM r
            """,
        )
        rows.append(row)
    return md_table(pd.concat(rows)) + "\n"


def pm_ratio(con) -> str:
    pm25, pm10 = POLLUTANTS["PM2.5"], POLLUTANTS["PM10"]
    df = q(
        con,
        f"""
        SELECT "Station Name" AS station, "{pm25}" / "{pm10}" AS ratio
        FROM r WHERE "{pm25}" > 0 AND "{pm10}" > 0
        """,
    )
    share_gt1 = 100 * (df["ratio"] > 1).mean()
    share_gt11 = 100 * (df["ratio"] > 1.1).mean()

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(df["ratio"].clip(upper=3), bins=120, color="#4a6fa5")
    ax.axvline(1, color="red", lw=1)
    ax.set_xlabel("PM2.5 / PM10 (clipped at 3)")
    ax.set_ylabel("readings")
    ax.set_title("PM2.5/PM10 ratio, Delhi 15-min readings (red: physical limit 1.0)")
    fig.tight_layout()
    fig.savefig(OUT / "pm_ratio.png", dpi=120)
    plt.close(fig)

    by_station = (
        df.assign(gt1=df["ratio"] > 1.1)
        .groupby("station")["gt1"]
        .mean()
        .mul(100)
        .round(2)
        .sort_values(ascending=False)
        .reset_index(name="pct_ratio_gt_1.1")
    )
    return (
        f"Readings with both PM values > 0: {len(df):,}. "
        f"Ratio > 1.0: **{share_gt1:.2f}%**, ratio > 1.1: **{share_gt11:.2f}%**.\n\n"
        "Stations with most ratio > 1.1 readings:\n\n"
        + md_table(by_station.head(10))
        + "\n\n![ratio](pm_ratio.png)\n"
    )


def flatlines(con) -> str:
    parts = []
    for name, col in POLLUTANTS.items():
        # Gaps-and-islands: a new island starts whenever the value changes.
        df = q(
            con,
            f"""
            WITH s AS (
                SELECT "Station Name" AS station, ts_ist, "{col}" AS v,
                       CASE WHEN "{col}" IS NOT DISTINCT FROM
                                 lag("{col}") OVER (PARTITION BY "Station ID" ORDER BY ts_ist)
                            THEN 0 ELSE 1 END AS is_new
                FROM r
            ),
            g AS (
                SELECT *, sum(is_new) OVER (PARTITION BY station ORDER BY ts_ist) AS island
                FROM s
            ),
            runs AS (
                SELECT station, island, any_value(v) AS value, count(*) AS n,
                       min(ts_ist) AS start_ist, max(ts_ist) AS end_ist
                FROM g WHERE v IS NOT NULL GROUP BY station, island
            )
            SELECT station, value, n AS readings, round(n / 4.0, 1) AS hours,
                   start_ist, end_ist
            FROM runs
            QUALIFY row_number() OVER (PARTITION BY station ORDER BY n DESC) = 1
            ORDER BY n DESC LIMIT 10
            """,
        )
        df.to_csv(OUT / f"flatlines_{name}.csv", index=False)
        n_4h = q(
            con,
            f"""
            WITH s AS (
                SELECT "Station ID" AS sid, ts_ist, "{col}" AS v,
                       CASE WHEN "{col}" IS NOT DISTINCT FROM
                                 lag("{col}") OVER (PARTITION BY "Station ID" ORDER BY ts_ist)
                            THEN 0 ELSE 1 END AS is_new
                FROM r
            ),
            g AS (SELECT *, sum(is_new) OVER (PARTITION BY sid ORDER BY ts_ist) AS island FROM s)
            SELECT count(*) AS runs FROM (
                SELECT sid, island FROM g WHERE v IS NOT NULL
                GROUP BY sid, island HAVING count(*) >= 16
            )
            """,
        )["runs"][0]
        parts.append(
            f"#### {name}\n\nRuns of ≥ 16 identical readings (≥ 4 h): **{n_4h:,}**. "
            "Longest run per station (top 10):\n\n" + md_table(df)
        )
    return "\n\n".join(parts) + "\n"


def diwali(con) -> str:
    col = POLLUTANTS["PM2.5"]
    lines = []
    for year, day in DIWALI.items():
        df = q(
            con,
            f"""
            SELECT "Station Name" AS station, ts_ist, "{col}" AS pm25 FROM r
            WHERE ts_ist BETWEEN TIMESTAMP '{day}' - INTERVAL 2 DAY
                             AND TIMESTAMP '{day}' + INTERVAL 3 DAY
            ORDER BY ts_ist
            """,
        )
        if df.empty:
            continue
        fig, ax = plt.subplots(figsize=(12, 5))
        for _, g in df.groupby("station"):
            ax.plot(g["ts_ist"], g["pm25"], lw=0.6, alpha=0.6)
        med = df.groupby("ts_ist")["pm25"].median()
        ax.plot(med.index, med.values, color="black", lw=2, label="median of stations")
        ax.axvline(pd.Timestamp(day) + pd.Timedelta(hours=20), color="red", ls="--",
                   label="Diwali night 8 pm IST")
        ax.set_title(f"PM2.5 at every Delhi station around Diwali {year} (IST)")
        ax.set_ylabel("µg/m³")
        ax.legend()
        fig.tight_layout()
        fig.savefig(OUT / f"diwali_{year}.png", dpi=120)
        plt.close(fig)
        peak = med.idxmax()
        lines.append(
            f"- {year}: station-median PM2.5 peaks at **{med.max():.0f} µg/m³** at "
            f"{peak:%Y-%m-%d %H:%M} IST. ![diwali {year}](diwali_{year}.png)"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(VIEW)

    n, stations, t0, t1 = con.execute(
        'SELECT count(*), count(DISTINCT "Station ID"), min(ts_ist), max(ts_ist) FROM r'
    ).fetchone()
    sections = [
        "# Delhi data profile (generated by scripts/profile_delhi.py; do not edit by hand)\n",
        f"{n:,} wide 15-min rows, {stations} stations, {t0} to {t1} IST.\n",
        "\n*(This profile is Delhi city alone. The project's scope is the 62 NCR stations;\n"
        "see `docs/domain_notes.md` section 7a for why four station counts all differ.)*\n",
        "## 0. Timezone check (diurnal cycle)\n\n" + timezone_check(con),
        "## 1. Completeness (PM2.5)\n\n" + completeness(con),
        "## 2. Value heaping (top exact values)\n\n" + heaping(con),
        "## 3. Zero / negative / ≥ 999 values\n\n" + sentinels(con),
        "## 4. PM2.5 / PM10 ratio\n\n" + pm_ratio(con),
        "## 5. Flatlines (identical consecutive readings)\n\n" + flatlines(con),
        "## 6. Diwali night, all stations\n\n" + diwali(con),
    ]
    (OUT / "README.md").write_text("\n".join(sections), encoding="utf-8")
    print(f"wrote {OUT / 'README.md'}")


if __name__ == "__main__":
    main()
