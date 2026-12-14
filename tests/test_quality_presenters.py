"""Data-quality presenter rules: suppression, rounding, exact name counts (no database)."""

import math

import pandas as pd

from ehr_analytics.presenters import quality as present


def raw(rows):
    return pd.DataFrame(rows, columns=["area", "check_key", "label", "unit", "kind", "flagged", "total", "note"])


def test_small_counts_are_suppressed_and_others_rounded():
    out = present.present_checks(raw([
        ("Admissions", "a", "Few", "admissions", "source", 7, 491_699, None),
        ("Admissions", "b", "Some", "admissions", "source", 132, 491_699, "x"),
        ("Admissions", "c", "None", "admissions", "source", 0, 491_699, None),
    ])).set_index("check_key")
    assert math.isnan(out.loc["a", "flagged"]) and out.loc["a", "flagged_text"] == "<11"
    assert math.isnan(out.loc["a", "pct"])
    assert out.loc["b", "flagged"] == 130 and out.loc["b", "flagged_text"] == "130"
    assert out.loc["b", "pct"] == 100 * 130 / 491_699          # percentage from the ROUNDED count
    assert out.loc["c", "flagged_text"] == "0" and not out.loc["c", "found"]
    assert out.loc["a", "found"]                                  # still counts as a finding
    assert out.loc["a", "note"] == ""


def test_name_counts_are_exact():
    out = present.present_checks(raw([("Lab results", "n", "Case names", "names", "etl", 1, 390, None)])).iloc[0]
    assert out["flagged"] == 1 and out["flagged_text"] == "1"


def test_kind_labels_and_empty_input():
    out = present.present_checks(raw([("Patients", "p", "x", "patients", "coverage", 50, 100, None)]))
    assert out.loc[0, "kind_label"].startswith("Not an error")
    assert present.present_checks(raw([])).empty


def test_kpis_and_reconciliation_status():
    tables = pd.DataFrame({"table_name": ["a", "b"], "row_count": [10.0, 20.0]})
    checks = present.present_checks(raw([
        ("A", "x", "x", "results", "source", 100, 1000, None),
        ("A", "y", "y", "results", "source", 0, 1000, None),
    ]))
    good = present.present_reconciliation(pd.DataFrame({
        "summary": ["s"], "table_name": ["a"], "source_rows": [10], "summary_total": [10], "matches": [True]}))
    bad = present.present_reconciliation(pd.DataFrame({
        "summary": ["s"], "table_name": ["a"], "source_rows": [10], "summary_total": [9], "matches": [False]}))
    k = present.present_kpis(tables, checks, good)
    assert (k.tables, k.rows_loaded, k.checks, k.with_findings, k.reconciled) == ("2", "30", "2", "1", "All match")
    assert present.present_kpis(tables, checks, bad).reconciled == "Mismatch"
    assert bad.loc[0, "difference"] == -1 and bad.loc[0, "status"] == "MISMATCH"
    assert present.present_kpis(tables, checks, good.iloc[0:0]).reconciled == "Not available"


def test_lab_parsing_rounds_and_suppresses():
    row = pd.Series({"numeric_results": 26_634_892, "censored_results": 511, "text_results": 7,
                     "missing_results": 577_928, "results": 27_241_338})
    out = present.present_lab_parsing(row).set_index("key")
    assert out.loc["numeric_results", "results"] == 26_634_890
    assert math.isnan(out.loc["text_results", "results"])
    assert out.loc["missing_results", "label"].startswith("Missing")
