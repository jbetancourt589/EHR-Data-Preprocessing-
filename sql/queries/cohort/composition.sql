-- -----------------------------------------------------------------------------
-- composition.sql — who is in the cohort, on every dimension, in ONE scan
-- -----------------------------------------------------------------------------
-- GROUPING SETS computes six independent GROUP BYs in a single pass.
-- GROUPING(col) = 0 says which dimension a row belongs to. The same query runs
-- once for the selected cohort and once for everyone (where = TRUE), so the page
-- can compare the two.
-- -----------------------------------------------------------------------------
WITH {{ base }}
SELECT
    CASE
        WHEN GROUPING(gender) = 0             THEN 'gender'
        WHEN GROUPING(age_group) = 0          THEN 'age_group'
        WHEN GROUPING(race_group) = 0         THEN 'race_group'
        WHEN GROUPING(insurance) = 0          THEN 'insurance'
        WHEN GROUPING(admission_type) = 0     THEN 'admission_type'
        ELSE                                       'discharge_location'
    END AS dimension,
    COALESCE(gender, age_group, race_group, insurance, admission_type, discharge_location) AS label,
    COUNT(*)                                          AS admissions,
    COUNT(*) FILTER (WHERE los_status = 'valid')      AS los_valid_n,
    PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY los_days)
        FILTER (WHERE los_status = 'valid')           AS los_median_days
FROM filtered
GROUP BY GROUPING SETS ((gender), (age_group), (race_group), (insurance),
                        (admission_type), (discharge_location))
ORDER BY dimension, label;
