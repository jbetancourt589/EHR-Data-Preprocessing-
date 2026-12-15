"""Page — Transfers & Patient Journeys."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.data import (
    overview_filter_options,
    transfer_bundle,
    transfer_objects_missing,
    transfer_population,
)
from components.ui import chart_card, page_header, stop_with_error, theme_mode
from ehr_analytics.charts import labs as lab_charts
from ehr_analytics.charts import transfers as charts
from ehr_analytics.charts.medications import ranked_bar
from ehr_analytics.domain import TRANSFER_NOTE, TRANSFER_PATH_LENGTH, TRANSFER_PATH_MIN_ADMISSIONS
from ehr_analytics.filters import TransferFilters
from ehr_analytics.presenters import formatting as fmt
from ehr_analytics.presenters import transfers as present
from ehr_analytics.privacy import ROUNDING_BASE, SMALL_CELL_THRESHOLD, STATISTIC_MIN_N, check_cohort

page_header(
    "Analytics · Page 4",
    "Transfers & Patient Journeys",
    "Which care units patients pass through, how long they stay, and the routes they take. "
    "Computed in PostgreSQL from 3.1 million transfer events.",
)

# ------------------------------------------------------------------ readiness
try:
    missing = transfer_objects_missing()
except Exception as exc:  # noqa: BLE001
    stop_with_error(exc)

if missing:
    st.info(
        "**Transfer summaries have not been built yet.** This page reads small precomputed "
        "summaries instead of ordering 3.1 million transfer events on every click. They are created "
        "by `sql/analytics/006_transfer_summaries.sql` (run once, as postgres).\n\n"
        f"Missing: {', '.join(f'`{m}`' for m in missing)}",
        icon=":material/build:",
    )
    st.stop()

try:
    type_options = overview_filter_options().get("admission_type", [])
except Exception as exc:  # noqa: BLE001
    stop_with_error(exc)


# -------------------------------------------------------------------- filters
def _reset_filters() -> None:
    st.session_state["t_admission_types"] = []


with st.container(border=True):
    with st.form("transfer_filters", border=False, enter_to_submit=False):
        col_type, col_buttons = st.columns([6, 1.4], vertical_alignment="bottom")
        col_type.multiselect("Admission type", type_options, key="t_admission_types",
                             placeholder="All admission types")
        with col_buttons:
            st.form_submit_button("Apply", type="primary", width="stretch")
            st.form_submit_button("Reset", on_click=_reset_filters, width="stretch")

filters = TransferFilters.from_selections(st.session_state.get("t_admission_types"))

try:
    with st.spinner("Querying transfer summaries…"):
        bundle = transfer_bundle(filters.admission_types)
        population = transfer_population()
except Exception as exc:  # noqa: BLE001
    stop_with_error(exc)

results = bundle["results"]
kpi_row = results["kpis"].data.iloc[0]

st.caption(
    f"**Selection:** {filters.describe()}  ·  "
    + (
        f"Counts rounded to the nearest {ROUNDING_BASE}; groups under {SMALL_CELL_THRESHOLD} hidden."
        if filters.is_active
        else f"Headline totals exact; breakdown counts rounded to the nearest {ROUNDING_BASE}."
    )
)

cohort = check_cohort(int(kpi_row["admissions"]), int(population["admissions"]), filters.is_active)
if not cohort.allowed:
    st.warning(cohort.message, icon=":material/shield_person:")
    st.stop()

mode = theme_mode()
exact = not filters.is_active

with st.expander("How journeys are read from the transfer data"):
    st.markdown(TRANSFER_NOTE)

# ----------------------------------------------------------------------- KPIs
kpis = present.present_kpis(kpi_row, exact=exact)
cols = st.columns(5)
cols[0].metric("Admissions with transfers", kpis.admissions_with_stays, border=True,
               help=f"Admissions with at least one care-unit stay ({kpis.coverage} of the selected admissions).")
cols[1].metric("Care-unit stays", kpis.stays, border=True, help="One stay per transfer into a real care unit.")
cols[2].metric("Units per admission", kpis.units_per_admission, border=True,
               help="Average number of care-unit stays per admission that has any.")
cols[3].metric("Admissions with ICU", kpis.icu_share, border=True,
               help="Share of admissions with at least one ICU or CCU stay.")
cols[4].metric("Starting in ED", kpis.ed_share, border=True,
               help="Share of admissions whose first unit was the Emergency Department.")

with_stays = float(kpi_row["admissions_with_stays"] or 0)
stays_total = float(kpi_row["stays"] or 0)

# ------------------------------------------------- busiest units + hours per stay
units = present.present_units(results["units"].data, stays_total)
durations = present.present_durations(results["durations"].data)

left, right = st.columns(2, gap="medium")
with left:
    chart_card(
        "Busiest care units",
        "Stays per unit. Units with fewer than 11 admissions are not listed. Gray = no value.",
        ranked_bar(units, "careunit", "stays", value_title="Care-unit stays", mode=mode,
                   hover_fields=[("share_pct", "Share of all stays", ".1f"), ("admissions", "Admissions", ",.0f")]),
        pd.DataFrame({
            "Care unit": units["careunit"],
            "Stays": units["stays"].map(fmt.count_cell),
            "Admissions": units["admissions"].map(fmt.count_cell),
            "Share of stays": units["share_pct"].map(fmt.percent_cell),
            "First unit": units["first_pct"].map(fmt.percent_cell),
            "Last unit": units["last_pct"].map(fmt.percent_cell),
        }),
        results["units"].sql, results["units"].params, key="tr_units",
    )
with right:
    scope = ("for all admission types" if filters.duration_scope == "*" else f"for {filters.duration_scope}")
    extra = (" With several admission types selected, hours are shown for all types."
             if len(filters.admission_types) > 1 else "")
    chart_card(
        "Hours per stay",
        f"Median and middle 50% of hours per stay {scope}, log scale. A unit needs at least "
        f"{STATISTIC_MIN_N} stays to appear.{extra}",
        charts.duration_ranges(durations, mode=mode),
        pd.DataFrame({
            "Care unit": durations["careunit"],
            "Stays": durations["n_shown"].map(fmt.count_cell),
            "Median hours": durations["p50"].map(lambda v: "—" if pd.isna(v) else f"{v:.1f}"),
            "25th–75th percentile": [
                "—" if pd.isna(a) else f"{a:.1f}–{b:.1f}" for a, b in zip(durations["p25"], durations["p75"])
            ],
        }),
        results["durations"].sql, results["durations"].params, key="tr_durations",
    )

# ------------------------------------------------------------------- flow
order = list(units["careunit"].head(12)) if not units.empty else []
matrix, flow_long = present.present_transitions(results["transitions"].data, order)
chart_card(
    "Where patients go next",
    "Each row is a care unit; each cell is the share of stays ending in that unit that moved to the "
    "column unit. 'End of record' means no further unit followed. Cells with fewer than "
    f"{SMALL_CELL_THRESHOLD} stays are blank.",
    charts.flow_heatmap(matrix, mode=mode),
    pd.DataFrame({
        "From": flow_long["from_unit"],
        "To": flow_long["to_unit"],
        "Stays": flow_long["stays"].map(fmt.count_cell),
        "Share of departures": flow_long["pct"].map(fmt.percent_cell),
    }),
    results["transitions"].sql, results["transitions"].params, key="tr_flow",
)

# ---------------------------------------------------------- journeys + units/admission
paths = present.present_paths(results["paths"].data, with_stays)
per_admission = present.present_units_per_admission(kpi_row)

left, right = st.columns([3, 2], gap="medium")
with left:
    chart_card(
        "Most common journeys",
        f"The first {TRANSFER_PATH_LENGTH} care units of each admission ('→ …' = it continued). Only routes "
        f"taken by at least {TRANSFER_PATH_MIN_ADMISSIONS} admissions of one admission type are stored, so "
        "rarer routes are never shown and shares are of all admissions with transfers.",
        ranked_bar(paths, "label", "admissions", value_title="Admissions", mode=mode,
                   hover_fields=[("share_pct", "Share of admissions with transfers", ".1f")]),
        pd.DataFrame({
            "Journey": paths["label"],
            "Admissions": paths["admissions"].map(fmt.count_cell),
            "Share": paths["share_pct"].map(fmt.percent_cell),
        }),
        results["paths"].sql, results["paths"].params, key="tr_paths",
    )
with right:
    chart_card(
        "Units visited per admission",
        "How many care units each admission passed through.",
        lab_charts.counts_over_time(per_admission, x_title="Care units visited", mode=mode),
        pd.DataFrame({
            "Units visited": per_admission["label"],
            "Admissions": per_admission["results"].map(fmt.count_cell),
            "Share": per_admission["share_pct"].map(fmt.percent_cell),
        }),
        results["kpis"].sql, results["kpis"].params, key="tr_units_per_admission",
    )
