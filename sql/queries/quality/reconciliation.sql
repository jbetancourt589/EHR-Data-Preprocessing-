-- -----------------------------------------------------------------------------
-- reconciliation.sql — do the precomputed summaries still add up to the source?
-- -----------------------------------------------------------------------------
-- Compares the row counts recorded when the quality summary was built with the
-- totals inside the dashboard's own summaries. A mismatch means a summary is
-- stale (the source tables changed after it was built) and must be refreshed.
-- -----------------------------------------------------------------------------
WITH source AS (
    SELECT table_name, row_count FROM analytics.dq_table_counts
),
summaries AS (
    SELECT 'Lab results in lab_cell' AS summary, 'lab_results' AS table_name,
           COALESCE(SUM(results), 0)::bigint AS summary_total
    FROM analytics.lab_cell
    UNION ALL
    SELECT 'Lab results in lab_day_counts', 'lab_results', COALESCE(SUM(results), 0)::bigint
    FROM analytics.lab_day_counts
    UNION ALL
    SELECT 'Admissions in lab_admission_profile', 'admissions', COALESCE(SUM(admissions), 0)::bigint
    FROM analytics.lab_admission_profile
)
SELECT s.summary, s.table_name, src.row_count AS source_rows, s.summary_total,
       (src.row_count = s.summary_total) AS matches
FROM summaries AS s
JOIN source AS src USING (table_name)
ORDER BY s.summary;
