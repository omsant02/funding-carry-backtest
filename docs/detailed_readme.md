> Long walkthrough of steps 01 to 08 (as of 28 Nov 2026): reasoning, expected outputs and sources. The short summary is the main [README](../README.md). The step-by-step record with every table is [build_log.md](build_log.md).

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
   │
   │  Step 07a: download the HLP vault history and today's lending rates
   │            from the Hyperliquid API  ──► JSON files in data/raw
   │  Step 07b: download daily yield history of three pools from DefiLlama
   │            ──► CSV files in data/raw
   │  Step 07c: clean the DefiLlama pools, then put the net carry next to
   │            Aave, HLP and Hyperliquid Earn  ──► printed tables only
   │
   │  Step 08a: does recent funding predict the next 24 hours?
   │            (SQL on carry_always_on, development period only)
   │            ──► table signal_dev and printed tables
   │  Step 08b: six on/off rules against always-on, after costs
   │            ──► printed table only
   │  Step 08c: test that a rule never uses data from the future
   ▼
Next: risk numbers, validation on the test period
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

More detail is in [`docs/build_log.md`](build_log.md).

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

## Comparison with alternatives (step 07)

**Question of this step:** the carry earned 11.70% a year on capital (BTC, 5x). Is that more or less than what the same dollar would have earned in simpler places? Step 07 does not change the carry. It only puts the step 06 numbers next to three alternatives. Later steps do not depend on it.

| Alternative | What it is | Where the numbers come from | History we have |
|---|---|---|---|
| Aave v3 USDC (Ethereum) | Lending dollars on Aave, a large lending market. Not a Hyperliquid product. | DefiLlama daily yield history | 6 Feb 2023 to 28 Nov 2026 |
| Hyperliquid Earn | Hyperliquid's own USDC lending. Borrowers pay interest to suppliers. | DefiLlama daily yield history, and today's rate from the Hyperliquid API | 21 Oct to 28 Nov 2026 only |
| HLP vault | Hyperliquid's own vault. It makes markets, takes over liquidations and collects a share of trading fees. Deposits are locked for 4 days after the latest deposit. | Hyperliquid API `vaultDetails` (profit and size over time), and DefiLlama daily rate | `vaultDetails`: 10 May 2023 to 28 Nov 2026, one point about every 14 days. DefiLlama: 21 Oct to 28 Nov 2026 |

Hyperliquid does not publish a history of its lending rates. Its API gives today's rate only, and its public data archive has no lending rates and no vault performance. This is why Hyperliquid Earn has 5 weeks of history from DefiLlama and nothing longer.

**Words.**

| Word | Meaning here |
|---|---|
| APY / APR | A yearly rate, in % a year. DefiLlama's column is called `apy` and the Hyperliquid vault field is called `apr`. We treat both as % a year and do not adjust for compounding. |
| TVL | Money in the pool. For Hyperliquid Earn the DefiLlama value looks like supplied minus borrowed (our reading, not confirmed). |
| Quoted rate | A rate shown on a given day. It is not a promise and not what was earned. |
| Realized | What the vault actually earned between two points, from its profit history. |
| Excess | Carry minus the alternative, in the same year, in percentage points. |
| Per $1 of capital | Every number in step 07 is % a year on one dollar of capital, so they can be compared. |

**How the data moves in step 07.**

1. **Download (07a, 07b).** Raw files are saved as received in `data/raw/` and never edited.
2. **Clean (07c).** Four rules for the DefiLlama pools, one rule for the vault history.
3. **Compare (07c).** The carry per year (the `per_year` table from step 06, before the one-off cost) is set next to each alternative. Nothing is written to the database. The tables are only printed.

**Cleaning rules.** The 5 weeks of Hyperliquid pools and the 3.8 years of Aave were checked the same way.

| Problem | Rule | Found |
|---|---|---|
| Two rows for the same day | Keep the last one | 0 |
| A day missing between the first and last date | Count it, change nothing | 0 |
| A day when the pool held less than $1M | Drop that day. Tiny pools give noisy rates. | Aave: 4 days. One of them, 30 Jul 2023, showed 56.68% on a $196K pool. The other 3 fall in 2026, when the pool held hundreds of millions, so they look like data glitches. We did not inspect them. |
| A rate of exactly 0.0 | Treat as missing and drop that day | HLP (DefiLlama): 8 days in a row, 1 to 8 Nov 2026, while its size looked normal. We think this is a reporting gap. We have not verified it. |
| HLP vault history: a gap between two points where the vault started under $1M | Skip that gap | 1 gap, 9 Aug 2023 (vault $0.97M, +35.8% in 14 days). 2023 went from 17 gaps and 100.40% to 16 gaps and 38.75%. |

| Pool (DefiLlama) | Rows before | Days dropped, pool under $1M | Days dropped, rate 0.0 | Rows after | Mean rate before | Mean rate after |
|---|---|---|---|---|---|---|
| Aave v3 USDC (Ethereum) | 1,392 | 4 | 0 | 1,388 | 4.69% | 4.64% |
| Hyperliquid Earn (USDC) | 39 | 0 | 0 | 39 | 3.66% | 3.66% |
| HLP vault | 39 | 0 | 8 | 31 | 11.11% | 13.98% |

**How the HLP realized yield is computed.** `vaultDetails` gives two lists: the vault's value and its total profit so far. For each gap between two points: gap return = (profit at the end − profit at the start) ÷ vault value at the start. We use profit, not the change in value, so that deposits and withdrawals do not look like gains or losses. Per year: the sum of gap returns ÷ days covered × 365, with no compounding. This is a rough measure. A deposit or withdrawal in the middle of a 14-day gap is not seen.

**Dates and units.** All rates are in % a year per $1 of capital. The carry columns are the 5x yield on capital from step 06, before the one-off cost of 0.43% (about 0.47% a year over 2026's 330 days). The 2023 row of every table starts on 8 June 2023. The carry data ends on 27 Nov 2026, and the alternatives end on 28 Nov 2026.

**Result 1: carry against Aave** (Aave = average of its daily rates, in the same dates as the carry)

| Year | Carry BTC | Carry ETH | Aave mean | Aave median | Carry − Aave, BTC | Carry − Aave, ETH |
|---|---|---|---|---|---|---|
| 2023 (206 days) | 13.70% | 19.57% | 4.62% | 3.21% | +9.08 | +14.95 |
| 2024 | 20.11% | 18.37% | 7.17% | 6.57% | +12.94 | +11.20 |
| 2025 | 8.86% | 7.11% | 4.12% | 3.88% | +4.74 | +2.99 |
| 2026 (329 days) | 4.66% | 4.78% | 3.37% | 3.28% | +1.29 | +1.41 |

- The carry is above Aave in every year, and the gap gets smaller each year: from 9 to 15 points in 2023 to about 1.3 points in 2026.
- The one-off cost is not subtracted here. Spread over 2026 it is about 0.47 points a year.
- The 5 highest Aave days after cleaning are 41.40% (2 Dec 2024, a $47M pool), 29.44% (5 Dec 2024), 21.53% (30 Mar 2024), 19.81% (8 Dec 2024) and 18.54% (14 Mar 2024). These happened on pools of $46M to $119M, so we kept them.

**Result 2: carry against the HLP vault's realized profit**

| Year | Gaps used | Days | HLP realized | Carry BTC | Carry ETH | Carry − HLP, BTC | Carry − HLP, ETH |
|---|---|---|---|---|---|---|---|
| 2023 | 16 | 189.0 | 38.75% | 13.70% | 19.57% | −25.05 | −19.18 |
| 2024 | 28 | 357.0 | 61.67% | 20.11% | 18.37% | −41.56 | −43.30 |
| 2025 | 28 | 371.0 | 17.55% | 8.86% | 7.11% | −8.69 | −10.44 |
| 2026 | 25 | 338.4 | 10.28% | 4.66% | 4.78% | −5.62 | −5.50 |

- The vault earned more than the carry in every year.
- The biggest single gaps since June 2023: 17.84% in the 14 days to 10 Jan 2024 (vault $11.4M), 9.70% in the 14 days to 15 Oct 2025 (vault $427M), 7.17% to 20 Mar 2024, 7.00% to 4 Feb 2026 and 6.27% in the 7 days to 22 Nov 2023. We have not looked into what caused them.
- The two are not the same kind of return. The carry holds a hedged position. The vault takes market-making and liquidation risk and has a 4-day lockup.

**Result 3: the last 5 weeks, same dates** (22 Oct to 28 Nov 2026)

| What | Yield per year |
|---|---|
| Carry BTC, on capital (36.4 days) | 6.74% |
| Carry ETH, on capital (36.4 days) | 3.76% |
| Hyperliquid Earn, mean of daily rates | 3.66% |
| Aave USDC, mean of daily rates | 4.04% |
| HLP, mean of DefiLlama daily rates (the 8 zero days removed) | 14.33% |
| HLP realized, vault `month` series (starts 28 Oct) | 18.11% |

- The two HLP lines differ because their windows differ: the DefiLlama rate was about 3.5% on 21 to 23 Oct and about 14.6% by the end of November. If the 8 zero days were real zeros, the DefiLlama mean would be 11.31%.
- Today's Hyperliquid lending rates, straight from the API (28 Nov 2026): USDC 2.62% a year (58% of the pool is borrowed, borrow rate 5%), USDT0 1.52%, USDH 0.58%, HYPE 0% and UBTC 0% (nobody borrows them).

**Limits of this step.**

- Hyperliquid lending (Earn) has only 5 weeks of history. No claim about other periods.
- DefiLlama's HLP rate is the API's `apr` field saved once a day. How the API computes it is not in the docs.
- HLP realized yield uses points 14 days apart. Deposits and withdrawals inside a gap are not seen, and the vault was small in 2023.
- The 8 zero-rate days are treated as missing. This is a choice, not a verified fact.
- Aave is on Ethereum, not on Hyperliquid. We did not search for the best lending market. HyperLend, Felix and other lending apps on Hyperliquid's EVM chain were left out.
- The one-off 0.43% cost is not subtracted from the carry in these tables.
- Risks differ: the carry can be liquidated if the price rises (not modelled), the vault can lose money and locks deposits for 4 days, lending carries the risk of the lending app.

## Strategy rules and the no-look-ahead test (step 08)

**Question of this step:** the always-on carry never stops. Would a rule that steps out when funding looks bad do better after costs? Step 08 tests six rules against always-on. It uses the development period only. The test period is not read.

### Why we start here, and what the theory says

**Why always-on is the benchmark.** It is the simplest version of the trade: one entry, one exit, no decisions. Any rule has to beat it after costs, or the rule is not worth having.

**Why funding is positive most of the time.** Two reasons, one from the formula and one from the research.

1. *The formula.* Hyperliquid's docs give the funding rate as: average premium + clamp(interest − premium, −0.0005, 0.0005). The interest part is fixed at 0.01% per 8 hours, paid hourly at one eighth of that, which is 0.0000125 per hour (10.95% a year without compounding). The premium is how far the perp trades above or below the oracle (reference) price, sampled every 5 seconds and averaged over the hour. Our reading of the formula, not a statement from the docs: whenever the perp trades within 0.05% of the oracle price, the clamp makes the two terms add up to the interest, so funding sits at the fixed default of 0.0000125 per hour. Funding goes below that only when the perp trades clearly under the oracle price, and below zero only when it trades more than 0.05% under it. So the built-in default is positive, and it takes real selling pressure on the perp to push it negative.
2. *The research.* Schmeling, Schrimpf and Todorov (BIS Working Paper 1087) find that crypto carry is high at times and link it to leveraged traders wanting long positions while the capital available for the hedged trade is limited. He, Manela, Ross and von Wachter ("Fundamentals of Perpetual Futures") say funding arbitrage is not risk-free. A study of Binance funding carry (arXiv 2510.14435) finds profits shrinking since 2024.

**What our own data says.** We tested the claim on our own numbers (BTC, hourly payments from 8 June 2023):

| Period | Hours with negative funding | Share of hours |
|---|---|---|
| 8 June 2023 to 27 Nov 2026 | 3,816 of 30,441 | 12.5% |
| 2024 | 339 of 8,784 | 3.9% |
| 2025 | 783 of 8,760 | 8.9% |
| 2026 (to 27 Nov) | 1,607 of about 7,930 | 20.3% |

- Funding is zero or positive in about 7 hours out of 8, so "positive most of the time" holds in our data.
- The share of negative hours rises every year. That fits the falling yields in step 05 (24.14% in 2024, 5.59% in 2026) and means the test period, which starts in July 2025, is harder than the development period. We keep this in mind when we read the test result.

**Where the data comes from.** Funding history comes from the Hyperliquid API (step 01), 500 payments per request, saved as received in `data/raw/`. It is loaded unchanged into DuckDB (step 02), checked for gaps (step 03) and cleaned into `clean_funding` (step 04). Step 08 reads only the table `carry_always_on` built in step 05.

### The idea we test, and the choices we made

**Hypothesis:** funding is persistent. If the last hours paid badly, the next hours are likely to pay badly too, so stepping out after bad funding should avoid some losses. If the hypothesis is wrong, the rule can only add costs.

| Choice | What we chose | Why | What we did not do |
|---|---|---|---|
| Signal | Average funding income of the past N hours, not counting the current hour | Simple, uses only what was known at the time, one input | Price signals (we have no price data), machine learning, many inputs |
| Window N | 24, 72 and 168 hours (1 day, 3 days, 1 week) | Three clearly different speeds | Searching for the best N |
| Threshold | ON if the past average is at or above zero, or at or above the default 0.0000125 per hour | Zero means "stay unless funding turned negative". The default means "stay only while funding is at least normal". | Other thresholds |
| Variants | 6 (3 windows × 2 thresholds), fixed before looking at any result | The more variants you try, the more likely one wins by luck (Bailey and López de Prado). All six are reported. | Adding variants after seeing results |
| One-hour lag | The decision for an hour uses the hours before it, never the hour itself | You cannot know the hour's funding before it is paid | |
| When OFF | Earn nothing | Cautious. Lending the cash for about 3% a year could be added later. | Lending income while OFF |
| Cost | Each ON stretch costs one round trip (0.43% at 5 basis points). A stretch is one entry plus one exit. | Same cost as step 06, so always-on pays it once | Partial fills, different costs for entering and leaving |
| Split | Development: 8 June 2023 01:00 to 30 June 2025 23:00. Test: 1 July 2025 onward. Fixed by calendar before any result. | We build and look on the first part. The second part is used once, at the end (step 10). | Using the test period in step 08 |

**Example with N = 3 hours and threshold zero** (rates in % of notional; "skipped" is what always-on would have earned in an hour where the rule is OFF):

| Hour | Funding | Average of the 3 hours before | Rule | Income earned | Skipped |
|---|---|---|---|---|---|
| 4 | −0.00250 | +0.00125 (hours 1 to 3) | ON | −0.00250 | |
| 5 | −0.00250 | 0.00000 (hours 2 to 4) | ON (0 is not below 0) | −0.00250 | |
| 6 | −0.00250 | −0.00125 (hours 3 to 5) | OFF | 0 | −0.00250 |
| 7 | +0.00125 | −0.00250 (hours 4 to 6) | OFF | 0 | +0.00125 |
| 8 | +0.00125 | −0.00125 (hours 5 to 7) | OFF | 0 | +0.00125 |
| 9 | +0.00125 | 0.00000 (hours 6 to 8) | ON | +0.00125 | |

The rule paid for two bad hours before it stepped out (the lag), then stayed out two hours after funding recovered. That OFF stretch also adds one extra entry and exit.

### Step 08a: does recent funding predict the next 24 hours?

For every hour we compute the average of the past 24, 72 and 168 hours (using SQL window functions) and the average of the next 24 hours. The table is `signal_dev`.

**Dates and rows.** 17,904 rows per coin, from 15 June 2023 01:00 to 30 June 2025 00:00. The first row is 15 June because a full 168-hour past is needed. The last is 30 June 00:00 because a full 24-hour future inside the development period is needed. Missing payments are rows with zero income (step 04), so counting rows counts hours. The script stops if any row is later than 30 June 2025 23:00.

**Correlation** (1 means the past average and the next-24-hour average move together, 0 means unrelated):

| Coin | 24-hour window | 72-hour window | 168-hour window |
|---|---|---|---|
| BTC | 0.787 | 0.752 | 0.709 |
| ETH | 0.797 | 0.768 | 0.736 |

Recent funding is a good guide to the next day, and the shortest window is the best.

**What the next 24 hours paid after ON and after OFF** (BTC; % of notional a year, converted from the hourly rate × 8,760):

| Window | Threshold | Group | Hours | Share | Next 24 h, % a year | Next 24 h negative |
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

ETH looks the same (for example 24h, zero: ON +20.90%, OFF −1.74%).

- The signal works: after OFF with threshold zero, the next day paid below zero (−3.5% to −4.6% a year) and was negative in about 62% to 64% of cases.
- With threshold zero, OFF covers only 8% to 10% of all hours. Avoiding −3.5% for 10% of the year saves about 0.35 percentage points a year.
- With the default threshold, the OFF group still pays +4% to +5% a year, so leaving gives up income.

**How often the signal flips and what that costs** (BTC; one flip = half a round trip, 0.215% at 5 basis points):

| Window | Threshold | Flips | Flips a year | Cost, % a year |
|---|---|---|---|---|
| 24h | zero | 102 | 49.9 | 10.73 |
| 24h | default | 159 | 77.8 | 16.73 |
| 72h | zero | 32 | 15.7 | 3.37 |
| 72h | default | 91 | 44.5 | 9.57 |
| 168h | zero | 16 | 7.8 | 1.68 |
| 168h | default | 55 | 26.9 | 5.79 |

ETH flips 13 to 85 times a year, at 2.95% to 18.30% a year in cost.

### Step 08b: the six rules against always-on

For each hour, if the rule says ON we earn that hour's funding income (it can be negative). If OFF we earn nothing. Every ON stretch costs one round trip.

**Units and dates.** % of notional a year, before dividing by capital (so not the "on capital" numbers of step 06), 15 June 2023 to 30 June 2025 (2.04 years), 5 basis points of slippage. Always-on pays 0.43% once, which is 0.21% a year. The always-on net here (18.42%) is higher than step 06's 14.04% because this is a different part of history that includes the strong year 2024.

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

- "Income while ON" plus "Skipped while OFF" is what always-on earned. A negative skipped value means the rule avoided paying that much.
- **No rule beat always-on.** All twelve are behind by 1.26 to 19.91 percentage points a year, on both coins.
- The zero-threshold rules do avoid losses (0.13 to 0.58 points a year), but they pay 1.9 to 14.7 points a year in costs to do it.
- The default-threshold rules skip income that was still positive and pay costs on top.
- The slower the rule, the closer it gets to always-on (168h, zero is the closest on both coins).

### Step 08c: the rule never uses the future

The test `tests/test_no_lookahead.py` builds a fake 600-hour funding history and a second copy that is identical until hour 400 and holds absurd numbers (around −1% an hour) from hour 400. It runs the real SQL and the real rule on both. Signals and ON/OFF decisions at or before hour 400 must be identical. Two controls check that the test can fail: the next-24-hour column must differ (it looks ahead on purpose), and decisions after hour 400 must differ.

### Limits of step 08

- Development period only (about 2 years). The test period has not been read, so no claim is made yet about data the rules have not seen.
- No price data. The gain or loss from the coin and the perp price drifting apart (the basis) is not modelled. Rules based on price are not possible.
- OFF earns nothing. Lending the cash while OFF is not tested.
- One cost level (5 basis points). Each ON stretch is charged a full round trip.
- Reverse carry (short the coin, long the perp, for when funding is negative) is not modelled.
- Overlapping windows: neighbouring hours share 23 of their 24 hours, so 17,904 rows are much less than 17,904 independent pieces of evidence.
- The share of negative-funding hours rises with the years (table above), so the later test period may behave differently.
- Results are not yet shown as Sharpe ratio, worst drop or length of bad stretches. That is step 09.

## Run it

Run each command from the main folder of the repo. Numbers are as of 27 Nov 2026 (step 07 and step 08: 28 Nov 2026). The data keeps growing, so later runs differ slightly.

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

**Step 07a: download the HLP vault history and today's lending rates**

```
uv run python -m pipeline.step07a_fetch_alternatives
```

You should see: three lines `saved data/raw/hl_spot_meta.json`, `hl_hlp_vault_details.json` and `hl_borrow_lend_reserves.json`; `USDC token index: 0`; an HLP block with a table of 8 intervals (the `allTime` row has 104 points from 2023-05-10 to 2026-11-28); a lending table with 5 tokens; and the line `USDC supply rate now: 2.62% a year`.

**Step 07b: download the DefiLlama yield history**

```
uv run python -m pipeline.step07b_fetch_defillama
```

You should see: three blocks. `hl_earn_usdc` and `hl_hlp_usdc` have 39 rows each (2026-10-21 to 2026-11-28). `aave_v3_usdc_ethereum` has 1,392 rows (2023-02-06 to 2026-11-28). Each block shows the saved CSV, the rate statistics and the first and last 3 rows.

**Step 07c: clean and compare**

```
uv run python -m pipeline.step07c_compare
```

You should see: five sections. Table 0 is the cleaning report (Aave 4 days dropped, HLP 8 days dropped). Table 1 is carry against Aave per year. Table 2 is carry against HLP per year. Table 3 is the last 5 weeks. Table 4 lists the 5 highest Aave days and the 5 biggest HLP gaps.

**Step 08a: does recent funding predict the next 24 hours?**

```
uv run python -m pipeline.step08a_signal_check
```

You should see: section 0 with 17,904 rows per coin from 2023-06-15 01:00 to 2025-06-30, and the line `a full round trip at 5 bps costs 0.43% of notional (expected 0.43)`. Section 1 has 6 correlations (0.709 to 0.797). Section 2 has 26 rows: for each coin one `ALL` row and an ON and an OFF row for each of 3 windows and 2 thresholds. Section 3 has 12 rows with the number of flips and the cost a year.

**Step 08b: the six rules against always-on**

```
uv run python -m pipeline.step08b_rule_backtest
```

You should see: one table with 14 rows (always-on and 6 rules, for BTC and ETH). Always-on nets 18.42% (BTC) and 18.14% (ETH) a year. The column `net_vs_always_on` is below zero for all 12 rules.

**Step 08c: test that the rule never uses the future**

```
uv run python -m tests.test_no_lookahead
```

You should see: `Rows compared: 233 hours, up to and including 2024-01-17 16:00:00`, four lines ending in `PASS` (Check 1, Check 2, Control A, Control B), and `ALL PASSED: the rule uses only hours before the one it decides.`

## Steps so far

| Step | Files | What it does |
|---|---|---|
| 01 | `pipeline/step01_fetch_funding.py`, `funding_carry/hyperliquid.py` | Downloads all funding payments for BTC and ETH and saves them as CSV files |
| 02 | `pipeline/step02_load_raw.py` | Loads the CSV files into the DuckDB table `raw_funding` |
| 03 | `pipeline/step03_check_intervals.py`, `sql/step03_funding_gaps.sql` | Measures the hours between payments and prints a summary |
| 04 | `pipeline/step04_clean_funding.py`, `sql/step04_clean_funding.sql` | Builds the clean table `clean_funding` and prints checks |
| 05 | `pipeline/step05_carry_always_on.py`, `sql/step05_carry_always_on.sql` | Builds `carry_always_on`: income, running total and drawdown per hour. Prints yield tables and saves a chart |
| 06 | `pipeline/step06_net_carry.py`, `sql/step06_carry_totals.sql`, `funding_carry/costs.py` | Takes off fees and slippage and divides by the capital needed. Prints net yield tables |
| 07a | `pipeline/step07a_fetch_alternatives.py`, `funding_carry/hl_info.py` | Downloads the HLP vault history, today's lending rates and the token list from the Hyperliquid API |
| 07b | `pipeline/step07b_fetch_defillama.py`, `funding_carry/defillama.py` | Downloads the daily yield history of Aave, Hyperliquid Earn and HLP from DefiLlama |
| 07c | `pipeline/step07c_compare.py`, `funding_carry/alternatives.py` | Cleans the DefiLlama pools and prints the carry next to each alternative |
| 08a | `pipeline/step08a_signal_check.py`, `sql/step08a_signal_check.sql`, `funding_carry/split.py`, `funding_carry/signals.py` | Builds `signal_dev` (past and next averages, development period only) and prints correlations, ON/OFF results and flip costs |
| 08b | `pipeline/step08b_rule_backtest.py`, `funding_carry/backtest.py` | Runs the six rules and always-on with costs and prints the comparison |
| 08c | `tests/test_no_lookahead.py` | Checks that signals and decisions never depend on later data |

## Folder layout

- `funding_carry/` holds code that other files import, such as the Hyperliquid API client, the DefiLlama client, the fee numbers, the period split, the signal functions and the backtest function.
- `pipeline/` holds the numbered steps that you run, in order.
- `sql/` holds the SQL queries, numbered like the steps.
- `tests/` holds the tests, including one that checks the strategy never uses future data.
- `docs/` holds the build log, the figures and, later, the final report.
- `data/` holds the downloaded files (CSV and JSON) and the database. It is not stored in git.

## Plan

- Keep all data in DuckDB and use SQL and Python together.
- Build the strategy, the costs and the profit calculation as separate parts, with a test that the strategy never sees the future.
- Split the history by time into a part for building the strategy and a part for testing it.
- Try different settings and keep a log of every variant tried.
- Write a report with profit, Sharpe ratio, worst drop, a confidence range and a section on the limits of the test.

## Status

Data stage: steps 01 to 04 are done. Step 05 (the always-on carry, gross), step 06 (costs and capital), step 07 (comparison with alternatives) and step 08 (rule check, rule backtest, no-look-ahead test) are done. Step 08 used the development period only (to 30 June 2025). The test period has not been read. Result so far: none of the six rules beat always-on after costs. Next: step 09 (Sharpe ratio, worst drop, length of bad stretches), step 10 (the one-time run on the test period and the log of variants), step 11 (report and limits).

## Sources

- Hyperliquid docs on funding: https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding
- Public notes that list the same 8-hour to hourly switch: https://github.com/JohnGavin/historical/issues/1072
- Hyperliquid docs on fees (read on 28 Nov 2026): https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees
- Hyperliquid docs on portfolio margin (read, not modelled): https://hyperliquid.gitbook.io/hyperliquid-docs/trading/portfolio-margin
- Hyperliquid docs on the info endpoint (read on 28 Nov 2026): https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint
- Hyperliquid docs on protocol vaults, including HLP and the 4-day lockup (read on 28 Nov 2026): https://hyperliquid.gitbook.io/hyperliquid-docs/hypercore/vaults/protocol-vaults
- Hyperliquid docs on historical data (read on 28 Nov 2026): https://hyperliquid.gitbook.io/hyperliquid-docs/historical-data
- DefiLlama pages for Hyperliquid Earn and HLP (read on 28 Nov 2026): https://defillama.com/protocol/hyperliquid-earn and https://defillama.com/protocol/hyperliquid-hlp
- DefiLlama yield history endpoint used by step 07b: https://yields.llama.fi/chart/{pool id}
- Papers read on 28 Nov 2026 for the choice of rule and test design: He, Manela, Ross and von Wachter, "Fundamentals of Perpetual Futures"; Schmeling, Schrimpf and Todorov, "Crypto carry" (BIS Working Paper 1087); a study of Binance funding carry, https://arxiv.org/abs/2510.14435; Bailey and López de Prado on backtest overfitting and the deflated Sharpe ratio; Suhonen, Lennkh and Perez on the gap between backtested and live results.