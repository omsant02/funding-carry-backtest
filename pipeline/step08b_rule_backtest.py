"""Step 08b: the six fixed rules against always-on, development period only.

Run step 05 first. The test period (funding_carry/split.py) is not read.
"""
import duckdb
import pandas as pd

from funding_carry import backtest, costs, signals, split
from pipeline.step06_net_carry import BASE_SLIPPAGE_BPS, DB_PATH, section, show
from pipeline.step08a_signal_check import check_period, load_signal


def main() -> None:
    con = duckdb.connect(str(DB_PATH))
    df = load_signal(con)
    check_period(df)  # stops if any row is outside the development period
    round_trip = costs.round_trip_cost(BASE_SLIPPAGE_BPS)

    rows = []
    for coin, d in df.groupby("coin"):
        d = d.reset_index(drop=True)
        always = pd.Series(True, index=d.index)
        results = [backtest.run(d, always, round_trip, "always on")]
        for window in split.WINDOWS:
            for name, threshold in split.THRESHOLDS.items():
                on = signals.is_on(d, window, threshold)
                results.append(backtest.run(d, on, round_trip, f"{window}h, {name}"))
        base = results[0]["net"]
        for r in results:
            r["net_vs_always_on"] = round(r["net"] - base, 2)
            rows.append({"coin": coin, **r})

    section("Development period: % of notional a year, after a round trip of "
            f"{round_trip * 100:.2f}% per ON stretch")
    show(pd.DataFrame(rows))
    print("\nincome_while_on + skipped_while_off = what always-on earned.")
    print("A negative skipped_while_off means the rule avoided paying that much.")
    print("net_vs_always_on above 0 would mean the rule beat always-on.")


if __name__ == "__main__":
    main()