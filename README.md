# funding-carry-backtest

**Question:** Would the funding carry used in NovaSIP (hold the coin, short its perpetual contract) have earned its advertised yield on real Hyperliquid history, after fees and slippage? And what happened when funding turned negative?

This is a separate project. The idea comes from NovaSIP, but no code is shared. Built with Python, SQL (DuckDB) and Git. Data as of 27 Nov 2026.

## Result so far

| Question | Answer (BTC; ETH is within 0.1 points) |
|---|---|
| What did the always-on carry earn? | 14.16% a year on notional before costs, from 8 Jun 2023 to 27 Nov 2026 |
| After fees and slippage? | 14.04% on notional, 11.70% on capital at 5x leverage (taker fees, 5 basis points of slippage per trade) |
| How did it change over time? | 24.14% in 2024, 10.63% in 2025, 5.59% in 2026 (before costs) |
| What happened when funding was negative? | Funding was negative in 12.5% of all hours (3.9% in 2024, 8.9% in 2025, 20.3% in 2026). The worst drop of the running total was 1.12% of notional. |
| Against lending? | Above Aave USDC in every year (by 9 to 15 points in 2023, by about 1.3 points in 2026). Below the HLP vault's realized profit in every year, which carries different risks. |
| Does a rule that steps out when funding looks bad help? | Recent funding does predict the next 24 hours (correlation 0.71 to 0.80), but none of six pre-declared rules beat always-on after costs (1.26 to 19.91 points a year behind, development period). |

The test period (from 1 July 2025) has not been used yet. Every table and check is in [`docs/build_log.md`](docs/build_log.md). The long walkthrough with the reasoning, expected outputs and sources is in [`docs/detailed_readme.md`](docs/detailed_readme.md).

## The idea in three lines

- A perpetual contract ("perp") is a futures contract with no expiry date. To keep its price close to the real coin price, longs and shorts pay each other a small amount regularly. This payment is called **funding**.
- When funding is positive, longs pay shorts. If you hold the coin and also short the perp, you earn the funding, and the price moves of the two positions cancel out. This is the **carry** trade.
- This project replays that trade on Hyperliquid's real history to see what it would have earned.

## How it works

```
Hyperliquid API  ──►  data/raw (CSV, never edited)  ──►  DuckDB table raw_funding
   Steps 01, 02                                              │ Steps 03, 04: find gaps, build clean table
                                                             ▼
                                                    clean_funding  ──►  carry_always_on (Step 05, gross)
                                                                              │ Step 06: fees, slippage, capital
                                                                              ▼
Steps 07a to 07c: Aave, HLP vault, Hyperliquid Earn  ──►  comparison tables (printed)
Step 08a: does recent funding predict the next 24 hours?  (development period only)
Step 08b: six on/off rules against always-on, after costs
Step 08c: test that a rule never uses data from the future
Next: 09 metrics, 10 validation on the test period, 11 report
```

## Choices and why

- **Always-on first.** It is the simplest version of the trade, so any rule has to beat it after costs.
- **Funding is positive most of the time.** Hyperliquid's formula adds a fixed default of 0.0000125 per hour (10.95% a year), and it takes real selling pressure on the perp to push funding below it. Our data agrees: funding was zero or positive in about 7 hours out of 8. The share of negative hours rises every year, which fits the falling yield.
- **Early 8-hour period kept but not used.** The main backtest starts on 8 June 2023, when hourly payments begin.
- **Missing payments count as zero income.** There are 3, the cautious choice.
- **Rules fixed in advance.** Six variants (3 windows × 2 thresholds), all reported, to avoid picking a lucky one.
- **Development and test periods split by calendar:** development until 30 Jun 2025, test from 1 Jul 2025. The test period is used once, at the end.
- **Decisions use only past data**, with a one-hour lag, and a test proves it.

Reasons, sources and the tables behind each choice are in the build log (Steps 04, 06 and 08).

## Limits

- No price data, so the basis (coin and perp prices drifting apart) and liquidation of the short are not modelled.
- Slippage and leverage are assumptions. Fees are Hyperliquid's base taker rates.
- Hyperliquid's own lending has only 5 weeks of history; HLP's yearly figures use points 14 days apart.
- The rule tests use 2 years of data, with overlapping windows, and OFF earns nothing in them.
- Reverse carry (short the coin, long the perp) is not modelled.
- Sharpe ratio and length of bad stretches are not computed yet (Step 09).

## Run it

Run each command from the main folder of the repo. Numbers are as of 27 Nov 2026 (steps 07 and 08: 28 Nov 2026). The data keeps growing, so later runs differ slightly.

```
uv sync
```

| Command | What it does | You should see |
|---|---|---|
| `uv run python -m pipeline.step01_fetch_funding` | Downloads all funding payments (about 5 minutes) | `data/raw/funding_BTC.csv` and `funding_ETH.csv`, 30,520 rows each, 2023-05-12 to 2026-11-27 |
| `uv run python -m pipeline.step02_load_raw` | Loads the CSV files into DuckDB | table `raw_funding`, 30,520 rows per coin |
| `uv run python -m pipeline.step03_check_intervals` | Checks the time between payments | per coin: 1 first payment, 81 payments 8 hours apart, 30,435 one hour apart, 3 two hours apart |
| `uv run python -m pipeline.step04_clean_funding` | Builds the clean table | `clean_funding`, 30,523 rows per coin (3 missing), 0 duplicates |
| `uv run python -m pipeline.step05_carry_always_on` | Always-on carry, gross, and a chart | 61,046 rows, BTC 14.16% and ETH 14.14% a year, chart saved to `docs/figures/step05_cumulative_funding.png` |
| `uv run python -m pipeline.step06_net_carry` | Takes off fees and slippage, divides by capital | round-trip cost 0.23%, 0.43%, 0.63%; an 18-row grid; BTC 11.70% on capital at 5x and 5 bps |
| `uv run python -m pipeline.step07a_fetch_alternatives` | Downloads the HLP vault history and today's lending rates | three saved JSON files, `USDC token index: 0`, `USDC supply rate now: 2.62% a year` |
| `uv run python -m pipeline.step07b_fetch_defillama` | Downloads daily yields of Aave, Hyperliquid Earn and HLP | Earn and HLP 39 rows each, Aave 1,392 rows |
| `uv run python -m pipeline.step07c_compare` | Cleans and compares with the carry | five tables: cleaning report, carry against Aave, against HLP, last 5 weeks, odd values |
| `uv run python -m pipeline.step08a_signal_check` | Does recent funding predict the next 24 hours? | 17,904 rows per coin, the line `a full round trip at 5 bps costs 0.43% (expected 0.43)`, 6 correlations, ON/OFF table, flip costs |
| `uv run python -m pipeline.step08b_rule_backtest` | Six rules against always-on | 14 rows; always-on nets 18.42% (BTC) and 18.14% (ETH); `net_vs_always_on` is below 0 for all 12 rules |
| `uv run python -m tests.test_no_lookahead` | Checks the rule never uses the future | four `PASS` lines and `ALL PASSED` |

## Folder layout

- `funding_carry/` code that other files import: API clients, fee numbers, the period split, signal and backtest functions.
- `pipeline/` the numbered steps you run, in order.
- `sql/` the SQL queries, numbered like the steps.
- `tests/` tests, including the no-look-ahead test.
- `docs/` the build log (every step, table, check and decision) and the figures.
- `data/` downloaded files and the database. Not stored in git.

## Status

Steps 01 to 08 are done on the development period (to 30 June 2025). The test period has not been read. Next: step 09 (Sharpe ratio, worst drop, length of bad stretches), step 10 (the one-time run on the test period, a sensitivity grid and the log of all variants) and step 11 (report and limits).

## Sources

- Hyperliquid docs: [funding](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding), [fees](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees), [portfolio margin](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/portfolio-margin), [info endpoint](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint), [protocol vaults](https://hyperliquid.gitbook.io/hyperliquid-docs/hypercore/vaults/protocol-vaults), [historical data](https://hyperliquid.gitbook.io/hyperliquid-docs/historical-data) (read on 28 Nov 2026).
- Public notes that list the 8-hour to hourly switch on 8 June 2023: https://github.com/JohnGavin/historical/issues/1072
- DefiLlama pages for [Hyperliquid Earn](https://defillama.com/protocol/hyperliquid-earn) and [HLP](https://defillama.com/protocol/hyperliquid-hlp), and the yield history endpoint https://yields.llama.fi/chart/{pool id}
- Papers for the design of the rule and the test (read on 28 Nov 2026): He, Manela, Ross and von Wachter, "Fundamentals of Perpetual Futures"; Schmeling, Schrimpf and Todorov, "Crypto carry" (BIS Working Paper 1087); a study of Binance funding carry, https://arxiv.org/abs/2510.14435; Bailey and López de Prado on backtest overfitting; Suhonen, Lennkh and Perez on backtested against live results.