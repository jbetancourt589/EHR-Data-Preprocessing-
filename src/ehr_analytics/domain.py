"""Shared domain constants.

These mirror the labels produced by sql/queries/overview/_base.sql. If a label
changes there it must change here too; tests check that the two agree.
"""

NOT_RECORDED = "Not recorded"

# Display order for anchor-age bands (alphabetical order would be wrong).
AGE_GROUP_ORDER: tuple[str, ...] = (
    "<18",
    "18–29",
    "30–39",
    "40–49",
    "50–59",
    "60–69",
    "70–79",
    "80–89",
    "90+ (capped)",
    NOT_RECORDED,
)

# Length-of-stay validity categories (see _base.sql).
LOS_VALID = "valid"
LOS_MISSING = "missing_timestamp"
LOS_NEGATIVE = "negative_duration"

# Stays at or beyond this many days share one histogram overflow bin.
LOS_HISTOGRAM_CAP_DAYS = 30

# --------------------------------------------------------------------- medications
# Orders-per-admission bands, matching the CASE in
# sql/analytics/002_medication_summaries.sql (med_admission_profile).
ORDERS_BUCKET_LABELS: dict[int, str] = {
    0: "0",
    1: "1–9",
    2: "10–24",
    3: "25–49",
    4: "50–99",
    5: "100–199",
    6: "200+",
}

# Mirrors analytics.medication_placeholders (tests check they agree).
MEDICATION_PLACEHOLDERS: tuple[str, ...] = (
    "Bag",
    "Vial",
    "Syringe",
    "Click Change <--- To Choose A Base Solution",
    "Click Change To Choose A Base Solution",
)

# Analytics objects the Medication page needs (built by sql/analytics/*.sql).
MEDICATION_ANALYTICS_OBJECTS: tuple[str, ...] = (
    "analytics.med_drug_cell",
    "analytics.med_admission_profile",
    "analytics.med_route_summary",
    "analytics.med_pair_summary",
    "analytics.medication_names",
    "analytics.med_pair_metrics",
)

MEDICATION_ORDER_NOTE = (
    "A **medication order** (MED_ORDER) is a prescription entered for the patient. "
    "It is **not** proof the drug was given — administrations are not in this "
    "dataset. A **stop event** (MED_STOP) records that an order was discontinued. "
    "Most orders have a matching stop in the same admission; an order without one "
    "was usually still active at discharge."
)

ANCHOR_AGE_NOTE = (
    "Anchor age is MIMIC's de-identified `anchor_age`: the patient's age in their "
    "anchor year, not necessarily their exact age at a given admission. Ages above "
    "89 are capped (recorded as 91)."
)

# --------------------------------------------------------------------------- labs
# Analytics objects the Lab page needs (built by sql/analytics/004_lab_summaries.sql).
LAB_ANALYTICS_OBJECTS: tuple[str, ...] = (
    "analytics.lab_cell",
    "analytics.lab_admission_profile",
    "analytics.lab_day_counts",
    "analytics.lab_value_trend",
    "analytics.lab_value_bounds",
    "analytics.lab_value_histogram",
    "analytics.lab_tests",
)

LAB_HISTOGRAM_BINS = 30           # equal-width bins between p1 and p99 (+ 2 overflow bins)
LAB_HISTOGRAM_MIN_RESULTS = 1000  # matches HAVING COUNT(*) >= 1000 in lab_value_bounds
LAB_DAY_MIN, LAB_DAY_MAX = -1, 30  # -1 = before admission, 30 = day 30 or later

LAB_FLAG_NOTE = (
    "The `flag` column is used exactly as recorded. Only explicit values are "
    "classified ('abnormal', 'normal'); a blank flag means the result was not "
    "flagged, which is **not** the same as normal. No reference ranges are "
    "inferred: `ref_range` and `derived_flag` are empty in this dataset."
)

LAB_QUIRKS_NOTE = (
    "**Known data quirks (found in the source file, not created by the dashboard):** "
    "(1) Every lab is flagged 'abnormal', so no abnormal rate can be computed. "
    "(2) About 578,000 results (≈2% of all labs) have no value: the source wrote the text 'nan'. "
    "Preprocessing now stores them as result type 'missing'; they are counted separately as "
    "**missing results** and are never treated as text findings. "
    "(3) Lab names that differ only by capitalisation (e.g. 'Mesothelial cells' vs "
    "'Mesothelial Cells') are merged into the most frequent spelling. "
    "(4) Drug names keep the casing of the source file (an earlier preprocessing version "
    "title-cased them, producing names such as 'D5Ns'; this was fixed and the data reloaded)."
)

LAB_DATE_NOTE = (
    "MIMIC shifts every patient's dates by a random offset for de-identification, "
    "so years (2105–2214) are not real calendar years. **Day of stay** is "
    "unaffected by the shift and is the meaningful time axis."
)

# ------------------------------------------------------------------ data quality
# Analytics objects the Data Quality page needs (sql/analytics/005_data_quality.sql).
QUALITY_ANALYTICS_OBJECTS: tuple[str, ...] = (
    "analytics.dq_table_counts",
    "analytics.dq_checks",
    # the reconciliation and lab-parsing cards also read the lab summaries
    "analytics.lab_cell",
    "analytics.lab_day_counts",
    "analytics.lab_admission_profile",
)

# Where a data problem comes from (the `kind` column of analytics.dq_checks).
QUALITY_KINDS = {
    "source": "In the source file",
    "etl": "From preprocessing",
    "coverage": "Not an error (no related records)",
    "info": "Worth knowing",
}

# Preprocessing issues found by auditing src/format.py and the loaded tables:
# (issue, what happens, suggested fix). The first two were FIXED in src/format.py and the data reloaded.
PREPROCESSING_ISSUES = (
    ("Missing values written as text (fixed)",
     "The source writes some missing lab values as the literal text 'nan'. They used to be kept as text results.",
     "Fixed: format.py now stores them as result type 'missing', and the database was reloaded."),
    ("Drug names altered by title-casing (fixed)",
     "normalize_drug_name used str.title(), producing 'D5Ns' for D5NS and '110Mcg' for 110mcg.",
     "Fixed: source casing is kept, and the database was reloaded."),
    ("Lab names differing only by case",
     "Names are compared exactly, so 'Mesothelial cells' and 'Mesothelial Cells' are separate tests.",
     "Compare lab names case-insensitively. The summaries already merge them."),
    ("Exact-duplicate events are dropped",
     "Events with the same time, type and text are removed: 3,865,177 events in the last full run, almost all medication events (about 10% of them) and some microbiology rows; labs and transfers are barely affected. A genuine repeat in the same minute would be lost.",
     "Kept as is. Whether these are repeats or artifacts cannot be told from the data; the effect is measured here so it is not a surprise."),
    ("Every lab is flagged 'abnormal'",
     "This comes from the source file, not format.py: the extract appears to hold only abnormal-flagged labs.",
     "Cannot be fixed downstream. Obtain the full extract if an abnormal rate is needed."),
)


# --------------------------------------------------------------------- transfers
# Analytics objects the Transfers page needs (sql/analytics/006_transfer_summaries.sql).
TRANSFER_ANALYTICS_OBJECTS: tuple[str, ...] = (
    "analytics.tr_unit_cell",
    "analytics.tr_unit_duration",
    "analytics.tr_transition",
    "analytics.tr_path",
    "analytics.tr_admission_profile",
)

END_OF_RECORD = "End of record"        # a stay with no following unit
OTHER_UNITS = "Other units"            # destinations outside the busiest units
TRANSFER_PATH_LENGTH = 4               # units shown per journey; matches n_real <= 4 in the DDL
TRANSFER_PATH_MIN_ADMISSIONS = 11      # matches HAVING COUNT(*) >= 11 in analytics.tr_path
UNITS_PER_ADMISSION_LABELS = ("1", "2", "3", "4", "5–6", "7+")

TRANSFER_NOTE = (
    "A **stay** is one transfer *in* to a care unit; it lasts until the next transfer in. "
    "The last row of every admission has the unit name `UNKNOWN`: it marks the end of the "
    "record rather than a place, so it is never counted as a unit and a stay followed by it is "
    "shown as moving to *End of record*. **ICU** means any intensive-care unit, the CCU or a "
    "surgical ICU. Journeys show the first four units. MIMIC shifts dates per patient, so only "
    "durations and order are meaningful, never calendar dates."
)


# ------------------------------------------------------------------ cohort explorer
# dimension key (as produced by sql/queries/cohort/composition.sql) -> display title
COHORT_DIMENSIONS: dict[str, str] = {
    "gender": "Gender",
    "age_group": "Anchor age group",
    "race_group": "Race / ethnicity (grouped)",
    "insurance": "Insurance",
    "admission_type": "Admission type",
    "discharge_location": "Discharge destination",
}

COHORT_NOTE = (
    "A **cohort** is every admission that matches all the selected filters; within one filter "
    "the choices are OR-ed. Each chart compares the cohort with **all admissions**, so differences in "
    "mix stand out. This describes who is in a group, not why: no filter here is a diagnosis, and "
    "differences between groups are not evidence of cause. Race is shown in six broad groups because "
    "the source has 32 detailed values, many too small to display. Anchor age is MIMIC's de-identified age."
)
