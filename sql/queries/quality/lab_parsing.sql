-- -----------------------------------------------------------------------------
-- lab_parsing.sql — how every lab result was classified during parsing
-- -----------------------------------------------------------------------------
-- numeric   a number (plotted)             censored  a number with < or > (counted only)
-- text      a real text result             missing   the literal text "nan" (a gap in the source)
-- -----------------------------------------------------------------------------
SELECT
    COALESCE(SUM(numeric_results), 0)::bigint  AS numeric_results,
    COALESCE(SUM(censored_results), 0)::bigint AS censored_results,
    COALESCE(SUM(text_results), 0)::bigint     AS text_results,
    COALESCE(SUM(missing_results), 0)::bigint  AS missing_results,
    COALESCE(SUM(results), 0)::bigint          AS results
FROM analytics.lab_cell;
