"""EHR Clinical Analytics — Streamlit entry point.

Run from the project root:
    streamlit run dashboard/app.py

The app binds to localhost only (.streamlit/config.toml) and connects to
PostgreSQL as the read-only `ehr_dashboard` role.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Make src/ importable so `pip install -e .` is optional.
_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

st.set_page_config(
    page_title="EHR Clinical Analytics",
    page_icon=":material/monitoring:",
    layout="wide",
    initial_sidebar_state="expanded",
)

from components.ui import inject_base_css  # noqa: E402  (must follow set_page_config)

inject_base_css()

pages = {
    "Analytics": [
        st.Page(
            "views/overview.py",
            title="Hospital Overview",
            icon=":material/local_hospital:",
            default=True,
        ),
        st.Page(
            "views/medications.py",
            title="Medication Analytics",
            icon=":material/medication:",
        ),
        st.Page(
            "views/labs.py",
            title="Lab Results Analytics",
            icon=":material/biotech:",
        ),
        st.Page(
            "views/transfers.py",
            title="Transfers & Journeys",
            icon=":material/route:",
        ),
        st.Page(
            "views/cohort.py",
            title="Cohort Explorer",
            icon=":material/groups:",
        ),
        st.Page(
            "views/quality.py",
            title="Data Quality & ETL",
            icon=":material/fact_check:",
        ),
    ],
    "Reference": [
        st.Page("views/methods.py", title="Methods & Privacy", icon=":material/policy:"),
    ],
}

navigation = st.navigation(pages, position="sidebar")

with st.sidebar:
    st.markdown("### EHR Clinical Analytics")
    st.caption(
        "MIMIC-derived admissions · PostgreSQL 18 · local only, read-only connection"
    )

navigation.run()
