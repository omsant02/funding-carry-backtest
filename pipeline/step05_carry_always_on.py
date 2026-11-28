"""Always-on carry without costs: build the table, print results, draw the chart."""

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")  # draw to a file, no window needed
import matplotlib.pyplot as plt
import pandas as pd

DB_PATH = Path("data/funding.duckdb")
SQL_PATH = Path("sql/step05_carry_always_on.sql")
CHART_PATH = Path("docs/figures/step05_cumulative_funding.png")

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)


def show(con, title, query):
    """Print a divider, a title, and the result of one query as a table."""
    print("-" * 70)
    print(title)
    print(con.execute(query).df().to_string(index=False))


def summary_sql(where):
    """One row per coin: days covered, total earned, yield per year, negative payments."""
    return f"""
        SELECT
            coin,
            COUNT(*) AS rows,
            ROUND(SUM(hours_covered) / 24.0, 1) AS days,
            ROUND(SUM(income) * 100, 2) AS earned_pct,
            ROUND(SUM(income) / (SUM(hours_covered) / 24.0) * 365 * 100, 2) AS yield_pct_per_year,
            COUNT(*) FILTER (WHERE income < 0) AS negative_payments
        FROM carry_always_on
        WHERE {where}
        GROUP BY coin
        ORDER BY coin
    """


def draw_chart(con):
    """Draw the running total of funding earned, one line per coin, and save it."""
    df = con.execute(
        """
        SELECT coin, paid_at, cumulative_income * 100 AS cumulative_pct
        FROM carry_always_on
        ORDER BY coin, paid_at
        """
    ).df()

    fig, ax = plt.subplots(figsize=(10, 5))
    for coin, group in df.groupby("coin"):
        ax.plot(group["paid_at"], group["cumulative_pct"], label=coin)
    ax.set_title("Always-on carry: funding earned so far (% of notional, no costs)")
    ax.set_xlabel("date (UTC)")
    ax.set_ylabel("% of notional")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    CHART_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(CHART_PATH, dpi=150)
    print("-" * 70)
    print(f"chart saved to {CHART_PATH}")


def main():
    con = duckdb.connect(str(DB_PATH))

    # build the carry_always_on table (defined in the SQL file)
    con.execute(SQL_PATH.read_text())

    # shows: the new table has the same number of rows as clean_funding
    show(
        con,
        "Check: row counts",
        """
        SELECT
            (SELECT COUNT(*) FROM carry_always_on) AS carry_rows,
            (SELECT COUNT(*) FROM clean_funding) AS clean_rows
        """,
    )

    # shows: total earned and yield per year over the whole history
    show(con, "All history (from 12 May 2023)", summary_sql("TRUE"))

    # shows: the same, only for the hourly period
    show(
        con,
        "Hourly period only (from 8 Jun 2023)",
        summary_sql("paid_at >= TIMESTAMP '2023-06-08 01:00:00'"),
    )

    # shows: earned and yield per calendar year (2023 and 2026 are partial years)
    show(
        con,
        "Per calendar year (check days_covered: 2023 and 2026 are partial)",
        """
        SELECT
            coin,
            EXTRACT(year FROM paid_at) AS year,
            ROUND(SUM(hours_covered) / 24.0, 1) AS days_covered,
            ROUND(SUM(income) * 100, 2) AS earned_pct,
            ROUND(SUM(income) / (SUM(hours_covered) / 24.0) * 365 * 100, 2) AS yield_pct_per_year,
            COUNT(*) FILTER (WHERE income < 0) AS negative_payments
        FROM carry_always_on
        GROUP BY coin, year
        ORDER BY coin, year
        """,
    )

    # shows: the biggest fall of the running total from its previous high, and when
    show(
        con,
        "Worst drop of the running total (in % of notional)",
        """
        SELECT
            c.coin,
            ROUND(MIN(c.drawdown) * 100, 3) AS worst_drop_pct,
            (SELECT c2.paid_at FROM carry_always_on c2
             WHERE c2.coin = c.coin ORDER BY c2.drawdown LIMIT 1) AS at_time
        FROM carry_always_on c
        GROUP BY c.coin
        ORDER BY c.coin
        """,
    )

    draw_chart(con)
    con.close()


if __name__ == "__main__":
    main()