"""Data Quality presenter: raw summary rows -> privacy-protected display tables.

Disclosure rules (provisional, see Methods & Privacy)
* Counts of patients, admissions, results, orders or events: 1-10 are hidden
  ("<11"); the rest are rounded to the nearest 5. Percentages use the rounded count.
* Counts of *names* (vocabulary strings, not people or events) are exact.
* Denominators are whole-table totals, shown exactly like every other headline
  total in the dashboard.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ehr_analytics.domain import QUALITY_KINDS
from ehr_analytics.privacy import SUPPRESSED_TEXT, is_small, protect_count_column, round_count, safe_percent

EXACT_UNITS = {"names"}

CHECK_COLUMNS = ["area", "check_key", "label", "unit", "kind", "kind_label", "flagged", "flagged_text",
                 "total", "pct", "found", "note"]


def present_table_counts(raw: pd.DataFrame) -> pd.DataFrame:
    """Row counts per table: exact, because they are whole-table headline totals."""
    out = raw.copy()
    out["row_count"] = out["row_count"].astype("float64")
    return out


def present_checks(raw: pd.DataFrame) -> pd.DataFrame:
    """One protected row per check, with a display text for the affected count."""
    if raw.empty:
        return pd.DataFrame(columns=CHECK_COLUMNS)
    out = raw.copy()
    exact = out["unit"].isin(EXACT_UNITS)
    raw_flagged = out["flagged"].astype("float64")
    out["found"] = raw_flagged > 0
    out["flagged"] = protect_count_column(raw_flagged).where(~exact, raw_flagged)
    out["total"] = out["total"].astype("float64")
    out["flagged_text"] = [
        "0" if f == 0 else f"{int(f):,}" if ex else SUPPRESSED_TEXT if is_small(f) else f"{round_count(f):,}"
        for f, ex in zip(raw_flagged, exact)
    ]
    out["pct"] = [safe_percent(f, t) for f, t in zip(out["flagged"], out["total"])]
    out["kind_label"] = out["kind"].map(QUALITY_KINDS).fillna(out["kind"])
    out["note"] = out["note"].fillna("")
    return out[CHECK_COLUMNS]


@dataclass(frozen=True)
class QualityKpis:
    tables: str
    rows_loaded: str
    checks: str
    with_findings: str
    reconciled: str
    reconciled_help: str


def present_kpis(table_counts: pd.DataFrame, checks: pd.DataFrame, reconciliation: pd.DataFrame) -> QualityKpis:
    ok = bool(len(reconciliation)) and bool(reconciliation["matches"].all())
    return QualityKpis(
        tables=f"{len(table_counts):,}",
        rows_loaded=f"{int(table_counts['row_count'].sum()):,}",
        checks=f"{len(checks):,}",
        with_findings=f"{int(checks['found'].sum()) if not checks.empty else 0:,}",
        reconciled="All match" if ok else ("Mismatch" if len(reconciliation) else "Not available"),
        reconciled_help=(
            "Every precomputed summary adds up to the loaded source tables."
            if ok
            else "A summary no longer matches its source table. Rebuild it (see sql/analytics/refresh_*.sql)."
        ),
    )


def present_reconciliation(raw: pd.DataFrame) -> pd.DataFrame:
    out = raw.copy()
    out["status"] = out["matches"].map({True: "Match", False: "MISMATCH"})
    out["difference"] = (out["summary_total"] - out["source_rows"]).astype("float64")
    return out


LAB_PARSE_CLASSES = (
    ("numeric_results", "Numeric"),
    ("censored_results", "Censored (<, >)"),
    ("text_results", "Text"),
    ("missing_results", "Missing (nan in source)"),
)


def present_lab_parsing(row: pd.Series) -> pd.DataFrame:
    raw = pd.Series([float(row[c] or 0) for c, _ in LAB_PARSE_CLASSES], dtype="float64")
    out = pd.DataFrame({"key": [c for c, _ in LAB_PARSE_CLASSES], "label": [lab for _, lab in LAB_PARSE_CLASSES]})
    out["results"] = protect_count_column(raw).to_numpy()
    total = round_count(float(row["results"] or 0))
    out["share_pct"] = [safe_percent(n, total) for n in out["results"]]
    return out
