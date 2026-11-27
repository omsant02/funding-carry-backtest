"""Download Hyperliquid funding history and save it as raw CSV files."""

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from funding_carry.hyperliquid import fetch_funding_history

COINS = ["BTC", "ETH"]
START = datetime(2023, 5, 1, tzinfo=timezone.utc)
RAW_DIR = Path("data/raw")


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    start_ms = int(START.timestamp() * 1000)
    end_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

    for coin in COINS:
        rows = fetch_funding_history(coin, start_ms, end_ms)
        df = pd.DataFrame(rows)
        path = RAW_DIR / f"funding_{coin}.csv"
        df.to_csv(path, index=False)

        print("-" * 50)
        print(f"{coin}: {len(df)} rows saved to {path}")  # how much data we got
        print(f"first record: {pd.to_datetime(df['time'].iloc[0], unit='ms', utc=True)}")
        print(f"last record:  {pd.to_datetime(df['time'].iloc[-1], unit='ms', utc=True)}")
        print(df.head(3))  # a peek at the raw columns


if __name__ == "__main__":
    main()