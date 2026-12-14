"""Data Quality & ETL queries.

All of them read small precomputed summaries in the `analytics` schema
(sql/analytics/005_data_quality.sql and the lab summaries). Nothing here scans a
large source table, and nothing is filtered, so there are no bind parameters.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Engine

from ehr_analytics.db import run_query
from ehr_analytics.domain import QUALITY_ANALYTICS_OBJECTS
from ehr_analytics.repositories.overview import QueryResult
from ehr_analytics.sql_loader import read_sql


def _run(engine: Engine, query: str) -> QueryResult:
    sql = read_sql(f"quality/{query}")
    return QueryResult(run_query(engine, sql, {}), sql, {})


def missing_analytics_objects(engine: Engine) -> list[str]:
    """Analytics objects the page needs that do not exist (or are not visible)."""
    with engine.connect() as conn:
        return [
            name
            for name in QUALITY_ANALYTICS_OBJECTS
            if conn.execute(text("SELECT to_regclass(:name)"), {"name": name}).scalar() is None
        ]


def fetch_table_counts(engine: Engine) -> QueryResult:
    return _run(engine, "table_counts")


def fetch_checks(engine: Engine) -> QueryResult:
    return _run(engine, "checks")


def fetch_reconciliation(engine: Engine) -> QueryResult:
    return _run(engine, "reconciliation")


def fetch_lab_parsing(engine: Engine) -> QueryResult:
    return _run(engine, "lab_parsing")
