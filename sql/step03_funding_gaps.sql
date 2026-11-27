-- One row per funding payment, with the hours since the previous payment of the same coin.
CREATE OR REPLACE VIEW funding_gaps AS
WITH with_prev AS (
    SELECT
        coin,
        time,
        fundingRate,
        premium,
        LAG(time) OVER (PARTITION BY coin ORDER BY time) AS prev_time
    FROM raw_funding
)
SELECT
    coin,
    epoch_ms(time) AS paid_at,
    fundingRate,
    premium,
    (time - prev_time) / 3600000.0 AS gap_hours_exact,
    ROUND((time - prev_time) / 3600000.0)::INTEGER AS gap_hours
FROM with_prev;