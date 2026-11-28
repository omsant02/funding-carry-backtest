"""Step 08c: the rule must not use the future.

Two copies of a fake funding history are identical up to the cut hour; after it,
the second copy holds absurd numbers. Signals and decisions at or before the cut
must be the same in both. Run from the repo root:
    uv run python -m tests.test_no_lookahead
"""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from funding_carry import signals, split

SQL_PATH = Path("sql/step08a_signal_check.sql")
HOURS = 600
CUT = 400  # row index: from this hour onward, the second copy holds garbage


def signal_table(income: np.ndarray, hours: pd.DatetimeIndex) -> pd.DataFrame:
    """Run the real step 08a SQL on a fake carry_always_on table."""
    con = duckdb.connect(":memory:")
    raw = pd.DataFrame({"coin": "TEST", "paid_at": hours, "income": income})
    con.register("raw_df", raw)
    con.execute("CREATE TABLE carry_always_on AS SELECT * FROM raw_df")
    sql = SQL_PATH.read_text().format(dev_start=str(hours[0]), dev_end=str(hours[-1]))
    con.execute(sql)
    return con.execute("SELECT * FROM signal_dev ORDER BY paid_at").df()


def main() -> None:
    rng = np.random.default_rng(0)
    hours = pd.date_range("2024-01-01 00:00:00", periods=HOURS, freq="h")
    real_income = rng.normal(0.0000125, 0.00002, HOURS)
    garbage_income = real_income.copy()
    garbage_income[CUT:] = rng.normal(-0.01, 0.01, HOURS - CUT)  # absurd, strongly negative

    real = signal_table(real_income, hours)
    fake = signal_table(garbage_income, hours)

    cut_time = hours[CUT]
    before_real = real[real["paid_at"] <= cut_time].reset_index(drop=True)
    before_fake = fake[fake["paid_at"] <= cut_time].reset_index(drop=True)
    assert len(before_real) > 0 and before_real["paid_at"].equals(before_fake["paid_at"])
    print(f"Rows compared: {len(before_real)} hours, up to and including {cut_time}")

    for window in split.WINDOWS:
        col = f"past_{window}h"
        assert np.allclose(before_real[col], before_fake[col], rtol=0, atol=1e-15), col
    print("Check 1: past averages up to the cut are identical ... PASS")

    for window in split.WINDOWS:
        for name, threshold in split.THRESHOLDS.items():
            same = signals.is_on(before_real, window, threshold) == signals.is_on(before_fake, window, threshold)
            assert same.all(), f"decision changed: {window}h {name}"
    print("Check 2: ON/OFF decisions up to the cut are identical ... PASS")

    assert not np.allclose(before_real["next_24h"], before_fake["next_24h"]), "garbage had no effect"
    print("Control A: next-24h (looks ahead on purpose) does change ... PASS")

    after_real = real[real["paid_at"] > cut_time].reset_index(drop=True)
    after_fake = fake[fake["paid_at"] > cut_time].reset_index(drop=True)
    changed = signals.is_on(after_real, 24, 0.0) != signals.is_on(after_fake, 24, 0.0)
    assert changed.any(), "garbage did not change later decisions"
    print("Control B: decisions after the cut do change ... PASS")

    print("\nALL PASSED: the rule uses only hours before the one it decides.")


if __name__ == "__main__":
    main()