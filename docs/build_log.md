# Build log

One entry per step. Each entry says what we did, how to run it, what came out, and what we decided. New steps are added at the bottom.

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
- **Commit:** 2aa696c.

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
- **Missing payments:** from 8 June 2023 to 27 Nov 2026 there should be 30,441 payments and there are 30,438, so 3 are missing. The dates are the same for BTC and ETH, so it looks like something on the exchange side. We don't know the cause. Step 04 found the exact times: 20:00 on 2 July 2023, 20:00 on 23 August 2023 and 13:00 on 15 August 2024.
- **Late payment:** one payment arrived 23 minutes late (2023-05-23 at 08:23). Rounding to the hour fixes this.
- **Duplicates:** none. No payment has a gap of 0 hours.
- **Negative funding:** besides the start of the data, BTC funding is negative on 26 Nov 2026 from 11:00 to 18:00. In those times the carry trade pays funding. This is the case our question asks about.
- **27 Nov 2026, 09:00 UTC:** the latest payment in our data.

**Checked against other sources**
- The Hyperliquid docs say funding is paid every hour, at one eighth of a rate that is calculated for 8 hours (https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding).
- Another person's public notes list the same switch: 82 payments with 81 gaps from 12 May to 8 June 2023, then hourly from 01:00 on 8 June. This matches our data (https://github.com/JohnGavin/historical/issues/1072).
- We found no official note about when or why the interval changed.
- One article says the rate was shown as an 8-hour rate at the start, and that the formula was different then (the old limit was 0.0003, now 0.0005). So early and later rates may not be fully comparable. This comes from one article, so we treat it as a point for the limits section, not as a fact (https://medium.com/@joaotx/inside-the-perpetual-the-mechanics-of-funding-rates-3896384695c7).
- We found nothing about the 3 missing payments. A list of past Hyperliquid incidents has nothing on those dates, and the list may not be complete (https://hyperliquid-co.gitbook.io/wiki/introduction/roadmap/incident).
- Hyperliquid's mainnet alpha started in February 2023, so our data starts about 3 months after launch (https://coinmarketcap.com/academy/it/article/what-is-hyperliquid).

## Step 04: build the clean funding table

- **Goal:** make one table that the calculations can trust. The raw table stays as it is, and the clean table is built from it.
- **Files:** `sql/step04_clean_funding.sql` builds the table. `pipeline/step04_clean_funding.py` runs it and prints checks.
- **Run:** `uv run python -m pipeline.step04_clean_funding`
- **Output:** the table `clean_funding` in `data/funding.duckdb`, next to `raw_funding` and the view `funding_gaps`.
- **Commits:** ec57479 (the step), and a later docs commit that added the example below.

**Where the data is at this point**
- Step 02 copied the CSV files into the table `raw_funding`. Nothing was changed.
- Step 03 made the view `funding_gaps`. A view only shows the same data with extra columns (the time since the previous payment). It changes nothing. It is how we found the problems below.
- Step 04 builds a new table, `clean_funding`. `raw_funding` is not touched.

**The problems in the raw table**
1. **Untidy times.** A payment for 16:00 is stored as `16:00:00.159`, and one is stored as `08:23:53.040`. Later we want to match funding with prices hour by hour, and times like these would not match.
2. **Two spacings in one table.** Early payments come every 8 hours and are 8 times larger. Later payments come every hour. Mixing them in one average would give wrong numbers.
3. **Missing payments leave no trace.** An hour that was skipped has no row, so nothing warns us. A calculation using "the previous row" would jump 2 hours without anyone noticing.

**Example with 10 rows** (made-up numbers with the same problems as the real table, which has 30,520 rows per coin)

`raw_funding` as downloaded:

| # | time paid | funding rate | what step 03 shows |
|---|---|---|---|
| 1 | 7 Jun 08:00:00 | 0.0001 | |
| 2 | 7 Jun 16:23:53 | 0.0001 | gap 8 h (really 8.4) |
| 3 | 8 Jun 00:00:00 | 0.0001 | gap 8 h (really 7.6) |
| 4 | 8 Jun 01:00:00 | 0.0000125 | gap 1 h, hourly starts |
| 5 | 8 Jun 02:00:00 | 0.0000125 | gap 1 h |
| 6 | 8 Jun 03:00:00 | 0.0000125 | gap 1 h |
| 7 | 8 Jun 05:00:00 | 0.0000125 | **gap 2 h, so 04:00 is missing** |
| 8 | 8 Jun 06:00:00 | 0.0000125 | gap 1 h |
| 9 | 8 Jun 07:00:00 | 0.0000125 | gap 1 h |
| 10 | 8 Jun 08:00:00 | 0.0000125 | gap 1 h |

`clean_funding` after step 04:

| # | slot | funding rate | hours covered | is_missing |
|---|---|---|---|---|
| 1 | 7 Jun 08:00 | 0.0001 | 8 | False |
| 2 | 7 Jun 16:00 | 0.0001 | 8 | False |
| 3 | 8 Jun 00:00 | 0.0001 | 8 | False |
| 4 | 8 Jun 01:00 | 0.0000125 | 1 | False |
| 5 | 8 Jun 02:00 | 0.0000125 | 1 | False |
| 6 | 8 Jun 03:00 | 0.0000125 | 1 | False |
| **7** | **8 Jun 04:00** | **empty** | 1 | **True** |
| 8 | 8 Jun 05:00 | 0.0000125 | 1 | False |
| 9 | 8 Jun 06:00 | 0.0000125 | 1 | False |
| 10 | 8 Jun 07:00 | 0.0000125 | 1 | False |
| 11 | 8 Jun 08:00 | 0.0000125 | 1 | False |

What changed, problem by problem:
- **Untidy times:** row 2 was paid at 16:23:53 and now sits in the 16:00 slot.
- **Two spacings:** we kept both. Each row now says how many hours it covers (`hours_covered`). We did not turn 8-hour rows into 8 hourly rows, because that would invent 7 payments we never saw.
- **Missing payment:** a new row 7 appears for 04:00, with an empty rate and `is_missing = True`.
- **Row count:** 10 rows became 11. Nothing was removed. In the real table, 30,520 rows became 30,523 per coin.

**How it works**
1. The real payments get their times rounded to the nearest hour. We add 30 minutes and then cut off the minutes, so `08:23:53` becomes `08:00`.
2. The SQL lists every payment time that should exist: every 8 hours from 12 May to 8 June 2023, then every hour. The dates come from the step 03 findings.
3. For each coin, it pairs every payment time with the real payment at that time (a LEFT JOIN). If there is no real payment, the columns stay empty, and that row is marked missing.
4. It cuts the list at the last real payment.

**How to compare rows and venues.** We never compare the average of payments, because an 8-hour payment and a 1-hour payment are different sizes. We compare income per time:
- yield per day = sum of rates ÷ hours covered × 24
- yield per year = yield per day × 365

Check on the example: three 8-hour rows of 0.0001 cover 24 hours and give 0.0003 a day. Hourly rows of 0.0000125 give 0.0000125 × 24 = 0.0003 a day. The same.

A venue that pays every 8 hours (Binance, for example) gets the same table shape with `hours_covered = 8` on every row, so the same formula compares it fairly. Before comparing, we still check for each venue: the same dates, what its rate means (per 8 hours or per hour), and how the rate is capped.

**Checks and results**

| Check | Result |
|---|---|
| Rows per coin | 30,523 for BTC and for ETH |
| Real payments | 30,520 per coin, which equals the raw rows, so nothing was lost |
| Missing payments | 3 per coin, 30,520 + 3 = 30,523 |
| Rows by length (BTC) | 82 rows with `hours_covered` 8 and 30,441 rows with 1 |
| Duplicate times | 0 |

The 3 missing payments, the same for BTC and ETH: 2023-07-02 20:00, 2023-08-23 20:00 and 2024-08-15 13:00.

**Decisions**
- **The 27 early 8-hourly days are kept**, marked `hours_covered = 8`. Nothing is lost and nothing is invented. One article says the formula was different in that period, so the main backtest starts on 8 June 2023, and the limits section will say so.
- **The 3 missing payments are added as empty rows** marked `is_missing`. In the clean table the rate stays empty. We do not guess a rate there.
- **Missing payments count as zero income in the calculations.** The hour stays in the time covered, so the yield is slightly understated. This is the cautious choice, and we use the same rule for every venue. Funding is almost certainly paid every hour, so zero is an assumption, not a fact. The effect is about 3 hours out of 30,441, roughly 0.001 percentage points of yield on BTC. In the 10-row example the same rule moves the daily yield from 0.0003 to 0.0002625, a big change on a tiny sample, but not on the real table.
- **The raw table is kept.** If anything looks wrong in the clean table, we can compare it with the original.

## Step 05: always-on carry (gross yield)

- **Goal:** find out what the carry would have earned if we had held it every hour, with no rule and no costs. Later steps (costs, a rule) start from this.
- **Files:** `sql/step05_carry_always_on.sql` builds the table. `pipeline/step05_carry_always_on.py` runs it, prints the results and saves a chart.
- **Run:** `uv run python -m pipeline.step05_carry_always_on`
- **Output:** the table `carry_always_on` in `data/funding.duckdb` (61,046 rows, 30,523 per coin), the printed tables below, and the chart `docs/figures/step05_cumulative_funding.png`.

**The idea.** Hold $1 of the coin and short $1 of its perp, every hour. The two price moves cancel, so funding is the only thing left. Each hour we earn the funding rate, or pay it if it is negative.

**How it works** (rates in % of notional, the 3rd payment is missing)

| Hour | Funding rate | `income` | `cumulative_income` | Highest so far | `drawdown` |
|---|---|---|---|---|---|
| 1 | +0.00125 | +0.00125 | 0.00125 | 0.00125 | 0 |
| 2 | +0.00125 | +0.00125 | 0.00250 | 0.00250 | 0 |
| 3 | empty | 0 | 0.00250 | 0.00250 | 0 |
| 4 | −0.00250 | −0.00250 | 0.00000 | 0.00250 | −0.00250 |
| 5 | +0.00125 | +0.00125 | 0.00125 | 0.00250 | −0.00125 |
| 6 | +0.00125 | +0.00125 | 0.00250 | 0.00250 | 0 |

- `income` is the funding rate of that hour, and 0 if the payment is missing.
- `cumulative_income` is the running total (a window function: `SUM(...) OVER (PARTITION BY coin ORDER BY paid_at)`).
- `drawdown` is the running total minus the highest value so far (`MAX(...) OVER`). The start counts as 0, so a loss at the start also shows.
- Yield per year = earned ÷ days covered × 365, where days covered = the sum of `hours_covered` ÷ 24.

**Checks**
- The new table has as many rows as `clean_funding`: 61,046 = 2 × 30,523, so nothing was lost.
- 48.57 ÷ 1,295.7 days × 365 = 13.68%, the same as the printed value for BTC over all history.
- Days covered: 30,441 hourly payments ÷ 24 = 1,268.4, plus 82 early payments × 8 ÷ 24 = 27.3, gives 1,295.7.

**Result** (as of 27 Nov 2026, gross, in % of notional)

All history (from 12 May 2023, includes the early 8-hour period):

| Coin | Days | Earned | Yield per year | Negative payments |
|---|---|---|---|---|
| BTC | 1,295.7 | 48.57 | 13.68 | 3,872 |
| ETH | 1,295.7 | 48.72 | 13.72 | 4,179 |

Hourly period only (from 8 Jun 2023):

| Coin | Days | Earned | Yield per year | Negative payments |
|---|---|---|---|---|
| BTC | 1,268.4 | 49.21 | 14.16 | 3,816 |
| ETH | 1,268.4 | 49.15 | 14.14 | 4,145 |

Per calendar year (2023 and 2026 are partial years, so look at the days):

| Coin | Year | Days | Earned | Yield per year | Negative payments |
|---|---|---|---|---|---|
| BTC | 2023 | 234.3 | 8.68 | 13.52 | 1,143 |
| BTC | 2024 | 366.0 | 24.20 | 24.14 | 339 |
| BTC | 2025 | 365.0 | 10.63 | 10.63 | 783 |
| BTC | 2026 | 330.4 | 5.06 | 5.59 | 1,607 |
| ETH | 2023 | 234.3 | 12.89 | 20.08 | 623 |
| ETH | 2024 | 366.0 | 22.11 | 22.05 | 608 |
| ETH | 2025 | 365.0 | 8.53 | 8.53 | 1,457 |
| ETH | 2026 | 330.4 | 5.19 | 5.73 | 1,491 |

Worst drop of the running total: BTC −1.120 on 2023-09-18 10:00, ETH −0.937 on 2023-05-31 08:00 (in % of notional).

**What the numbers show**
- The yield is positive in every year and lower in the later years: BTC 24.14% in 2024, 10.63% in 2025, 5.59% in 2026.
- About 1 hour in 8 had negative funding.
- These numbers are gross, so costs can only lower them.

**Decisions**
- **A missing payment counts as zero income**, and its hour stays in the time covered. This slightly understates the yield. It is the cautious choice, and we use the same rule for every venue.
- **The main number is the hourly period (from 8 June 2023).** The early 8-hour period may have used a different formula, so we report it separately.
- **Everything is a percentage of notional**, not of total capital. Real capital is split between the coin and the short's margin, so the return on capital is lower. The costs step will model this.
- **No prices yet.** The price moves cancel in a delta-neutral position.

**Limits**
- No fees, no slippage, no capital split.
- Hyperliquid only.
- The running total does not show how long a bad stretch lasts. A later metrics step will measure that.
- Commit: see `git log`.