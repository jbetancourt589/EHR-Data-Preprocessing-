-- -----------------------------------------------------------------------------
-- unit_durations.sql — hours per stay (quartiles) for the busiest units
-- -----------------------------------------------------------------------------
-- Quartiles cannot be added across admission types, so they come from a
-- dedicated summary: duration_scope is one admission type, or '*' for all
-- types (used when none or several types are selected).
-- A statistic is shown only if it rests on at least 30 stays (checked by the page).
-- -----------------------------------------------------------------------------
WITH {{ base }}
SELECT d.careunit, d.n, d.p25_hours, d.p50_hours, d.p75_hours
FROM analytics.tr_unit_duration AS d
WHERE d.admission_type = :duration_scope
  AND d.careunit IN (SELECT careunit FROM top_units)
ORDER BY d.n DESC, d.careunit;
