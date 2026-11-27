"""Load the raw funding CSVs into a DuckDB database file."""

from pathlib import Path

import duckdb

DB_PATH = Path("data/funding.duckdb")
RAW_GLOB = "data/raw/funding_*.csv"


def main():
    con = duckdb.connect(str(DB_PATH))

    con.execute(
        f"""
        CREATE OR REPLACE TABLE raw_funding AS
        SELECT * FROM read_csv('{RAW_GLOB}')
        """
    )

    print("-" * 50)
    print("rows per coin, with first and last payment time")
    print(
        con.execute(
            """
            SELECT coin,
                   COUNT(*) AS n_rows,
                   epoch_ms(MIN(time)) AS first_time,
                   epoch_ms(MAX(time)) AS last_time
            FROM raw_funding
            GROUP BY coin
            ORDER BY coin
            """
        ).df()
    )

    con.close()


if __name__ == "__main__":
    main()