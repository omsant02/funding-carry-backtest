-- Totals of the always-on carry per coin and calendar year.
-- Only the hourly period is used (from 8 Jun 2023), so every row covers 1 hour.
-- earned = sum of income, as a fraction of notional (0.49 = 49%).
-- days   = hours covered / 24.
CREATE OR REPLACE TABLE carry_totals AS
SELECT coin,
       EXTRACT(year FROM paid_at)::INTEGER AS year,
       SUM(income) AS earned,
       SUM(hours_covered) / 24.0 AS days
FROM carry_always_on
WHERE paid_at >= TIMESTAMP '2023-06-08 01:00:00'
GROUP BY coin, EXTRACT(year FROM paid_at)
ORDER BY coin, year;