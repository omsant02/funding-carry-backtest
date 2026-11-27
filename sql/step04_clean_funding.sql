-- Builds clean_funding from raw_funding.
-- One row per payment time, times rounded to the hour, missing payments marked.
CREATE OR REPLACE TABLE clean_funding AS
WITH payments AS (
    -- the real payments, with the time rounded to the nearest hour
    SELECT
        coin,
        date_trunc('hour', epoch_ms(time) + INTERVAL 30 MINUTE) AS paid_at,
        fundingRate AS funding_rate,
        premium
    FROM raw_funding
),
slots AS (
    -- every payment time that should exist (dates from the step 03 findings)
    SELECT paid_at, 8 AS hours_covered
    FROM generate_series(
        TIMESTAMP '2023-05-12 00:00:00',
        TIMESTAMP '2023-06-08 00:00:00',
        INTERVAL 8 HOUR
    ) AS t(paid_at)
    UNION ALL
    -- the end date is only a generous upper limit, the WHERE below cuts it at the last payment
    SELECT paid_at, 1 AS hours_covered
    FROM generate_series(
        TIMESTAMP '2023-06-08 01:00:00',
        TIMESTAMP '2030-01-01 00:00:00',
        INTERVAL 1 HOUR
    ) AS t(paid_at)
),
coins AS (
    SELECT DISTINCT coin FROM payments
)
SELECT
    c.coin,
    s.paid_at,
    p.funding_rate,
    p.premium,
    s.hours_covered,
    p.paid_at IS NULL AS is_missing
FROM coins AS c
CROSS JOIN slots AS s
LEFT JOIN payments AS p
    ON p.coin = c.coin AND p.paid_at = s.paid_at
WHERE s.paid_at <= (SELECT MAX(paid_at) FROM payments)
ORDER BY c.coin, s.paid_at;