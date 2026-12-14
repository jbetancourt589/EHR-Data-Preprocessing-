"""Headless tests of the Patient Cohort Explorer page on SYNTHETIC data."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

pytestmark = pytest.mark.db

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
CACHED = ("cohort_filter_options", "cohort_bundle")


@pytest.fixture()
def data_module(test_engine, monkeypatch):
    monkeypatch.syspath_prepend(str(DASHBOARD))
    import components.data as data  # noqa: PLC0415

    monkeypatch.setattr(data, "dashboard_engine", lambda: test_engine)
    for name in CACHED:
        getattr(data, name).clear()
    yield data
    for name in CACHED:
        getattr(data, name).clear()
    sys.modules.pop("components.data", None)


def page() -> AppTest:
    return AppTest.from_file(str(DASHBOARD / "views" / "cohort.py"), default_timeout=60)


def test_page_renders_and_hides_tiny_counts(data_module):
    at = page().run()
    assert not at.exception, [e.value for e in at.exception]
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Admissions"] == "<11"            # 7 admissions: below the display minimum
    assert metrics["Died in hospital"] == "<11"
    assert metrics["Median stay"] == "—"              # only 4 valid stays: below the 30 needed
    assert len(at.multiselect) == 6


def test_small_cohort_blocked(data_module):
    at = page().run()
    at.multiselect(key="c_genders").set_value(["Male"])
    at.button[0].click()
    at.run()
    assert not at.exception
    assert any("fewer than 11" in w.value for w in at.warning)
    assert not at.metric
