-- Always-on carry, no costs: what a position that is never closed would earn from funding.
-- Numbers are per 1 unit of notional (multiply by 100 for percent).
-- income = the funding rate of each payment, 0 for a missing payment.
CREATE OR REPLACE TABLE carry_always_on AS
WITH running AS (
    SELECT
        coin,
        paid_at,
        hours_covered,
        COALESCE(funding_rate, 0) AS income,
        SUM(COALESCE(funding_rate, 0)) OVER (PARTITION BY coin ORDER BY paid_at) AS cumulative_income
    FROM clean_funding
)
SELECT
    *,
    -- how far the running total is below its highest point so far (the start counts as 0)
    cumulative_income
        - GREATEST(0, MAX(cumulative_income) OVER (PARTITION BY coin ORDER BY paid_at)) AS drawdown
FROM running
ORDER BY coin, paid_at;