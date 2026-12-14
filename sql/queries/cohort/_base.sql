-- -----------------------------------------------------------------------------
-- _base.sql — shared CTEs for every Cohort Explorer query
-- -----------------------------------------------------------------------------
-- cohort_base  one row per admission (grain = hadm_id) with demographic labels
-- filtered     cohort_base restricted by the dashboard filters
--
-- Same age, admission-type, discharge and length-of-stay definitions as
-- sql/queries/overview/_base.sql, plus gender, a coarse race/ethnicity group and
-- insurance. Race is grouped because the source has 32 detailed values, many far
-- too small to show. Nothing here is stored: it is computed per query.
-- -----------------------------------------------------------------------------
cohort_base AS (
    SELECT
        a.hadm_id,
        a.subject_id,
        COALESCE(a.admission_type, 'Not recorded')     COLLATE "C" AS admission_type,
        COALESCE(a.discharge_location, 'Not recorded') COLLATE "C" AS discharge_location,
        CASE p.gender
            WHEN 'F' THEN 'Female'
            WHEN 'M' THEN 'Male'
            ELSE 'Not recorded'
        END COLLATE "C" AS gender,
        COALESCE(p.insurance, 'Not recorded') COLLATE "C" AS insurance,
        CASE
            WHEN p.race IS NULL OR p.race IN ('UNKNOWN', 'UNABLE TO OBTAIN', 'PATIENT DECLINED TO ANSWER')
                                                      THEN 'Unknown or declined'
            WHEN p.race LIKE 'WHITE%'                 THEN 'White'
            WHEN p.race LIKE 'BLACK%'                 THEN 'Black'
            WHEN p.race LIKE 'HISPANIC%'              THEN 'Hispanic or Latino'
            WHEN p.race LIKE 'ASIAN%'                 THEN 'Asian'
            ELSE                                           'Other'
        END COLLATE "C" AS race_group,
        CASE
            WHEN p.age IS NULL THEN 'Not recorded'
            WHEN p.age < 18    THEN '<18'
            WHEN p.age < 30    THEN '18–29'
            WHEN p.age < 40    THEN '30–39'
            WHEN p.age < 50    THEN '40–49'
            WHEN p.age < 60    THEN '50–59'
            WHEN p.age < 70    THEN '60–69'
            WHEN p.age < 80    THEN '70–79'
            WHEN p.age < 90    THEN '80–89'
            ELSE                    '90+ (capped)'
        END COLLATE "C" AS age_group,
        CASE
            WHEN a.admission_time IS NULL OR a.discharge_time IS NULL THEN 'missing_timestamp'
            WHEN a.discharge_time < a.admission_time                  THEN 'negative_duration'
            ELSE 'valid'
        END AS los_status,
        CASE
            WHEN a.discharge_time >= a.admission_time
            THEN (EXTRACT(EPOCH FROM (a.discharge_time - a.admission_time)) / 86400.0)::double precision
        END AS los_days
    FROM admissions AS a
    LEFT JOIN patients AS p ON p.subject_id = a.subject_id
),
filtered AS (
    SELECT *
    FROM cohort_base
    WHERE {{ where }}
)
