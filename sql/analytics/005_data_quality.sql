-- =============================================================================
-- 005_data_quality.sql — precomputed data-quality counts for the Data Quality page
-- =============================================================================
-- Two small materialized views (about 40 rows in total). Only AGGREGATE COUNTS
-- are stored: no identifiers, timestamps, values or note text.
--
-- analytics.dq_table_counts   one row per source table: how many rows were loaded.
-- analytics.dq_checks         one row per check: how many records are affected
--                             ("flagged") out of how many were examined ("total").
--
-- Each check has a KIND so the page can say where a problem comes from:
--   source    already present in the MIMIC-derived source file
--   etl       introduced (or left unfixed) by preprocessing in src/format.py
--   coverage  a record simply has no related records of another kind (not an error)
--   info      worth knowing, not necessarily wrong
-- and a UNIT ('patients', 'admissions', 'results', 'orders', 'events', 'names')
-- so counts of people are protected by the same small-cell rules as everywhere.
--
-- Requires 001-004 first (it reads analytics.lab_name_map and
-- analytics.medication_placeholders). Run as postgres on ehr_analytics: it needs
-- to read clinical_notes, which the dashboard role cannot. Takes a few minutes
-- on the full data.
-- Undo: DROP MATERIALIZED VIEW analytics.dq_checks, analytics.dq_table_counts;
-- =============================================================================

CREATE MATERIALIZED VIEW IF NOT EXISTS analytics.dq_table_counts AS
SELECT t.table_name, t.row_count, t.sort_order
FROM (
    SELECT 'patients'       AS table_name, COUNT(*)::bigint AS row_count, 1 AS sort_order FROM public.patients
    UNION ALL SELECT 'admissions',     COUNT(*), 2 FROM public.admissions
    UNION ALL SELECT 'lab_results',    COUNT(*), 3 FROM public.lab_results
    UNION ALL SELECT 'medications',    COUNT(*), 4 FROM public.medications
    UNION ALL SELECT 'transfers',      COUNT(*), 5 FROM public.transfers
    UNION ALL SELECT 'clinical_notes', COUNT(*), 6 FROM public.clinical_notes
    UNION ALL SELECT 'microbiology',   COUNT(*), 7 FROM public.microbiology
) AS t;

CREATE MATERIALIZED VIEW IF NOT EXISTS analytics.dq_checks AS
WITH
adm AS (
    SELECT
        COUNT(*)                                                                      AS total,
        COUNT(*) FILTER (WHERE admission_time IS NULL)                                AS no_admit,
        COUNT(*) FILTER (WHERE discharge_time IS NULL)                                AS no_discharge,
        COUNT(*) FILTER (WHERE discharge_time < admission_time)                       AS negative_los,
        COUNT(*) FILTER (WHERE admission_type IS NULL)                                AS no_type,
        COUNT(*) FILTER (WHERE discharge_time - admission_time > interval '365 days') AS over_year,
        COUNT(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM public.lab_results    x WHERE x.hadm_id = a.hadm_id)) AS no_labs,
        COUNT(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM public.medications    x WHERE x.hadm_id = a.hadm_id)) AS no_meds,
        COUNT(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM public.transfers      x WHERE x.hadm_id = a.hadm_id)) AS no_transfers,
        COUNT(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM public.clinical_notes x WHERE x.hadm_id = a.hadm_id)) AS no_notes,
        COUNT(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM public.microbiology   x WHERE x.hadm_id = a.hadm_id)) AS no_micro
    FROM public.admissions AS a
),
pat AS (
    SELECT
        COUNT(*)                                       AS total,
        COUNT(*) FILTER (WHERE age IS NULL)            AS no_age,
        COUNT(*) FILTER (WHERE gender IS NULL)         AS no_gender
    FROM public.patients
),
lab AS (
    SELECT
        COUNT(*)                                                                         AS total,
        COUNT(*) FILTER (WHERE lower(btrim(l.flag)) = 'abnormal')                        AS flag_abnormal,
        COUNT(*) FILTER (WHERE NULLIF(btrim(l.flag), '') IS NULL)                        AS flag_blank,
        COUNT(*) FILTER (WHERE l.result_type = 'missing'
                           OR (l.result_type IS DISTINCT FROM 'numeric'
                               AND l.text_value ~* '^\s*nan(\s|$)'))                 AS nan_text,
        COUNT(*) FILTER (WHERE l.result_type = 'numeric'
                           AND NULLIF(btrim(l.units), '') IS NULL)                       AS numeric_no_unit,
        COUNT(*) FILTER (WHERE l.event_time IS NULL)                                     AS no_time,
        COUNT(*) FILTER (WHERE l.event_time < a.admission_time)                          AS before_admission,
        COUNT(*) FILTER (WHERE l.event_time > a.discharge_time)                          AS after_discharge
    FROM public.lab_results AS l
    LEFT JOIN public.admissions AS a ON a.hadm_id = l.hadm_id
),
lab_names AS (
    SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE raw_name <> lab_name) AS merged
    FROM analytics.lab_name_map
),
med AS (
    SELECT
        COUNT(*)                                                                              AS total,
        COUNT(*) FILTER (WHERE drug IS NULL OR btrim(drug) = '')                              AS no_drug,
        COUNT(*) FILTER (WHERE event_type = 'MED_ORDER')                                      AS orders,
        COUNT(*) FILTER (WHERE event_type = 'MED_ORDER' AND NULLIF(btrim(dose), '') IS NULL)  AS order_no_dose,
        COUNT(*) FILTER (WHERE event_type = 'MED_ORDER' AND NULLIF(btrim(route), '') IS NULL) AS order_no_route,
        COUNT(*) FILTER (WHERE drug ~ '\d[A-Z][a-z]')                                         AS title_case_artifact,
        COUNT(*) FILTER (WHERE drug IN (SELECT drug FROM analytics.medication_placeholders))  AS placeholders,
        COUNT(*) FILTER (WHERE event_time IS NULL)                                            AS no_time
    FROM public.medications
),
tr AS (
    SELECT COUNT(*) AS total,
           COUNT(*) FILTER (WHERE direction IS NULL)  AS no_direction,
           COUNT(*) FILTER (WHERE careunit IS NULL)   AS no_unit
    FROM public.transfers
),
mi AS (
    SELECT COUNT(*) AS total,
           COUNT(*) FILTER (WHERE result_text IS NULL OR btrim(result_text) = '') AS no_text,
           COUNT(*) FILTER (WHERE event_time IS NULL)                              AS no_time
    FROM public.microbiology
),
nt AS (
    SELECT COUNT(*) AS total,
           COUNT(*) FILTER (WHERE note_text IS NULL OR btrim(note_text) = '') AS empty_note
    FROM public.clinical_notes
)
SELECT area, check_key, label, unit, kind, flagged::bigint AS flagged, total::bigint AS total, note
FROM (
    -- ------------------------------------------------------------------ patients
    SELECT 'Patients' AS area, 'patient_no_age' AS check_key, 'Missing anchor age' AS label,
           'patients' AS unit, 'source' AS kind, no_age AS flagged, total,
           'Age is absent in the source record.' AS note FROM pat
    UNION ALL SELECT 'Patients', 'patient_no_gender', 'Missing gender', 'patients', 'source', no_gender, total,
           'Gender is absent in the source record.' FROM pat
    -- --------------------------------------------------------------- admissions
    UNION ALL SELECT 'Admissions', 'adm_no_admit', 'Missing admission time', 'admissions', 'source', no_admit, total,
           'Excluded from length-of-stay statistics only; never deleted.' FROM adm
    UNION ALL SELECT 'Admissions', 'adm_no_discharge', 'Missing discharge time', 'admissions', 'source', no_discharge, total,
           'Excluded from length-of-stay statistics only; never deleted.' FROM adm
    UNION ALL SELECT 'Admissions', 'adm_negative_los', 'Discharge before admission', 'admissions', 'source', negative_los, total,
           'Negative length of stay. Excluded from length-of-stay statistics only.' FROM adm
    UNION ALL SELECT 'Admissions', 'adm_no_type', 'Missing admission type', 'admissions', 'source', no_type, total,
           'Shown as "Not recorded" in breakdowns.' FROM adm
    UNION ALL SELECT 'Admissions', 'adm_over_year', 'Stays longer than 365 days', 'admissions', 'info', over_year, total,
           'Possible but unusual; worth checking against the source.' FROM adm
    UNION ALL SELECT 'Admissions', 'adm_no_labs', 'Admissions with no lab results', 'admissions', 'coverage', no_labs, total,
           'The source appears to hold only abnormal-flagged labs, so many admissions have none.' FROM adm
    UNION ALL SELECT 'Admissions', 'adm_no_meds', 'Admissions with no medication events', 'admissions', 'coverage', no_meds, total, NULL FROM adm
    UNION ALL SELECT 'Admissions', 'adm_no_transfers', 'Admissions with no transfers', 'admissions', 'coverage', no_transfers, total, NULL FROM adm
    UNION ALL SELECT 'Admissions', 'adm_no_notes', 'Admissions with no discharge note', 'admissions', 'coverage', no_notes, total, NULL FROM adm
    UNION ALL SELECT 'Admissions', 'adm_no_micro', 'Admissions with no microbiology', 'admissions', 'coverage', no_micro, total, NULL FROM adm
    -- ---------------------------------------------------------------------- labs
    UNION ALL SELECT 'Lab results', 'lab_all_abnormal', 'Results flagged "abnormal"', 'results', 'source', flag_abnormal, total,
           'If this is every result, no abnormal rate can be computed.' FROM lab
    UNION ALL SELECT 'Lab results', 'lab_flag_blank', 'Results with a blank flag', 'results', 'source', flag_blank, total,
           'A blank flag means "not flagged", which is not the same as normal.' FROM lab
    UNION ALL SELECT 'Lab results', 'lab_nan_text', 'Results with no value (source wrote "nan")', 'results', 'source', nan_text, total,
           'Stored as result type missing (older loads kept the text "nan"). Counted as missing, never as a finding.' FROM lab
    UNION ALL SELECT 'Lab results', 'lab_numeric_no_unit', 'Numeric results without a unit', 'results', 'info', numeric_no_unit, total,
           'Often legitimate (for example specific gravity is unitless).' FROM lab
    UNION ALL SELECT 'Lab results', 'lab_before_admission', 'Results timed before admission', 'results', 'info', before_admission, total,
           'Plausible: emergency-department or pre-admission draws.' FROM lab
    UNION ALL SELECT 'Lab results', 'lab_after_discharge', 'Results timed after discharge', 'results', 'info', after_discharge, total,
           'Usually a result finalized after the stay.' FROM lab
    UNION ALL SELECT 'Lab results', 'lab_no_time', 'Results with no timestamp', 'results', 'source', no_time, total, NULL FROM lab
    UNION ALL SELECT 'Lab results', 'lab_name_case', 'Test names that differ only by capitalisation', 'names', 'etl', merged, total,
           'Preprocessing does not normalise case; the summaries merge such names.' FROM lab_names
    -- ---------------------------------------------------------------- medications
    UNION ALL SELECT 'Medications', 'med_no_drug', 'Events with no drug name', 'events', 'source', no_drug, total,
           'Excluded from medication analytics.' FROM med
    UNION ALL SELECT 'Medications', 'med_order_no_dose', 'Orders with no dose', 'orders', 'source', order_no_dose, orders,
           'Doses are not analysed.' FROM med
    UNION ALL SELECT 'Medications', 'med_order_no_route', 'Orders with no route', 'orders', 'source', order_no_route, orders,
           'Shown as "Not recorded" in route breakdowns.' FROM med
    UNION ALL SELECT 'Medications', 'med_title_case', 'Drug names that look title-case damaged', 'events', 'info', title_case_artifact, total,
           'A digit followed by a capital and lowercase letter, such as D5Ns for D5NS. Preprocessing no longer changes casing, so this should be near zero.' FROM med
    UNION ALL SELECT 'Medications', 'med_placeholder', 'Events with a container or prompt as the drug name', 'events', 'source', placeholders, total,
           'Bag, Vial, Syringe, "Click Change...". Flagged and excluded by default.' FROM med
    UNION ALL SELECT 'Medications', 'med_no_time', 'Events with no timestamp', 'events', 'source', no_time, total, NULL FROM med
    -- ----------------------------------------------------------------- transfers
    UNION ALL SELECT 'Transfers', 'tr_no_direction', 'Transfers with no direction', 'events', 'source', no_direction, total, NULL FROM tr
    UNION ALL SELECT 'Transfers', 'tr_no_unit', 'Transfers with no care unit', 'events', 'source', no_unit, total, NULL FROM tr
    -- --------------------------------------------------------------- microbiology
    UNION ALL SELECT 'Microbiology', 'mi_no_text', 'Results with no text', 'events', 'source', no_text, total, NULL FROM mi
    UNION ALL SELECT 'Microbiology', 'mi_no_time', 'Results with no timestamp', 'events', 'source', no_time, total, NULL FROM mi
    -- ---------------------------------------------------------------------- notes
    UNION ALL SELECT 'Clinical notes', 'note_empty', 'Empty notes', 'events', 'source', empty_note, total,
           'Counts only. Note text is never shown or read by the dashboard.' FROM nt
) AS checks;

GRANT USAGE  ON SCHEMA analytics TO ehr_dashboard;
GRANT SELECT ON analytics.dq_table_counts, analytics.dq_checks TO ehr_dashboard;
