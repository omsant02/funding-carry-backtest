"""Step 07b: download DefiLlama history for Hyperliquid Earn and HLP.

Saves each pool as a CSV in data/raw/ and prints what is inside.
"""
from pathlib import Path

from funding_carry import defillama

RAW_DIR = Path("data/raw")


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for name, pool_id in defillama.POOLS.items():
        history = defillama.fetch_pool_history(pool_id)
        path = RAW_DIR / f"defillama_{name}.csv"
        history.to_csv(path, index=False)

        print(f"\n--- {name} ({pool_id}) ---")  # one block per pool
        print("saved:", path)
        print("rows:", len(history))
        print("columns:", list(history.columns))
        print("first date:", history["timestamp"].iloc[0])
        print("last date:", history["timestamp"].iloc[-1])
        print("apy: mean %.2f  median %.2f  min %.2f  max %.2f" % (
            history["apy"].mean(), history["apy"].median(),
            history["apy"].min(), history["apy"].max()))
        print("\nfirst 3 rows:")
        print(history.head(3).to_string(index=False))
        print("\nlast 3 rows:")
        print(history.tail(3).to_string(index=False))


if __name__ == "__main__":
    main()