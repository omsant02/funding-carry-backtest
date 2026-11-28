-- Step 08a: signal table for the development period only.
-- {dev_start} and {dev_end} are filled in by the Python script from funding_carry/split.py.
-- One row per coin and hour. Missing payments are rows with income 0 (step 04),
-- so counting rows is the same as counting hours.
CREATE OR REPLACE TABLE signal_dev AS
WITH dev AS (
    SELECT coin, paid_at, income
    FROM carry_always_on
    WHERE paid_at >= TIMESTAMP '{dev_start}'
      AND paid_at <= TIMESTAMP '{dev_end}'
),
windows AS (
    SELECT
        coin,
        paid_at,
        income,
        ROW_NUMBER() OVER (PARTITION BY coin ORDER BY paid_at) AS n,
        -- Past averages stop one row before the current hour (no look-ahead).
        AVG(income) OVER (PARTITION BY coin ORDER BY paid_at
                          ROWS BETWEEN 24 PRECEDING AND 1 PRECEDING) AS past_24h,
        AVG(income) OVER (PARTITION BY coin ORDER BY paid_at
                          ROWS BETWEEN 72 PRECEDING AND 1 PRECEDING) AS past_72h,
        AVG(income) OVER (PARTITION BY coin ORDER BY paid_at
                          ROWS BETWEEN 168 PRECEDING AND 1 PRECEDING) AS past_168h,
        -- What the signal tries to predict: the average of this hour and the next 23.
        AVG(income) OVER (PARTITION BY coin ORDER BY paid_at
                          ROWS BETWEEN CURRENT ROW AND 23 FOLLOWING) AS next_24h,
        COUNT(*) OVER (PARTITION BY coin ORDER BY paid_at
                       ROWS BETWEEN CURRENT ROW AND 23 FOLLOWING) AS rows_ahead
    FROM dev
)
SELECT coin, paid_at, income, past_24h, past_72h, past_168h, next_24h
FROM windows
WHERE n > 168          -- every row has a full 168-hour past, so all windows use the same rows
  AND rows_ahead = 24  -- every row has a full 24-hour future inside the development period
ORDER BY coin, paid_at;