# funding-carry-backtest

A backtest of delta-neutral funding carry on Hyperliquid, testing the strategy used in NovaSIP.

## Question

Would the delta-neutral funding carry used in NovaSIP (long spot, short perpetual) have earned its advertised yield on real Hyperliquid history, after fees and slippage, and what happened when funding turned negative?

## Planned approach

- Data: Hyperliquid funding and price history, stored in DuckDB
- Pipeline: ingest, clean (UTC, gaps, duplicates), transform with SQL, analyse in Python
- Backtest: signal, costs and PnL as separate modules, with a test that rules out look-ahead bias
- Validation: in-sample and out-of-sample split, sensitivity grid, log of variants tried
- Report: PnL, Sharpe, drawdown, confidence interval, and a limits section

## Status

Phase 1: data ingestion.
