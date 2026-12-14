"""Page — Patient Cohort Explorer."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.data import cohort_bundle, cohort_filter_options
from components.ui import chart_card, page_header, stop_with_error, theme_mode
from ehr_analytics.charts import cohort as charts
from ehr_analytics.domain import AGE_GROUP_ORDER, ANCHOR_AGE_NOTE, COHORT_DIMENSIONS, COHORT_NOTE
from ehr_analytics.filters import CohortFilters
from ehr_analytics.presenters import cohort as present
from ehr_analytics.presenters import formatting as fmt
from ehr_analytics.privacy import ROUNDING_BASE, SMALL_CELL_THRESHOLD, STATISTIC_MIN_N, check_cohort

# session key -> (CohortFilters field, dimension key, widget label)
FILTERS = {
    "c_genders": ("genders", "gender", "Gender"),
    "c_age_groups": ("age_groups", "age_group", "Anchor age group"),
    "c_race_groups": ("race_groups", "race_group", "Race / ethnicity (grouped)"),
    "c_insurances": ("insurances", "insurance", "Insurance"),
    "c_admission_types": ("admission_types", "admission_type", "Admission type"),
    "c_discharge_locations": ("discharge_locations", "discharge_location", "Discharge destination"),
}

page_header(
    "Analytics · Page 6",
    "Patient Cohort Explorer",
    "Combine demographic and admission filters to define a group of admissions, then compare "
    "it with everyone. Only aggregates are shown, never individual patients.",
)

try:
    options = cohort_filter_options()
except Exception as exc:  # noqa: BLE001
    stop_with_error(exc)


def _reset_filters() -> None:
    for key in FILTERS:
        st.session_state[key] = []


def _choices(dimension: str) -> list[str]:
    found = options.get(dimension, [])
    return [g for g in AGE_GROUP_ORDER if g in set(found)] if dimension == "age_group" else found


with st.container(border=True):
    with st.form("cohort_filters", border=False, enter_to_submit=False):
        slots = [*st.columns(3), *st.columns(3)]
        for slot, (key, (_, dim, label)) in zip(slots, FILTERS.items()):
            slot.multiselect(label, _choices(dim), key=key, placeholder=f"All ({label.lower()})",
                             help=ANCHOR_AGE_NOTE if dim == "age_group" else None)
        b1, b2, _ = st.columns([1, 1, 4])
        b1.form_submit_button("Apply", type="primary", width="stretch")
        b2.form_submit_button("Reset", on_click=_reset_filters, width="stretch")

filters = CohortFilters.from_selections(
    **{field: st.session_state.get(key) for key, (field, _, _) in FILTERS.items()}
)
args = (filters.genders, filters.age_groups, filters.race_groups, filters.insurances,
        filters.admission_types, filters.discharge_locations)

try:
    with st.spinner("Querying PostgreSQL…"):
        bundle = cohort_bundle(*args)
        everyone = cohort_bundle((), (), (), (), (), ())
except Exception as exc:  # noqa: BLE001
    stop_with_error(exc)

results, base = bundle["results"], everyone["results"]
kpi_row, pop_row = results["kpis"].data.iloc[0], base["kpis"].data.iloc[0]

st.caption(
    f"**Cohort:** {filters.describe()}  ·  "
    + (f"Counts rounded to the nearest {ROUNDING_BASE}; groups under {SMALL_CELL_THRESHOLD} hidden."
       if filters.is_active
       else f"Headline totals exact; breakdown counts rounded to the nearest {ROUNDING_BASE}.")
)

cohort_check = check_cohort(int(kpi_row["admissions"]), int(pop_row["admissions"]), filters.is_active)
if not cohort_check.allowed:
    st.warning(cohort_check.message, icon=":material/shield_person:")
    st.stop()

mode = theme_mode()
with st.expander("How to read this page"):
    st.markdown(COHORT_NOTE)

# ----------------------------------------------------------------------- KPIs
kpis = present.present_kpis(kpi_row, exact=not filters.is_active)
ref = present.present_kpis(pop_row, exact=True)
cols = st.columns(5)
cols[0].metric("Admissions", kpis.admissions, border=True, help=f"All admissions: {ref.admissions}")
cols[1].metric("Patients", kpis.patients, border=True, help=f"All patients: {ref.patients}")
cols[2].metric("Admissions per patient", kpis.admissions_per_patient, border=True,
               help=f"All admissions: {ref.admissions_per_patient}")
cols[3].metric("Median stay", kpis.median_los, border=True,
               help=f"{kpis.los_iqr}. All admissions: {ref.median_los} ({ref.los_iqr}). "
                    f"Needs at least {STATISTIC_MIN_N} valid stays.")
cols[4].metric("Died in hospital", kpis.died_share, border=True,
               help="Share of admissions with a recorded discharge destination recorded as DIED. "
                    f"All admissions: {ref.died_share}. Not adjusted for age or illness, so not a quality measure.")

# -------------------------------------------------- composition, one card per dimension
composition = results["composition"].data
population = base["composition"].data
dims = list(COHORT_DIMENSIONS)
for left_dim, right_dim in zip(dims[0::2], dims[1::2]):
    left, right = st.columns(2, gap="medium")
    for column, dim in ((left, left_dim), (right, right_dim)):
        df = present.present_composition(composition, population, dim)
        with column:
            chart_card(
                COHORT_DIMENSIONS[dim],
                "Share of admissions in this cohort (blue) and in all admissions (orange).",
                charts.composition_bars(df, mode=mode),
                pd.DataFrame({
                    "Category": df["label"],
                    "Cohort admissions": df["cohort_admissions"].map(fmt.count_cell),
                    "% of cohort": df["cohort_pct"].map(fmt.percent_cell),
                    "% of all admissions": df["all_pct"].map(fmt.percent_cell),
                    "Median stay (days)": df["median_los_days"].map(fmt.days_cell),
                }),
                results["composition"].sql, results["composition"].params, key=f"co_{dim}",
            )

# --------------------------------------------------------------------- length of stay
los = present.present_los_comparison(results["los_histogram"].data, base["los_histogram"].data)
chart_card(
    "Length of stay",
    "Share of valid stays by day (bars = cohort, line = all admissions). 30+ days share the last bin.",
    charts.los_comparison(los, mode=mode),
    pd.DataFrame({
        "Days": los["bin_label"],
        "Cohort admissions": los["cohort_admissions"].map(fmt.count_cell),
        "% of cohort": los["cohort_pct"].map(fmt.percent_cell),
        "% of all admissions": los["all_pct"].map(fmt.percent_cell),
    }),
    results["los_histogram"].sql, results["los_histogram"].params, key="co_los",
)

timings = bundle["timings_ms"]
st.caption(f"PostgreSQL time for this cohort: {max(timings.values()):,.0f} ms "
           "(queries run in parallel; repeat views are cached).")
