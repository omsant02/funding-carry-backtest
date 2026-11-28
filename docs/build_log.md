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
- **Commit:** a6bd673.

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

## Step 06: costs and capital

- **Goal:** take the gross yield from step 05 and subtract what it costs to run the trade, then divide by the cash it needs. The answer is the yield on the cash you lock up.
- **Files:** `funding_carry/costs.py` holds the fee numbers and the cost of one round trip. `sql/step06_carry_totals.sql` totals the income per coin and year. `pipeline/step06_net_carry.py` runs it and prints the tables.
- **Run:** `uv run python -m pipeline.step06_net_carry`
- **Output:** the table `carry_totals` in `data/funding.duckdb` and the printed tables below.
- **Commit:** c7beb9f.

**Words used in this step**

| Word | Meaning |
|---|---|
| Notional | The dollar size of the position, for example $1,000 of coin and a $1,000 short. It is not your total cash. |
| Margin | The cash locked up to hold the short. At 5x it is 1/5 of the notional. |
| Capital | The cash you lock up: notional plus margin. At 2x, 5x and 10x it is 1.5, 1.2 and 1.1 times the notional. |
| Basis point (bps) | 0.01%. 5 bps = 0.05%. |
| Taker | An order that takes liquidity from the book. Costs more than a maker order. We use taker rates, the cautious case. |
| Slippage | Getting a slightly worse price than the screen shows. |

**Where the numbers come from**

| Cost | Value | Source |
|---|---|---|
| Perps taker fee | 0.045% | Hyperliquid fees page, base rate, read on 28 Nov 2026 |
| Spot taker fee | 0.070% | The same page |
| Slippage | 0, 5 and 10 bps per trade | Our assumption, not in the docs |
| Leverage of the short | 2x, 5x and 10x | Our assumption. 5x is the base case. |

One round trip is 4 trades: buy the coin, short the perp, sell the coin, buy back the perp. Fees are 2 × (0.070% + 0.045%) = 0.23% of notional.

**How it works**
1. The SQL file adds up `income` and `hours_covered` from `carry_always_on` per coin and year. It only uses payments from 8 June 2023, so every row covers one hour.
2. The Python file adds the years together to get one total per coin.
3. It subtracts the cost of one round trip from the total earned. The cost is paid once, because the always-on carry opens once and closes once.
4. It turns the net total into a yearly number: net total ÷ days × 365.
5. It divides by the capital needed (1 + 1/leverage) to get the yield on the cash you lock up.

**Worked example** (BTC, 5 bps slippage, 5x)

| Step | Calculation | Result |
|---|---|---|
| Gross earned in total | from step 05 | 49.21% of notional |
| Fees, 4 trades | 2 × (0.070% + 0.045%) | 0.23% |
| Slippage, 4 trades | 4 × 0.05% | 0.20% |
| Total cost | 0.23% + 0.20% | 0.43% |
| Net earned in total | 49.21% − 0.43% | 48.78% |
| Net yield per year on notional | 48.78% ÷ 1,268.4 days × 365 | 14.04% |
| Capital needed at 5x | 1 + 1/5 | 1.20 |
| Net yield per year on capital | 14.04% ÷ 1.20 | 11.70% |

**Units.** The total earned (49.21%) covers the whole 1,268.4 days. The yield (14.16%) is per year. A one-off cost is a total, so it must be subtracted from the total first, or first converted to a yearly number (0.43% ÷ 1,268.4 × 365 = 0.124% a year). Both give 14.04%. Subtracting 0.43 directly from a yearly 14.16 would mix the two units.

**Which dates.** The data starts on 12 May 2023. The main backtest starts on 8 June 2023, when hourly payments begin, because the early 8-hour period may have used a different formula. Step 05's "all history" rows and its per-year table use 12 May. Step 06 uses only 8 June. So 2024, 2025 and 2026 are the same in both steps, and 2023 differs: BTC 13.52% in step 05, 16.44% in step 06. The first 16 early BTC payments were negative, which pulled step 05's 2023 down.

**Checks**
- Gross earned over the hourly period matches step 05: BTC 49.21%, ETH 49.15%, 1,268.4 days.
- Cost of one round trip: 0.23% at 0 bps, 0.43% at 5 bps, 0.63% at 10 bps.
- The BTC row with 5 bps and 5x gives 14.04% and 11.70%, the same as the hand calculation above.

**Result: cost of one round trip** (in % of notional)

| Slippage per trade | Fees | Slippage (4 trades) | Total |
|---|---|---|---|
| 0 bps | 0.23% | 0.00% | 0.23% |
| 5 bps | 0.23% | 0.20% | 0.43% |
| 10 bps | 0.23% | 0.40% | 0.63% |

**Result: net yield, whole hourly period (8 Jun 2023 to 27 Nov 2026), per year**

| Coin | Slippage (bps) | Leverage | Capital needed | Gross yield (%) | Net yield on notional (%) | Net yield on capital (%) |
|---|---|---|---|---|---|---|
| BTC | 0 | 2 | 1.5 | 14.16 | 14.10 | 9.40 |
| BTC | 0 | 5 | 1.2 | 14.16 | 14.10 | 11.75 |
| BTC | 0 | 10 | 1.1 | 14.16 | 14.10 | 12.81 |
| BTC | 5 | 2 | 1.5 | 14.16 | 14.04 | 9.36 |
| BTC | 5 | 5 | 1.2 | 14.16 | 14.04 | 11.70 |
| BTC | 5 | 10 | 1.1 | 14.16 | 14.04 | 12.76 |
| BTC | 10 | 2 | 1.5 | 14.16 | 13.98 | 9.32 |
| BTC | 10 | 5 | 1.2 | 14.16 | 13.98 | 11.65 |
| BTC | 10 | 10 | 1.1 | 14.16 | 13.98 | 12.71 |
| ETH | 0 | 2 | 1.5 | 14.14 | 14.08 | 9.38 |
| ETH | 0 | 5 | 1.2 | 14.14 | 14.08 | 11.73 |
| ETH | 0 | 10 | 1.1 | 14.14 | 14.08 | 12.80 |
| ETH | 5 | 2 | 1.5 | 14.14 | 14.02 | 9.35 |
| ETH | 5 | 5 | 1.2 | 14.14 | 14.02 | 11.68 |
| ETH | 5 | 10 | 1.1 | 14.14 | 14.02 | 12.74 |
| ETH | 10 | 2 | 1.5 | 14.14 | 13.96 | 9.31 |
| ETH | 10 | 5 | 1.2 | 14.14 | 13.96 | 11.63 |
| ETH | 10 | 10 | 1.1 | 14.14 | 13.96 | 12.69 |

How to read the three yield columns: `gross` is before costs, on the notional. `net on notional` is after costs, on the notional. `net on capital` is the same net, divided by the capital needed. The gross column is the same in every row of a coin.

**Result: per year, on capital at 5x** (fees are one-off, so they are not spread over the years; 2023 starts on 8 June)

| Coin | Year | Days | Gross yield (%) | Yield on capital (%) |
|---|---|---|---|---|
| BTC | 2023 | 207.0 | 16.44 | 13.70 |
| BTC | 2024 | 366.0 | 24.14 | 20.11 |
| BTC | 2025 | 365.0 | 10.63 | 8.86 |
| BTC | 2026 | 330.4 | 5.59 | 4.66 |
| ETH | 2023 | 207.0 | 23.48 | 19.57 |
| ETH | 2024 | 366.0 | 22.05 | 18.37 |
| ETH | 2025 | 365.0 | 8.53 | 7.11 |
| ETH | 2026 | 330.4 | 5.73 | 4.78 |

**Result: the same in dollars** ($1,000 of coin, a $1,000 short, 5x, 5 bps slippage, 1,268.4 days)

| Coin | Capital | Gross earned | Costs | Net earned |
|---|---|---|---|---|
| BTC | $1,200 | $492.14 | $4.30 | $487.84 |
| ETH | $1,200 | $491.47 | $4.30 | $487.17 |

**What the numbers show**
- Fees and slippage together take about 0.12 percentage points a year off the yield on notional. Slippage from 0 to 10 bps changes the net yield by about 0.12 points. For a carry that opens and closes once, costs are small.
- The capital split matters more. It turns 14% on notional into about 11.7% on capital at 5x.
- Leverage changes the yield on capital a lot (BTC 9.36% at 2x, 12.76% at 10x, with 5 bps), but a higher leverage also means a smaller price rise can liquidate the short.
- The yield falls over time. On capital at 5x, BTC earned 20.11% in 2024, 8.86% in 2025 and 4.66% in 2026.

**Decisions**
- **Taker fees are used,** the cautious case. Maker orders would be cheaper (0.110% per round trip) but are not guaranteed to fill.
- **Base rates are used,** not volume discounts or staking discounts. A small account sits at the base tier.
- **The base case is 5 bps slippage and 5x leverage,** a middle choice. The other levels are shown next to it.
- **The cost is charged once,** for one round trip over the whole period. When a strategy rule trades many times, the cost function in `funding_carry/costs.py` will be used for each round trip.
- **Results are shown as percentages of notional.** The $1,000 example is only for illustration, because the percentages do not depend on the amount. Slippage would grow with a larger size.

**Limits**
- **Liquidation of the short is not modelled,** because we have no price data. If the price rises a lot, the short's margin can run out. A rough estimate (not tested): at 10x a rise of about 9% could do it (10% margin minus about 1.25% maintenance margin for BTC), and at 2x about 49%.
- **The fee base is not confirmed.** The fees page does not say outright that the fee is charged on the dollar value of the trade. This is the usual way, but it is not checked against a real fill yet.
- **Spot leg in 2023:** we have not checked when spot BTC and ETH could be bought on Hyperliquid. The spot fee is Hyperliquid's, used as an assumption.
- **Slippage and leverage are assumptions,** not data.
- **Portfolio margin is not modelled.** Hyperliquid's docs describe a unified account where HYPE and BTC count as collateral and the carry trade pays interest only on the margin. The page does not say when it went live and does not mention ETH.
- Hyperliquid only.

## Step 07: comparison with alternatives

- **Goal:** the carry earned 11.70% a year on capital (BTC, 5x, step 06). Put that next to what the same dollar would have earned in three other places: Aave USDC lending, Hyperliquid's own USDC lending (Earn) and the HLP vault. This step does not change the carry, and later steps do not depend on it. Its result goes into the final report as context.
- **Files:**
  - `funding_carry/hl_info.py`: a small read-only client for the Hyperliquid info endpoint.
  - `pipeline/step07a_fetch_alternatives.py`: downloads from the Hyperliquid API.
  - `funding_carry/defillama.py`: a small client for DefiLlama's yield history, with the three pool ids.
  - `pipeline/step07b_fetch_defillama.py`: downloads from DefiLlama.
  - `funding_carry/alternatives.py`: the cleaning rules and the calculations.
  - `pipeline/step07c_compare.py`: cleans, compares and prints.
- **Run:**
  - `uv run python -m pipeline.step07a_fetch_alternatives`
  - `uv run python -m pipeline.step07b_fetch_defillama`
  - `uv run python -m pipeline.step07c_compare`
- **Output:** six raw files in `data/raw/` (`hl_spot_meta.json`, `hl_hlp_vault_details.json`, `hl_borrow_lend_reserves.json`, `defillama_hl_earn_usdc.csv`, `defillama_hl_hlp_usdc.csv`, `defillama_aave_v3_usdc_ethereum.csv`) and printed tables. Nothing is written to the database.
- **Commits:** 56b38af (the downloads, 07a and 07b), 2670414 (07c with these docs).

**Words used in this step**

| Word | Meaning |
|---|---|
| APY / APR | A yearly rate, in % a year. DefiLlama's column is called `apy`, the Hyperliquid vault field is called `apr`. We treat both as % a year and do not adjust for compounding. |
| TVL | Money in the pool. For Hyperliquid Earn the DefiLlama value looks like supplied minus borrowed: $611M supplied × (1 − 0.58 borrowed) ≈ $255M, and the file says $253M. This is our reading, not confirmed. |
| Quoted rate | A rate shown on a given day. It is not a promise, and not what was earned. |
| Realized | What the vault actually earned between two points, from its profit history. |
| Excess | Carry minus the alternative, in the same year, in percentage points. |
| Per $1 of capital | Every number in this step is % a year on one dollar of capital, so the numbers can be compared. |

**What we read before writing code** (official Hyperliquid docs, read on 28 Nov 2026)

| Page | What it says | Used for |
|---|---|---|
| Info endpoint | `vaultDetails` returns the vault's account value and profit over time (`accountValueHistory`, `pnlHistory`) for day, week, month and allTime, plus an `apr` field. | HLP history |
| Info endpoint | `borrowLendReserveState` and `allBorrowLendReserveStates` return the lending rates of today only. No history. | Today's lending rates |
| Spot info page | The token index of USDC is found in `spotMeta`, in the `tokens` list. | Index of USDC |
| Rate limits | 1,200 weight per minute per IP. Most info requests cost 20. We make 3 requests. | No problem |
| Protocol vaults | HLP provides liquidity through market making, performs liquidations, supplies USDC in Earn and accrues a part of trading fees. Deposits are locked for 4 days after the latest deposit. The page says nothing about depositor fees or how the APR is computed. | What HLP is |
| Portfolio margin | Stablecoin interest rate = 0.05 + 4.75 × max(0, utilization − 0.8) a year. USDC, USDT, HYPE and BTC can be supplied. The page names the carry trade (spot offset by a perp short) as something portfolio margin allows. No launch date. | Context only |
| Historical data | A public archive of order books, fills and funding. No lending rates and no vault performance. | We cannot get a lending history from Hyperliquid |
| Exchange endpoint | Trading actions need a signature and a nonce. Info requests do not. | Not needed |

Not read or not useful: websocket, error responses, signing details, tick and lot size, asset IDs (the notation page gave nothing on this). None of them changes a historical backtest.

**Where the numbers come from**

| Alternative | Source | History |
|---|---|---|
| Aave v3 USDC on Ethereum | DefiLlama pool `aa70268e-4b52-42bf-a116-608b370f9501` | 6 Feb 2023 to 28 Nov 2026 |
| Hyperliquid Earn (USDC) | DefiLlama pool `6cd85774-b80b-5fd4-8194-7b4126b24634`, and the API for today's rate | 21 Oct to 28 Nov 2026 |
| HLP vault | API `vaultDetails` (profit and size), and DefiLlama pool `c676790b-ba37-5aa8-9ccf-d9a533daafdc` for its daily rate | `vaultDetails`: 10 May 2023 to 28 Nov 2026, a point about every 14 days. DefiLlama: 21 Oct to 28 Nov 2026 |

The pool ids were taken from the DefiLlama pages for Hyperliquid, Hyperliquid Earn and Hyperliquid HLP. The Aave pool id is from an earlier search.

**Why DefiLlama.** The Hyperliquid API gives the lending rate of today only, and the public archive has no lending data. DefiLlama saves each pool's rate once a day. Its Hyperliquid pools were added on 21 Oct 2026, so the history is short.

**Step 07a: download from the Hyperliquid API**

Three requests: `spotMeta` (the token list), `vaultDetails` for the HLP vault `0xdfc24b077bc1425ad1dea75bcb6f8158e10df303`, and `allBorrowLendReserveStates`. The raw answers are saved untouched, then printed.

HLP block of the output:

| Line | Value | What it means |
|---|---|---|
| `USDC token index` | 0 | Found in `spotMeta`, as the docs say |
| `apr` | 0.1460 | The API's own yearly figure for HLP: 14.6% |
| `allTime` | 104 points, 2023-05-10 to 2026-11-28 | The whole history, a point about every 14 days. Value starts at 0 and ends at $151.6M. Total profit $141.2M. |
| `day`, `week`, `month` | 57, 66 and 46 points | Finer points, but only for the last day, week and month |

A rough yearly rate from the `day`, `week` and `month` rows: profit ÷ starting value, scaled to a year. That gives about 3.2%, 4.8% and 15% (our arithmetic, assuming each window's profit starts at 0, which we did not check). So HLP's rate moves a lot from window to window.

In the `month` row the vault value fell from $172.4M to $151.6M while profit was $2.2M, so about $23M was withdrawn. This is why the vault's value cannot be used as a return: deposits and withdrawals move it. The return has to come from the profit series.

Lending block (today, 28 Nov 2026):

| Token | Supply rate | Borrow rate | Utilization | Total supplied | LTV |
|---|---|---|---|---|---|
| USDC (index 0) | 2.62% | 5% | 58.3% | $611M | 0 |
| HYPE (150) | 0% | 5% | 0% | $15.9M | 0.65 |
| UBTC (197) | 0% | 5% | 0% | $3,763 | 0.50 |
| USDT0 (268) | 1.52% | 5% | 33.8% | $3.4M | 0 |
| USDH (360) | 0.58% | 5% | 12.8% | $0.14M | 0 |

The USDC supply rate (2.62%) is about 90% of borrow rate × utilization (5% × 0.583 = 2.91%). This looks like suppliers get about 90% of what borrowers pay. It is our inference, and the docs do not say it. HYPE and UBTC pay nothing because nobody borrows them.

**Step 07b: download from DefiLlama**

One daily history per pool, saved as CSV. Each row is one snapshot of the pool's yearly rate (`apy`), taken at about 23:00 UTC. `apy` equals `apyBase` and the reward columns are empty, so there are no reward tokens in the numbers.

| Pool | Rows | From | To | apy mean | median | min | max |
|---|---|---|---|---|---|---|---|
| Hyperliquid Earn USDC | 39 | 2026-10-21 | 2026-11-28 | 3.66 | 3.12 | 2.45 | 16.93 |
| HLP | 39 | 2026-10-21 | 2026-11-28 | 11.11 | 14.58 | 0.00 | 25.82 |
| Aave v3 USDC Ethereum | 1,392 | 2023-02-06 | 2026-11-28 | 4.69 | 3.81 | 0.30 | 56.68 |

**Cross-checks of DefiLlama against the API**

| Check | API | DefiLlama |
|---|---|---|
| HLP rate on 28 Nov | 14.596% | 14.592% |
| Hyperliquid Earn rate on 28 Nov | 2.62% | 2.64% |
| HLP size | $151.6M | $151.8M |

The small differences come from different timestamps (DefiLlama about 10:01 UTC, our API call about 10:37 UTC). They may also use different compounding. We did not check this. DefiLlama's HLP rate is the API's `apr` field saved once a day.

**Step 07c: clean and compare**

**Cleaning rules** (the Aave history has 1,392 days and the two Hyperliquid pools have 39, all checked the same way)

| Problem | Rule | Found |
|---|---|---|
| Two rows for the same day | Keep the last one | 0 |
| A day missing between the first and last date | Count it, change nothing | 0 |
| A day when the pool held less than $1M | Drop that day | Aave: 4 days |
| A rate of exactly 0.0 | Treat as missing, drop that day | HLP (DefiLlama): 8 days in a row, 1 to 8 Nov 2026 |
| HLP vault history: a gap between two points where the vault started under $1M | Skip that gap | 1 gap: 9 Aug 2023 (vault $0.97M, +35.8% in 14 days) |

| Pool (DefiLlama) | Rows before | Dropped: pool under $1M | Dropped: rate 0.0 | Rows after | Mean before | Mean after | Median after |
|---|---|---|---|---|---|---|---|
| Aave v3 USDC (Ethereum) | 1,392 | 4 | 0 | 1,388 | 4.69 | 4.64 | 3.81 |
| Hyperliquid Earn (USDC) | 39 | 0 | 0 | 39 | 3.66 | 3.66 | 3.12 |
| HLP vault | 39 | 0 | 8 | 31 | 11.11 | 13.98 | 16.52 |

**Which Aave days were dropped.** One was 30 Jul 2023: a pool of $196K that showed 56.68%. The yearly day counts show where the other three are. Aave 2023 went from 207 to 206 days and 2026 went from 332 to 329 days, so 3 of the 4 are in 2026, when the pool held hundreds of millions of dollars. These three look like errors in the reported pool size, not tiny pools. We did not inspect them. The effect on the yearly mean is small (2026: 3.45% before, 3.37% after).

**The 8 HLP zero days.** The rate reads exactly 0.0 from 1 to 8 Nov 2026 while the pool size looks normal (about $150M). We think this is a reporting gap, but we have not checked it, for example against the vault's profit on those days. If the zeros were real, the DefiLlama mean in the last-5-weeks table would be 11.31% and not 14.33%.

**How the HLP realized yield is computed.** `vaultDetails` gives two lists: the vault's value and its total profit so far. For each gap between two points: gap return = (profit at the end − profit at the start) ÷ vault value at the start. We use profit, not the change in value, so that deposits and withdrawals do not look like gains or losses. Per year: sum of gap returns ÷ days covered × 365, with no compounding. This is rough. A deposit or withdrawal in the middle of a 14-day gap is not seen, and a gap is counted in the year where it ends.

**Dates and units.** All rates are in % a year per $1 of capital. The carry columns are the 5x yield on capital from step 06 (`per_year`), before the one-off cost of 0.43% (about 0.47% a year over 2026's 330 days). The 2023 rows start on 8 June 2023. The carry data ends on 27 Nov 2026 and the alternatives end on 28 Nov 2026, so the 2026 day counts differ by a day or so. The last-5-weeks window starts on 22 Oct 2026, the first full day after DefiLlama's first Hyperliquid snapshot.

**Checks**
- The carry columns equal step 06's per-year table: BTC 13.70, 20.11, 8.86, 4.66 and ETH 19.57, 18.37, 7.11, 4.78.
- Aave day counts from 8 Jun 2023, before cleaning: 207, 366, 365, 332. This matches the carry's 207 days for 2023.
- The HLP vault values match the API: $151.6M in step 07a and $151.8M from DefiLlama.

**Before and after cleaning** (the same tables, first run and second run)

| Number | Before | After | Why |
|---|---|---|---|
| Aave 2023, mean of daily rates | 4.87% (207 days) | 4.62% (206 days) | The 56.68% day on a $196K pool is gone |
| Aave 2026, mean | 3.45% (332 days) | 3.37% (329 days) | Three days dropped |
| Carry − Aave 2023, BTC / ETH | +8.83 / +14.70 | +9.08 / +14.95 | Follows the Aave change |
| Carry − Aave 2026, BTC / ETH | +1.21 / +1.33 | +1.29 / +1.41 | Follows the Aave change |
| HLP DefiLlama mean, last 5 weeks | 11.31% | 14.33% | The 8 zero days are removed |
| HLP realized 2023 | 100.40% (17 gaps, 203 days) | 38.75% (16 gaps, 189 days) | The gap with a $0.97M vault is skipped |

**Result 1: carry against Aave** (Aave = average of its daily rates in the same dates as the carry)

| Year | Carry BTC | Carry ETH | Aave mean | Aave median | Carry − Aave, BTC | Carry − Aave, ETH |
|---|---|---|---|---|---|---|
| 2023 (206 days) | 13.70% | 19.57% | 4.62% | 3.21% | +9.08 | +14.95 |
| 2024 | 20.11% | 18.37% | 7.17% | 6.57% | +12.94 | +11.20 |
| 2025 | 8.86% | 7.11% | 4.12% | 3.88% | +4.74 | +2.99 |
| 2026 (329 days) | 4.66% | 4.78% | 3.37% | 3.28% | +1.29 | +1.41 |

The 5 highest Aave days after cleaning: 41.40% (2 Dec 2024, a $47M pool), 29.44% (5 Dec 2024), 21.53% (30 Mar 2024), 19.81% (8 Dec 2024) and 18.54% (14 Mar 2024). The pools held $46M to $119M, so we kept them.

**Result 2: carry against the HLP vault's realized profit**

| Year | Gaps used | Days | HLP realized | Carry BTC | Carry ETH | Carry − HLP, BTC | Carry − HLP, ETH |
|---|---|---|---|---|---|---|---|
| 2023 | 16 | 189.0 | 38.75% | 13.70% | 19.57% | −25.05 | −19.18 |
| 2024 | 28 | 357.0 | 61.67% | 20.11% | 18.37% | −41.56 | −43.30 |
| 2025 | 28 | 371.0 | 17.55% | 8.86% | 7.11% | −8.69 | −10.44 |
| 2026 | 25 | 338.4 | 10.28% | 4.66% | 4.78% | −5.62 | −5.50 |

The 5 biggest gaps since 8 Jun 2023:

| Gap ends | Days | Vault at start | Gap return | Yearly equivalent |
|---|---|---|---|---|
| 2024-01-10 | 14.0 | $11.4M | 17.84% | 465% |
| 2025-10-15 | 14.0 | $427M | 9.70% | 253% |
| 2024-03-20 | 14.0 | $69.9M | 7.17% | 187% |
| 2026-02-04 | 14.0 | $269M | 7.00% | 183% |
| 2023-11-22 | 7.0 | $7.2M | 6.27% | 326% |

We have not looked into what caused these.

**Result 3: the last 5 weeks, same dates** (22 Oct to 28 Nov 2026)

| What | Yield per year |
|---|---|
| Carry BTC, on capital (36.4 days) | 6.74% |
| Carry ETH, on capital (36.4 days) | 3.76% |
| Hyperliquid Earn, mean of daily rates | 3.66% |
| Aave USDC, mean of daily rates | 4.04% |
| HLP, mean of DefiLlama daily rates (8 zero days removed) | 14.33% |
| HLP realized, vault `month` series (starts 28 Oct) | 18.11% |

The two HLP lines differ because their windows differ. The DefiLlama rate was about 3.5% on 21 to 23 Oct and about 14.6% at the end of November.

**What the numbers show**
- The carry is above Aave in every year, and the gap gets smaller each year: 9 to 15 points in 2023, about 1.3 points in 2026. The one-off cost, spread over 2026, is about 0.47 points a year.
- The HLP vault earned more than the carry in every year on realized profit. The two are not the same kind of return: the carry is a hedged position, the vault takes market-making and liquidation risk and locks deposits for 4 days.
- HLP's rate is very unstable. The DefiLlama rate was about 3.5% in late October and about 14.6% at the end of November.
- In the last 5 weeks the carry (6.74% BTC, 3.76% ETH) was close to Aave and Hyperliquid Earn (4.04% and 3.66%), and below HLP.

**Decisions**
- **We compare against Aave, Hyperliquid Earn and HLP,** not only against one. Aave is not a Hyperliquid product, but it is the only lending history that goes back to 2023.
- **We did not search for the "best" lending market.** HyperLend, Felix and other lending apps on Hyperliquid's EVM chain were left out. That is a separate piece of work, and the best market changes quickly.
- **The cleaning rules are ours.** The $1M limit is a round number, not a tested threshold. It is used for both the DefiLlama pools and the HLP vault gaps.
- **A rate of exactly 0.0 is treated as missing,** because it lasted 8 days in a row at a normal pool size.
- **HLP realized yield is built from profit, not from value,** so that deposits and withdrawals do not count as returns.
- **Averages of daily rates stand in for earned interest.** This is a simple approximation, and we use the mean and the median side by side because spikes pull the mean up.
- **The carry is shown before the one-off cost,** the same basis as step 06's per-year table.
- **Nothing is stored.** Step 07c only prints, because later steps do not use these tables.

**Limits**
- Hyperliquid's own lending (Earn) has only 5 weeks of history from DefiLlama, and the Hyperliquid API has none. No claim about other periods.
- DefiLlama's HLP rate is the API's `apr` field saved once a day. The docs do not say how it is computed.
- HLP realized yield uses points 14 days apart. Deposits and withdrawals inside a gap are not seen. The vault was small in 2023 (under $12M until early 2024), so the 2023 figure is the least reliable.
- The 8 zero-rate HLP days and the 3 Aave days dropped in 2026 are not inspected.
- Aave is on Ethereum, not on Hyperliquid.
- The one-off 0.43% cost is not subtracted from the carry in these tables.
- Risks differ: the carry can be liquidated if the price rises (not modelled), the vault can lose money and locks deposits for 4 days, and lending carries the risk of the lending app.
- A yield comparison is not a risk-adjusted comparison. That comes with the metrics step.

## Step 08: strategy rules and the no-look-ahead test

- **Goal:** find out whether a rule that steps out of the carry when funding looks bad beats the always-on carry after costs. Step 08 uses the development period only. The test period is not read.
- **Files:**
  - `funding_carry/split.py`: the dates of the two periods, the window lengths and the thresholds. Fixed before any result was seen.
  - `sql/step08a_signal_check.sql`: builds the table `signal_dev` (past averages and next-24-hour average for every hour).
  - `funding_carry/signals.py`: ON/OFF decision, correlation, group summary and flip count.
  - `pipeline/step08a_signal_check.py`: runs the SQL and prints the checks.
  - `funding_carry/backtest.py`: income, costs and net result of one rule.
  - `pipeline/step08b_rule_backtest.py`: runs the six rules and always-on and prints the comparison.
  - `tests/test_no_lookahead.py`: the no-look-ahead test.
- **Run (28 Nov 2026):**
  - `uv run python -m pipeline.step08a_signal_check`
  - `uv run python -m pipeline.step08b_rule_backtest`
  - `uv run python -m tests.test_no_lookahead`
- **Output:** the table `signal_dev` in `data/funding.duckdb` (rebuilt on every run of 08a) and printed tables. 08b and 08c store nothing.
- **Commit:** see `git log` (added together with these docs).

### Why we start here (the thinking)

**Why always-on is the benchmark.** One entry, one exit, no decisions. It is the simplest version of the trade. A rule is only worth having if it beats this after costs.

**Why we expected funding to be positive most of the time.** There are two reasons.

1. *The formula (Hyperliquid docs, read on 28 Nov 2026).* Funding = average premium + clamp(interest − premium, −0.0005, 0.0005). The interest part is 0.01% per 8 hours, paid hourly at one eighth, which is 0.0000125 per hour (10.95% a year without compounding, the same number as in step 03). The premium is how far the perp trades from the oracle (reference) price, sampled every 5 seconds and averaged over the hour. Our own reading, not a statement in the docs: when the premium is within 0.05% of the interest, the clamp makes the two terms add up to the interest. So whenever the perp trades close to the oracle price, funding sits at the fixed default, which is positive. Funding only falls below the default when the perp trades clearly below the oracle price, and below zero when it trades more than 0.05% under it.
2. *The research.* We found no public onboarding curriculum from a trading firm, so we used papers. They are listed in the table below.

**What our own data says.** We checked the claim on our own hourly payments (BTC, from 8 June 2023):

| Period | Hours with negative funding | Share |
|---|---|---|
| 8 Jun 2023 to 27 Nov 2026 | 3,816 of 30,441 | 12.5% |
| 2024 | 339 of 8,784 | 3.9% |
| 2025 | 783 of 8,760 | 8.9% |
| 2026 (to 27 Nov) | 1,607 of about 7,930 | 20.3% |

- About 7 hours in 8 had funding at zero or above, so "positive most of the time" holds in our data.
- The share of negative hours rises every year, and the yearly yield falls (step 05: 24.14%, 10.63%, 5.59% for BTC). This matches the Binance study below, which finds profits shrinking since 2024. It also means the test period (from 1 July 2025) is harder than the development period.

**Where the data comes from.** Funding history comes from the Hyperliquid API (step 01), 500 payments per request, saved as received in `data/raw/`. It is loaded unchanged into DuckDB (step 02), checked for gaps (step 03) and cleaned into `clean_funding` (step 04). Step 05 turns it into `carry_always_on`, with the hourly income of the always-on carry. Step 08 reads only that table.

**What we read before choosing the design** (read on 28 Nov 2026)

| Source | What it says | How we used it |
|---|---|---|
| He, Manela, Ross, von Wachter, "Fundamentals of Perpetual Futures" | Funding arbitrage is not risk-free. Price convergence matters more than funding payments. Deviations shrink over the years. | We do not call the carry risk-free. We do not copy any Sharpe number from the paper as a target. |
| Schmeling, Schrimpf, Todorov, "Crypto carry" (BIS Working Paper 1087) | Carry is high at times, driven by leveraged traders wanting long positions and limited capital for the hedged trade. | Explains why funding is positive most of the time. Does not tell us the rule. |
| Study of Binance funding carry (arXiv 2510.14435) | The carry was very profitable in 2020 to 2025 as a whole, but weaker since 2024 and negative in 2025. | We expect the later periods to be harder, which matches our yearly numbers. |
| Bailey and López de Prado on backtest overfitting and the deflated Sharpe ratio | The more variants you try, the more likely the best one is luck. | We fixed 6 variants before looking and report all of them. |
| Suhonen, Lennkh, Perez on backtested against live results | Backtests of more complex strategies lose more when run live. | We keep the rule to one input and two settings. |

The standard order of work, taken from these sources and our own judgement: state a hypothesis first, compare against a simple benchmark, check the signal on its own before building the rule, keep few settings, delay every decision by one step, charge costs for every switch, split the history by time, fix the list of variants in advance and log all of them.

### The idea and the choices

**Hypothesis:** funding is persistent. If the last hours paid badly, the next hours are likely to pay badly too, so stepping out after bad funding should avoid some losses. If the hypothesis is wrong, the rule can only add costs.

| Choice | What we chose | Why | What we did not do |
|---|---|---|---|
| Signal | Average of the funding income of the past N hours, not counting the current hour | One input, only what was known at the time | Price signals (no price data), machine learning, many inputs |
| Window N | 24, 72 and 168 hours | Three clearly different speeds: 1 day, 3 days, 1 week | Searching for the best N |
| Threshold | ON if the past average is at or above 0 ("zero"), or at or above 0.0000125 per hour ("default") | Zero: stay unless funding turned negative. Default: stay only while funding is at least normal. | Other thresholds |
| Variants | 6 = 3 windows × 2 thresholds | Fixed before looking at any result. All are reported. | Adding variants after seeing results |
| One-hour lag | The decision for an hour uses only the hours before it | The funding of an hour is not known before it is paid | |
| When OFF | Earn nothing | Cautious | Lending income while OFF (about 3% a year) |
| Cost | One round trip (0.43% at 5 bps) per ON stretch | The same cost as step 06. A stretch is one entry and one exit. Always-on is one stretch. | Different costs for entering and leaving |
| Split | Development 8 Jun 2023 01:00 to 30 Jun 2025 23:00. Test 1 Jul 2025 onward. | Fixed by calendar before any result. The test period is used once, in step 10. | Using the test period in step 08 |

**Toy example, N = 3 hours, threshold zero** (rates in % of notional; "skipped" is what always-on would have earned in an hour where the rule is OFF):

| Hour | Funding | Average of the 3 hours before | Rule | Income earned | Skipped |
|---|---|---|---|---|---|
| 4 | −0.00250 | +0.00125 (hours 1 to 3) | ON | −0.00250 | |
| 5 | −0.00250 | 0.00000 (hours 2 to 4) | ON (0 is not below 0) | −0.00250 | |
| 6 | −0.00250 | −0.00125 (hours 3 to 5) | OFF | 0 | −0.00250 |
| 7 | +0.00125 | −0.00250 (hours 4 to 6) | OFF | 0 | +0.00125 |
| 8 | +0.00125 | −0.00125 (hours 5 to 7) | OFF | 0 | +0.00125 |
| 9 | +0.00125 | 0.00000 (hours 6 to 8) | ON | +0.00125 | |

The rule paid for two bad hours before stepping out, then stayed out two hours after funding recovered, and the OFF stretch adds one extra entry and exit.

### Step 08a: does recent funding predict the next 24 hours?

**How it works**
1. The SQL takes `carry_always_on` for the development period (`{dev_start}` and `{dev_end}` are filled in by Python from `split.py`).
2. For every hour it computes `past_24h`, `past_72h` and `past_168h` with `AVG(income) OVER (... ROWS BETWEEN N PRECEDING AND 1 PRECEDING)`. The window stops one row before the current hour, so the current hour is never used.
3. It computes `next_24h`, the average of this hour and the next 23, with `ROWS BETWEEN CURRENT ROW AND 23 FOLLOWING`. This is what the signal tries to guess. It is never used for a decision.
4. It keeps only rows that have a full 168-hour past and a full 24-hour future inside the development period. All windows then use the same rows.
5. Python adds a check: the script stops if any row is later than 30 June 2025 23:00.

**Dates and rows.** 17,904 rows per coin, from 15 Jun 2023 01:00 to 30 Jun 2025 00:00. The first row is 15 June because 168 hours of past are needed after the first payment (8 Jun 01:00). The last row is 30 June 00:00 because 23 more hours are needed after it. Missing payments are rows with zero income (step 04), so counting rows counts hours: 746 days × 24 hours − 1 + 1 = 17,904.

**Checks**
- Rows per coin: 17,904 for BTC and ETH.
- Last row: 2025-06-30 00:00, before the end of the development period.
- A full round trip at 5 bps costs 0.43% of notional (expected 0.43). This confirms that `costs.round_trip_cost` returns a fraction (0.0043) and that the switch cost used later (half of it, 0.215%) has the right unit.

**Result 1: correlation between the past average and the next-24-hour average** (1 = move together, 0 = unrelated)

| Coin | 24-hour window | 72-hour window | 168-hour window |
|---|---|---|---|
| BTC | 0.787 | 0.752 | 0.709 |
| ETH | 0.797 | 0.768 | 0.736 |

Calculation: for each of the 17,904 rows, take how far each value is from the average of its column, multiply the two distances, add them up and divide by the square root of the product of the summed squared distances. In pandas this is `df["past_24h"].corr(df["next_24h"])`. Worked on 5 rows (past → next: 25→22, 20→18, 5→8, −3→−5, 15→12) it gives 463 ÷ √(515.2 × 436) = 0.977.

**Result 2: what the next 24 hours paid after ON and after OFF** (% of notional a year, hourly average × 8,760)

BTC:

| Window | Threshold | Group | Hours | Share | Next 24 h | Next 24 h negative |
|---|---|---|---|---|---|---|
| all | | all hours | 17,904 | 100.0% | 18.63 | 9.9% |
| 24h | zero | ON | 16,132 | 90.1% | 21.06 | 4.2% |
| 24h | zero | OFF | 1,772 | 9.9% | −3.53 | 62.0% |
| 24h | default | ON | 11,448 | 63.9% | 26.69 | 0.6% |
| 24h | default | OFF | 6,456 | 36.1% | 4.33 | 26.3% |
| 72h | zero | ON | 16,315 | 91.1% | 20.79 | 4.6% |
| 72h | zero | OFF | 1,589 | 8.9% | −3.59 | 64.4% |
| 72h | default | ON | 10,790 | 60.3% | 27.31 | 1.1% |
| 72h | default | OFF | 7,114 | 39.7% | 5.46 | 23.2% |
| 168h | zero | ON | 16,482 | 92.1% | 20.63 | 5.2% |
| 168h | zero | OFF | 1,422 | 7.9% | −4.58 | 63.9% |
| 168h | default | ON | 11,099 | 62.0% | 26.73 | 1.6% |
| 168h | default | OFF | 6,805 | 38.0% | 5.41 | 23.4% |

ETH:

| Window | Threshold | Group | Hours | Share | Next 24 h | Next 24 h negative |
|---|---|---|---|---|---|---|
| all | | all hours | 17,904 | 100.0% | 18.33 | 11.3% |
| 24h | zero | ON | 15,875 | 88.7% | 20.90 | 6.2% |
| 24h | zero | OFF | 2,029 | 11.3% | −1.74 | 51.7% |
| 24h | default | ON | 10,125 | 56.6% | 28.94 | 0.6% |
| 24h | default | OFF | 7,779 | 43.4% | 4.52 | 25.3% |
| 72h | zero | ON | 16,138 | 90.1% | 20.45 | 7.3% |
| 72h | zero | OFF | 1,766 | 9.9% | −0.95 | 47.9% |
| 72h | default | ON | 9,373 | 52.4% | 30.38 | 0.5% |
| 72h | default | OFF | 8,531 | 47.6% | 5.10 | 23.2% |
| 168h | zero | ON | 16,519 | 92.3% | 19.90 | 8.5% |
| 168h | zero | OFF | 1,385 | 7.7% | −0.32 | 44.7% |
| 168h | default | ON | 9,494 | 53.0% | 29.58 | 1.5% |
| 168h | default | OFF | 8,410 | 47.0% | 5.64 | 22.4% |

How to read a row: BTC, 24h, zero, OFF means that in 1,772 hours (9.9% of the period) the average of the previous 24 hours was below zero. In those hours the next 24 hours paid −3.53% a year on average, and 62.0% of those next-24-hour averages were below zero. The ALL row checks out: 0.901 × 21.06 + 0.099 × (−3.53) = 18.62, close to 18.63.

**Result 3: how often the signal flips and what that would cost** (one flip = half a round trip = 0.215% at 5 bps; the period is 2.04 years)

| Coin | Window | Threshold | Flips | Flips a year | Cost, % a year |
|---|---|---|---|---|---|
| BTC | 24h | zero | 102 | 49.9 | 10.73 |
| BTC | 24h | default | 159 | 77.8 | 16.73 |
| BTC | 72h | zero | 32 | 15.7 | 3.37 |
| BTC | 72h | default | 91 | 44.5 | 9.57 |
| BTC | 168h | zero | 16 | 7.8 | 1.68 |
| BTC | 168h | default | 55 | 26.9 | 5.79 |
| ETH | 24h | zero | 138 | 67.5 | 14.52 |
| ETH | 24h | default | 174 | 85.1 | 18.30 |
| ETH | 72h | zero | 58 | 28.4 | 6.10 |
| ETH | 72h | default | 63 | 30.8 | 6.63 |
| ETH | 168h | zero | 28 | 13.7 | 2.95 |
| ETH | 168h | default | 39 | 19.1 | 4.10 |

Check on one row: BTC, 24h, zero: 102 ÷ 2.04 = 49.9 flips a year × 0.215% = 10.73%.

**What the numbers show**
- The signal works. Recent funding predicts the next 24 hours (correlation 0.71 to 0.80), and the shortest window is the best.
- After OFF with threshold zero, the next day paid below zero (−4.58% to −3.53% a year on BTC) and was negative in about 62% to 64% of cases. After ON it was negative in only 4% to 5%.
- With threshold zero, OFF covers only 8% to 10% of the hours on BTC. Avoiding −3.5% for 10% of the year saves about 0.35 percentage points a year.
- With the default threshold, the OFF group still paid +4% to +6% a year, so stepping out gives up income.
- Flipping costs between 1.68% and 18.30% a year. This is far above the roughly 0.4 points a year that avoiding the negative stretches can save.
- The overlap note: neighbouring hours share 23 of their 24 hours, so 17,904 rows are much less than 17,904 independent pieces of evidence.

### Step 08b: the six rules against always-on

**How it works**
1. For one coin, take the rows of `signal_dev`.
2. For each rule, mark every hour ON or OFF with `is_on` (past average at or above the threshold).
3. If ON we earn that hour's `income` (it can be negative). If OFF we earn nothing.
4. The number of ON stretches is counted (a stretch is a run of ON hours). Each stretch costs one round trip, 0.43% at 5 bps, because it has one entry and one exit.
5. Always-on is one stretch, so it pays 0.43% once.
6. Everything is turned into % of notional a year by dividing by the years covered (17,904 ÷ 8,760 = 2.04).

**Units and dates.** % of notional a year, before dividing by capital, so not the "on capital" numbers of step 06. 15 Jun 2023 to 30 Jun 2025, 5 bps of slippage. The always-on net here (BTC 18.42%) is higher than step 06's 14.04% because this is a different part of history: it includes the strong year 2024 (24.14% gross) and leaves out the weak 2026.

| Coin | Strategy | ON share | ON stretches | Income while ON | Skipped while OFF | Cost | Net | Net vs always-on |
|---|---|---|---|---|---|---|---|---|
| BTC | always on | 100.0% | 1 | 18.63 | 0.00 | 0.21 | 18.42 | 0.00 |
| BTC | 24h, zero | 90.1% | 52 | 19.22 | −0.58 | 10.94 | 8.28 | −10.14 |
| BTC | 24h, default | 63.9% | 80 | 17.43 | 1.20 | 16.83 | 0.60 | −17.82 |
| BTC | 72h, zero | 91.1% | 17 | 19.11 | −0.48 | 3.58 | 15.54 | −2.88 |
| BTC | 72h, default | 60.3% | 46 | 16.75 | 1.88 | 9.68 | 7.07 | −11.35 |
| BTC | 168h, zero | 92.1% | 9 | 19.05 | −0.42 | 1.89 | 17.16 | −1.26 |
| BTC | 168h, default | 62.0% | 28 | 16.76 | 1.88 | 5.89 | 10.87 | −7.55 |
| ETH | always on | 100.0% | 1 | 18.35 | 0.00 | 0.21 | 18.14 | 0.00 |
| ETH | 24h, zero | 88.7% | 70 | 18.83 | −0.48 | 14.73 | 4.10 | −14.04 |
| ETH | 24h, default | 56.6% | 88 | 16.74 | 1.61 | 18.51 | −1.77 | −19.91 |
| ETH | 72h, zero | 90.1% | 30 | 18.65 | −0.30 | 6.31 | 12.34 | −5.80 |
| ETH | 72h, default | 52.4% | 32 | 16.12 | 2.23 | 6.73 | 9.39 | −8.75 |
| ETH | 168h, zero | 92.3% | 15 | 18.48 | −0.13 | 3.16 | 15.33 | −2.81 |
| ETH | 168h, default | 53.0% | 20 | 15.90 | 2.45 | 4.21 | 11.69 | −6.45 |

**Checks**
- Income while ON plus skipped while OFF is what always-on earned (BTC 24h, zero: 19.22 − 0.58 = 18.64, against 18.63, a rounding difference).
- Always-on cost: 0.43% ÷ 2.04 years = 0.21% a year.
- BTC 24h, zero cost: 52 stretches × 0.43% ÷ 2.044 years = 10.94% a year.
- Net vs always-on for the same row: 0.58 (avoided) − (10.94 − 0.21) (extra cost) = −10.15, printed −10.14 (rounding).
- Why 08a and 08b show slightly different costs for the same rule (10.73 against 10.94): 08a counts flips × half a round trip, 08b counts stretches × a full round trip. The difference is the first entry and the last exit (0.21% a year), which always-on pays too. 102 flips = 51 exits and 51 re-entries, which makes 52 stretches.

**What the numbers show**
- **No rule beat always-on.** All twelve rules (6 per coin) are behind by 1.26 to 19.91 percentage points a year.
- The zero-threshold rules do avoid losses (0.13 to 0.58 points a year), but they pay 1.89 to 14.73 points a year in costs to do it.
- The default-threshold rules skip income that was still positive (1.20 to 2.45 points a year) and pay costs on top.
- The slower the rule, the closer it gets to always-on. 168h with threshold zero is the closest on both coins (BTC −1.26, ETH −2.81).
- BTC and ETH agree.
- The signal is right but the bad stretches are too rare and too shallow to pay for the exits. Always-on's worst drop in step 05 was only 1.12% (BTC) and 0.94% (ETH).

### Step 08c: the rule never uses the future

**The test.** `tests/test_no_lookahead.py` builds a fake 600-hour funding history for one coin and a second copy that is identical until hour 400 and holds absurd numbers (around −1% an hour) from hour 400 on. It runs the real SQL file and the real `is_on` function on both copies and compares the rows at or before hour 400.

**What must hold**
- Check 1: the past averages (24, 72, 168) are identical in both copies at or before hour 400. The row at hour 400 is included, which tests the one-hour lag: the decision for hour 400 must not use hour 400 itself.
- Check 2: the ON/OFF decisions for all six rules are identical at or before hour 400.
- Control A: the `next_24h` column is not identical in both copies. It looks ahead on purpose, so this proves the garbage really changed the data.
- Control B: decisions after hour 400 are not identical. This proves the rule does react to data, so the test can fail.

**Run:** `uv run python -m tests.test_no_lookahead`

**Result (28 Nov 2026)**

```
Rows compared: 233 hours, up to and including 2024-01-17 16:00:00
Check 1: past averages up to the cut are identical ... PASS
Check 2: ON/OFF decisions up to the cut are identical ... PASS
Control A: next-24h (looks ahead on purpose) does change ... PASS
Control B: decisions after the cut do change ... PASS

ALL PASSED: the rule uses only hours before the one it decides.
```

233 rows = hours 168 to 400 of the fake history (the first 168 hours have no full past).

### Decisions of step 08

- **We tested the signal before building the rule.** Correlation and the ON/OFF split show whether there is anything to exploit.
- **Six variants, fixed in advance, all reported.** No variant was added after seeing results.
- **The development period was fixed by calendar** (until 30 Jun 2025). The test period (from 1 Jul 2025) is not read in this step. It is used once, at the end.
- **A stretch costs one round trip.** This keeps the cost the same as step 06 and makes always-on the one-stretch case.
- **OFF earns nothing.** A cautious choice. Lending the cash while OFF is not tested.
- **We report a negative result as it is.** None of the rules beat always-on, and that goes into the report.

### Limits of step 08

- Development period only, about 2 years. The test period has not been read, so no claim is made yet about data the rules have not seen.
- No price data. The gain or loss from the coin and the perp price drifting apart (the basis) is not modelled, and rules based on price are not possible.
- OFF earns nothing. Lending the cash while OFF is not tested. It was not expected to change the result: costs here are far larger than any lending income during the OFF hours.
- One cost level (5 bps of slippage, taker fees). Maker orders would cost less (0.110% per round trip in step 06's estimate) and were not tested.
- Reverse carry (short the coin, long the perp, for when funding is negative) is not modelled.
- Overlapping windows: the 17,904 rows are not independent pieces of evidence.
- The share of negative-funding hours rises with the years (12.5% over all, 3.9% in 2024, 8.9% in 2025, 20.3% in 2026), so the later test period may behave differently from the development period.
- Sharpe ratio, worst drop and length of bad stretches are not computed yet. That is step 09.

### Next

- Step 09: metrics (Sharpe ratio, worst drop, length of bad stretches) for always-on and the six rules, on the development period.
- Step 10: the one-time run on the test period, a sensitivity grid and the log of all variants.
- Step 11: the report and the limits section.