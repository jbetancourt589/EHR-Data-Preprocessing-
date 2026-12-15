"""Transfer summaries + queries on SYNTHETIC data (tests/conftest.py TRANSFERS).

Hand-computed expectations (UNKNOWN rows are end-of-record markers, not units)
  101 (EW EMER)  ED 6 h -> Medicine 24 h -> MICU 24 h            then end of record
  103 (EW EMER)  ED 12 h -> Medicine 228 h                       then end of record
  106 (EW EMER)  Medicine 48 h                                   then end of record
  102 (URGENT)   ED 0 h (zero-length stay is valid)              then end of record
  105, 104, 107 have no transfers.
  Stays: ED 3 (2 EW EMER + 1 URGENT), Medicine 3, MICU 1 = 7 stays on 4 admissions.
  Hours: ED 0, 6, 12 (median 6, p25 3, p75 9); Medicine 24, 48, 228 (median 48,
  p25 36, p75 138); EW EMER ED 6, 12 (median 9).
  Moves (EW EMER): ED->Medicine 2, Medicine->MICU 1, MICU->End 1, Medicine->End 2;
  (URGENT): ED->End 1.
"""

import re

import pytest
from sqlalchemy import text

from ehr_analytics.filters import TransferFilters
from ehr_analytics.repositories import transfers as repo
from ehr_analytics.sql_loader import QUERY_DIR

pytestmark = pytest.mark.db

ALL = TransferFilters()
ED, MED, MICU = "Emergency Department", "Medicine", "Medical Intensive Care Unit (MICU)"


def test_analytics_objects_exist(test_engine):
    assert repo.missing_analytics_objects(test_engine) == []


def test_kpis(test_engine):
    row = repo.fetch_kpis(test_engine, ALL).data.iloc[0]
    assert row["admissions"] == 7
    assert row["admissions_with_stays"] == 4
    assert row["stays"] == 7                                   # the UNKNOWN end markers are not stays
    assert (row["units_1"], row["units_2"], row["units_3"]) == (2, 1, 1)
    assert (row["units_4"], row["units_5_6"], row["units_7_plus"]) == (0, 0, 0)
    assert row["admissions_with_icu"] == 1                     # 101 passed through the MICU
    assert row["admissions_starting_in_ed"] == 3               # 101, 103, 102


def test_admission_type_filter(test_engine):
    urgent = repo.fetch_kpis(test_engine, TransferFilters(admission_types=("URGENT",))).data.iloc[0]
    assert (urgent["admissions"], urgent["admissions_with_stays"], urgent["stays"]) == (1, 1, 1)
    assert urgent["admissions_with_icu"] == 0 and urgent["admissions_starting_in_ed"] == 1


def test_units_never_list_the_end_marker(test_engine):
    units = repo.fetch_units(test_engine, ALL, min_admissions=1).data.set_index("careunit")
    assert "UNKNOWN" not in units.index
    assert units.loc[ED, ["stays", "admissions", "first_unit_stays", "last_unit_stays"]].tolist() == [3, 3, 3, 1]
    assert units.loc[MED, ["stays", "admissions", "first_unit_stays", "last_unit_stays"]].tolist() == [3, 3, 1, 2]
    assert units.loc[MICU, ["stays", "admissions", "last_unit_stays"]].tolist() == [1, 1, 1]
    assert list(units["rank"]) == [1, 2, 3] or units["rank"].is_monotonic_increasing


def test_units_respect_the_privacy_minimum(test_engine):
    assert repo.fetch_units(test_engine, ALL).data.empty          # default: at least 11 admissions per unit


def test_durations_all_types_and_one_type(test_engine):
    d = repo.fetch_unit_durations(test_engine, ALL, min_admissions=1).data.set_index("careunit")
    assert d.loc[ED, ["n", "p25_hours", "p50_hours", "p75_hours"]].tolist() == [3, 3.0, 6.0, 9.0]
    assert d.loc[MED, ["n", "p25_hours", "p50_hours", "p75_hours"]].tolist() == [3, 36.0, 48.0, 138.0]
    one = repo.fetch_unit_durations(test_engine, TransferFilters(admission_types=("EW EMER.",)), min_admissions=1)
    assert one.params["duration_scope"] == "EW EMER."
    assert one.data.set_index("careunit").loc[ED, "p50_hours"] == 9.0
    two = TransferFilters.from_selections(["EW EMER.", "URGENT"])
    assert two.duration_scope == "*"                                # quartiles are not additive


def test_transitions(test_engine):
    t = repo.fetch_transitions(test_engine, ALL, min_admissions=1).data
    moves = {(r.from_unit, r.to_unit): r.transitions for r in t.itertuples()}
    assert moves == {(ED, MED): 2, (ED, "End of record"): 1, (MED, MICU): 1, (MED, "End of record"): 2,
                     (MICU, "End of record"): 1}
    assert t.groupby("from_unit")["departures"].first().to_dict() == {ED: 3, MED: 3, MICU: 1}


def test_transitions_merge_units_outside_the_matrix(test_engine):
    t = repo.fetch_transitions(test_engine, ALL, top_n=1, min_admissions=1).data   # busiest unit only
    assert set(t["from_unit"]) == {ED}
    assert set(t["to_unit"]) == {"Other units", "End of record"}


def test_rare_journeys_are_not_stored(test_engine):
    with test_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM analytics.tr_path")).scalar() == 0
    assert repo.fetch_paths(test_engine, ALL).data.empty


def test_path_logic_with_a_threshold_of_one(test_engine):
    """The stored view needs 11 admissions per route; rerun its SELECT with a threshold of 1."""
    ddl = (QUERY_DIR.parent / "analytics" / "006_transfer_summaries.sql").read_text(encoding="utf-8")
    body = re.search(r"CREATE MATERIALIZED VIEW IF NOT EXISTS analytics\.tr_path AS\n(.*?);", ddl, re.S).group(1)
    assert "HAVING COUNT(*) >= 11" in body
    with test_engine.connect() as conn:
        rows = conn.exec_driver_sql(body.replace(">= 11", ">= 1")).all()
    got = {(r[0], r[1], r[2]): r[3] for r in rows}
    assert got == {
        ("EW EMER.", f"{ED} > {MED} > {MICU}", False): 1,
        ("EW EMER.", f"{ED} > {MED}", False): 1,
        ("EW EMER.", MED, False): 1,
        ("URGENT", ED, False): 1,
    }


def test_profile_covers_every_admission(test_engine):
    with test_engine.connect() as conn:
        rows = conn.execute(text("SELECT admission_type, admissions, admissions_with_stays, stays "
                                 "FROM analytics.tr_admission_profile")).all()
    assert {r[0]: (r[1], r[2], r[3]) for r in rows} == {
        "EW EMER.": (4, 3, 6), "URGENT": (1, 1, 1), "ELECTIVE": (1, 0, 0), "Not recorded": (1, 0, 0)}


def test_summaries_hold_no_identifiers(test_engine):
    with test_engine.connect() as conn:
        cols = {r[0] for r in conn.execute(text(
            "SELECT attname FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
            "WHERE c.relnamespace = 'analytics'::regnamespace AND c.relname LIKE 'tr\\_%' "
            "AND c.relkind = 'm' AND a.attnum > 0 AND NOT a.attisdropped"))}
    assert not cols & {"hadm_id", "subject_id", "event_time", "t_in", "t_next", "transfer_id", "hours"}
