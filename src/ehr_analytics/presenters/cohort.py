"""Cohort Explorer presenter: raw aggregates -> privacy-protected comparison views."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import pandas as pd

from ehr_analytics.domain import AGE_GROUP_ORDER, COHORT_DIMENSIONS
from ehr_analytics.presenters import overview as overview_present
from ehr_analytics.privacy import (
    OTHER_LABEL,
    SUPPRESSED_TEXT,
    is_small,
    protect_count_column,
    round_count,
    safe_percent,
    statistic_allowed,
)

__all__ = ["CohortKpis", "present_kpis", "present_composition", "present_los_comparison"]


@dataclass(frozen=True)
class CohortKpis:
    patients: str
    admissions: str
    admissions_per_patient: str
    median_los: str
    los_iqr: str
    died_share: str


def _count(n: float, exact: bool) -> float:
    return float(n) if exact else float(round_count(n))


def _shown(n: float, exact: bool) -> str:
    return SUPPRESSED_TEXT if is_small(n) else f"{_count(n, exact):,.0f}"


def present_kpis(row: Mapping[str, float], *, exact: bool) -> CohortKpis:
    admissions, patients = float(row["admissions"]), float(row["patients"])
    ratio = (_count(admissions, exact) / _count(patients, exact)) if patients and not is_small(patients) \
        and not is_small(admissions) else float("nan")
    recorded, died = float(row["discharge_recorded_n"]), float(row["died_n"])
    if is_small(died) or is_small(recorded) or recorded <= 0:
        died_share = SUPPRESSED_TEXT if is_small(died) else "—"
    else:
        died_share = f"{safe_percent(_count(died, exact), _count(recorded, exact)):.1f}%"
    stats_ok = statistic_allowed(row["los_valid_n"])
    return CohortKpis(
        patients=_shown(patients, exact),
        admissions=_shown(admissions, exact),
        admissions_per_patient="—" if pd.isna(ratio) else f"{ratio:.2f}",
        median_los=f"{row['los_median_days']:.1f} days" if stats_ok else "—",
        los_iqr=f"IQR {row['los_p25_days']:.1f}–{row['los_p75_days']:.1f} days" if stats_ok else "",
        died_share=died_share,
    )


def present_composition(cohort: pd.DataFrame, population: pd.DataFrame, dimension: str) -> pd.DataFrame:
    """Cohort vs everyone for one dimension.

    Returns label, cohort_admissions (rounded, NaN = suppressed), cohort_pct,
    all_pct, median_los_days, is_other. Small cohort cells are merged into one
    "Other (small groups)" row; labels the cohort does not contain show 0.
    """
    if dimension not in COHORT_DIMENSIONS:
        raise ValueError(f"Unknown dimension: {dimension}")
    c_raw = cohort[cohort["dimension"] == dimension].drop(columns="dimension")
    p_raw = population[population["dimension"] == dimension].drop(columns="dimension")
    order = AGE_GROUP_ORDER if dimension == "age_group" else None
    c = overview_present.present_distribution(c_raw, "label", order=order)
    p = overview_present.present_distribution(p_raw, "label", order=order)
    if p.empty:
        return pd.DataFrame(columns=["label", "cohort_admissions", "cohort_pct", "all_pct",
                                     "median_los_days", "is_other"])
    c_by = c[~c["is_other"]].set_index("label")
    p_by = p[~p["is_other"]].set_index("label")
    raw_labels = set(c_raw["label"])
    rows = []
    for label in list(dict.fromkeys([*p_by.index, *c_by.index])):
        if label in c_by.index:
            n, pct, med = c_by.at[label, "admissions"], c_by.at[label, "share_pct"], c_by.at[label, "los_median_days"]
        elif label in raw_labels:                       # present but small: merged into Other
            continue
        else:
            n, pct, med = 0.0, 0.0, float("nan")
        rows.append({"label": label, "cohort_admissions": n, "cohort_pct": pct,
                     "all_pct": p_by.at[label, "share_pct"] if label in p_by.index else float("nan"),
                     "median_los_days": med, "is_other": False})
    other = c[c["is_other"]]
    if not other.empty:
        rows.append({"label": OTHER_LABEL, "cohort_admissions": other.iloc[0]["admissions"],
                     "cohort_pct": other.iloc[0]["share_pct"], "all_pct": float("nan"),
                     "median_los_days": float("nan"), "is_other": True})
    return pd.DataFrame(rows)


def present_los_comparison(cohort: pd.DataFrame, population: pd.DataFrame) -> pd.DataFrame:
    """Share of valid stays per day bin, cohort vs everyone (bins under 11 hidden)."""
    c = overview_present.present_los_histogram(cohort)
    p = overview_present.present_los_histogram(population)
    if c.empty or p.empty:
        return pd.DataFrame(columns=["bin_label", "cohort_pct", "all_pct"])
    c_total, p_total = c["admissions"].sum(), p["admissions"].sum()
    out = pd.DataFrame({"bin_start_day": c["bin_start_day"], "bin_label": c["bin_label"]})
    out["cohort_pct"] = [safe_percent(n, c_total) for n in c["admissions"]]
    out["all_pct"] = [safe_percent(n, p_total) for n in p["admissions"]]
    out["cohort_admissions"] = protect_count_column(c["admissions"])
    return out
