"""AirTrust dashboard. Run: streamlit run dashboard/app.py

Reads data/serve/*.parquet (python -m jobs.export_serve) and, for one station's time series,
Silver and the quality flags directly with DuckDB. No Spark at serving time.

Where the lake is not present (the hosted copy), the station tab falls back to the season of
plain Parquet written by scripts/export_demo.py, and says so.
"""

from __future__ import annotations

import sys
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import pydeck as pdk
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.paths import gold, lake, silver  # noqa: E402

SERVE = lake().parent / "serve"
DEMO = lake().parent / "demo"

# The lake is 900 MB and is not deployed. Its absence, not an env var, is what puts the
# dashboard into its hosted shape: one season of Parquet instead of Delta.
HOSTED = not (silver("readings_long") / "_delta_log").exists()

# Validated reference palette (dataviz skill): status colours for grades, always shown with
# the grade letter; series blue for the station, grey for neighbours, critical red for flags.
GRADE_COLOURS = {"A": "#0aac23", "B": "#fbb315", "C": "#fbb315", "D": "#f18a59",
                 "F": "#dc3c3d"}
STATION, NEIGHBOUR, FLAGGED = "#257de0", "#9e9e9e", "#dc3c3d"
RAW, CLEAN = "#257de0", "#f47230"
CATS = ["Good", "Satisfactory", "Moderate", "Poor", "Very Poor", "Severe"]

st.set_page_config(page_title="AirTrust: can you trust this AQI?", layout="wide")


@st.cache_resource
def db() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect(config={"threads": 2, "memory_limit": "2GB"})
    if not HOSTED:
        c.execute("LOAD delta")
    return c


def readings_src() -> str:
    """The readings table, as a FROM clause: the lake, or the season shipped beside it."""
    if HOSTED:
        return f"'{(DEMO / 'readings.parquet').as_posix()}'"
    return f"delta_scan('{silver('readings_long').as_posix()}')"


def flags_src() -> str:
    if HOSTED:
        return f"'{(DEMO / 'flags.parquet').as_posix()}'"
    return f"delta_scan('{gold('quality_flags').as_posix()}')"


def demo_window() -> tuple[pd.Timestamp, pd.Timestamp]:
    lo, hi = (DEMO / "WINDOW").read_text(encoding="utf-8").split()
    return pd.Timestamp(lo), pd.Timestamp(hi) - pd.Timedelta(days=1)


@st.cache_data
def serve(name: str) -> pd.DataFrame:
    p = SERVE / f"{name}.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


def hex_rgb(h: str) -> list[int]:
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


summary = serve("station_summary")
if summary.empty:
    st.error("No serving data. Run `python -m jobs.export_serve` first.")
    st.stop()

st.title("AirTrust: can you trust this AQI?")
st.caption("Reliability of CPCB air-quality stations in Delhi NCR, 2023–2025. Every point a "
           "station loses traces back to a rule and a reading.")

tab_map, tab_station, tab_aqi, tab_board, tab_method, tab_health = st.tabs(
    ["Map", "Station", "Raw vs clean AQI", "Leaderboard", "Methodology", "Pipeline health"])

with tab_map:
    worst = st.toggle("Grade by the station's worst parameter", value=False,
                      help="A mean across parameters hides a single dead sensor.")
    col = "grade_worst_30d" if worst else "grade_30d"
    m = summary.dropna(subset=["lat", "lon", col]).copy()
    m["shown_grade"] = m[col]
    m["colour"] = m.shown_grade.map(lambda g: hex_rgb(GRADE_COLOURS[g]) + [220])
    layer = pdk.Layer("ScatterplotLayer", m, get_position=["lon", "lat"],
                      get_fill_color="colour", get_radius=700, pickable=True,
                      stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=2)
    text = pdk.Layer("TextLayer", m, get_position=["lon", "lat"], get_text="shown_grade",
                     get_size=13, get_color=[25, 25, 25])
    st.pydeck_chart(pdk.Deck(
        layers=[layer, text], map_style=None,
        initial_view_state=pdk.ViewState(latitude=28.61, longitude=77.21, zoom=9.2),
        tooltip={"text": "{station_name}\nGrade {grade_30d} · trust {trust_30d} (last 30 "
                         "days)\nworst parameter: {worst_parameter} at {trust_worst_30d}"
                         "\nall-time {trust_all}"}))
    st.caption("Grade over the last 30 days of data: A ≥ 85, B ≥ 70, C ≥ 55, D ≥ 40, F below. "
               f"{summary.lat.isna().sum()} station(s) have no coordinates and are not drawn.")

with tab_station:
    names = summary.sort_values("station_name")
    label = st.selectbox("Station", names.station_name + " · " + names.station_id)
    sid = label.split(" · ")[-1]
    c1, c2 = st.columns(2)
    param = c1.selectbox("Parameter", ["PM2.5", "PM10", "NO2", "O3", "CO"])
    tm = serve("trust_monthly")
    bounds = demo_window() if HOSTED and (DEMO / "WINDOW").exists() else (None, None)
    days = c2.date_input("Window", (pd.Timestamp("2024-11-01"), pd.Timestamp("2024-11-14")),
                         min_value=bounds[0], max_value=bounds[1])
    if HOSTED and bounds[0] is not None:
        c2.caption(f"Readings here cover {bounds[0]:%d %b %Y} to {bounds[1]:%d %b %Y}. "
                   "The full history is in the repo.")
    if len(days) == 2:
        lo, hi = pd.Timestamp(days[0]), pd.Timestamp(days[1]) + pd.Timedelta(days=1)
        r = db().execute(
            f"SELECT ts_ist, value FROM {readings_src()} "
            "WHERE station_id = ? AND parameter = ? AND ts_ist >= ? AND ts_ist < ? "
            "ORDER BY 1", [sid, param, lo, hi]).df()
        f = db().execute(
            f"SELECT DISTINCT ts_ist, rule_id FROM {flags_src()} "
            "WHERE station_id = ? AND parameter = ? "
            "AND ts_ist >= ? AND ts_ist < ? AND rule_id <> 'R09_diurnal'",
            [sid, param, lo, hi]).df()
        f = f.merge(r, on="ts_ist")
        base = alt.Chart(r).mark_line(color=STATION, strokeWidth=2).encode(
            x=alt.X("ts_ist:T", title=None), y=alt.Y("value:Q", title=param),
            tooltip=[alt.Tooltip("ts_ist:T", format="%d %b %H:%M"), "value:Q"])
        pts = alt.Chart(f).mark_circle(color=FLAGGED, size=60, stroke="white",
                                       strokeWidth=2).encode(
            x="ts_ist:T", y="value:Q",
            tooltip=[alt.Tooltip("ts_ist:T", format="%d %b %H:%M"), "rule_id:N", "value:Q"])
        st.altair_chart((base + pts).properties(height=300), use_container_width=True)
        st.caption(f"{len(r):,} readings, {f.ts_ist.nunique():,} flagged (red dots; hover "
                   "for the rule).")
        if len(f):
            st.dataframe(f.groupby("rule_id").size().rename("flagged readings"))
    s = tm[(tm.station_id == sid) & (tm.parameter == param)]
    if len(s):
        trend = alt.Chart(s).mark_line(color=STATION, strokeWidth=2, point=True).encode(
            x=alt.X("month:T", title=None),
            y=alt.Y("trust:Q", title="monthly trust score", scale=alt.Scale(domain=[0, 100])),
            tooltip=[alt.Tooltip("month:T", format="%b %Y"), "trust:Q", "completeness:Q",
                     "validity:Q", "consistency:Q"])
        st.altair_chart(trend.properties(height=220), use_container_width=True)

with tab_aqi:
    a = serve("aqi_raw_vs_clean")
    if a.empty:
        st.info("Run `python -m jobs.aqi_compare` and re-export.")
    else:
        both = a.dropna(subset=["aqi_raw", "aqi_clean"])
        k1, k2, k3 = st.columns(3)
        k1.metric("Station-days with a valid AQI both ways", f"{len(both):,}")
        k2.metric("AQI category changes after cleaning", f"{both.category_flipped.mean():.1%}")
        k3.metric("Days that lose a valid AQI when cleaned", f"{a.lost_validity.sum():,}")
        ct = pd.crosstab(both.category_raw, both.category_clean).reindex(
            index=CATS, columns=CATS, fill_value=0)
        st.write("Rows: category from all readings. Columns: category from trusted readings "
                 "only.")
        st.dataframe(ct)
        sid2 = st.selectbox("Station for the calendar", summary.station_id.sort_values())
        s = a[a.station_id == sid2].melt(id_vars=["service_date_ist"],
                                         value_vars=["aqi_raw", "aqi_clean"],
                                         var_name="version", value_name="aqi")
        s["version"] = s.version.map({"aqi_raw": "all readings", "aqi_clean": "trusted only"})
        ch = alt.Chart(s).mark_line(strokeWidth=2).encode(
            x=alt.X("service_date_ist:T", title=None), y=alt.Y("aqi:Q", title="daily AQI"),
            color=alt.Color("version:N", scale=alt.Scale(
                domain=["all readings", "trusted only"], range=[RAW, CLEAN]),
                legend=alt.Legend(orient="top", title=None)),
            tooltip=[alt.Tooltip("service_date_ist:T", format="%d %b %Y"), "version:N",
                     "aqi:Q"])
        st.altair_chart(ch.properties(height=280), use_container_width=True)

with tab_board:
    b = summary.dropna(subset=["trust_all"]).sort_values("trust_all", ascending=False)
    cols = ["station_name", "city", "operator", "grade_30d", "trust_30d", "trust_all",
            "worst_parameter", "trust_worst_30d"]
    c1, c2 = st.columns(2)
    c1.subheader("Most reliable")
    c1.dataframe(b[cols].head(10), hide_index=True)
    c2.subheader("Least reliable")
    c2.dataframe(b[cols].tail(10).iloc[::-1], hide_index=True)
    fc = serve("flag_counts")
    if len(fc):
        st.subheader("Flags by rule and year")
        st.dataframe(fc.pivot_table(index="rule_id", columns="year", values="n",
                                    aggfunc="sum", fill_value=0))

with tab_method:
    for doc in ["trust_score.md", "fault_taxonomy.md", "validation.md", "live_feed.md",
                "benchmark.md"]:
        p = ROOT / "docs" / doc
        if p.exists():
            with st.expander(doc, expanded=doc == "trust_score.md"):
                st.markdown(p.read_text(encoding="utf-8"))

with tab_health:
    h = serve("pipeline_health")
    st.dataframe(h.sort_values("finished_at", ascending=False) if len(h) else h,
                 hide_index=True)
