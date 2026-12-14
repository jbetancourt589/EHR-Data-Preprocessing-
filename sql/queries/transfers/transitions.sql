-- -----------------------------------------------------------------------------
-- transitions.sql — where patients go next, for the busiest units
-- -----------------------------------------------------------------------------
-- One row per (from unit, to unit). Destinations outside the busiest units are
-- merged into 'Other units'; 'End of record' means no further unit followed.
-- departures = all stays that ended in the from unit (the percentage's
-- denominator), summed with a window function over the unit's rows.
-- -----------------------------------------------------------------------------
WITH {{ base }},
moves AS (
    SELECT
        t.from_unit,
        CASE
            WHEN t.to_unit = 'End of record'                       THEN t.to_unit
            WHEN t.to_unit IN (SELECT careunit FROM top_units)     THEN t.to_unit
            ELSE 'Other units'
        END AS to_unit,
        SUM(t.transitions) AS transitions
    FROM analytics.tr_transition AS t
    WHERE {{ where }}
      AND t.from_unit IN (SELECT careunit FROM top_units)
    GROUP BY 1, 2
)
SELECT
    from_unit,
    to_unit,
    transitions,
    SUM(transitions) OVER (PARTITION BY from_unit) AS departures
FROM moves
ORDER BY from_unit, to_unit;
