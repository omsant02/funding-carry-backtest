"""Step 08a: does the recent past of funding predict its near future?

Development period only (funding_carry/split.py). No trading, no costs in the signal check.
Run step 05 first: this reads carry_always_on.
"""
from pathlib import Path

import duckdb
import pandas as pd

from funding_carry import costs, signals, split
from pipeline.step06_net_carry import BASE_SLIPPAGE_BPS, DB_PATH, section, show

SQL_PATH = Path("sql/step08a_signal_check.sql")


def load_signal(con) -> pd.DataFrame:
    """Run the SQL file with the fixed dates and return the signal table."""
    sql = SQL_PATH.read_text().format(dev_start=split.DEV_START, dev_end=split.DEV_END)
    con.execute(sql)
    return con.execute("SELECT * FROM signal_dev ORDER BY coin, paid_at").df()


def check_period(df: pd.DataFrame) -> pd.DataFrame:
    """Stop if any row lies outside the development period."""
    assert df["paid_at"].max() <= pd.Timestamp(split.DEV_END), "test data was read"
    return df.groupby("coin").agg(
        rows=("paid_at", "count"), first=("paid_at", "min"), last=("paid_at", "max")
    ).reset_index()


def main() -> None:
    con = duckdb.connect(str(DB_PATH))
    df = load_signal(con)
    cost_per_switch = costs.round_trip_cost(BASE_SLIPPAGE_BPS) / 2  # a switch = 2 of the 4 trades

    section("0. Development period only: rows per coin")
    show(check_period(df))
    print(f"\nTest period starts {split.TEST_START} and is not read in this step.")
    print(f"Check: a full round trip at {BASE_SLIPPAGE_BPS} bps costs "
          f"{costs.round_trip_cost(BASE_SLIPPAGE_BPS) * 100:.2f}% of notional (expected 0.43).")

    corr_rows, split_rows, switch_rows = [], [], []
    for coin, d in df.groupby("coin"):
        d = d.reset_index(drop=True)
        years = len(d) / signals.HOURS_PER_YEAR
        split_rows.append({
            "coin": coin, "window_h": "-", "threshold": "-", "group": "ALL",
            "hours": len(d), "share_pct": 100.0,
            "next24_yearly_pct": round(signals.yearly_pct(d["next_24h"].mean()), 2),
            "next24_negative_pct": round((d["next_24h"] < 0).mean() * 100, 1),
        })
        for window in split.WINDOWS:
            corr_rows.append({"coin": coin, "window_h": window,
                              "correlation": round(signals.correlation(d, window), 3)})
            for name, threshold in split.THRESHOLDS.items():
                for row in signals.summarize(d, window, threshold):
                    split_rows.append({"coin": coin, "window_h": window, "threshold": name, **row})
                count = signals.switches(d, window, threshold)
                switch_rows.append({
                    "coin": coin, "window_h": window, "threshold": name, "switches": count,
                    "per_year": round(count / years, 1),
                    "cost_pct_per_year": round(count / years * cost_per_switch * 100, 2),
                })

    section("1. Correlation: past average vs the next 24 hours")  # one number per coin and window
    show(pd.DataFrame(corr_rows))

    section("2. What the next 24 hours looked like after ON and after OFF (% of notional a year)")
    show(pd.DataFrame(split_rows))

    section("3. How often the signal flips, and what that would cost")  # switch cost = half a round trip
    show(pd.DataFrame(switch_rows))

    print("\nNote: the hours overlap (each next-24h window shares 23 hours with its neighbour),")
    print("so the number of rows overstates how much independent evidence we have.")


if __name__ == "__main__":
    main()