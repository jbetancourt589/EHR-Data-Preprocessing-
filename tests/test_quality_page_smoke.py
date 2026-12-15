"""Headless tests of the Data Quality & ETL page on SYNTHETIC data."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

pytestmark = pytest.mark.db

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
CACHED = ("quality_objects_missing", "quality_bundle")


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
    return AppTest.from_file(str(DASHBOARD / "views" / "quality.py"), default_timeout=60)


def test_page_renders_kpis(data_module):
    at = page().run()
    assert not at.exception, [e.value for e in at.exception]
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Source tables"] == "7"
    assert metrics["Rows loaded"] == "1,264"            # 4 patients + 7 admissions + 1,209 labs + 26 medication events + 18 transfers
    assert metrics["Summaries vs source"] == "All match"
    assert int(metrics["Checks run"]) >= 25


def test_filters_work(data_module):
    at = page().run()
    at.multiselect(key="dq_areas").set_value(["Patients"]).run()
    assert not at.exception, [e.value for e in at.exception]
    at.toggle(key="dq_only_found").set_value(False).run()
    assert not at.exception
    at.multiselect(key="dq_kinds").set_value(["etl"]).run()
    assert not at.exception


def test_missing_summaries_show_setup_message(data_module, monkeypatch):
    monkeypatch.setattr(data_module.quality_repo, "missing_analytics_objects", lambda engine: ["analytics.dq_checks"])
    data_module.quality_objects_missing.clear()
    at = page().run()
    assert not at.exception
    assert any("not been built" in i.value for i in at.info)
