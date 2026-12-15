"""Data-quality summaries + queries on SYNTHETIC data (tests/conftest.py).

Hand-computed expectations
  patients     4 total; subject 4 has no age and no gender
  admissions   7 total; 104 has no times/type, 107 no discharge, 105 discharges
               before it was admitted -> missing admit 1, missing discharge 2,
               negative LOS 1, no type 1, no labs 1 (104), no meds 1 (106);
               the synthetic data has 18 transfer rows on 4 admissions (3 have none), and no notes or microbiology
  labs         1,209 total; 1,207 flagged 'abnormal', 1 'normal', 1 blank
               (Potassium); 1 "nan" text; 1 numeric result without a unit
               (Lactate); 1 before admission (Potassium); 4 after discharge
               (3 on hadm 102 and Potassium); 'glucose' differs only by case
               from 'Glucose' (1 of 6 names)
  medications  one blank drug name; one placeholder ('Bag')
"""

import pytest

from ehr_analytics.repositories import quality as repo

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def checks(test_engine):
    data = repo.fetch_checks(test_engine).data
    return data.set_index("check_key")


def test_analytics_objects_exist(test_engine):
    assert repo.missing_analytics_objects(test_engine) == []


def test_table_counts(test_engine):
    counts = repo.fetch_table_counts(test_engine).data.set_index("table_name")["row_count"]
    assert list(counts.index) == ["patients", "admissions", "lab_results", "medications",
                                  "transfers", "clinical_notes", "microbiology"]
    assert counts["patients"] == 4 and counts["admissions"] == 7
    assert counts["lab_results"] == 1209
    assert counts["transfers"] == 18 and counts["microbiology"] == 0


@pytest.mark.parametrize("key, flagged, total", [
    ("patient_no_age", 1, 4),
    ("patient_no_gender", 1, 4),
    ("adm_no_admit", 1, 7),
    ("adm_no_discharge", 2, 7),
    ("adm_negative_los", 1, 7),
    ("adm_no_type", 1, 7),
    ("adm_over_year", 0, 7),
    ("adm_no_labs", 1, 7),
    ("adm_no_meds", 1, 7),
    ("adm_no_transfers", 3, 7),
    ("adm_no_notes", 7, 7),
    ("adm_no_micro", 7, 7),
    ("lab_all_abnormal", 1207, 1209),
    ("lab_flag_blank", 1, 1209),
    ("lab_nan_text", 1, 1209),
    ("lab_numeric_no_unit", 1, 1209),
    ("lab_before_admission", 1, 1209),
    ("lab_after_discharge", 4, 1209),
    ("lab_no_time", 0, 1209),
    ("lab_name_case", 1, 6),
    ("med_no_drug", 1, None),
    ("med_placeholder", 1, None),
    ("med_title_case", 0, None),
    ("tr_no_direction", 0, 18),
    ("note_empty", 0, 0),
])
def test_check_counts(checks, key, flagged, total):
    row = checks.loc[key]
    assert row["flagged"] == flagged, key
    if total is not None:
        assert row["total"] == total, key


def test_every_check_has_a_known_kind_and_unit(checks):
    assert set(checks["kind"]) <= {"source", "etl", "coverage", "info"}
    assert set(checks["unit"]) <= {"patients", "admissions", "results", "orders", "events", "names"}
    assert checks.index.is_unique


def test_flagged_never_exceeds_total(checks):
    assert (checks["flagged"] <= checks["total"]).all()


def test_reconciliation_matches(test_engine):
    recon = repo.fetch_reconciliation(test_engine).data
    assert len(recon) == 3
    assert recon["matches"].all()
    assert set(recon["table_name"]) == {"lab_results", "admissions"}


def test_lab_parsing_adds_up(test_engine):
    row = repo.fetch_lab_parsing(test_engine).data.iloc[0]
    assert (row["numeric_results"], row["censored_results"], row["text_results"], row["missing_results"]) == (1206, 1, 1, 1)
    assert row["results"] == 1209


def test_summaries_hold_no_identifiers(test_engine):
    from sqlalchemy import text

    with test_engine.connect() as conn:
        cols = {r[0] for r in conn.execute(text(
            "SELECT attname FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
            "WHERE c.relnamespace = 'analytics'::regnamespace AND c.relname IN ('dq_checks', 'dq_table_counts') "
            "AND a.attnum > 0 AND NOT a.attisdropped"))}
    assert not cols & {"hadm_id", "subject_id", "event_time", "note_text", "value"}
