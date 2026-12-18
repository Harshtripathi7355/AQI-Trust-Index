"""Static overview figure for the README: station grades, and what the rules found.

Needs data/serve/*.parquet (python -m jobs.export_serve). Writes docs/figures/overview.png.

Colours are the validated status palette: good green through critical red, each mark also
labelled with its grade letter, so colour is never the only carrier.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.paths import lake  # noqa: E402

SERVE = lake().parent / "serve"
OUT = ROOT / "docs" / "figures"
GRADE_COLOUR = {"A": "#0aac23", "B": "#fbb315", "C": "#f18a59", "D": "#dc3c3d",
                "F": "#8a1c1d"}
TEXT, MUTED = "#191919", "#666666"


def main() -> int:
    f = SERVE / "station_summary.parquet"
    if not f.exists():
        print("run `python -m jobs.export_serve` first")
        return 1
    # Graded by each station's WORST parameter, not its mean. Averaged over parameters every
    # station is an A (61 of 62), because faults touch under 1% of readings and a mean buries
    # them -- the first version of this figure was 61 identical green dots. The worst parameter
    # is what the index is for: it separates the handful worth looking at from the rest.
    s = pd.read_parquet(f).dropna(subset=["lat", "lon", "grade_worst_30d"])
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12, 5.4),
                                 gridspec_kw={"width_ratios": [1.15, 1]})

    for g, part in s.groupby("grade_worst_30d"):
        ax.scatter(part.lon, part.lat, s=190, c=GRADE_COLOUR.get(g, MUTED),
                   edgecolors="white", linewidths=1.6, zorder=3, label=f"{g}  ({len(part)})")
    for r in s.itertuples():
        ax.annotate(r.grade_worst_30d, (r.lon, r.lat), ha="center", va="center", fontsize=7,
                    color="white", zorder=4, weight="bold")
    ax.set_title("Station trust grade, last 30 days", fontsize=11, color=TEXT, loc="left",
                 pad=16)
    ax.text(0, 1.012, "by each station's worst parameter", transform=ax.transAxes,
            fontsize=8.5, color=MUTED, va="bottom")
    # Name only the stations worth looking at, and alternate the offset so the labels of
    # neighbouring stations do not sit on top of each other.
    flagged = s[s.grade_worst_30d.notna() & (s.grade_worst_30d != "A")]
    for i, r in enumerate(flagged.sort_values("lon").itertuples()):
        short = r.station_name.split(",")[0]
        dy = 10 if i % 2 == 0 else -14
        ax.annotate(f"{short} ({r.worst_parameter})", (r.lon, r.lat),
                    textcoords="offset points", xytext=(0, dy), fontsize=7, color=TEXT,
                    ha="center")
    ax.set_xlabel("longitude", color=MUTED, fontsize=8)
    ax.set_ylabel("latitude", color=MUTED, fontsize=8)
    ax.legend(title="grade (stations)", fontsize=8, title_fontsize=8,
              loc="upper left", bbox_to_anchor=(1.0, 1.0), frameon=False)
    ax.margins(x=0.1, y=0.08)   # room for the station labels at the edges
    ax.grid(alpha=0.25)
    ax.tick_params(colors=MUTED, labelsize=8)

    flags = SERVE / "flag_counts.parquet"
    if flags.exists():
        fc = (pd.read_parquet(flags).groupby("rule_id", as_index=False).n.sum()
              .sort_values("n"))
        bars = bx.barh(fc.rule_id, fc.n, color="#257de0", height=0.62)
        bx.bar_label(bars, labels=[f"{v:,}" for v in fc.n], padding=4, fontsize=8, color=TEXT)
        bx.set_title("Flagged readings by rule, 2023–2025", fontsize=11, color=TEXT,
                     loc="left")
        bx.set_xlim(0, fc.n.max() * 1.22)
        for side in ("top", "right", "bottom"):
            bx.spines[side].set_visible(False)
        bx.tick_params(colors=MUTED, labelsize=8, bottom=False, labelbottom=False)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "overview.png", dpi=140, facecolor="white")
    print(f"wrote {OUT / 'overview.png'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
