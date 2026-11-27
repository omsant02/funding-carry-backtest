"""Check the spacing between funding payments: when is it 8 hours, when is it 1 hour."""

from pathlib import Path

import duckdb
import pandas as pd

DB_PATH = Path("data/funding.duckdb")
SQL_PATH = Path("sql/step03_funding_gaps.sql")

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)


def show(con, title, query):
    """Print a divider, a title, and the result of one query as a table."""
    print("-" * 70)
    print(title)
    print(con.execute(query).df().to_string(index=False))


def main():
    con = duckdb.connect(str(DB_PATH))

    # create the funding_gaps view (defined in the SQL file)
    con.execute(SQL_PATH.read_text())

    # shows: the first 50 BTC payments, with hours since the previous payment
    show(
        con,
        "BTC: first 50 payments (gap_hours = hours since previous payment)",
        """
        SELECT paid_at, gap_hours, fundingRate
        FROM funding_gaps
        WHERE coin = 'BTC'
        ORDER BY paid_at
        LIMIT 50
        """,
    )

    # shows: the last 50 BTC payments, oldest of the 50 first
    show(
        con,
        "BTC: last 50 payments",
        """
        SELECT * FROM (
            SELECT paid_at, gap_hours, fundingRate
            FROM funding_gaps
            WHERE coin = 'BTC'
            ORDER BY paid_at DESC
            LIMIT 50
        )
        ORDER BY paid_at
        """,
    )

    # shows: one row per coin and gap size, with counts, date range and rate sizes
    show(
        con,
        "Summary: rows per gap size, with date range and rate sizes",
        """
        SELECT
            coin,
            gap_hours,
            COUNT(*) AS n_rows,
            MIN(paid_at) AS first_seen,
            MAX(paid_at) AS last_seen,
            MIN(fundingRate) AS min_rate,
            MEDIAN(fundingRate) AS median_rate,
            MAX(fundingRate) AS max_rate
        FROM funding_gaps
        GROUP BY coin, gap_hours
        ORDER BY coin, first_seen
        """,
    )

    con.close()


if __name__ == "__main__":
    main()