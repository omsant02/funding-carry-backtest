"""Fixed choices for the rule-based strategy. Set before looking at any results.

The development period is where we build and check the rule. The test period is
used once, at the end of the project. Dates are fixed by the calendar.
"""

DEV_START = "2023-06-08 01:00:00"  # first hourly payment (step 03)
DEV_END = "2025-06-30 23:00:00"
TEST_START = "2025-07-01 00:00:00"  # not read in step 08a

WINDOWS = [24, 72, 168]  # hours of past funding averaged by the signal

# ON when the past average is at or above the threshold (per hour, fraction of notional).
BASELINE_HOURLY = 0.0000125  # Hyperliquid's built-in 0.01% per 8 hours, per hour
THRESHOLDS = {"zero": 0.0, "baseline": BASELINE_HOURLY}