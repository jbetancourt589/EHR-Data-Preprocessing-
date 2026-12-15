"""Transfers & Patient Journeys queries.

Every query reads the precomputed summaries in the `analytics` schema
(sql/analytics/006_transfer_summaries.sql), never the 3.1M-row transfers table.
`min_admissions` parameters exist so tests can inspect tiny synthetic data; the
dashboard always uses the default (SMALL_CELL_THRESHOLD = 11).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from ehr_analytics.db import run_query
from ehr_analytics.domain import TRANSFER_ANALYTICS_OBJECTS
from ehr_analytics.filters import TransferFilters, build_where
from ehr_analytics.privacy import SMALL_CELL_THRESHOLD
from ehr_analytics.repositories.overview import QueryResult
from ehr_analytics.sql_loader import build_page_query

PAGE = "transfers"
TOP_UNITS = 15
MATRIX_UNITS = 12
TOP_PATHS = 12


def _run(engine: Engine, query: str, filters: TransferFilters, **extra: Any) -> QueryResult:
    where, params = build_where(filters)
    sql = build_page_query(PAGE, query, where)
    # every query's base CTE binds the unit-ranking parameters
    params = {"min_admissions": SMALL_CELL_THRESHOLD, "top_n": TOP_UNITS, **params, **extra}
    shown = {k: v for k, v in params.items() if f":{k}" in sql}
    return QueryResult(run_query(engine, sql, shown), sql, shown)


def missing_analytics_objects(engine: Engine) -> list[str]:
    """Analytics objects the page needs that do not exist (or are not visible)."""
    with engine.connect() as conn:
        return [
            name
            for name in TRANSFER_ANALYTICS_OBJECTS
            if conn.execute(text("SELECT to_regclass(:name)"), {"name": name}).scalar() is None
        ]


def fetch_kpis(engine: Engine, filters: TransferFilters) -> QueryResult:
    return _run(engine, "kpis", filters)


def fetch_units(engine: Engine, filters: TransferFilters, top_n: int = TOP_UNITS,
                min_admissions: int = SMALL_CELL_THRESHOLD) -> QueryResult:
    return _run(engine, "units", filters, top_n=top_n, min_admissions=min_admissions)


def fetch_unit_durations(engine: Engine, filters: TransferFilters, top_n: int = TOP_UNITS,
                         min_admissions: int = SMALL_CELL_THRESHOLD) -> QueryResult:
    return _run(engine, "unit_durations", filters, top_n=top_n, min_admissions=min_admissions,
                duration_scope=filters.duration_scope)


def fetch_transitions(engine: Engine, filters: TransferFilters, top_n: int = MATRIX_UNITS,
                      min_admissions: int = SMALL_CELL_THRESHOLD) -> QueryResult:
    return _run(engine, "transitions", filters, top_n=top_n, min_admissions=min_admissions)


def fetch_paths(engine: Engine, filters: TransferFilters, path_limit: int = TOP_PATHS) -> QueryResult:
    return _run(engine, "paths", filters, path_limit=path_limit)
