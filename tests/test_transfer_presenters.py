"""Transfers presenter + chart rules: suppression, rounding, honest labels (no database)."""

import math

import pandas as pd
import plotly.graph_objects as go

from ehr_analytics.charts import transfers as charts
from ehr_analytics.filters import TransferFilters, build_where
from ehr_analytics.presenters import transfers as present


def kpi_row(**overrides):
    base = dict(admissions=491_699, admissions_with_stays=491_567, stays=1_312_703,
                units_1=100_000, units_2=150_000, units_3=100_000, units_4=60_000, units_5_6=60_000,
                units_7_plus=21_567, admissions_with_icu=100_000, admissions_starting_in_ed=340_000)
    base.update(overrides)
    return base


def test_filters():
    f = TransferFilters.from_selections(["URGENT", "ELECTIVE", "URGENT"])
    assert f.admission_types == ("ELECTIVE", "URGENT") and f.is_active
    assert build_where(f) == ("admission_type = ANY(:admission_types)", {"admission_types": ["ELECTIVE", "URGENT"]})
    assert TransferFilters().duration_scope == "*"
    assert TransferFilters(("URGENT",)).duration_scope == "URGENT"
    assert not TransferFilters().is_active


def test_kpis_exact_and_rounded():
    exact = present.present_kpis(kpi_row(), exact=True)
    assert exact.admissions_with_stays == "491,567" and exact.stays == "1,312,703"
    assert exact.units_per_admission == "2.7"
    rounded = present.present_kpis(kpi_row(), exact=False)
    assert rounded.admissions_with_stays == "491,565"


def test_kpis_hide_small_shares_and_survive_empty():
    small = present.present_kpis(kpi_row(admissions_with_icu=7), exact=False)
    assert small.icu_share == "<11 admissions"
    empty = present.present_kpis(kpi_row(admissions=0, admissions_with_stays=0, stays=0,
                                         admissions_with_icu=0, admissions_starting_in_ed=0), exact=True)
    assert empty.units_per_admission == "—" and empty.icu_share == "—" and empty.coverage == "—"


def test_units_round_and_suppress():
    raw = pd.DataFrame({"careunit": ["A", "B"], "stays": [1_000, 8], "admissions": [400, 8],
                        "first_unit_stays": [500, 3], "last_unit_stays": [100, 2], "rank": [1, 2]})
    out = present.present_units(raw, total_stays=2_000).set_index("careunit")
    assert out.loc["A", "stays"] == 1_000 and out.loc["A", "share_pct"] == 50.0
    assert out.loc["A", "first_pct"] == 50.0
    assert math.isnan(out.loc["B", "stays"]) and math.isnan(out.loc["B", "first_pct"])
    assert present.present_units(raw.iloc[0:0], 0).empty


def test_durations_need_thirty_stays():
    raw = pd.DataFrame({"careunit": ["A", "B"], "n": [600, 29], "p25_hours": [1.0, 1.0],
                        "p50_hours": [2.0, 2.0], "p75_hours": [3.0, 3.0]})
    out = present.present_durations(raw).set_index("careunit")
    assert out.loc["A", "p50"] == 2.0
    assert math.isnan(out.loc["B", "p50"])
    assert present.present_durations(raw.iloc[0:0]).empty


def test_transition_matrix_hides_small_cells_and_orders_columns():
    raw = pd.DataFrame({
        "from_unit": ["ED", "ED", "ED", "ED"],
        "to_unit": ["Other units", "Medicine", "End of record", "ICU"],
        "transitions": [20, 700, 5, 270], "departures": [995, 995, 995, 995]})
    matrix, long = present.present_transitions(raw, ["ED", "Medicine", "ICU"])
    assert list(matrix.columns) == ["Medicine", "ICU", "Other units", "End of record"]
    assert matrix.loc["ED", "Medicine"] == 100 * 700 / 995
    assert math.isnan(matrix.loc["ED", "End of record"])              # 5 stays: hidden
    assert present.present_transitions(raw.iloc[0:0], [])[0].empty


def test_paths_labels_and_protection():
    raw = pd.DataFrame({"path": ["Emergency Department > Medicine", "Medicine"], "truncated": [True, False],
                        "admissions": [1_003, 12], "rank": [1, 2]})
    out = present.present_paths(raw, admissions_with_stays=10_000)
    assert out.loc[0, "label"] == "Emergency Department → Medicine → …"
    assert out.loc[0, "admissions"] == 1_005
    assert out.loc[1, "label"] == "Medicine" and out.loc[1, "admissions"] == 10
    assert present.present_paths(raw.iloc[0:0], 0).empty


def test_units_per_admission_bands():
    out = present.present_units_per_admission(kpi_row(units_1=7))
    assert list(out["label"]) == ["1", "2", "3", "4", "5–6", "7+"]
    assert math.isnan(out.loc[0, "results"]) and out.loc[1, "results"] == 150_000


def test_charts_render_in_both_modes():
    durations = present.present_durations(pd.DataFrame({
        "careunit": ["A", "B"], "n": [600, 700], "p25_hours": [1.0, 2.0], "p50_hours": [2.0, 4.0], "p75_hours": [3.0, 8.0]}))
    matrix = pd.DataFrame([[50.0, float("nan")]], index=["A"], columns=["B", "End of record"])
    for mode in ("light", "dark"):
        assert isinstance(charts.duration_ranges(durations, mode=mode), go.Figure)
        assert isinstance(charts.flow_heatmap(matrix, mode=mode), go.Figure)
    assert isinstance(charts.duration_ranges(durations.iloc[0:0]), go.Figure)
    assert isinstance(charts.flow_heatmap(pd.DataFrame()), go.Figure)
