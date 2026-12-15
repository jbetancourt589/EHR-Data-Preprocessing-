-- -----------------------------------------------------------------------------
-- kpis.sql — headline journey metrics and units-per-admission bands (1 row)
-- -----------------------------------------------------------------------------
-- stays                 care-unit stays (TRANSFER IN rows to a real unit)
-- admissions_with_stays admissions with at least one stay
-- units_*               admissions by number of units visited (1, 2, 3, 4, 5-6, 7+)
-- admissions_with_icu   admissions with at least one ICU or CCU stay
-- admissions_starting_in_ed  first unit was the Emergency Department
-- -----------------------------------------------------------------------------
WITH {{ base }}
SELECT
    COALESCE(SUM(admissions), 0)                  AS admissions,
    COALESCE(SUM(admissions_with_stays), 0)       AS admissions_with_stays,
    COALESCE(SUM(stays), 0)                       AS stays,
    COALESCE(SUM(units_1), 0)                     AS units_1,
    COALESCE(SUM(units_2), 0)                     AS units_2,
    COALESCE(SUM(units_3), 0)                     AS units_3,
    COALESCE(SUM(units_4), 0)                     AS units_4,
    COALESCE(SUM(units_5_6), 0)                   AS units_5_6,
    COALESCE(SUM(units_7_plus), 0)                AS units_7_plus,
    COALESCE(SUM(admissions_with_icu), 0)         AS admissions_with_icu,
    COALESCE(SUM(admissions_starting_in_ed), 0)   AS admissions_starting_in_ed
FROM profile;
