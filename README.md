# funding-carry-backtest

**Question:** Would the funding carry used in NovaSIP (hold the coin, short its perpetual contract) have earned its advertised yield on real Hyperliquid history, after fees and slippage? And what happened when funding turned negative?

This is a separate project. The idea comes from NovaSIP, but no code is shared.

## The idea in three lines

- A perpetual contract ("perp") is a futures contract with no expiry date. To keep its price close to the real coin price, longs and shorts pay each other a small amount regularly. This payment is called **funding**.
- When funding is positive, longs pay shorts. If you hold the coin and also short the perp, you earn the funding, and the price moves of the two positions cancel out. This is the **carry** trade.
- This project replays that trade on Hyperliquid's real history to see what it would have earned.

## How the data moves

```
Hyperliquid API
   │  Step 01: we ask for every funding payment of BTC and ETH, 500 at a time
   ▼
CSV files in data/raw  (saved exactly as received, never edited)
   │  Step 02: we load the CSV files into a database
   ▼
Table raw_funding in data/funding.duckdb
   │  Step 03: we measure the time between payments, using SQL
   ▼
Findings (see "What the data shows" below)
   │  Step 04 (next): we build a clean table for the calculations
   ▼
Strategy, then costs, then profit and loss, then metrics, then the report
```

## What the data shows

Data as of 27 Nov 2026. Everything below comes from our own checks (step 03).

- **12 May 2023, 00:00 UTC:** the first funding payment in the API, for both BTC and ETH.
- **12 May to 8 June 2023:** one payment every 8 hours, 82 payments in total. BTC funding is negative for the first 16 of them (until 17 May), so a carry trade would have paid money in that time.
- **8 June 2023:** the last 8-hour payment is at 00:00 and the first hourly payment is at 01:00. From here, payments come every hour. Each payment is one eighth of the size, so a quiet market pays about 0.03% a day before and after.
- **2 July 2023, 15 August 2024 and one date in between:** one hourly payment is missing each time. That is 3 missing payments, on the same dates for BTC and ETH.
- **26 November 2026, 11:00 to 18:00:** BTC funding is negative for several hours in a row.
- **27 November 2026, 09:00 UTC:** the latest payment in our data.
- There are no duplicate payments.

**Checked against other sources:** Hyperliquid's docs say funding is hourly today. Another person's public notes list the same switch on 8 June 2023. We found no official note about when or why it changed, and nothing about the 3 missing payments.

More detail is in [`docs/build_log.md`](docs/build_log.md).

## Run it

Run these from the main folder of the repo:

```
uv sync
uv run python -m pipeline.step01_fetch_funding     # takes about 5 minutes, downloads and saves the CSV files
uv run python -m pipeline.step02_load_raw          # loads the CSV files into DuckDB
uv run python -m pipeline.step03_check_intervals   # prints the first 50 and last 50 payments and a summary
```

## Steps so far

| Step | Files | What it does |
|---|---|---|
| 01 | `pipeline/step01_fetch_funding.py`, `funding_carry/hyperliquid.py` | Downloads all funding payments for BTC and ETH and saves them as CSV files |
| 02 | `pipeline/step02_load_raw.py` | Loads the CSV files into the DuckDB table `raw_funding` |
| 03 | `pipeline/step03_check_intervals.py`, `sql/step03_funding_gaps.sql` | Measures the hours between payments and prints a summary |

## Folder layout

- `funding_carry/` holds code that other files import, such as the Hyperliquid API client.
- `pipeline/` holds the numbered steps that you run, in order.
- `sql/` holds the SQL queries, numbered like the steps.
- `tests/` holds the tests, including one that checks the strategy never uses future data.
- `docs/` holds the build log and, later, the final report.
- `data/` holds the downloaded CSV files and the database. It is not stored in git.

## Plan

- Keep all data in DuckDB and use SQL and Python together.
- Build the strategy, the costs and the profit calculation as separate parts, with a test that the strategy never sees the future.
- Split the history by time into a part for building the strategy and a part for testing it.
- Try different settings and keep a log of every variant tried.
- Write a report with profit, Sharpe ratio, worst drop, a confidence range and a section on the limits of the test.

## Status

Data stage: steps 01 to 03 are done. Next is step 04, the clean funding table.

## Sources

- Hyperliquid docs on funding: https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding
- Public notes that list the same 8-hour to hourly switch: https://github.com/JohnGavin/historical/issues/1072