"""Phase 3 validation: sample station-days and plot them for hand labelling.

Stratified sample (fixed seed): N_PER_RULE flagged station-days for each reading-level rule
and R07, plus N_CLEAN station-days with no flag at all (for recall). Each plot shows 3 days
centred on the sampled day: the station's series, the median of its neighbours (grey) and
the readings flagged by any rule (red). For R04 the PM10 series is drawn too.

Writes docs/validation/plots/<id>.png and docs/validation/sample.csv. Labels go in
docs/validation/labels.csv (id, label in {fault, ok, unsure}, note); the sample does not
reveal which rule picked the day, so the labeller is not anchored on it.

Usage: python scripts/validation_sample.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.neighbours import load_edges  # noqa: E402

LAKE = ROOT / "data" / "lake"
OUT = ROOT / "docs" / "validation"
RULES = ["R02_zero_run", "R02_ceiling", "R03_flatline", "R04_pm25_gt_pm10", "R05_hampel",
         "R06_spatial", "R07_drift", "R09_diurnal", "R10_damped"]
N_PER_RULE, N_CLEAN, SEED = 10, 30, 42


def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()
    c.execute("LOAD delta")
    c.execute(f"CREATE VIEW r AS SELECT station_id, ts_ist, parameter, value, service_date_ist "
              f"FROM delta_scan('{(LAKE / 'silver' / 'readings_long').as_posix()}')")
    c.execute(f"CREATE VIEW f AS SELECT * FROM delta_scan("
              f"'{(LAKE / 'gold' / 'quality_flags').as_posix()}')")
    c.execute(f"CREATE VIEW d AS SELECT * FROM delta_scan("
              f"'{(LAKE / 'gold' / 'drift_flags').as_posix()}')")
    c.execute("SELECT setseed(0.42)")
    return c


def sample(c: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    parts = []
    for rule in RULES:
        src = "d" if rule == "R07_drift" else "f"
        day = ("cast(ts_ist + interval 14 day as date)" if rule == "R09_diurnal"
               else "cast(ts_ist as date)")
        parts.append(c.execute(f"""
            SELECT DISTINCT station_id, parameter, {day} AS day, '{rule}' AS rule
            FROM {src} WHERE rule_id = ?
            ORDER BY hash(station_id || parameter || cast({day} AS varchar) || '{SEED}')
            LIMIT {N_PER_RULE}""", [rule]).df())
    parts.append(c.execute(f"""
        WITH days AS (SELECT DISTINCT station_id, parameter, service_date_ist AS day FROM r
                      WHERE parameter IN ('PM2.5','PM10','NO2','O3','CO')),
             flagged AS (SELECT DISTINCT station_id, parameter, cast(ts_ist AS date) AS day
                         FROM f UNION SELECT DISTINCT station_id, parameter,
                         cast(ts_ist AS date) FROM d)
        SELECT days.*, 'none' AS rule FROM days ANTI JOIN flagged USING (station_id,
            parameter, day)
        ORDER BY hash(station_id || parameter || cast(day AS varchar) || '{SEED}')
        LIMIT {N_CLEAN}""").df())
    # One plot per station-day: two rules often flag the same day, and labelling it twice
    # wastes effort and invites two different verdicts. The rules are joined with '+', and
    # validation_score.py credits the day to each of them.
    s = (pd.concat(parts, ignore_index=True)
         .groupby(["station_id", "parameter", "day"], as_index=False)
         .agg(rule=("rule", lambda v: "+".join(sorted(set(v))))))
    s = s.sample(frac=1, random_state=SEED).reset_index(drop=True)
    s.insert(0, "id", [f"v{i:03d}" for i in range(len(s))])
    return s


def broken(g: pd.DataFrame, col: str = "value") -> pd.DataFrame:
    """Insert a NaN row at every gap, so matplotlib breaks the line instead of joining it.

    A straight segment drawn across four missing hours looks like a slow, smooth ramp -- the
    very shape a labeller reads as "instrument drifting". Absent data must look absent.
    """
    g = g.sort_values("ts_ist").copy()
    gap = g.ts_ist.diff() > pd.Timedelta(minutes=20)
    if not gap.any():
        return g
    cuts = g[gap].copy()
    cuts[col] = float("nan")
    cuts["ts_ist"] = cuts.ts_ist - pd.Timedelta(minutes=1)
    return pd.concat([g, cuts]).sort_values("ts_ist")


def plot(c, row, nbrs: dict[str, list[str]]) -> None:
    lo, hi = row.day - pd.Timedelta(days=1), row.day + pd.Timedelta(days=2)
    # PM10 on EVERY PM2.5 day, not only R04's. Drawing it only for R04 made the second line
    # a tell: a PM2.5 plot with an orange trace was an R04 day and nothing else, so the sample
    # was not blind for that rule -- and worse, a PM2.5 > PM10 day drawn from the unflagged
    # stratum had no PM10 to be spotted against, so R04 misses were invisible by construction.
    # (It also missed real R04 days, since after days are merged the rule reads
    # "R04_pm25_gt_pm10+R05_hampel" and the equality test failed.)
    params = [row.parameter] + (["PM10"] if row.parameter == "PM2.5" else [])
    # ORDER BY is not cosmetic here: matplotlib joins points in row order, so an unsorted
    # frame draws the series as criss-crossing spaghetti instead of a time series. The first
    # labelling run was done on plots like that, which hid exactly the shapes -- flat runs,
    # diurnal profile, isolated spikes -- that most of the rules are judged on.
    st = c.execute("SELECT ts_ist, parameter, value FROM r WHERE station_id = ? AND "
                   "ts_ist >= ? AND ts_ist < ? AND parameter IN (SELECT unnest(?)) "
                   "ORDER BY parameter, ts_ist",
                   [row.station_id, lo, hi, params]).df()
    nb = c.execute("SELECT ts_ist, median(value) AS v FROM r WHERE station_id IN "
                   "(SELECT unnest(?)) AND parameter = ? AND ts_ist >= ? AND ts_ist < ? "
                   "GROUP BY 1 ORDER BY 1",
                   [nbrs.get(row.station_id, []), row.parameter, lo, hi]).df()
    fl = c.execute("SELECT DISTINCT f.ts_ist, r.value FROM f JOIN r USING (station_id, "
                   "ts_ist, parameter) WHERE f.station_id = ? AND f.parameter = ? AND "
                   "f.ts_ist >= ? AND f.ts_ist < ? AND f.rule_id NOT IN "
                   # Both are whole-day verdicts written at one timestamp. Drawn as dots they
                   # would put a single red mark at midnight, which reads as "this reading is
                   # wrong" when the claim is about the shape of the whole day.
                   "('R09_diurnal', 'R10_damped')",
                   [row.station_id, row.parameter, lo, hi]).df()
    fig, ax = plt.subplots(figsize=(10, 3.6))
    if len(nb):
        nbb = broken(nb, "v")
        ax.plot(nbb.ts_ist, nbb.v, color="#9e9e9e", lw=1.2, label="neighbour median")
    else:
        # Silence is not the same as agreement. Without this the labeller cannot tell "the
        # area was calm" from "this station has no neighbours to compare against".
        ax.text(0.5, 0.94, "no neighbour data for this station", transform=ax.transAxes,
                ha="center", va="top", fontsize=8, color="#9e9e9e")
    for p, g in st.groupby("parameter"):
        g = broken(g)
        ax.plot(g.ts_ist, g.value, lw=1.2, label=f"{row.station_id} {p}", zorder=4,
                color="#1f5fa8" if p == row.parameter else "#8a6d00")
    if len(fl):
        # Hollow rings under the line, not filled dots over it. Solid markers hid the series
        # wherever a long run was flagged: a 33-reading zero run came out as a red bar with
        # no blue line beneath it, and a labeller reasonably read that as the line and the
        # flags disagreeing about the data.
        ax.scatter(fl.ts_ist, fl.value, s=16, facecolors="none", edgecolors="#c62828",
                   linewidths=0.7, zorder=3, label="flagged")
    ax.axvspan(row.day, row.day + pd.Timedelta(days=1), color="#fff3c4", zorder=0)
    ax.set_title(f"{row.id}: {row.station_id} {row.parameter} {row.day:%Y-%m-%d} "
                 "(shaded day is the one to label)", fontsize=10)
    ax.legend(fontsize=7, loc="upper left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT / "plots" / f"{row.id}.png", dpi=90)
    plt.close(fig)


def main() -> None:
    (OUT / "plots").mkdir(parents=True, exist_ok=True)
    c = con()
    s = sample(c)
    s["day"] = pd.to_datetime(s["day"])
    nbrs: dict[str, list[str]] = {}
    for a, b, _ in load_edges():
        nbrs.setdefault(a, []).append(b)
    for row in s.itertuples():
        plot(c, row, nbrs)
    s.to_csv(OUT / "sample.csv", index=False)
    labels = OUT / "labels.csv"
    if not labels.exists():          # never overwrite work already done
        pd.DataFrame({"id": s.id, "label": "", "note": ""}).to_csv(labels, index=False)
        print(f"wrote {labels.name}: fill label with fault | ok | unsure")
    print(s.groupby("rule").size())


if __name__ == "__main__":
    main()
