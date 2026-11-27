# Build log

One entry per step. Each entry says what we did, how to run it, what came out, and what we decided.

## Step 01: download the funding history from Hyperliquid

- **Goal:** get every funding payment for BTC and ETH and save it exactly as received.
- **Files:** `funding_carry/hyperliquid.py` talks to the API. `pipeline/step01_fetch_funding.py` decides which coins and which dates, and where to save.
- **Run:** `uv run python -m pipeline.step01_fetch_funding`
- **How it works:** one request returns at most 500 payments, so the code asks again and again. After each answer it notes the time of the last payment and asks for payments starting 1 millisecond after that. The 1 millisecond stops the last payment from coming twice. When the API answers with an empty list, we have everything.
- **Rate limit:** the API only allows so many requests per minute. The code waits 2.5 seconds between requests. If the API still says "too many requests", the code waits longer and tries again. We chose this after reading the rate limit section of the Hyperliquid docs.
- **Output:** `data/raw/funding_BTC.csv` and `data/raw/funding_ETH.csv`, 30,520 rows each, with the columns `coin`, `fundingRate`, `premium` and `time` (time in milliseconds).
- **Range:** from 2023-05-12 00:00 UTC to 2026-11-27 09:00 UTC.
- **Commits:** 2f16da0 (first commit of the repo), 37d31dc (the downloader).

**Decisions**
- We keep the downloaded files untouched. If we make a mistake in cleaning, we can start again without downloading.
- Timestamps are off by a few milliseconds (for example .048 and .388). We round them to the hour when we clean.

## Step 02: load the CSV files into DuckDB

- **Goal:** put both files into one table, so we can ask questions with SQL.
- **File:** `pipeline/step02_load_raw.py`
- **Run:** `uv run python -m pipeline.step02_load_raw`
- **How it works:** one SQL command reads both CSV files and stacks them into a table called `raw_funding`. The `coin` column tells which rows are BTC and which are ETH. Running it again rebuilds the table.
- **Output:** the file `data/funding.duckdb` with the table `raw_funding`, 61,040 rows (30,520 per coin).
- **Commit:** b008cca.

**Decisions**
- We use DuckDB because it runs inside our Python program, keeps everything in one file and needs no server.
- The CSV files stay as the original download. The DuckDB table is a copy we can rebuild any time.

## Restructure: shared code, steps and SQL in separate folders

- `funding_carry/` holds code that other files import. `pipeline/` holds the numbered steps we run. `sql/` holds the SQL files.
- The step files are numbered, so the folder listing shows the order in which things happen.
- Commit: 71c908f.

## Step 03: check the time between payments

- **Goal:** before we calculate any yield, find out how far apart the payments are and whether any are missing or doubled. The Hyperliquid docs say funding is paid hourly, but the first rows looked 8 hours apart, so we checked the data and did not assume.
- **Files:** `sql/step03_funding_gaps.sql` and `pipeline/step03_check_intervals.py`.
- **Run:** `uv run python -m pipeline.step03_check_intervals`
- **How it works:**
  - The SQL file makes a view called `funding_gaps`. A view is a saved query that we can use like a table.
  - For each payment it finds the time of the previous payment of the same coin (the SQL function is `LAG`).
  - It subtracts the two times to get `gap_hours`, and rounds to whole hours so that millisecond noise disappears. A `gap_hours` of 8 means 8 hours since the previous payment.
  - The script prints the first 50 payments, the last 50 payments, and a summary. The summary puts payments with the same coin and the same `gap_hours` into one group and prints one line per group.

**Result for BTC** (ETH has the same counts and dates)

| gap_hours | Payments | From | To | What it means |
|---|---|---|---|---|
| empty | 1 | 2023-05-12 00:00 | 2023-05-12 00:00 | The first payment has no previous payment |
| 8 | 81 | 2023-05-12 08:00 | 2023-06-08 00:00 | The 8-hourly period |
| 1 | 30,435 | 2023-06-08 01:00 | 2026-11-27 09:00 | The hourly period |
| 2 | 3 | 2023-07-02 21:00 | 2024-08-15 14:00 | A payment came 2 hours after the previous one, so one hourly payment is missing before each of these |

The counts add up: 1 + 81 + 30,435 + 3 = 30,520, which is the number of rows in each CSV file.

**What the data shows (timeline)**
- **12 May 2023, 00:00 UTC:** the first funding payment in the API, for BTC and ETH.
- **12 May to 8 June 2023:** one payment every 8 hours, 82 payments in 27 days. BTC funding is negative for the first 16 payments (until 17 May).
- **8 June 2023:** the last 8-hour payment is at 00:00 and the first hourly payment is at 01:00. After that, payments come every hour.
- **Payment size:** at the same moment, the size of the rates changes. In a quiet market the 8-hourly rate is 0.0001 per payment and the hourly rate is 0.0000125, one eighth. Both give 0.0003 a day, which is 0.03%. In a year that is about 10.95% without compounding. The Hyperliquid docs say 11.6%, and by our calculation that is the same rate compounded every hour. The middle ETH rate agrees: 0.000088 in the 8-hour group and 0.000013 in the hourly group.
- **Missing payments:** from 8 June 2023 to 27 Nov 2026 there should be 30,441 payments and there are 30,438, so 3 are missing. The dates are the same for BTC and ETH. The first missing payment is the one at 20:00 on 2 July 2023, the last is on 15 August 2024, and the third is between them.
- **Late payment:** one payment arrived 23 minutes late (2023-05-23 at 08:23). Rounding to the hour fixes this.
- **Duplicates:** none. No payment has a gap of 0 hours.
- **Negative funding:** besides the start of the data, BTC funding is negative on 26 Nov 2026 from 11:00 to 18:00. In those times the carry trade pays funding. This is the case our question asks about.
- **27 Nov 2026, 09:00 UTC:** the latest payment in our data.

**Checked against other sources**
- The Hyperliquid docs say funding is paid every hour, at one eighth of a rate that is calculated for 8 hours.
- Another person's public notes list the same switch: 82 payments with 81 gaps from 12 May to 8 June 2023, then hourly from 01:00 on 8 June. This matches our data.
- We found no official note about when or why the interval changed.
- One article says the rate was shown as an 8-hour rate at the start, and that the formula was different then (the old limit was 0.0003, now 0.0005). So early and later rates may not be fully comparable. This comes from one article, so we treat it as a point for the limits section, not as a fact.
- We found nothing about the 3 missing payments. A list of past Hyperliquid incidents has nothing on those dates, and the list may not be complete.
- Hyperliquid's mainnet alpha started in February 2023, so our data starts about 3 months after launch.

**Decisions for step 04**
- We do not change the size of the rates between the two periods. We calculate income as the rate times the number of payments per day: 3 in the 8-hourly period and 24 in the hourly period.
- We round the times to the hour and add a column with the number of payments per day.
- We decide what to do with the 27 early 8-hourly days and with the 3 missing payments, and we write the choice down. They are a very small part of the 3.5 years.
- Commit: see `git log`.

## Sources

- Hyperliquid docs on funding: https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding
- Public notes that list the same 8-hour to hourly switch: https://github.com/JohnGavin/historical/issues/1072
- Article on the funding formulas over time: https://medium.com/@joaotx/inside-the-perpetual-the-mechanics-of-funding-rates-3896384695c7
- Past incident list: https://hyperliquid-co.gitbook.io/wiki/introduction/roadmap/incident
- Launch timeline: https://coinmarketcap.com/academy/it/article/what-is-hyperliquid