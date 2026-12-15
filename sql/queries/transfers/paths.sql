-- -----------------------------------------------------------------------------
-- paths.sql — most common journeys (the first 4 care units)
-- -----------------------------------------------------------------------------
-- The summary only stores journeys taken by at least 11 admissions of one
-- admission type, so rare routes never reach the dashboard. Admissions are
-- summed across the selected types; a route below 11 in some type is simply
-- missing from that type's total (the page says so).
-- -----------------------------------------------------------------------------
WITH {{ base }}
SELECT
    p.path,
    p.truncated,
    SUM(p.admissions) AS admissions,
    ROW_NUMBER() OVER (ORDER BY SUM(p.admissions) DESC, p.path) AS rank
FROM analytics.tr_path AS p
WHERE {{ where }}
GROUP BY p.path, p.truncated
ORDER BY SUM(p.admissions) DESC, p.path
LIMIT :path_limit;
