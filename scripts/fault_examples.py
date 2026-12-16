"""Phase 0: one real, plotted example per fault type, for docs/fault_taxonomy.md.

Station/date windows were found with the queries in profile_delhi.py and the exploration
notes in docs/fault_taxonomy.md. Each figure shows the suspect series against the
same-timestamp median of all Delhi stations (grey), so a reader can judge "fault or real
event" without trusting the author.

Timestamps in the source are IST wall-clock values labelled UTC (see docs/profile, section 0),
so ts_ist = timezone('UTC', "Timestamp").

Usage: python scripts/fault_examples.py   (writes docs/fault_examples/*.png)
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
OUT = ROOT / "docs" / "fault_examples"

PM25, PM10 = "PM2.5 (µg/m³)", "PM10 (µg/m³)"
NO, NO2, NOX = "NO (µg/m³)", "NO2 (µg/m³)", "NOx (ppb)"
O3, CO = "Ozone (µg/m³)", "CO (mg/m³)"

# ppb = µg/m³ × 24.45 / MW  (25 °C, 1 atm)
NOX_RATIO = f'("{NO}" * 24.45 / 30.01 + "{NO2}" * 24.45 / 46.01) / "{NOX}"'


def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()
    c.execute(
        f"""CREATE VIEW r AS SELECT *, timezone('UTC', "Timestamp") AS ts
            FROM read_parquet('{SRC}')"""
    )
    return c


def window(c, col: str, start: str, end: str) -> pd.DataFrame:
    return c.execute(
        f"""SELECT "Station Name" AS station, ts, "{col}" AS v FROM r
            WHERE ts >= TIMESTAMP '{start}' AND ts < TIMESTAMP '{end}'"""
    ).df()


def series_plot(
    c, col: str, stations: list[str], start: str, end: str, fname: str, title: str,
    hline: float | None = None, ylabel: str | None = None,
) -> None:
    df = window(c, col, start, end)
    med = df.groupby("ts")["v"].median()
    fig, ax = plt.subplots(figsize=(11, 3.8))
    ax.plot(med.index, med.values, color="grey", lw=1.2, label="median of all Delhi stations")
    for st in stations:
        g = df[df["station"] == st].sort_values("ts")
        ax.plot(g["ts"], g["v"], lw=1.4, label=st)
    if hline is not None:
        ax.axhline(hline, color="red", ls="--", lw=1)
    ax.set_title(title, fontsize=10)
    ax.set_ylabel(ylabel or col)
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT / fname, dpi=110)
    plt.close(fig)


def r01_gaps(c) -> None:
    st = "Sirifort, Delhi - CPCB"
    df = c.execute(
        f"""SELECT CAST(ts AS DATE) AS d, 100.0 * count("{PM25}") / 96 AS pct FROM r
            WHERE "Station Name" = '{st}' AND ts < TIMESTAMP '2024-06-01'
            GROUP BY 1 ORDER BY 1"""
    ).df()
    fig, ax = plt.subplots(figsize=(11, 3.2))
    ax.bar(df["d"], df["pct"], width=1.0, color="#4a6fa5")
    ax.set_ylim(0, 105)
    ax.set_ylabel("% of 96 slots")
    ax.set_title(f"R01 gaps: daily PM2.5 completeness, {st}, Jan–May 2024", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "r01_gaps_sirifort.png", dpi=110)
    plt.close(fig)


def r04_nox(c) -> None:
    stations = ["DTU, Delhi - CPCB", "Pusa, Delhi - IMD", "Mundka, Delhi - DPCC"]
    names = ", ".join(f"'{s}'" for s in stations)
    df = c.execute(
        f"""SELECT "Station Name" AS station, date_trunc('month', ts) AS m,
                   median({NOX_RATIO}) AS ratio
            FROM r WHERE "Station Name" IN ({names}) AND "{NOX}" > 5
            GROUP BY 1, 2 ORDER BY 2"""
    ).df()
    fig, ax = plt.subplots(figsize=(11, 3.5))
    for st, g in df.groupby("station"):
        ax.plot(g["m"], g["ratio"], marker="o", ms=3, label=st)
    ax.axhline(1, color="red", ls="--", lw=1)
    ax.set_ylabel("(NO + NO2 in ppb) / NOx")
    ax.set_title("R04 NOx consistency: monthly median ratio; > 1 is impossible, "
                 "exactly 1.00 suggests NOx is derived", fontsize=10)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "r04_nox_ratio.png", dpi=110)
    plt.close(fig)


def r07_drift(c) -> None:
    """Monthly station/city ratio plus a centred 12-month mean, which removes the seasonal cycle.

    Station/city ratios swing with the seasons (local sources matter more in some months), so a
    short window can make a seasonal swing look like drift. Only the 12-month mean is evidence.
    """
    stations = ["NSIT Dwarka, Delhi - CPCB", "North Campus, DU, Delhi - IMD"]
    names = ", ".join(f"'{s}'" for s in stations)
    df = c.execute(
        f"""WITH m AS (SELECT ts, median("{PM25}") AS med FROM r GROUP BY ts)
            SELECT "Station Name" AS station, date_trunc('month', r.ts) AS mo,
                   median("{PM25}" / nullif(med, 0)) AS ratio
            FROM r JOIN m USING (ts) WHERE "Station Name" IN ({names})
            GROUP BY 1, 2 ORDER BY 2"""
    ).df()
    fig, ax = plt.subplots(figsize=(11, 3.8))
    for (st, g), color in zip(df.groupby("station"), ["#c44e52", "#4a6fa5"], strict=True):
        ax.plot(g["mo"], g["ratio"], color=color, alpha=0.35, lw=1, marker="o", ms=2)
        roll = g["ratio"].rolling(12, center=True, min_periods=12).mean()
        ax.plot(g["mo"], roll, color=color, lw=2.2, label=f"{st} (12-month mean)")
    ax.axhline(1, color="grey", ls="--", lw=1)
    ax.set_ylabel("station / city median")
    ax.set_title("R07 drift candidate: PM2.5 relative to the city median. Thin: monthly "
                 "(seasonal); thick: 12-month mean", fontsize=10)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "r07_drift_nsit_dwarka.png", dpi=110)
    plt.close(fig)


def r09_diurnal(c) -> None:
    st = "Lodhi Road, Delhi - IITM"
    df = c.execute(
        f"""SELECT hour(ts) AS h,
                   avg("{O3}") FILTER (WHERE "Station Name" = '{st}') AS station,
                   avg("{O3}") AS city
            FROM r GROUP BY 1 ORDER BY 1"""
    ).df()
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.plot(df["h"], df["city"], color="grey", marker="o", ms=3, label="all Delhi stations")
    ax.plot(df["h"], df["station"], marker="o", ms=3, label=st)
    ax.set_xlabel("hour (IST)")
    ax.set_ylabel("mean O3 (µg/m³)")
    ax.set_xticks(range(0, 24, 3))
    ax.set_title("R09 diurnal break: O3 with almost no photochemical afternoon peak", fontsize=10)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "r09_o3_diurnal_lodhi_iitm.png", dpi=110)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    c = con()
    r01_gaps(c)
    series_plot(c, PM10, ["DTU, Delhi - CPCB"], "2025-05-14", "2025-05-17",
                "r02_ceiling_dtu_pm10.png",
                "R02 ceiling: DTU PM10 pinned at exactly 1000 µg/m³ (red) while the city "
                "median is far lower", hline=1000)
    series_plot(c, CO, ["Pusa, Delhi - IMD", "Pusa, Delhi - DPCC"], "2024-01-20", "2024-02-14",
                "r02_zero_pusa_co.png",
                "R02 zero placeholder: Pusa (IMD) CO reads exactly 0 for 379 h; "
                "the other Pusa station does not")
    series_plot(c, PM25, ["Pusa, Delhi - IMD", "Pusa, Delhi - DPCC"], "2024-08-27", "2024-09-01",
                "r03_flatline_pusa_pm25.png",
                "R03 flatline: Pusa (IMD) PM2.5 stuck at 43.9 µg/m³ for 67 h")
    series_plot(c, PM25, ["IHBAS, Dilshad Garden, Delhi - CPCB"], "2025-02-22", "2025-02-26",
                "r03_dayfill_ihbas_pm25.png",
                "R03 day-fill: one value (65) for every slot of an IST day, 00:00–23:45")
    pm = c.execute(
        f"""SELECT ts, "{PM25}" AS pm25, "{PM10}" AS pm10 FROM r
            WHERE "Station Name" = 'Lodhi Road, Delhi - IITM'
              AND ts >= TIMESTAMP '2024-08-05' AND ts < TIMESTAMP '2024-08-12'
            ORDER BY ts"""
    ).df()
    fig, ax = plt.subplots(figsize=(11, 3.5))
    ax.plot(pm["ts"], pm["pm25"], label="PM2.5")
    ax.plot(pm["ts"], pm["pm10"], label="PM10")
    ax.set_ylabel("µg/m³")
    ax.set_title("R04 impossible: Lodhi Road (IITM) PM2.5 only ever 5 or 13, PM10 fixed at 10; "
                 "PM2.5 > PM10 for 97% of Aug 2024 readings", fontsize=10)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "r04_pm25_gt_pm10_lodhi_iitm.png", dpi=110)
    plt.close(fig)
    r04_nox(c)
    series_plot(c, PM25, ["IGI Airport (T3), Delhi - IMD"], "2024-09-26", "2024-09-29",
                "r05_r06_spike_igi.png",
                "R05/R06 isolated spike: IGI Airport PM2.5 952 µg/m³ while the city median is 8")
    r07_drift(c)
    r09_diurnal(c)
    print(f"wrote {len(list(OUT.glob('*.png')))} figures to {OUT}")


if __name__ == "__main__":
    main()
