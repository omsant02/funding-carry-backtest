# Build log

One entry per step, in order: what we did, how to run it, what came out, and what we decided.

## Step 01: download funding history from Hyperliquid

- **Goal:** get every funding payment for BTC and ETH, saved raw.
- **Files:** `funding_carry/hyperliquid.py` (talks to the API), `pipeline/step01_fetch_funding.py` (the job: which coins, from when, where to save).
- **Run:** `uv run python -m pipeline.step01_fetch_funding`
- **How it works:** one request returns at most 500 records, so the code loops. It asks from a `cursor` time, appends the page, then sets `cursor = last record time + 1 ms` and asks again until the server returns an empty list. The +1 ms stops the boundary record repeating.
- **Rate limit:** 2.5 s pause between pages, plus a retry with growing waits on HTTP 429. Chosen after reading the rate-limit section of the Hyperliquid docs.
- **Output:** `data/raw/funding_BTC.csv` and `data/raw/funding_ETH.csv`, 30,520 rows each, columns `coin, fundingRate, premium, time` (time in ms).
- **First rows (BTC):** rate -0.0006133368 at 1683849600048, then -0.000745027, then -0.0008179771.
- **Range:** 2023-05-12 00:00:00.048 UTC to 2026-11-27 09:00:00.020 UTC.
- **Commits:** 2f16da0 (initial repo), 37d31dc (downloader).

**Decisions and observations**
- The raw layer is saved untouched, so cleaning never needs another download.
- Timestamps carry millisecond noise (.048, .388, .253) and must be rounded to the hour when cleaning.
- The first timestamps are about 8 hours apart, not 1 hour. Row counts suggest hourly payments later (30,520 rows versus about 31,090 if hourly throughout), but this is an inference to verify in step 03.
- Why it matters: 8-hourly rates annualise with x3x365, hourly rates with x24x365. Mixing them would be wrong by a factor of 8.

## Step 02: load the raw CSVs into DuckDB

- **Goal:** put both CSVs in one queryable table so we can check the data with SQL.
- **File:** `pipeline/step02_load_raw.py`
- **Run:** `uv run python -m pipeline.step02_load_raw`
- **How it works:** `CREATE OR REPLACE TABLE raw_funding AS SELECT * FROM read_csv('data/raw/funding_*.csv')` stacks both files into one table. The `coin` column says which rows are BTC or ETH. Re-running rebuilds the table.
- **Output:** `data/funding.duckdb`, table `raw_funding`, 61,040 rows.
- **Check printed:** BTC 30,520 rows and ETH 30,520 rows, both from 2023-05-12 00:00:00.048 to 2026-11-27 09:00:00.020.
- **Commit:** b008cca.

**Decisions**
- DuckDB: SQL engine inside the Python process, one file, no server. The CSVs stay as the original download, and the DuckDB file is a working copy that can be rebuilt from them.

## Restructure: library code versus runnable steps

- `funding_carry/` holds reusable code that is imported. `pipeline/` holds numbered steps that are run.
- Step files moved from `funding_carry/` to `pipeline/` and were renamed `stepNN_...`, so the folder listing reads as the flow.
- Run commands now use `python -m pipeline.stepNN_name`.
- README rewritten with the data flow and run commands, and this log started.