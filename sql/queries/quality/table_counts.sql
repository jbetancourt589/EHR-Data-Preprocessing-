-- Rows loaded per source table (a snapshot taken when the quality summary was built).
SELECT table_name, row_count
FROM analytics.dq_table_counts
ORDER BY sort_order;
