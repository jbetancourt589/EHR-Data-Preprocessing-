"""Preprocessing parsers in src/format.py, on made-up strings (no real data, no files read)."""

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("zstandard")
_spec = importlib.util.spec_from_file_location("ehr_format", Path(__file__).resolve().parents[1] / "src" / "format.py")
fmt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fmt)


def test_nan_result_is_missing_not_text():
    for raw in ("LAB: Glucose = nan [flag=abnormal]", "LAB: Glucose = NaN mg/dL", "LAB: Glucose = nan"):
        _, data = fmt.parse_lab(raw)
        assert data["result_type"] == "missing"
        assert data["value"] is None and data["text_value"] is None
        assert data["lab_name"] == "Glucose"


def test_flag_is_kept_for_missing_results():
    _, data = fmt.parse_lab("LAB: Glucose = nan [flag=abnormal]")
    assert data["flag"] == "abnormal"


def test_real_results_are_unchanged():
    _, num = fmt.parse_lab("LAB: Glucose = 105 mg/dL [flag=abnormal]")
    assert (num["result_type"], num["value"], num["units"]) == ("numeric", 105.0, "mg/dL")
    _, cens = fmt.parse_lab("LAB: Troponin = <0.01 ng/mL")
    assert (cens["operator"], cens["value"]) == ("<", 0.01)
    _, text = fmt.parse_lab("LAB: Urine Color = Yellow")
    assert (text["result_type"], text["text_value"]) == ("text", "Yellow")
    _, word = fmt.parse_lab("LAB: Comment = nanoparticles seen")      # starts with 'nan' but is a real word
    assert word["result_type"] == "text"


def test_unparsable_labs_still_fail():
    assert fmt.parse_lab("LAB: Glucose = ")[1] is None
    assert fmt.parse_lab("not a lab")[1] is None


def test_drug_names_keep_source_casing():
    assert fmt.normalize_drug_name("  :D5NS ") == "D5NS"
    assert fmt.normalize_drug_name("110mcg Fentanyl") == "110mcg Fentanyl"
    category, med = fmt.parse_med("MED ORDER: Insulin (dose=5 units, route=SC)")
    assert category == "MED_ORDER" and med["drug"] == "Insulin"
