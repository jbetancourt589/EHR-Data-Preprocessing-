"""Headless tests of the Transfers & Patient Journeys page on SYNTHETIC data."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

pytestmark = pytest.mark.db

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
CACHED = ("transfer_objects_missing", "transfer_bundle", "overview_filter_options")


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
    return AppTest.from_file(str(DASHBOARD / "views" / "transfers.py"), default_timeout=60)


def test_page_renders_and_hides_tiny_counts(data_module):
    at = page().run()
    assert not at.exception, [e.value for e in at.exception]
    metrics = {m.label: m.value for m in at.metric}
    # The synthetic data has only 4 admissions with transfers, so counts are suppressed.
    assert metrics["Admissions with transfers"] == "<11"
    assert metrics["Care-unit stays"] == "<11"
    assert metrics["Units per admission"] == "1.8"              # an average of 7 stays over 4 admissions
    assert metrics["Admissions with ICU"] == "<11 admissions"


def test_small_cohort_blocked(data_module):
    at = page().run()
    at.multiselect(key="t_admission_types").set_value(["URGENT"])
    at.button[0].click()
    at.run()
    assert not at.exception
    assert any("fewer than 11" in w.value for w in at.warning)
    assert not at.metric


def test_missing_summaries_show_setup_message(data_module, monkeypatch):
    monkeypatch.setattr(data_module.transfer_repo, "missing_analytics_objects",
                        lambda engine: ["analytics.tr_path"])
    data_module.transfer_objects_missing.clear()
    at = page().run()
    assert not at.exception
    assert any("not been built" in i.value for i in at.info)
