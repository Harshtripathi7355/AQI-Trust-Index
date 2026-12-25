"""Figures for the plain-words explainer (explainer/AirTrust_explained.pdf).

    python explainer/make_figures.py

Every chart here is drawn from the project's own lake or its published numbers, so the
explainer cannot drift away from the thing it explains. Nothing is illustrative-only; where a
figure shows a broken sensor, that sensor really is in the data on that date.
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = Path(__file__).resolve().parent / "figures"
LAKE = ROOT / "data" / "lake"

INK, MUTED = "#1a1a1a", "#6b6b6b"
STATION, NEIGHBOUR, FAULT = "#1f5fa8", "#9e9e9e", "#c62828"
GOOD, WARN = "#2e7d32", "#b8860b"

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": "#cccccc", "axes.labelcolor": INK,
    "text.color": INK, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.6,
    "figure.facecolor": "white", "savefig.facecolor": "white",
})


def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()
    c.execute("INSTALL delta; LOAD delta")
    c.execute("CREATE VIEW r AS SELECT * FROM delta_scan("
              f"'{(LAKE / 'silver' / 'readings_long').as_posix()}')")
    return c


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print("wrote", name)


# ---------------------------------------------------------------- 1. the pipeline

def pipeline() -> None:
    """Boxes and arrows: where the data comes from and what each stage does to it."""
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.set_axis_off()
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 48)

    stages = [
        (2, "SOURCE", "#eef2f7", "#4a6fa5", [
            "CPCB / DPCC monitoring",
            "stations across Delhi NCR",
            "",
            "a Kaggle archive of",
            "15-minute readings,",
            "2023-2025",
        ]),
        (21.5, "BRONZE", "#f5e9d7", "#8a6d00", [
            "the raw files, copied",
            "and never edited",
            "",
            "so any later mistake",
            "can be traced back",
            "to what arrived",
        ]),
        (41, "SILVER", "#e8eef5", "#1f5fa8", [
            "one tidy table:",
            "station, time,",
            "pollutant, value",
            "",
            "timestamps fixed,",
            "contract checked",
        ]),
        (60.5, "GOLD", "#e6f0e8", "#2e7d32", [
            "the answers:",
            "quality flags,",
            "trust scores,",
            "AQI before vs after",
            "",
            "one row per finding",
        ]),
        (80, "SERVE", "#f3e9ee", "#9c3f5d", [
            "small Parquet files",
            "the dashboard reads",
            "",
            "a map, a leaderboard,",
            "one station's story",
        ]),
    ]
    for x, title, fill, edge, lines in stages:
        ax.add_patch(mpatches.FancyBboxPatch(
            (x, 8), 16.5, 32, boxstyle="round,pad=0.6,rounding_size=1.2",
            facecolor=fill, edgecolor=edge, linewidth=1.4))
        ax.text(x + 8.25, 36, title, ha="center", va="center", fontsize=11,
                fontweight="bold", color=edge)
        for i, line in enumerate(lines):
            ax.text(x + 8.25, 31.5 - i * 3.4, line, ha="center", va="center",
                    fontsize=8, color=INK)
        if x > 2:
            ax.annotate("", xy=(x - 0.5, 24), xytext=(x - 3.0, 24),
                        arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.8,
                                        mutation_scale=16))

    for x, label in [(11, "download"), (30.5, "PySpark + DuckDB"),
                     (50, "the 10 rules + trust score"), (69.5, "DuckDB export")]:
        ax.text(x + 8.25, 5.5, label, ha="center", va="top", fontsize=8.5,
                color=MUTED, style="italic")

    ax.text(50, 45, "The whole pipeline: raw files in on the left, answers out on the right",
            ha="center", fontsize=11, color=INK)
    save(fig, "pipeline.png")


# ---------------------------------------------------------------- 2. what a fault looks like

CASES = [
    ("site_263", "O3", "2023-05-09", "Stuck  —  Sector-16A, Faridabad",
     "Reads 13.92 all day, to the same two decimals. Real air is never that steady."),
    ("site_5345", "CO", "2024-11-12", "Dead zeros  —  Sector-51, Gurugram",
     "Falls to exactly 0.0 for hours at a time. Delhi's air never truly reaches zero."),
    ("site_119", "PM10", "2024-05-27", "Hit the ceiling  —  Sirifort, Delhi",
     "Flat top at exactly 1000: the machine's limit, not the real dust level."),
    ("site_111", "NO2", "2023-08-19", "Half asleep  —  Sector-62, Noida",
     "Barely moves while the neighbours swing from 10 to 50. The needle is stuck low."),
]


def faults() -> None:
    c = con()
    sys.path.insert(0, str(ROOT))
    from engine.neighbours import load_edges
    nbrs: dict[str, list[str]] = {}
    for a, b, _ in load_edges():
        nbrs.setdefault(a, []).append(b)

    fig, axes = plt.subplots(2, 2, figsize=(11, 6.8))
    for ax, (sid, param, day, title, caption) in zip(axes.ravel(), CASES, strict=True):
        lo = pd.Timestamp(day)
        hi = lo + pd.Timedelta(days=1)
        st = c.execute("SELECT ts_ist, value FROM r WHERE station_id = ? AND parameter = ? "
                       "AND ts_ist >= ? AND ts_ist < ? ORDER BY ts_ist",
                       [sid, param, lo, hi]).df()
        nb = c.execute("SELECT ts_ist, median(value) v FROM r WHERE station_id IN "
                       "(SELECT unnest(?)) AND parameter = ? AND ts_ist >= ? AND ts_ist < ? "
                       "GROUP BY 1 ORDER BY 1",
                       [nbrs.get(sid, []), param, lo, hi]).df()
        if len(nb):
            ax.plot(nb.ts_ist, nb.v, color=NEIGHBOUR, lw=1.2)
        ax.plot(st.ts_ist, st.value, color=FAULT, lw=1.6)
        ax.set_title(f"{title}\n{param}, {day}", fontsize=9.5, loc="left", color=INK)
        # Captions go under the axes, never inside: inside, they sat on top of the very
        # line the reader is being asked to look at.
        ax.set_xlabel(caption, fontsize=8, color=MUTED, loc="left", labelpad=8, wrap=True)
        ax.set_xticks([lo, lo + pd.Timedelta(hours=12), hi])
        ax.set_xticklabels(["00:00", "12:00", "24:00"])
    handles = [plt.Line2D([], [], color=FAULT, lw=1.6, label="the station in question"),
               plt.Line2D([], [], color=NEIGHBOUR, lw=1.2, label="nearby stations (median)")]
    fig.legend(handles=handles, loc="upper right", ncol=2, frameon=False, fontsize=8.5,
               bbox_to_anchor=(0.995, 1.005))
    fig.suptitle("Four broken sensors, taken straight from the data",
                 fontsize=12, x=0.012, ha="left", y=1.0)
    fig.tight_layout(h_pad=2.6)
    save(fig, "faults.png")


# ---------------------------------------------------------------- 3. the headline

def headline() -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 3.4),
                                   gridspec_kw={"width_ratios": [1, 1.5]})

    ax1.set_axis_off()
    ax1.text(0.5, 0.74, "2.64%", ha="center", fontsize=46, fontweight="bold", color=STATION)
    ax1.text(0.5, 0.46, "of station-days change their\nAQI category once broken\n"
                        "readings are removed",
             ha="center", fontsize=9.5, color=INK)
    ax1.text(0.5, 0.14, "1,576 days out of 59,738", ha="center", fontsize=8.5, color=MUTED)

    # barh draws the first item at the bottom, so the list is reversed to put the big,
    # one-directional finding on top where it is read first.
    bars = ax2.barh(["Category got WORSE",
                     "Category got BETTER\n(the air was not as bad\nas the raw data said)"],
                    [37, 1539], color=[WARN, GOOD], height=0.5)
    ax2.bar_label(bars, labels=["37 days", "1,539 days"], padding=6, fontsize=9.5, color=INK)
    ax2.set_xlim(0, 1850)
    ax2.set_xticks([])
    ax2.grid(False)
    for side in ("top", "right", "bottom", "left"):
        ax2.spines[side].set_visible(False)
    ax2.set_title("And the change almost always goes one way", fontsize=10,
                  loc="left", color=INK)
    ax2.text(0, -0.42, "Broken sensors mostly read too HIGH, so they do not cancel out.\n"
                       "Averaging the raw feed quietly overstates the pollution.",
             transform=ax2.transAxes, fontsize=8.5, color=MUTED)
    fig.tight_layout()
    save(fig, "headline.png")


# ---------------------------------------------------------------- 4. the trust score

def trust() -> None:
    fig, ax = plt.subplots(figsize=(11, 3.9))
    ax.set_axis_off()
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 40)

    parts = [
        (4, "COMPLETENESS", "30%", "#e8eef5", STATION,
         ["Did the station", "send its readings?", "96 slots a day"]),
        (28, "VALIDITY", "40%", "#f5e9d7", WARN,
         ["Were the readings", "believable?", "share not flagged"]),
        (52, "CONSISTENCY", "30%", "#e6f0e8", GOOD,
         ["Did it agree with", "its neighbours", "and with itself?"]),
    ]
    for x, name, weight, fill, edge, lines in parts:
        ax.add_patch(mpatches.FancyBboxPatch(
            (x, 10), 20, 22, boxstyle="round,pad=0.5,rounding_size=1",
            facecolor=fill, edgecolor=edge, linewidth=1.3))
        ax.text(x + 10, 28.5, name, ha="center", fontsize=9.5,
                fontweight="bold", color=edge)
        ax.text(x + 10, 24.5, weight, ha="center", fontsize=13, color=edge)
        for i, line in enumerate(lines):
            ax.text(x + 10, 20 - i * 3, line, ha="center", fontsize=7.8, color=INK)
        if x > 4:
            ax.text(x - 2, 21, "+", ha="center", fontsize=15, color=MUTED)

    ax.text(76, 21, "=", ha="center", fontsize=15, color=MUTED)
    ax.add_patch(mpatches.FancyBboxPatch(
        (80, 10), 17, 22, boxstyle="round,pad=0.5,rounding_size=1",
        facecolor="white", edgecolor=INK, linewidth=1.4))
    ax.text(88.5, 27, "SCORE 0-100", ha="center", fontsize=9.5,
            fontweight="bold", color=INK)
    for i, (g, rng, col) in enumerate([("A", "85 and up", GOOD), ("B", "70-84", "#7a9a3b"),
                                       ("C", "55-69", WARN), ("D", "40-54", "#c2622c"),
                                       ("F", "under 40", FAULT)]):
        ax.text(84, 23 - i * 2.8, g, ha="center", fontsize=9, fontweight="bold", color=col)
        ax.text(90.5, 23 - i * 2.8, rng, ha="center", fontsize=8, color=MUTED)

    ax.text(50, 37, "One station, one pollutant, one day — scored three ways",
            ha="center", fontsize=11.5, color=INK)
    ax.text(50, 5.5, "Every point lost can be traced back to a rule and to the exact reading "
                     "that broke it.\nThat is the whole reason this is not a machine-learning "
                     "model: a model's score cannot be checked.",
            ha="center", fontsize=8.5, color=MUTED)
    save(fig, "trust.png")


# ---------------------------------------------------------------- 5. how well the rules work

def validation() -> None:
    rules = [("Zero run", 100, 72, 100), ("Flat line", 100, 72, 100),
             ("Half asleep", 100, 72, 100), ("Ceiling", 90, 60, 98),
             ("PM2.5 > PM10", 88, 53, 98), ("Neighbour check", 70, 40, 89),
             ("Spike", 50, 24, 76)]
    names = [r[0] for r in rules][::-1]
    vals = [r[1] for r in rules][::-1]
    los = [r[2] for r in rules][::-1]
    his = [r[3] for r in rules][::-1]

    fig, ax = plt.subplots(figsize=(10, 3.3))
    y = range(len(names))
    ax.barh(list(y), vals, color=STATION, height=0.5, zorder=2)
    ax.errorbar(vals, list(y), xerr=[[v - lo for v, lo in zip(vals, los, strict=True)],
                                     [hi - v for v, hi in zip(vals, his, strict=True)]],
                fmt="none", ecolor=INK, elinewidth=1.1, capsize=3, zorder=3)
    # One fixed column for the values, clear of the longest error bar: placed next to each
    # bar they landed on top of the whiskers, which are the honest part of this chart.
    for i, v in enumerate(vals):
        ax.text(104, i, f"{v}%", va="center", fontsize=9, color=INK)
    ax.set_yticks(list(y))
    ax.set_yticklabels(names, fontsize=9)
    ax.set_xlim(0, 115)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xticklabels(["0%", "25%", "50%", "75%", "100%"])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.set_title("Of the days each rule flagged, how many really were broken?",
                 fontsize=11, loc="left", color=INK)
    ax.text(0, -0.22, "Black lines are the uncertainty range. Only 10 days were checked per "
                      "rule, so the ranges are wide:\nthe order is meaningful, the exact "
                      "numbers are not. Simple rules do best; the rules that compare\n"
                      "one station to another are the hard ones.",
            transform=ax.transAxes, fontsize=8.3, color=MUTED, va="top")
    save(fig, "validation.png")


if __name__ == "__main__":
    pipeline()
    faults()
    headline()
    trust()
    validation()
