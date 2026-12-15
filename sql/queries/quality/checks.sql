-- -----------------------------------------------------------------------------
-- checks.sql — every data-quality check: records affected out of records examined
-- -----------------------------------------------------------------------------
-- Counts come from analytics.dq_checks (built by sql/analytics/005_data_quality.sql).
-- The page applies the privacy rules afterwards: counts under 11 are suppressed
-- and the rest are rounded to the nearest 5. 'names' counts (vocabulary strings,
-- not people or events) are shown exactly.
-- -----------------------------------------------------------------------------
SELECT area, check_key, label, unit, kind, flagged, total, note
FROM analytics.dq_checks
ORDER BY CASE area
             WHEN 'Patients'     THEN 1
             WHEN 'Admissions'   THEN 2
             WHEN 'Lab results'  THEN 3
             WHEN 'Medications'  THEN 4
             WHEN 'Transfers'    THEN 5
             WHEN 'Microbiology' THEN 6
             ELSE 7
         END,
         check_key;
