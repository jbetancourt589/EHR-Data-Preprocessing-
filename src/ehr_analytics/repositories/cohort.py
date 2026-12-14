"""Patient Cohort Explorer queries (live, read-only, aggregate output only)."""

from __future__ import annotations

from sqlalchemy.engine import Engine

from ehr_analytics.db import run_query
from ehr_analytics.domain import LOS_HISTOGRAM_CAP_DAYS
from ehr_analytics.filters import CohortFilters, build_where
from ehr_analytics.repositories.overview import QueryResult
from ehr_analytics.sql_loader import build_page_query

PAGE = "cohort"


def _run(engine: Engine, query: str, filters: CohortFilters, **extra) -> QueryResult:
    where, params = build_where(filters)
    params = {**params, **extra}
    sql = build_page_query(PAGE, query, where)
    return QueryResult(run_query(engine, sql, params), sql, params)


def fetch_kpis(engine: Engine, filters: CohortFilters) -> QueryResult:
    return _run(engine, "kpis", filters)


def fetch_composition(engine: Engine, filters: CohortFilters) -> QueryResult:
    return _run(engine, "composition", filters)


def fetch_los_histogram(engine: Engine, filters: CohortFilters) -> QueryResult:
    return _run(engine, "los_histogram", filters, los_cap_days=LOS_HISTOGRAM_CAP_DAYS)


def fetch_filter_options(engine: Engine) -> dict[str, list[str]]:
    result = _run(engine, "filter_options", CohortFilters())
    options: dict[str, list[str]] = {}
    for dimension, label in result.data.itertuples(index=False):
        options.setdefault(dimension, []).append(label)
    return options
