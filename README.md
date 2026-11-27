# funding-carry-backtest

**Question:** Would the delta-neutral funding carry used in NovaSIP (long spot, short perpetual) have earned its advertised yield on real Hyperliquid history, after fees and slippage, and what happened when funding turned negative?

This is a standalone repo. It follows from the NovaSIP project in thinking, not in code.

## How the data flows

```
Hyperliquid public info API
        │  step 01: POST /info, type "fundingHistory", 500 records per request
        ▼
data/raw/funding_BTC.csv, funding_ETH.csv     raw download, never edited
        │  step 02: DuckDB read_csv
        ▼
data/funding.duckdb  →  table raw_funding     61,040 rows (30,520 per coin)
        │  step 03 (next): SQL checks on payment spacing, gaps, duplicates
        ▼
clean funding table → signal → costs → PnL → metrics → report
```

Data as of 27 Nov 2026: BTC and ETH funding payments from 12 May 2023 to 27 Nov 2026.

## Run it

From the repo root:

```
uv sync
uv run python -m pipeline.step01_fetch_funding   # about 5 min: downloads, saves CSVs
uv run python -m pipeline.step02_load_raw        # loads CSVs into DuckDB, prints a summary
```

## Steps so far

| Step | File | What it does | Output |
|---|---|---|---|
| 01 | `pipeline/step01_fetch_funding.py` (uses `funding_carry/hyperliquid.py`) | Downloads the full funding history for BTC and ETH, page by page | `data/raw/funding_<coin>.csv` |
| 02 | `pipeline/step02_load_raw.py` | Loads the CSVs into DuckDB and prints rows per coin with first and last payment | `data/funding.duckdb`, table `raw_funding` |

The detailed step-by-step log, with outputs and decisions, is in [`docs/build_log.md`](docs/build_log.md).

## Folder layout

```
funding_carry/    reusable code, imported by the steps (API client, later signal, costs, PnL, metrics)
pipeline/         runnable steps, numbered in order
sql/              SQL queries, numbered like the steps (added from step 03)
tests/            tests, including a look-ahead check
docs/             build log and, later, the report
data/             raw CSVs and the DuckDB file (not in git)
```

## Planned approach

- Data in DuckDB; ingest, clean, SQL and Python analysis as one pipeline.
- Signal, costs and PnL as separate modules, with a test that the signal never sees the future.
- In-sample and out-of-sample split by time.
- Sensitivity grid and a log of every variant tried.
- Report with PnL, Sharpe, drawdown, confidence interval and a limits section.

## Status

Phase 1, data ingestion: steps 01 and 02 done. Next is step 03, SQL checks on the raw table. The first payments are 8 hours apart, and step 03 finds out when and whether the spacing changes, since that decides how funding rates are annualised.