"""Cohort Explorer queries on SYNTHETIC data (tests/conftest.py PATIENTS / ADMISSIONS).

Patients: 1 F white Medicare (adm 101, 102) · 2 M Black Private (103, 104)
          3 F Hispanic Medicaid (105, 107) · 4 no gender, race UNKNOWN, no insurance (106)
Valid stays: 101, 102, 103, 106 (4). Recorded discharge: 101, 103, 105, 106 (4); 103 DIED.
"""

import pytest

from ehr_analytics.filters import CohortFilters, build_where
from ehr_analytics.repositories import cohort as repo

pytestmark = pytest.mark.db


def composition(engine, filters=CohortFilters()):
    df = repo.fetch_composition(engine, filters).data
    return {d: dict(zip(g["label"], g["admissions"])) for d, g in df.groupby("dimension")}


def test_filters_use_whitelisted_columns():
    f = CohortFilters.from_selections(genders=["Female"], race_groups=["White", "Asian"], insurances=None)
    assert build_where(f) == ("gender = ANY(:genders) AND race_group = ANY(:race_groups)",
                              {"genders": ["Female"], "race_groups": ["Asian", "White"]})
    assert f.is_active and not CohortFilters().is_active
    with pytest.raises(TypeError):
        CohortFilters.from_selections(color=["red"])


def test_kpis_everyone(test_engine):
    row = repo.fetch_kpis(test_engine, CohortFilters()).data.iloc[0]
    assert (row["admissions"], row["patients"], row["los_valid_n"]) == (7, 4, 4)
    assert (row["discharge_recorded_n"], row["died_n"]) == (4, 1)


def test_composition_dimensions(test_engine):
    c = composition(test_engine)
    assert set(c) == {"gender", "age_group", "race_group", "insurance", "admission_type", "discharge_location"}
    assert c["gender"] == {"Female": 4, "Male": 2, "Not recorded": 1}
    assert c["race_group"] == {"White": 2, "Black": 2, "Hispanic or Latino": 2, "Unknown or declined": 1}
    assert c["insurance"] == {"Medicare": 2, "Private": 2, "Medicaid": 2, "Not recorded": 1}
    for dim in c:                                   # every admission lands in exactly one category per dimension
        assert sum(c[dim].values()) == 7


def test_filters_combine_with_and(test_engine):
    f = CohortFilters(genders=("Female",), admission_types=("EW EMER.",))
    row = repo.fetch_kpis(test_engine, f).data.iloc[0]
    assert row["admissions"] == 2                   # 101 and 107
    assert composition(test_engine, f)["insurance"] == {"Medicare": 1, "Medicaid": 1}
    either = CohortFilters(race_groups=("White", "Black"))
    assert repo.fetch_kpis(test_engine, either).data.iloc[0]["admissions"] == 4


def test_filter_values_are_bind_parameters(test_engine):
    hostile = CohortFilters(genders=("x'; DROP TABLE admissions; --",))
    assert repo.fetch_kpis(test_engine, hostile).data.iloc[0]["admissions"] == 0
    assert repo.fetch_kpis(test_engine, CohortFilters()).data.iloc[0]["admissions"] == 7


def test_los_histogram_and_options(test_engine):
    h = repo.fetch_los_histogram(test_engine, CohortFilters()).data
    assert dict(zip(h["bin_start_day"], h["admissions"])) == {0: 1, 2: 1, 10: 1, 30: 1}   # 0, 2.5, 10, 45 days
    options = repo.fetch_filter_options(test_engine)
    assert options["gender"] == ["Female", "Male", "Not recorded"]
    assert "White" in options["race_group"]
