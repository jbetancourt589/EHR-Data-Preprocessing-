"""Page 4 — Data Quality & ETL monitoring."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.data import quality_bundle, quality_objects_missing
from components.ui import chart_card, page_header, sql_panel, stop_with_error, theme_mode
from ehr_analytics.charts.medications import ranked_bar
from ehr_analytics.domain import PREPROCESSING_ISSUES, QUALITY_KINDS
from ehr_analytics.presenters import formatting as fmt
from ehr_analytics.presenters import quality as present
from ehr_analytics.privacy import ROUNDING_BASE, SMALL_CELL_THRESHOLD

page_header(
    "Monitoring · Page 5",
    "Data Quality & ETL",
    "What was loaded, what is missing or unusual in it, and whether the dashboard's "
    "precomputed summaries still add up to the source tables.",
)

# ------------------------------------------------------------------ readiness
try:
    missing = quality_objects_missing()
except Exception as exc:  # noqa: BLE001
    stop_with_error(exc)

if missing:
    st.info(
        "**Data-quality summaries have not been built yet.** This page reads small precomputed "
        "counts instead of scanning tens of millions of rows. They are created by "
        "`sql/analytics/005_data_quality.sql` (run once, as postgres, after the lab summaries).\n\n"
        f"Missing: {', '.join(f'`{m}`' for m in missing)}",
        icon=":material/build:",
    )
    st.stop()

try:
    with st.spinner("Reading data-quality summaries…"):
        bundle = quality_bundle()
except Exception as exc:  # noqa: BLE001
    stop_with_error(exc)

results = bundle["results"]
mode = theme_mode()
tables = present.present_table_counts(results["table_counts"].data)
checks = present.present_checks(results["checks"].data)
recon = present.present_reconciliation(results["reconciliation"].data)
kpis = present.present_kpis(tables, checks, recon)

# ----------------------------------------------------------------------- KPIs
cols = st.columns(5)
cols[0].metric("Source tables", kpis.tables, border=True, help="Tables loaded into PostgreSQL by load_to_sql.py.")
cols[1].metric("Rows loaded", kpis.rows_loaded, border=True, help="Total rows across all source tables.")
cols[2].metric("Checks run", kpis.checks, border=True, help="Automated data-quality checks (see the table below).")
cols[3].metric("Checks with findings", kpis.with_findings, border=True,
               help="Checks that found at least one affected record. Many are expected: "
                    "see the 'kind' column for where each problem comes from.")
cols[4].metric("Summaries vs source", kpis.reconciled, border=True, help=kpis.reconciled_help)

if kpis.reconciled == "Mismatch":
    st.warning(f"**A precomputed summary is out of date.** {kpis.reconciled_help}", icon=":material/sync_problem:")

st.caption(
    f"Counts of patients, admissions, results and events under {SMALL_CELL_THRESHOLD} are hidden and the rest are "
    f"rounded to the nearest {ROUNDING_BASE}. Whole-table row counts are exact."
)

# ------------------------------------------------------- inventory + pipeline
left, right = st.columns([3, 2], gap="medium")
with left:
    chart_card(
        "Rows loaded per table",
        "Row counts recorded when the quality summary was built. Bars share one linear scale, "
        "so small tables look tiny; read the Table tab for exact numbers.",
        ranked_bar(tables, "table_name", "row_count", value_title="Rows", mode=mode,
                   hover_fields=[("row_count", "Rows", ",.0f")]),
        pd.DataFrame({"Table": tables["table_name"], "Rows": tables["row_count"].map(fmt.count_cell)}),
        results["table_counts"].sql, results["table_counts"].params, key="dq_tables",
    )
with right:
    with st.container(border=True):
        st.markdown("**How the data got here**")
        st.markdown(
            """
1. **Source** — MIMIC-derived admission timelines (`.jsonl.zst`).
2. **`src/format.py`** — parses labs, medications, transfers, notes and
   microbiology; removes exact-duplicate events; orders each timeline.
3. **`output.jsonl`** — cleaned records (local only, never committed).
4. **`src/load_to_sql.py`** — batched, resumable import; admissions already
   loaded are skipped, and unparsable lab events are counted but not loaded.
5. **`sql/analytics/`** — aggregate-only summaries that every page reads.
"""
        )

# ---------------------------------------------------------------- checks
st.subheader("Data-quality checks", anchor=False)
st.caption(
    "Each check counts the records affected out of the records examined. **Kind** says where a "
    "problem comes from: in the source file, introduced by preprocessing, or simply no related "
    "records (not an error)."
)

area_options = list(dict.fromkeys(checks["area"])) if not checks.empty else []
f1, f2, f3 = st.columns([3, 3, 2], vertical_alignment="bottom")
areas = f1.multiselect("Area", area_options, key="dq_areas", placeholder="All areas")
kinds = f2.multiselect("Kind", list(QUALITY_KINDS), key="dq_kinds", placeholder="All kinds",
                       format_func=lambda k: QUALITY_KINDS[k])
only_found = f3.toggle("Only checks with findings", value=True, key="dq_only_found")

view = checks
if areas:
    view = view[view["area"].isin(areas)]
if kinds:
    view = view[view["kind"].isin(kinds)]
if only_found:
    view = view[view["found"]]
view = view.reset_index(drop=True)

if view.empty:
    st.info("No checks match these selections." if len(checks) else "No checks available.")
else:
    plotted = view.assign(pct_label=view["label"] + "  (" + view["area"] + ")")
    chart_card(
        "Share of records affected",
        "Percent of the examined records each check flags. Gray bars are not errors "
        "(no related records, or worth knowing). Hidden small counts are not drawn.",
        ranked_bar(plotted, "pct_label", "pct", value_title="% of records affected", mode=mode,
                   muted=plotted["kind"].isin(["coverage", "info"]), value_format=",.2f", tick_suffix="%",
                   hover_fields=[("flagged", "Affected", ",.0f"), ("total", "Examined", ",.0f")]),
        pd.DataFrame({
            "Area": view["area"],
            "Check": view["label"],
            "Affected": view["flagged_text"],
            "Examined": view["total"].map(fmt.count_cell),
            "Share": view["pct"].map(fmt.percent_cell),
            "Kind": view["kind_label"],
            "What it means": view["note"],
        }),
        results["checks"].sql, results["checks"].params, key="dq_checks",
    )

# ------------------------------------------------------ reconciliation + parsing
left, right = st.columns([3, 2], gap="medium")
with left:
    with st.container(border=True):
        st.markdown("**Do the summaries still add up to the source?**")
        st.markdown(
            "<div class='card-caption'>Totals inside the precomputed summaries compared with the row "
            "counts of the source tables. A mismatch means a summary is stale.</div>",
            unsafe_allow_html=True,
        )
        table_tab, sql_tab = st.tabs(["Table", "SQL"])
        with table_tab:
            st.dataframe(
                pd.DataFrame({
                    "Summary": recon["summary"],
                    "Source rows": recon["source_rows"].map(fmt.count_cell),
                    "Summary total": recon["summary_total"].map(fmt.count_cell),
                    "Status": recon["status"],
                }),
                hide_index=True, width="stretch",
            )
        with sql_tab:
            sql_panel(results["reconciliation"].sql, results["reconciliation"].params)
with right:
    parsing = present.present_lab_parsing(results["lab_parsing"].data.iloc[0])
    chart_card(
        "How lab results were classified",
        "Numbers are plotted. Censored (< or >) are counted only. Text results are counted, never "
        "interpreted. Missing means the source wrote the text 'nan'.",
        ranked_bar(parsing, "label", "results", value_title="Results", mode=mode,
                   muted=parsing["key"].eq("missing_results"),
                   hover_fields=[("share_pct", "Share", ".1f")]),
        pd.DataFrame({"Class": parsing["label"], "Results": parsing["results"].map(fmt.count_cell),
                      "Share": parsing["share_pct"].map(fmt.percent_cell)}),
        results["lab_parsing"].sql, results["lab_parsing"].params, key="dq_parsing",
    )

# ---------------------------------------------------------- preprocessing issues
st.subheader("Known preprocessing issues", anchor=False)
st.caption(
    "Found by auditing `src/format.py` and the loaded tables. The first two were fixed in preprocessing and "
    "the data was reloaded; the rest are documented here rather than silently changed."
)
with st.container(border=True):
    st.dataframe(
        pd.DataFrame(PREPROCESSING_ISSUES, columns=["Issue", "What happens", "Suggested fix"]),
        hide_index=True, width="stretch",
    )
