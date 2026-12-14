-- los_histogram.sql — length of stay in 1-day bins (30+ share one bin)
WITH {{ base }}
SELECT
    LEAST(FLOOR(los_days)::int, :los_cap_days)  AS bin_start_day,
    COUNT(*)                                    AS admissions
FROM filtered
WHERE los_status = 'valid'
GROUP BY 1
ORDER BY 1;
