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
Table raw_funding in data/funding.duckdb  (the original data, never changed)
   │  Step 03: we measure the time between payments, using SQL
   ▼
Findings: 8-hour payments, then hourly payments, and 3 missing payments
   │  Step 04: we build a clean table from raw_funding
   ▼
Table clean_funding in the same database file  (used for all calculations)
   │  Step 05: always-on carry, adding up the funding earned hour by hour
   ▼
Table carry_always_on and a chart  (gross yield, before costs)
   │  Step 06: subtract fees and slippage, divide by the capital needed
   ▼
Table carry_totals and printed tables  (net yield)
   │  Next: lending-rate comparison, strategy rule, metrics
   ▼
Report
```

## What the data shows

Data as of 27 Nov 2026. Everything below comes from our own checks.

- **12 May 2023, 00:00 UTC:** the first funding payment in the API, for both BTC and ETH.
- **12 May to 8 June 2023:** one payment every 8 hours, 82 payments in total. BTC funding is negative for the first 16 of them (until 17 May), so a carry trade would have paid money in that time.
- **8 June 2023:** the last 8-hour payment is at 00:00 and the first hourly payment is at 01:00. From here, payments come every hour. Each payment is one eighth of the size, so a quiet market pays about 0.03% a day before and after.
- **3 hourly payments are missing**, at the same times for BTC and ETH: 20:00 on 2 July 2023, 20:00 on 23 August 2023 and 13:00 on 15 August 2024.
- **26 November 2026, 11:00 to 18:00:** BTC funding is negative for several hours in a row.
- **27 November 2026, 09:00 UTC:** the latest payment in our data.
- There are no duplicate payments.

**Checked against other sources:** Hyperliquid's docs say funding is hourly today. Another person's public notes list the same switch on 8 June 2023. We found no official note about when or why it changed, and nothing about the 3 missing payments.

## The clean table

The raw table had three problems:
1. **Untidy times**, like `08:23:53.040`, which won't match an hourly clock.
2. **Two spacings**: payments every 8 hours at first, then every hour, with rates 8 times different in size.
3. **Missing payments** that leave no row at all.

The clean table `clean_funding` fixes them without losing or inventing data. Here is a 10-row example (made-up numbers, same problems as the real table):

| Raw time paid | Raw rate | | Clean slot | Clean rate | Hours covered | Missing? |
|---|---|---|---|---|---|---|
| 7 Jun 08:00:00 | 0.0001 | → | 7 Jun 08:00 | 0.0001 | 8 | no |
| 7 Jun 16:23:53 | 0.0001 | → | 7 Jun 16:00 | 0.0001 | 8 | no |
| 8 Jun 00:00:00 | 0.0001 | → | 8 Jun 00:00 | 0.0001 | 8 | no |
| 8 Jun 01:00:00 | 0.0000125 | → | 8 Jun 01:00 | 0.0000125 | 1 | no |
| 8 Jun 02:00:00 | 0.0000125 | → | 8 Jun 02:00 | 0.0000125 | 1 | no |
| 8 Jun 03:00:00 | 0.0000125 | → | 8 Jun 03:00 | 0.0000125 | 1 | no |
| (no row) | | → | **8 Jun 04:00** | **empty** | 1 | **yes** |
| 8 Jun 05:00:00 | 0.0000125 | → | 8 Jun 05:00 | 0.0000125 | 1 | no |
| 8 Jun 06:00:00 | 0.0000125 | → | 8 Jun 06:00 | 0.0000125 | 1 | no |
| 8 Jun 07:00:00 | 0.0000125 | → | 8 Jun 07:00 | 0.0000125 | 1 | no |
| 8 Jun 08:00:00 | 0.0000125 | → | 8 Jun 08:00 | 0.0000125 | 1 | no |

- The late payment (16:23:53) moves to its own slot, 16:00.
- Both spacings stay. A new column says how many hours each row covers.
- The hole at 04:00 gets a row, with an empty rate and a flag.
- 10 rows became 11. Nothing was removed. In the real data, 30,520 rows per coin became 30,523.

| Column | Meaning |
|---|---|
| `coin` | BTC or ETH |
| `paid_at` | The payment time, rounded to the hour |
| `funding_rate` | The rate of that payment. Empty if the payment is missing. |
| `premium` | The premium of that payment. Empty if the payment is missing. |
| `hours_covered` | How many hours the payment covers: 8 in the early period, 1 after |
| `is_missing` | True when the payment is missing in the data |

**How we compare.** Never by the average of payments, always by income per time: yield per day = sum of rates ÷ hours covered × 24, and per year × 365. Missing payments count as zero income, which is a cautious choice and slightly understates the yield (about 0.001 percentage points on BTC).

More detail is in [`docs/build_log.md`](docs/build_log.md).

## The always-on carry (step 05)

We pretend to hold $1 of the coin and short $1 of its perp every hour, and never stop. Each hour the short side receives the funding rate, or pays it if the rate is negative. The price moves cancel, so only funding is left. Example with 6 hourly rows (rates in % of notional, the 3rd payment is missing):

| Hour | Funding rate | `income` | `cumulative_income` | Highest so far | `drawdown` |
|---|---|---|---|---|---|
| 1 | +0.00125 | +0.00125 | 0.00125 | 0.00125 | 0 |
| 2 | +0.00125 | +0.00125 | 0.00250 | 0.00250 | 0 |
| 3 | empty | 0 | 0.00250 | 0.00250 | 0 |
| 4 | −0.00250 | −0.00250 | 0.00000 | 0.00250 | −0.00250 |
| 5 | +0.00125 | +0.00125 | 0.00125 | 0.00250 | −0.00125 |
| 6 | +0.00125 | +0.00125 | 0.00250 | 0.00250 | 0 |

- `income`: the funding rate of that hour (0 if missing).
- `cumulative_income`: the running total.
- `drawdown`: the running total minus its highest value so far.

Result on the real data, from 8 June 2023 to 27 November 2026. These numbers are **gross**: no fees, no slippage, and no split of capital between the coin and the short's margin.

| Coin | Yield per year | Earned in total (% of notional) | Negative-funding hours | Worst drop |
|---|---|---|---|---|
| BTC | 14.16% | 49.21% | 3,816 of 30,441 | 1.12% (18 Sep 2023) |
| ETH | 14.14% | 49.15% | 4,145 of 30,441 | 0.94% (31 May 2023) |

| Yield per year | 2023 (234 days) | 2024 | 2025 | 2026 (330 days) |
|---|---|---|---|---|
| BTC | 13.52% | 24.14% | 10.63% | 5.59% |
| ETH | 20.08% | 22.05% | 8.53% | 5.73% |

The chart is saved at `docs/figures/step05_cumulative_funding.png`.

## Costs and capital (step 06)

Step 05 is the gross yield. Step 06 takes off what it costs to run the trade and divides by the cash it needs.

| What | Where the number comes from |
|---|---|
| Fees | Hyperliquid docs (base rates: perps taker 0.045%, spot taker 0.070%) |
| Slippage | Our assumption: 0, 5 and 10 basis points per trade (1 basis point = 0.01%) |
| Capital | Our assumption: the short's leverage is 2x, 5x or 10x |

- **Notional** means the dollar size of the position, for example $1,000 of coin and a $1,000 short. It is not your total cash.
- **Capital** is the cash you lock up: the notional plus the margin for the short. At 2x the margin is 1/2 of the notional (capital 1.5), at 5x it is 1/5 (capital 1.2), at 10x it is 1/10 (capital 1.1).
- **One round trip is 4 trades:** buy the coin, short the perp, sell the coin, buy back the perp. Fees are 2 × (0.070% + 0.045%) = 0.23% of notional. With 5 basis points of slippage per trade, slippage is 4 × 0.05% = 0.20%, so the total is 0.43%.
- The cost is paid once, over the whole period, because the always-on carry opens once and closes once.

**Dates.** The data starts on 12 May 2023. The main backtest starts on 8 June 2023, when hourly payments begin, because the early 8-hour period may have used a different formula. Step 05's "all history" rows use 12 May. Step 06 uses 8 June only. This is why 2023 differs between the step 05 and step 06 tables.

**Units.** "Earned in total" is the sum over the whole period (1,268.4 days). "Yield per year" is that total divided by the days and multiplied by 365. A one-off cost is first subtracted from the total, then the result is turned into a yearly number.

Result, 5 basis points of slippage, 8 June 2023 to 27 November 2026:

| Coin | Gross yield per year | Net yield per year on notional | Net per year on capital, 2x | 5x | 10x |
|---|---|---|---|---|---|
| BTC | 14.16% | 14.04% | 9.36% | 11.70% | 12.76% |
| ETH | 14.14% | 14.02% | 9.35% | 11.68% | 12.74% |

- Fees and slippage together take about 0.12 percentage points a year off the yield.
- Slippage from 0 to 10 basis points changes the net yield by about 0.12 percentage points.
- Leverage changes the yield on capital a lot (9.36% at 2x, 12.76% at 10x for BTC), but a higher leverage also means the short can be liquidated by a smaller price rise. This is not modelled.

Per year, on capital at 5x (2023 starts on 8 June, fees not spread over the years):

| Year | BTC | ETH |
|---|---|---|
| 2023 (207 days) | 13.70% | 19.57% |
| 2024 | 20.11% | 18.37% |
| 2025 | 8.86% | 7.11% |
| 2026 (330 days) | 4.66% | 4.78% |

In dollars, for $1,000 of coin and a $1,000 short at 5x (capital $1,200) with 5 basis points of slippage, over 1,268.4 days:

| Coin | Gross earned | Costs | Net earned |
|---|---|---|---|
| BTC | $492.14 | $4.30 | $487.84 |
| ETH | $491.47 | $4.30 | $487.17 |

Not modelled: liquidation of the short if the price rises, the fee of the spot leg in 2023 (we use Hyperliquid's spot fee as an assumption), and Hyperliquid's portfolio margin.

## Run it

Run each command from the main folder of the repo. Numbers are as of 27 Nov 2026. The data keeps growing, so later runs differ slightly.

**Set up the environment**

```
uv sync
```

Installs the Python packages from `pyproject.toml`.

**Step 01: download the funding history** (about 5 minutes)

```
uv run python -m pipeline.step01_fetch_funding
```

You should see: one progress line every 10 requests, then `data/raw/funding_BTC.csv` and `funding_ETH.csv` with 30,520 rows each, from 2023-05-12 to 2026-11-27.

**Step 02: load the CSV files into DuckDB**

```
uv run python -m pipeline.step02_load_raw
```

You should see: the table `raw_funding` in `data/funding.duckdb`, 30,520 rows per coin.

**Step 03: check the time between payments**

```
uv run python -m pipeline.step03_check_intervals
```

You should see: the first 50 and last 50 payments, then a summary per coin: 1 first payment, 81 payments 8 hours apart, 30,435 payments 1 hour apart and 3 payments 2 hours apart.

**Step 04: build the clean table**

```
uv run python -m pipeline.step04_clean_funding
```

You should see: `clean_funding` with 30,523 rows per coin (30,520 real and 3 missing), 82 rows with `hours_covered` 8 and 30,441 with 1, and 0 duplicates.

**Step 05: always-on carry**

```
uv run python -m pipeline.step05_carry_always_on
```

You should see: a row-count check (61,046 rows in both tables), the yield tables for all history, the hourly period and each calendar year, the worst drop, and the line `chart saved to docs/figures/step05_cumulative_funding.png`.

**Step 06: costs and capital**

```
uv run python -m pipeline.step06_net_carry
```

You should see: a check that gross earned matches step 05 (BTC 49.21, ETH 49.15), the cost of one round trip (0.23%, 0.43%, 0.63%), an 18-row grid of net yields (2 coins × 3 slippage levels × 3 leverages), a per-year table, and the $1,000 example.

## Steps so far

| Step | Files | What it does |
|---|---|---|
| 01 | `pipeline/step01_fetch_funding.py`, `funding_carry/hyperliquid.py` | Downloads all funding payments for BTC and ETH and saves them as CSV files |
| 02 | `pipeline/step02_load_raw.py` | Loads the CSV files into the DuckDB table `raw_funding` |
| 03 | `pipeline/step03_check_intervals.py`, `sql/step03_funding_gaps.sql` | Measures the hours between payments and prints a summary |
| 04 | `pipeline/step04_clean_funding.py`, `sql/step04_clean_funding.sql` | Builds the clean table `clean_funding` and prints checks |
| 05 | `pipeline/step05_carry_always_on.py`, `sql/step05_carry_always_on.sql` | Builds `carry_always_on`: income, running total and drawdown per hour. Prints yield tables and saves a chart |
| 06 | `pipeline/step06_net_carry.py`, `sql/step06_carry_totals.sql`, `funding_carry/costs.py` | Takes off fees and slippage and divides by the capital needed. Prints net yield tables |

## Folder layout

- `funding_carry/` holds code that other files import, such as the Hyperliquid API client and the fee numbers.
- `pipeline/` holds the numbered steps that you run, in order.
- `sql/` holds the SQL queries, numbered like the steps.
- `tests/` holds the tests, including one that checks the strategy never uses future data.
- `docs/` holds the build log, the figures and, later, the final report.
- `data/` holds the downloaded CSV files and the database. It is not stored in git.

## Plan

- Keep all data in DuckDB and use SQL and Python together.
- Build the strategy, the costs and the profit calculation as separate parts, with a test that the strategy never sees the future.
- Split the history by time into a part for building the strategy and a part for testing it.
- Try different settings and keep a log of every variant tried.
- Write a report with profit, Sharpe ratio, worst drop, a confidence range and a section on the limits of the test.

## Status

Data stage: steps 01 to 04 are done. Step 05 (the always-on carry, gross) and step 06 (costs and capital) are done. Next: a lending-rate comparison, then the strategy rule.

## Sources

- Hyperliquid docs on funding: https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding
- Public notes that list the same 8-hour to hourly switch: https://github.com/JohnGavin/historical/issues/1072
- Hyperliquid docs on fees (read on 28 Nov 2026): https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees
- Hyperliquid docs on portfolio margin (read, not modelled): https://hyperliquid.gitbook.io/hyperliquid-docs/trading/portfolio-margin