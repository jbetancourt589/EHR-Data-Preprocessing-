-- -----------------------------------------------------------------------------
-- units.sql — busiest care units
-- -----------------------------------------------------------------------------
-- Admission counts add up across admission types because each admission has one
-- type, so SUM(admissions) here is a true distinct count. A unit is listed only
-- if at least min_admissions admissions stayed in it.
-- -----------------------------------------------------------------------------
WITH {{ base }}
SELECT
    careunit,
    SUM(stays)             AS stays,
    SUM(admissions)        AS admissions,
    SUM(first_unit_stays)  AS first_unit_stays,
    SUM(last_unit_stays)   AS last_unit_stays,
    ROW_NUMBER() OVER (ORDER BY SUM(stays) DESC, careunit) AS rank
FROM unit_cells
GROUP BY careunit
HAVING SUM(admissions) >= :min_admissions
ORDER BY SUM(stays) DESC, careunit
LIMIT :top_n;
