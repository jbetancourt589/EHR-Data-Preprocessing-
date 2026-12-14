-- -----------------------------------------------------------------------------
-- _base.sql — shared CTEs for Transfers & Patient Journeys queries
-- -----------------------------------------------------------------------------
-- Reads the precomputed summaries (sql/analytics/006_transfer_summaries.sql),
-- never the 3.1M-row transfers table.
--
-- unit_cells    care unit x admission type, restricted by admission type
-- profile       admissions per admission type (with/without stays, units per
--               admission, ICU / ED involvement), restricted by admission type
-- top_units     the busiest care units (by stays) that meet the privacy minimum;
--               used to keep the flow matrix readable
-- -----------------------------------------------------------------------------
unit_cells AS (
    SELECT *
    FROM analytics.tr_unit_cell
    WHERE {{ where }}
),
profile AS (
    SELECT *
    FROM analytics.tr_admission_profile
    WHERE {{ where }}
),
top_units AS (
    SELECT careunit
    FROM unit_cells
    GROUP BY careunit
    HAVING SUM(admissions) >= :min_admissions
    ORDER BY SUM(stays) DESC, careunit
    LIMIT :top_n
)
