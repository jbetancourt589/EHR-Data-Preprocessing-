-- kpis.sql — headline numbers for the selected cohort (one row)
WITH {{ base }}
SELECT
    COUNT(*)                                                       AS admissions,
    COUNT(DISTINCT subject_id)                                     AS patients,
    COUNT(*) FILTER (WHERE los_status = 'valid')                   AS los_valid_n,
    AVG(los_days) FILTER (WHERE los_status = 'valid')              AS los_mean_days,
    PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY los_days)
        FILTER (WHERE los_status = 'valid')                        AS los_p25_days,
    PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY los_days)
        FILTER (WHERE los_status = 'valid')                        AS los_median_days,
    PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY los_days)
        FILTER (WHERE los_status = 'valid')                        AS los_p75_days,
    COUNT(*) FILTER (WHERE discharge_location <> 'Not recorded')   AS discharge_recorded_n,
    COUNT(*) FILTER (WHERE discharge_location = 'DIED')            AS died_n
FROM filtered;
