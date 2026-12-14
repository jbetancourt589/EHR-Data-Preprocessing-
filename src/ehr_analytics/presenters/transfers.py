"""Transfers & Patient Journeys presenter: summary rows -> privacy-protected views.

Disclosure rules (provisional, see Methods & Privacy)
* Counts under 11 are hidden; the rest are rounded to the nearest 5 and
  percentages use the rounded counts.
* Hours per stay (quartiles) need at least 30 stays.
* Whole-population headline totals are exact; filtered ones are rounded.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import pandas as pd

from ehr_analytics.domain import END_OF_RECORD, OTHER_UNITS, UNITS_PER_ADMISSION_LABELS
from ehr_analytics.privacy import (
    format_count,
    is_small,
    protect_count_column,
    round_count,
    safe_percent,
    statistic_allowed,
)

UNITS_COLUMNS = ("units_1", "units_2", "units_3", "units_4", "units_5_6", "units_7_plus")


def _rounded(n: float | None) -> float:
    if n is None or pd.isna(n) or is_small(n):
        return float("nan")
    return float(round_count(n))


def _pct(part: float, whole: float, exact: bool, digits: int = 1) -> str:
    """Percentage text from protected counts ('—' when undefined or hidden)."""
    if part is None or whole is None or pd.isna(part) or pd.isna(whole) or whole <= 0:
        return "—"
    if is_small(part):
        return "<11 admissions"
    p = 100.0 * (part if exact else round_count(part)) / (whole if exact else round_count(whole))
    return f"{p:.{digits}f}%"


# ------------------------------------------------------------------------- KPIs
@dataclass(frozen=True)
class KpiView:
    admissions_with_stays: str
    stays: str
    units_per_admission: str
    icu_share: str
    ed_share: str
    coverage: str
    exact: bool


def present_kpis(row: Mapping[str, float], *, exact: bool) -> KpiView:
    with_stays = float(row["admissions_with_stays"] or 0)
    stays = float(row["stays"] or 0)
    admissions = float(row["admissions"] or 0)
    avg = (stays / with_stays) if with_stays > 0 else float("nan")
    return KpiView(
        admissions_with_stays=format_count(with_stays, exact=exact),
        stays=format_count(stays, exact=exact),
        units_per_admission="—" if pd.isna(avg) else f"{avg:.1f}",
        icu_share=_pct(float(row["admissions_with_icu"] or 0), with_stays, exact),
        ed_share=_pct(float(row["admissions_starting_in_ed"] or 0), with_stays, exact),
        coverage=_pct(with_stays, admissions, exact),
        exact=exact,
    )


# ------------------------------------------------------------------------ units
def present_units(raw: pd.DataFrame, total_stays: float) -> pd.DataFrame:
    """Busiest units with rounded counts and shares (empty-safe)."""
    columns = ["careunit", "stays", "admissions", "share_pct", "first_pct", "last_pct", "rank"]
    if raw.empty:
        return pd.DataFrame(columns=columns)
    out = raw[["careunit", "rank"]].copy()
    stays = protect_count_column(raw["stays"].astype("float64"))
    out["stays"] = stays.to_numpy()
    out["admissions"] = protect_count_column(raw["admissions"].astype("float64")).to_numpy()
    total = round_count(total_stays)
    out["share_pct"] = [safe_percent(s, total) for s in out["stays"]]
    out["first_pct"] = [
        safe_percent(_rounded(f), s) for f, s in zip(raw["first_unit_stays"], out["stays"])
    ]
    out["last_pct"] = [
        safe_percent(_rounded(f), s) for f, s in zip(raw["last_unit_stays"], out["stays"])
    ]
    return out[columns]


def present_durations(raw: pd.DataFrame) -> pd.DataFrame:
    """Hours per stay by unit; a unit's quartiles are hidden below 30 stays."""
    columns = ["careunit", "n", "p25", "p50", "p75", "n_shown"]
    if raw.empty:
        return pd.DataFrame(columns=columns)
    out = pd.DataFrame({"careunit": raw["careunit"]})
    ok = [statistic_allowed(n) for n in raw["n"]]
    for source, name in (("p25_hours", "p25"), ("p50_hours", "p50"), ("p75_hours", "p75")):
        out[name] = [float(v) if allowed else float("nan") for v, allowed in zip(raw[source], ok)]
    out["n"] = raw["n"].astype("float64").to_numpy()
    out["n_shown"] = protect_count_column(raw["n"].astype("float64")).to_numpy()
    return out[columns]


# ------------------------------------------------------------------- flow matrix
def present_transitions(raw: pd.DataFrame, unit_order: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(percent matrix, long table). Rows = from unit, columns = to unit.

    A cell is hidden when fewer than 11 stays made that move. Percentages use
    rounded counts over the rounded number of departures from the row's unit.
    """
    if raw.empty:
        return pd.DataFrame(), pd.DataFrame(columns=["from_unit", "to_unit", "stays", "pct", "departures"])
    long = raw.copy()
    long["stays"] = protect_count_column(long["transitions"].astype("float64")).to_numpy()
    long["departures"] = [_rounded(d) for d in long["departures"]]
    long["pct"] = [safe_percent(s, d) for s, d in zip(long["stays"], long["departures"])]
    columns = [u for u in unit_order if u in set(long["to_unit"])]
    columns += [c for c in (OTHER_UNITS, END_OF_RECORD) if c in set(long["to_unit"])]
    rows = [u for u in unit_order if u in set(long["from_unit"])]
    matrix = long.pivot(index="from_unit", columns="to_unit", values="pct").reindex(index=rows, columns=columns)
    return matrix, long[["from_unit", "to_unit", "stays", "pct", "departures"]]


# ------------------------------------------------------------------------ paths
def present_paths(raw: pd.DataFrame, admissions_with_stays: float) -> pd.DataFrame:
    columns = ["label", "admissions", "share_pct", "truncated", "rank"]
    if raw.empty:
        return pd.DataFrame(columns=columns)
    out = pd.DataFrame({
        "label": [p.replace(" > ", " → ") + (" → …" if t else "") for p, t in zip(raw["path"], raw["truncated"])],
        "truncated": raw["truncated"].astype(bool).to_numpy(),
        "rank": raw["rank"].to_numpy(),
    })
    out["admissions"] = protect_count_column(raw["admissions"].astype("float64")).to_numpy()
    total = round_count(admissions_with_stays)
    out["share_pct"] = [safe_percent(n, total) for n in out["admissions"]]
    return out[columns]


# ------------------------------------------------------------ units per admission
def present_units_per_admission(row: Mapping[str, float]) -> pd.DataFrame:
    raw = pd.Series([float(row[c] or 0) for c in UNITS_COLUMNS], dtype="float64")
    out = pd.DataFrame({"label": list(UNITS_PER_ADMISSION_LABELS)})
    out["results"] = protect_count_column(raw).to_numpy()      # column name matches the shared bar chart
    total = round_count(float(row["admissions_with_stays"] or 0))
    out["share_pct"] = [safe_percent(n, total) for n in out["results"]]
    return out
