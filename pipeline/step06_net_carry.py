"""Step 06: net yield of the always-on carry after fees, slippage and capital.

Reads carry_always_on (step 05), makes carry_totals with SQL, then applies:
  - one round trip of fees and slippage (the carry is opened once and closed once)
  - the capital split: the coin needs 1.00 of cash, the short needs 1/leverage more

Slippage and leverage are assumptions, so we show a grid of each.
Run: uv run python -m pipeline.step06_net_carry
"""

from pathlib import Path

import duckdb
import pandas as pd

from funding_carry.costs import (
    fee_per_round_trip,
    round_trip_cost,
    slippage_per_round_trip,
)

DB_PATH = Path("data/funding.duckdb")
SQL_PATH = Path("sql/step06_carry_totals.sql")

SLIPPAGE_BPS = [0, 5, 10]  # assumption, per trade
LEVERAGES = [2, 5, 10]  # assumption, leverage of the short
BASE_SLIPPAGE_BPS = 5
BASE_LEVERAGE = 5
EXAMPLE_NOTIONAL = 1000  # dollars, for the worked example
DIVIDER = "-" * 70


def section(title: str) -> None:
    print(DIVIDER)
    print(title)


def show(df: pd.DataFrame) -> None:
    print(df.to_string(index=False))


def load_totals(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Run the SQL file and return carry_totals (per coin and year)."""
    con.execute(SQL_PATH.read_text())
    return con.execute("SELECT * FROM carry_totals ORDER BY coin, year").df()


def whole_period(totals: pd.DataFrame) -> pd.DataFrame:
    """Add the years together: one row per coin."""
    return totals.groupby("coin", as_index=False)[["earned", "days"]].sum()


def cost_table() -> pd.DataFrame:
    """What one round trip costs for each slippage level, in % of notional."""
    rows = []
    for slip in SLIPPAGE_BPS:
        rows.append(
            {
                "slippage_bps_per_trade": slip,
                "fees_pct": round(fee_per_round_trip() * 100, 3),
                "slippage_pct": round(slippage_per_round_trip(slip) * 100, 3),
                "total_pct": round(round_trip_cost(slip) * 100, 3),
            }
        )
    return pd.DataFrame(rows)


def net_grid(period: pd.DataFrame) -> pd.DataFrame:
    """Net yield per coin for every slippage and leverage level."""
    rows = []
    for _, r in period.iterrows():
        gross_yield = r.earned / r.days * 365
        for slip in SLIPPAGE_BPS:
            cost = round_trip_cost(slip)
            net_yield = (r.earned - cost) / r.days * 365
            for lev in LEVERAGES:
                capital = 1 + 1 / lev
                rows.append(
                    {
                        "coin": r.coin,
                        "slippage_bps": slip,
                        "leverage": lev,
                        "capital_needed": round(capital, 2),
                        "gross_yield_pct": round(gross_yield * 100, 2),
                        "net_yield_on_notional_pct": round(net_yield * 100, 2),
                        "net_yield_on_capital_pct": round(net_yield / capital * 100, 2),
                    }
                )
    return pd.DataFrame(rows)


def per_year(totals: pd.DataFrame) -> pd.DataFrame:
    """Yield per year at the base leverage. One-off fees are not spread over years."""
    capital = 1 + 1 / BASE_LEVERAGE
    out = totals.copy()
    out["gross_yield_pct"] = (out.earned / out.days * 365 * 100).round(2)
    out["yield_on_capital_pct"] = (out.earned / out.days * 365 / capital * 100).round(2)
    out["days"] = out.days.round(1)
    return out[["coin", "year", "days", "gross_yield_pct", "yield_on_capital_pct"]]


def dollar_example(period: pd.DataFrame) -> pd.DataFrame:
    """The same numbers for $1,000 of coin and a $1,000 short, at the base case."""
    capital = 1 + 1 / BASE_LEVERAGE
    cost = round_trip_cost(BASE_SLIPPAGE_BPS)
    rows = []
    for _, r in period.iterrows():
        rows.append(
            {
                "coin": r.coin,
                "days": round(r.days, 1),
                "capital_$": round(EXAMPLE_NOTIONAL * capital),
                "earned_gross_$": round(EXAMPLE_NOTIONAL * r.earned, 2),
                "costs_$": round(EXAMPLE_NOTIONAL * cost, 2),
                "earned_net_$": round(EXAMPLE_NOTIONAL * (r.earned - cost), 2),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    con = duckdb.connect(str(DB_PATH))
    totals = load_totals(con)
    period = whole_period(totals)

    # Check: the gross numbers must match step 05 (hourly period: BTC 49.21, ETH 49.15).
    section("Check: gross earned over the hourly period (step 05 showed BTC 49.21, ETH 49.15)")
    check = period.copy()
    check["earned_pct"] = (check.earned * 100).round(2)
    check["days"] = check.days.round(1)
    show(check[["coin", "days", "earned_pct"]])

    # What one round trip costs. Fees come from the docs, slippage is assumed.
    section("Cost of one round trip (4 trades), in % of notional")
    show(cost_table())

    # Net yield for every combination of slippage and leverage.
    section("Net yield, whole hourly period (from 8 Jun 2023), per coin")
    show(net_grid(period))

    # Per year at the base case. 2023 here starts on 8 Jun, so it differs from step 05.
    section(f"Per year, before one-off fees, at {BASE_LEVERAGE}x (2023 starts 8 Jun)")
    show(per_year(totals))

    # The same story in dollars.
    section(
        f"Example: ${EXAMPLE_NOTIONAL} of coin + ${EXAMPLE_NOTIONAL} short, "
        f"{BASE_LEVERAGE}x, {BASE_SLIPPAGE_BPS} bps slippage"
    )
    show(dollar_example(period))

    con.close()


if __name__ == "__main__":
    main()