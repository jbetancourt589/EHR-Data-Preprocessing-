-- filter_options.sql — category names for the filter widgets (no counts)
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
    COALESCE(gender, age_group, race_group, insurance, admission_type, discharge_location) AS label
FROM cohort_base
GROUP BY GROUPING SETS ((gender), (age_group), (race_group), (insurance),
                        (admission_type), (discharge_location))
ORDER BY dimension, label;
