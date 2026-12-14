"""Cohort presenter + chart rules (no database)."""

import math

import pandas as pd
import plotly.graph_objects as go

from ehr_analytics.charts import cohort as charts
from ehr_analytics.presenters import cohort as present


def frame(rows):
    return pd.DataFrame(rows, columns=["dimension", "label", "admissions", "los_valid_n", "los_median_days"])


def kpi_row(**kw):
    base = dict(admissions=1_000, patients=400, los_valid_n=900, los_mean_days=4.0, los_p25_days=1.0,
                los_median_days=2.5, los_p75_days=5.0, discharge_recorded_n=800, died_n=40)
    base.update(kw)
    return base


def test_kpis_exact_and_rounded():
    exact = present.present_kpis(kpi_row(admissions=1_003), exact=True)
    assert exact.admissions == "1,003" and exact.admissions_per_patient == "2.51"
    assert exact.median_los == "2.5 days" and exact.died_share == "5.0%"
    assert present.present_kpis(kpi_row(admissions=1_003), exact=False).admissions == "1,005"


def test_kpis_hide_small_numbers_and_statistics():
    small = present.present_kpis(kpi_row(died_n=7, los_valid_n=20, admissions=8, patients=8), exact=False)
    assert small.died_share == "<11" and small.median_los == "—" and small.admissions == "<11"
    assert small.admissions_per_patient == "—"


def test_composition_merges_small_cells_and_fills_missing_labels():
    cohort = frame([("race_group", "White", 1_000, 900, 3.0), ("race_group", "Asian", 4, 4, 1.0),
                    ("race_group", "Other", 6, 6, 2.0)])
    everyone = frame([("race_group", "White", 6_000, 5_000, 3.0), ("race_group", "Asian", 600, 500, 2.0),
                      ("race_group", "Other", 400, 300, 2.0), ("race_group", "Black", 1_000, 900, 2.0)])
    out = present.present_composition(cohort, everyone, "race_group").set_index("label")
    assert "Asian" not in out.index                      # small cells never appear by name
    assert out.loc["Other (small groups)", "cohort_admissions"] == 10 or math.isnan(
        out.loc["Other (small groups)", "cohort_admissions"])
    assert out.loc["Black", "cohort_admissions"] == 0    # absent from the cohort entirely
    assert out.loc["White", "cohort_admissions"] == 1_000
    assert round(out.loc["White", "all_pct"], 1) == 75.0
    assert math.isnan(out.loc["White", "median_los_days"]) is False


def test_composition_orders_age_groups_and_rejects_unknown_dimension():
    both = frame([("age_group", "70–79", 500, 500, 4.0), ("age_group", "<18", 400, 400, 2.0)])
    out = present.present_composition(both, both, "age_group")
    assert list(out["label"]) == ["<18", "70–79"]
    try:
        present.present_composition(both, both, "ssn")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown dimension accepted")


def test_los_comparison_hides_small_bins():
    cohort = pd.DataFrame({"bin_start_day": [0, 1], "admissions": [500, 8]})
    everyone = pd.DataFrame({"bin_start_day": [0, 1], "admissions": [5_000, 3_000]})
    out = present.present_los_comparison(cohort, everyone)
    assert out.loc[0, "cohort_pct"] == 100.0             # bin 1 (8 stays) is hidden, not counted
    assert math.isnan(out.loc[1, "cohort_pct"]) and math.isnan(out.loc[1, "cohort_admissions"])
    assert present.present_los_comparison(cohort.iloc[0:0], everyone).empty


def test_charts_render():
    df = pd.DataFrame({"label": ["A", "B"], "cohort_admissions": [100.0, 50.0], "cohort_pct": [66.7, 33.3],
                       "all_pct": [50.0, 50.0], "median_los_days": [1.0, 2.0], "is_other": [False, False]})
    los = pd.DataFrame({"bin_label": ["0–1", "1–2"], "cohort_pct": [60.0, 40.0], "all_pct": [50.0, 50.0]})
    for mode in ("light", "dark"):
        assert isinstance(charts.composition_bars(df, mode=mode), go.Figure)
        assert isinstance(charts.los_comparison(los, mode=mode), go.Figure)
    assert isinstance(charts.composition_bars(df.iloc[0:0]), go.Figure)
    assert isinstance(charts.los_comparison(los.iloc[0:0]), go.Figure)
