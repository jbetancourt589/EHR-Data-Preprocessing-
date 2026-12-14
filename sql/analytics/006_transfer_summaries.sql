-- =============================================================================
-- 006_transfer_summaries.sql — precomputed aggregates for Transfers & Patient Journeys
-- =============================================================================
-- Why precompute? A journey is the ordered list of care units one admission
-- passed through. Building it needs window functions over all 3.1M transfer
-- events; the dashboard reads the small summaries below instead.
--
-- What is stored: only AGGREGATES grouped by care unit, admission type, unit
-- pair, or journey pattern. No hadm_id, subject_id, timestamps or individual
-- durations are stored, and journey patterns seen in fewer than 11 admissions
-- are never stored at all.
--
-- How the source data is read (checked with aggregate queries before writing this)
--   * Each stay in a care unit is a TRANSFER IN row. The stay lasts until the
--     next IN row of the same admission (this equals the matching OUT row's
--     time in 99.99% of stays).
--   * The final IN row of every admission has careunit 'UNKNOWN'. It marks the
--     end of the record, not a place, so it is never counted as a unit. A stay
--     followed by it is recorded as moving to 'End of record'.
--   * Rows are ordered by event_time, then transfer_id (a stable tie-break).
--   * Durations are in hours. They are never negative in this extract; the
--     queries still ignore any that would be.
--
-- Definitions
--   stay              one TRANSFER IN to a real care unit (not 'UNKNOWN')
--   journey           the admission's stays in time order
--   ICU               unit name matches 'intensive care|care unit|sicu'
--                     (all ICU names, CCU and the surgical ICUs); see domain.py
--   ED                unit name starts with 'Emergency Department'
--   path              the first 4 units joined with ' > ' ; a journey longer
--                     than 4 units is flagged `truncated`
--
-- Requires 001 (analytics.admission_labels). Run as postgres on ehr_analytics.
-- Undo: DROP MATERIALIZED VIEW analytics.tr_*;
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. tr_unit_cell — one row per care unit x admission type
-- -----------------------------------------------------------------------------
CREATE MATERIALIZED VIEW IF NOT EXISTS analytics.tr_unit_cell AS
WITH ins AS (
    SELECT t.hadm_id, t.event_time AS t_in, t.careunit COLLATE "C" AS careunit,
           LEAD(t.event_time) OVER w AS t_next,
           LEAD(t.careunit)   OVER w AS next_unit,
           ROW_NUMBER()       OVER w AS seq
    FROM public.transfers AS t
    WHERE t.direction = 'IN' AND t.event_time IS NOT NULL AND t.careunit IS NOT NULL
    WINDOW w AS (PARTITION BY t.hadm_id ORDER BY t.event_time, t.transfer_id)
),
stays AS (
    SELECT i.hadm_id, i.careunit,
           ROW_NUMBER() OVER (PARTITION BY i.hadm_id ORDER BY i.seq) AS n_real,
           EXTRACT(EPOCH FROM (i.t_next - i.t_in)) / 3600.0 AS hours,
           (i.next_unit IS NULL OR i.next_unit = 'UNKNOWN') AS is_last
    FROM ins AS i
    WHERE i.careunit <> 'UNKNOWN'
)
SELECT
    s.careunit,
    al.admission_type,
    COUNT(*)::bigint                                  AS stays,
    COUNT(DISTINCT s.hadm_id)::bigint                 AS admissions,
    COUNT(*) FILTER (WHERE s.hours >= 0)::bigint      AS timed_stays,
    COUNT(*) FILTER (WHERE s.n_real = 1)::bigint      AS first_unit_stays,
    COUNT(*) FILTER (WHERE s.is_last)::bigint         AS last_unit_stays
FROM stays AS s
JOIN analytics.admission_labels AS al ON al.hadm_id = s.hadm_id
GROUP BY s.careunit, al.admission_type;

-- -----------------------------------------------------------------------------
-- 2. tr_unit_duration — quartiles of hours per stay, per care unit
--    GROUPING SETS gives one row for all admission types ('*') and one per
--    type in a single pass. Quartiles are not additive, hence a separate view.
-- -----------------------------------------------------------------------------
CREATE MATERIALIZED VIEW IF NOT EXISTS analytics.tr_unit_duration AS
WITH ins AS (
    SELECT t.hadm_id, t.event_time AS t_in, t.careunit COLLATE "C" AS careunit,
           LEAD(t.event_time) OVER w AS t_next
    FROM public.transfers AS t
    WHERE t.direction = 'IN' AND t.event_time IS NOT NULL AND t.careunit IS NOT NULL
    WINDOW w AS (PARTITION BY t.hadm_id ORDER BY t.event_time, t.transfer_id)
),
stays AS (
    SELECT i.hadm_id, i.careunit, EXTRACT(EPOCH FROM (i.t_next - i.t_in)) / 3600.0 AS hours
    FROM ins AS i
    WHERE i.careunit <> 'UNKNOWN' AND i.t_next >= i.t_in
),
q AS (
    SELECT s.careunit,
           CASE WHEN GROUPING(al.admission_type) = 1 THEN '*' ELSE al.admission_type END AS admission_type,
           COUNT(*)::bigint AS n,
           percentile_cont(ARRAY[0.25, 0.5, 0.75]) WITHIN GROUP (ORDER BY s.hours) AS quartiles
    FROM stays AS s
    JOIN analytics.admission_labels AS al ON al.hadm_id = s.hadm_id
    GROUP BY GROUPING SETS ((s.careunit), (s.careunit, al.admission_type))
)
SELECT careunit, admission_type, n,
       quartiles[1] AS p25_hours, quartiles[2] AS p50_hours, quartiles[3] AS p75_hours
FROM q;

-- -----------------------------------------------------------------------------
-- 3. tr_transition — how many times each unit was followed by each other unit
--    (or by 'End of record'), per admission type
-- -----------------------------------------------------------------------------
CREATE MATERIALIZED VIEW IF NOT EXISTS analytics.tr_transition AS
WITH ins AS (
    SELECT t.hadm_id, t.careunit COLLATE "C" AS careunit,
           LEAD(t.careunit COLLATE "C") OVER w AS next_unit
    FROM public.transfers AS t
    WHERE t.direction = 'IN' AND t.event_time IS NOT NULL AND t.careunit IS NOT NULL
    WINDOW w AS (PARTITION BY t.hadm_id ORDER BY t.event_time, t.transfer_id)
)
SELECT
    i.careunit AS from_unit,
    CASE WHEN i.next_unit IS NULL OR i.next_unit = 'UNKNOWN' THEN 'End of record' ELSE i.next_unit END AS to_unit,
    al.admission_type,
    COUNT(*)::bigint AS transitions
FROM ins AS i
JOIN analytics.admission_labels AS al ON al.hadm_id = i.hadm_id
WHERE i.careunit <> 'UNKNOWN'
GROUP BY 1, 2, 3;

-- -----------------------------------------------------------------------------
-- 4. tr_path — the most common journeys (first 4 units)
--    HAVING keeps only paths taken by at least 11 admissions of one type, so a
--    rare route is never stored. The page shows the top paths of what is kept.
-- -----------------------------------------------------------------------------
CREATE MATERIALIZED VIEW IF NOT EXISTS analytics.tr_path AS
WITH ins AS (
    SELECT t.hadm_id, t.careunit COLLATE "C" AS careunit,
           ROW_NUMBER() OVER w AS seq
    FROM public.transfers AS t
    WHERE t.direction = 'IN' AND t.event_time IS NOT NULL AND t.careunit IS NOT NULL
    WINDOW w AS (PARTITION BY t.hadm_id ORDER BY t.event_time, t.transfer_id)
),
real AS (
    SELECT i.hadm_id, i.careunit,
           ROW_NUMBER() OVER (PARTITION BY i.hadm_id ORDER BY i.seq) AS n_real
    FROM ins AS i
    WHERE i.careunit <> 'UNKNOWN'
),
paths AS (
    SELECT r.hadm_id,
           string_agg(r.careunit, ' > ' ORDER BY r.n_real) FILTER (WHERE r.n_real <= 4) AS path,
           (MAX(r.n_real) > 4) AS truncated
    FROM real AS r
    GROUP BY r.hadm_id
)
SELECT al.admission_type, p.path, p.truncated, COUNT(*)::bigint AS admissions
FROM paths AS p
JOIN analytics.admission_labels AS al ON al.hadm_id = p.hadm_id
GROUP BY al.admission_type, p.path, p.truncated
HAVING COUNT(*) >= 11;

-- -----------------------------------------------------------------------------
-- 5. tr_admission_profile — admissions per type: with/without transfers, how
--    many units they passed through, and ICU / ED involvement
-- -----------------------------------------------------------------------------
CREATE MATERIALIZED VIEW IF NOT EXISTS analytics.tr_admission_profile AS
WITH ins AS (
    SELECT t.hadm_id, t.careunit COLLATE "C" AS careunit,
           ROW_NUMBER() OVER w AS seq
    FROM public.transfers AS t
    WHERE t.direction = 'IN' AND t.event_time IS NOT NULL AND t.careunit IS NOT NULL
    WINDOW w AS (PARTITION BY t.hadm_id ORDER BY t.event_time, t.transfer_id)
),
real AS (
    SELECT i.hadm_id, i.careunit,
           ROW_NUMBER() OVER (PARTITION BY i.hadm_id ORDER BY i.seq) AS n_real
    FROM ins AS i
    WHERE i.careunit <> 'UNKNOWN'
),
per_admission AS (
    SELECT r.hadm_id,
           COUNT(*)                                                                AS units,
           BOOL_OR(r.careunit ~* 'intensive care|care unit|sicu')                  AS has_icu,
           BOOL_OR(r.n_real = 1 AND r.careunit LIKE 'Emergency Department%')      AS starts_in_ed
    FROM real AS r
    GROUP BY r.hadm_id
)
SELECT
    al.admission_type,
    COUNT(*)::bigint                                        AS admissions,
    COUNT(pa.hadm_id)::bigint                               AS admissions_with_stays,
    COALESCE(SUM(pa.units), 0)::bigint                      AS stays,
    COUNT(*) FILTER (WHERE pa.units = 1)::bigint            AS units_1,
    COUNT(*) FILTER (WHERE pa.units = 2)::bigint            AS units_2,
    COUNT(*) FILTER (WHERE pa.units = 3)::bigint            AS units_3,
    COUNT(*) FILTER (WHERE pa.units = 4)::bigint            AS units_4,
    COUNT(*) FILTER (WHERE pa.units BETWEEN 5 AND 6)::bigint AS units_5_6,
    COUNT(*) FILTER (WHERE pa.units >= 7)::bigint           AS units_7_plus,
    COUNT(*) FILTER (WHERE pa.has_icu)::bigint              AS admissions_with_icu,
    COUNT(*) FILTER (WHERE pa.starts_in_ed)::bigint         AS admissions_starting_in_ed
FROM analytics.admission_labels AS al
LEFT JOIN per_admission AS pa ON pa.hadm_id = al.hadm_id
GROUP BY al.admission_type;

CREATE INDEX IF NOT EXISTS tr_unit_cell_idx ON analytics.tr_unit_cell (careunit);
CREATE INDEX IF NOT EXISTS tr_transition_idx ON analytics.tr_transition (from_unit, to_unit);

-- Read-only access for the dashboard role (also covered by default privileges
-- from 003_grants.sql; repeated so this file is self-contained).
GRANT USAGE  ON SCHEMA analytics TO ehr_dashboard;
GRANT SELECT ON analytics.tr_unit_cell, analytics.tr_unit_duration, analytics.tr_transition,
                analytics.tr_path, analytics.tr_admission_profile TO ehr_dashboard;
