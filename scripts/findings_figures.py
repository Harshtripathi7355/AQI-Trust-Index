"""Figures for docs/findings.md. Needs data/serve/*.parquet (python -m jobs.export_serve).

Three questions, three figures, written to docs/figures/:
  trust_by_operator.png  — do CPCB, DPCC, UPPCB and IMD stations score differently?
  flags_over_time.png    — is the network getting cleaner, by rule, month by month?
  aqi_flips.png          — where does cleaning move the AQI category?

Palette: sequential blue for magnitude, status colours only for grades, one axis per chart,
values labelled directly so the figure reads without a legend lookup.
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
BLUE, MUTED, TEXT = "#257de0", "#666666", "#191919"
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
CATS = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"]


def tidy(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=8)
    ax.grid(alpha=0.22, axis="y")


def trust_by_operator() -> None:
    s = pd.read_parquet(SERVE / "station_summary.parquet").dropna(subset=["trust_all"])
    if s.empty:
        return
    groups = [(op, g.trust_all.values) for op, g in s.groupby("operator") if len(g) >= 2]
    if not groups:
        return
    groups.sort(key=lambda kv: -pd.Series(kv[1]).median())
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    ax.boxplot([v for _, v in groups], tick_labels=[f"{k}\n(n={len(v)})" for k, v in groups],
               widths=0.5, patch_artist=True,
               boxprops={"facecolor": SEQ[1], "edgecolor": BLUE},
               medianprops={"color": TEXT, "linewidth": 2},
               whiskerprops={"color": MUTED}, capprops={"color": MUTED},
               flierprops={"markeredgecolor": MUTED, "markersize": 4})
    ax.set_ylabel("mean trust score, all days", color=MUTED, fontsize=9)
    ax.set_title("Trust score by operator", fontsize=11, color=TEXT, loc="left")
    tidy(ax)
    fig.tight_layout()
    fig.savefig(OUT / "trust_by_operator.png", dpi=140, facecolor="white")
    plt.close(fig)


def flags_over_time() -> None:
    f = pd.read_parquet(SERVE / "flag_counts.parquet")
    if f.empty:
        return
    f["month"] = pd.to_datetime(dict(year=f.year, month=f.month, day=1))
    wide = f.pivot_table(index="month", columns="rule_id", values="n", aggfunc="sum",
                         fill_value=0)
    order = wide.sum().sort_values(ascending=False).index[:5]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for i, rule in enumerate(order):
        ax.plot(wide.index, wide[rule], lw=2, color=SEQ[-(i + 1)], label=rule)
        ax.annotate(rule, (wide.index[-1], wide[rule].iloc[-1]), fontsize=8,
                    color=SEQ[-(i + 1)], xytext=(6, 0), textcoords="offset points",
                    va="center")
    ax.set_ylabel("flagged readings per month", color=MUTED, fontsize=9)
    ax.set_title("Flags per month, the five busiest rules", fontsize=11, color=TEXT,
                 loc="left")
    ax.set_xlim(wide.index.min(), wide.index.max() + pd.Timedelta(days=150))
    tidy(ax)
    fig.tight_layout()
    fig.savefig(OUT / "flags_over_time.png", dpi=140, facecolor="white")
    plt.close(fig)


def aqi_flips() -> None:
    p = SERVE / "aqi_raw_vs_clean.parquet"
    if not p.exists():
        return
    a = pd.read_parquet(p).dropna(subset=["aqi_raw", "aqi_clean"])
    ct = (pd.crosstab(a.category_raw, a.category_clean)
          .reindex(index=CATS, columns=CATS, fill_value=0))
    fig, ax = plt.subplots(figsize=(6.4, 5.4))
    im = ax.imshow(ct.values, cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(CATS)), CATS, rotation=35, ha="right")
    ax.set_yticks(range(len(CATS)), CATS)
    top = ct.values.max() or 1
    for i in range(len(CATS)):
        for j in range(len(CATS)):
            v = ct.values[i, j]
            if v:
                ax.text(j, i, f"{v:,}", ha="center", va="center", fontsize=8,
                        color="white" if v > top * 0.55 else TEXT)
    ax.set_xlabel("category from trusted readings", color=MUTED, fontsize=9)
    ax.set_ylabel("category from all readings", color=MUTED, fontsize=9)
    ax.set_title("Where cleaning moves the daily AQI category", fontsize=11, color=TEXT,
                 loc="left")
    ax.tick_params(colors=MUTED, labelsize=8)
    fig.colorbar(im, ax=ax, shrink=0.8, label="station-days")
    fig.tight_layout()
    fig.savefig(OUT / "aqi_flips.png", dpi=140, facecolor="white")
    plt.close(fig)


def main() -> int:
    if not (SERVE / "station_summary.parquet").exists():
        print("run `python -m jobs.export_serve` first")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    trust_by_operator()
    flags_over_time()
    aqi_flips()
    print(f"wrote figures to {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
