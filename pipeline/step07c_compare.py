"""Step 07c: put the carry next to Aave, HLP and Hyperliquid Earn.

Reads: the carry tables from step 06 (data/funding.duckdb) and the raw files from 07a/07b.
Everything is in % a year per $1 of capital. Carry columns are before the one-off cost.
The DefiLlama pools are cleaned first (rules in funding_carry/alternatives.py).
"""
import duckdb
import pandas as pd

from funding_carry import alternatives as alt
from pipeline.step06_net_carry import BASE_LEVERAGE, DB_PATH, load_totals, per_year, section, show

# First full day after DefiLlama's first Hyperliquid snapshot (21 Oct 2026).
WINDOW_START = "2026-10-22"

POOLS = ["aave_v3_usdc_ethereum", "hl_earn_usdc", "hl_hlp_usdc"]


def side_by_side(carry, alt_table, alt_col, alt_name):
    """One row per year: carry for each coin, the alternative, and the difference."""
    wide = carry.pivot(index="year", columns="coin", values="yield_on_capital_pct")
    coins = list(wide.columns)
    wide.columns = [f"carry_{c}" for c in coins]
    out = wide.reset_index().merge(alt_table[["year", alt_col]], on="year", how="left")
    out = out.rename(columns={alt_col: alt_name})
    for c in coins:
        out[f"excess_{c}"] = (out[f"carry_{c}"] - out[alt_name]).round(2)
    return out


def carry_window(con):
    """Carry over the same last weeks as the Hyperliquid pools, on capital."""
    capital = 1 + 1 / BASE_LEVERAGE
    df = con.execute(f"""
        SELECT coin, SUM(income) AS earned, SUM(hours_covered) / 24.0 AS days
        FROM carry_always_on
        WHERE paid_at >= TIMESTAMP '{WINDOW_START} 00:00:00'
        GROUP BY coin ORDER BY coin
    """).df()
    df["yield_pct"] = (df.earned / df.days * 365 / capital * 100).round(2)
    return df


def main():
    con = duckdb.connect(str(DB_PATH))
    carry = per_year(load_totals(con))

    section("0. Cleaning the DefiLlama pools: what changed")  # table 0
    clean, reports = {}, []
    for name in POOLS:
        clean[name], report = alt.clean_defillama(alt.load_defillama(name), name)
        reports.append(report)
    show(pd.DataFrame(reports))
    aave, earn, hlp_dl = clean["aave_v3_usdc_ethereum"], clean["hl_earn_usdc"], clean["hl_hlp_usdc"]

    section("1. Carry vs Aave USDC (Ethereum), % a year on capital")  # table 1
    aave_year = alt.yearly_average_rate(aave)
    print("Aave per year (average of daily rates):")
    show(aave_year)
    print("\nCarry, Aave and the difference:")
    show(side_by_side(carry, aave_year, "mean_pct", "aave_mean"))

    section("2. Carry vs HLP realized profit, % a year")  # table 2
    hlp_returns = alt.interval_returns(alt.load_vault_series("allTime"))
    hlp_year = alt.yearly_realized(hlp_returns)
    print("HLP realized per year (from vaultDetails allTime):")
    show(hlp_year)
    print("\nCarry, HLP and the difference:")
    show(side_by_side(carry, hlp_year, "yield_pct", "hlp_realized"))

    section(f"3. Same last weeks (from {WINDOW_START}), % a year")  # table 3
    window = carry_window(con)
    month_returns = alt.interval_returns(alt.load_vault_series("month"))
    rows = [{"what": f"carry {r.coin} (on capital)", "yield_pct": r.yield_pct,
             "days": round(r.days, 1)} for r in window.itertuples()]
    rows += [
        {"what": "Hyperliquid Earn (USDC lending, DefiLlama mean)",
         "yield_pct": alt.window_average_rate(earn, WINDOW_START), "days": None},
        {"what": "HLP (DefiLlama mean of daily APR, 0.0 days removed)",
         "yield_pct": alt.window_average_rate(hlp_dl, WINDOW_START), "days": None},
        {"what": "HLP realized (vault 'month' series, from 28 Oct)",
         "yield_pct": alt.window_realized(month_returns), "days": None},
        {"what": "Aave USDC (DefiLlama mean)",
         "yield_pct": alt.window_average_rate(aave, WINDOW_START), "days": None},
    ]
    show(pd.DataFrame(rows))

    section("4. Odd values to look at")  # table 4
    print("Aave (after cleaning): the 5 highest daily rates")
    show(aave.nlargest(5, "apy"))
    print("\nHLP realized: the 5 biggest gaps between vault points (since 8 Jun 2023)")
    top = hlp_returns[hlp_returns["time"] >= alt.CARRY_START].nlargest(5, "r")
    top = top[["time", "days", "profit", "start_value", "r"]].copy()
    top["yearly_pct"] = (top["r"] / top["days"] * 365 * 100).round(0)
    top["r"] = (top["r"] * 100).round(2)
    show(top.rename(columns={"r": "gap_return_pct"}))


if __name__ == "__main__":
    main()