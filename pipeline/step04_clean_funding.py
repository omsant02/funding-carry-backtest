"""Build the clean funding table and print checks that it is correct."""

from pathlib import Path

import duckdb
import pandas as pd

DB_PATH = Path("data/funding.duckdb")
SQL_PATH = Path("sql/step04_clean_funding.sql")

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)


def show(con, title, query):
    """Print a divider, a title, and the result of one query as a table."""
    print("-" * 70)
    print(title)
    print(con.execute(query).df().to_string(index=False))


def main():
    con = duckdb.connect(str(DB_PATH))

    # build the clean_funding table (defined in the SQL file)
    con.execute(SQL_PATH.read_text())

    # shows: rows per coin; real_payments must equal raw_rows
    show(
        con,
        "Check 1: rows per coin (real_payments must equal raw_rows)",
        """
        SELECT
            c.coin,
            COUNT(*) AS rows_total,
            COUNT(*) FILTER (WHERE NOT c.is_missing) AS real_payments,
            COUNT(*) FILTER (WHERE c.is_missing) AS missing_payments,
            (SELECT COUNT(*) FROM raw_funding r WHERE r.coin = c.coin) AS raw_rows
        FROM clean_funding c
        GROUP BY c.coin
        ORDER BY c.coin
        """,
    )

    # shows: how many 8-hour and 1-hour rows BTC has, and their date range
    show(
        con,
        "Check 2: BTC rows by hours_covered",
        """
        SELECT hours_covered, COUNT(*) AS n_rows,
               MIN(paid_at) AS first_time, MAX(paid_at) AS last_time
        FROM clean_funding
        WHERE coin = 'BTC'
        GROUP BY hours_covered
        ORDER BY first_time
        """,
    )

    # shows: how many (coin, time) pairs appear more than once; must be 0
    show(
        con,
        "Check 3: duplicate payment times (must be 0)",
        """
        SELECT COUNT(*) AS duplicate_times FROM (
            SELECT 1 FROM clean_funding
            GROUP BY coin, paid_at
            HAVING COUNT(*) > 1
        )
        """,
    )

    # shows: every missing payment
    show(
        con,
        "Check 4: the missing payments",
        """
        SELECT coin, paid_at, hours_covered, is_missing
        FROM clean_funding
        WHERE is_missing
        ORDER BY coin, paid_at
        """,
    )

    # shows: BEFORE, the raw rows around the late payment on 23 May 2023
    show(
        con,
        "Before: raw_funding, BTC, 22 to 23 May 2023",
        """
        SELECT epoch_ms(time) AS time_raw, fundingRate, premium
        FROM raw_funding
        WHERE coin = 'BTC'
          AND epoch_ms(time) BETWEEN TIMESTAMP '2023-05-22 12:00:00'
                                 AND TIMESTAMP '2023-05-23 20:00:00'
        ORDER BY time
        """,
    )

    # shows: AFTER, the same period in the clean table
    show(
        con,
        "After: clean_funding, BTC, 22 to 23 May 2023",
        """
        SELECT paid_at, funding_rate, premium, hours_covered, is_missing
        FROM clean_funding
        WHERE coin = 'BTC'
          AND paid_at BETWEEN TIMESTAMP '2023-05-22 12:00:00'
                          AND TIMESTAMP '2023-05-23 20:00:00'
        ORDER BY paid_at
        """,
    )

    # shows: AFTER, the area around the first missing payment
    show(
        con,
        "After: clean_funding, BTC, around the first missing payment",
        """
        SELECT paid_at, funding_rate, premium, hours_covered, is_missing
        FROM clean_funding
        WHERE coin = 'BTC'
          AND paid_at BETWEEN TIMESTAMP '2023-07-02 17:00:00'
                          AND TIMESTAMP '2023-07-02 23:00:00'
        ORDER BY paid_at
        """,
    )

    con.close()


if __name__ == "__main__":
    main()