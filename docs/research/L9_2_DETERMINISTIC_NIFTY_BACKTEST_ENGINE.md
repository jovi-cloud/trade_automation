# L9.2: Deterministic NIFTY Index Backtesting Engine

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`) | L8 Closed (`L8.13`)  
**Status:** Implemented & Verified (Isolated `src/backtest/`; no L4–L7 modifications, no broad strategy optimization)

---

## 1. Architecture & Module Inventory (`src/backtest/`)

| Module | Responsibility |
|---|---|
| `src/backtest/__init__.py` | Public exports for engine, config, models, cost model, data loader, and strategies. |
| `src/backtest/exceptions.py` | `BacktestError`, `BacktestConfigError`, `BacktestDataError`, `BacktestExecutionError`. |
| `src/backtest/models.py` | Immutable `BacktestConfig` (with `config_hash`), `SignalEvent`, `TradeRecord`, `SignalRejection`, `SessionResult`, `PerformanceMetrics`, `BacktestResult`. |
| `src/backtest/data_loader.py` | `load_aligned_sessions()` — validates chronological order, duplicates, OHLC integrity, `is_complete`, `NseMarketCalendar` verification, `expected_5m_bars=75`, and `1m` coverage through `15:10 IST`. |
| `src/backtest/costs.py` | `PointCostModel` — point-denominated `cost_per_side` + `slippage_per_side`, `scaled()` for `1×`/`2×`/`3×` sensitivity, and `to_trade_costs()` integration with `src.risk.TradeCosts`. |
| `src/backtest/risk.py` | `DailyRiskState` — enforces `max_trades_per_day (3)`, `max_daily_loss_points` / `max_daily_loss_r`, and `eod_cutoff (15:10 IST)`. |
| `src/backtest/execution.py` | `simulate_session_trades()` — next `1m` bar open entry after `signal_complete_time`, gap handling, conservative `stop_first` same-bar conflict resolution, single-open-position rule, and `15:10 IST` EOD liquidation. |
| `src/backtest/metrics.py` | Computes trade-level and session-level metrics (win rate, gross/net points, expectancy in points and R, max drawdown in points and R, profit factor, consecutive losses, conflict count) and `result_fingerprint`. |
| `src/backtest/strategies.py` | `StrategySignalGenerator` protocol + deterministic implementations for `L9-H-01`, `L9-H-02`, `L9-H-03`, and `L9-H-04`. |
| `src/backtest/engine.py` | `NiftyBacktestEngine` (`run_datasets()`, `run_bars()`) orchestrating end-to-end deterministic runs. |

---

## 2. Execution-Model Specification
1. **Signal Generation (`5m`):** Signals are generated only from completed `5m` bars (`signal_complete_time = signal_time + 5m`). Never filled at the signal candle's close.
2. **Entry Execution (`1m`):** Filled at the **open** of the first `1m` bar with `bar_1m.timestamp >= signal_complete_time` (and `< 15:10 IST`), adjusted for entry slippage (`+slippage` LONG, `-slippage` SHORT). If `bar_1m.open` already gaps past `stop_price`, the signal is rejected (`entry_open_beyond_stop`).
3. **Stop-Loss, Target & Gap Rules (`1m`):**
   - **Gap Stop / Gap Target:** If `bar_1m.open` opens beyond `stop_price` (`EXIT_GAP_STOP`) or `target_price` (`EXIT_GAP_TARGET`), fills at `bar_1m.open`.
   - **Same-Bar Conflict (`CONFLICT_STOP_FIRST`):** If both `stop_price` and `target_price` are touched within the same `1m` bar, conservatively fills at `stop_price` (`EXIT_STOP`) and records `same_bar_conflict = True`.
4. **End-of-Day Liquidation (`15:10 IST`):** Any open position at `bar_1m.timestamp >= 15:10 IST` is liquidated at `bar_1m.open` (`EXIT_EOD`), avoiding overnight carry and avoiding the `2026-08-03..12-04` `15:15–15:29` zero-range anomaly.

---

## 3. Cost Handling & Risk-Control Implementation
- **Costs (`PointCostModel` + `src.risk.TradeCosts`):** Applied **once** per closed trade (`net_points = gross_points - round_trip_slippage - round_trip_cost`), keeping `gross_points` and `net_points` separate. Point-denominated costs are explicitly distinguished from INR charges because index OHLC backtests have no lot size or rupee multiplier.
- **Risk Controls (`DailyRiskState`):** Enforces `max_trades_per_day = 3`, `max_daily_loss_r` / `max_daily_loss_points`, `eod_cutoff = 15:10 IST`, and single open position at a time. Note: the user's provisional ₹100/trade and ₹400/day rupee limits are **not** claimed to be enforced in INR by an index-point backtest without a tradable contract multiplier.

---

## 4. Data-Quality Safeguards
- Rejects duplicate timestamps, non-chronological bars, incomplete bars (`is_complete=False`), and invalid OHLC (`low <= 0`, `high < low`, `open`/`close` outside `[low, high]`).
- Excludes unverified calendar dates, weekends/holidays, and incomplete `5m` sessions (`!= 75` bars, e.g., `2025-10-21` Muhurat).
- Hard `15:10 IST` EOD liquidation prevents any trade from entering or exiting during the `15:15–15:29 IST` zero-range anomaly window.

---

## 5. Unit, Integration & Connectivity Test Results
- **Unit & Synthetic Integration (`tests/test_backtest_engine.py`):** **7/7 passed** (`0.065s`) covering signal timestamps, `1m` next-bar execution, stop/target fills, gap stops/targets, `stop_first` same-bar conflicts, single-application transaction costs & slippage, `max_trades_per_day=3`, `max_daily_loss_r`, `15:10 IST` EOD liquidation, duplicate/invalid data rejection, `H-01`–`H-04` synthetic runs, and `result_fingerprint` reproducibility.
- **Real NIFTY PostgreSQL Connectivity Smoke Check (`2024-01-01`–`2024-01-10`):** Connected `NiftyBacktestEngine.run_datasets()` to `ResearchDatasetBuilder` `5m` + `1m` datasets (`8` eligible sessions, `8` trades, deterministic `result_fingerprint = 4e602af2687e753775bf8cd059a3ce4d9d5b8e0414cbbd1f54fb8bd273fa1481` verified).
- **Frozen-Layer Isolation:** `git diff --stat 17e3802` confirmed `0` changes to any frozen L4–L7 `src/` module or existing test file, and `config/nse_calendar.json` remained unchanged since `L8.2B`.

---

## 6. Known Limitations & Readiness for `L9-H-01`–`L9-H-04`
- **Limitations:** Index-point / R-multiple only (no rupee conversion or NIFTY options chain/Greeks/theta); `L9-H-02` relies on the frozen Exploratory `P90 = 39.20` pts threshold; `1m` datasets must be loaded within L6/L7 memory bounds (annual partitions or combined `1m` slice).
- **Readiness:** **`L9-H-01`, `L9-H-02`, `L9-H-03`, and `L9-H-04` are all READY** for controlled Exploratory (`2024–2025`) vs Confirmation (`2026`) testing in **L9.3**.

---

## 7. Reproducibility Procedure & Recommended L9.3 Scope
- **Reproducibility:** Pass an immutable `BacktestConfig` (with `config_hash`), verified `5m` and `1m` `ResearchDataset`s (with SHA-256 fingerprints), and a `StrategySignalGenerator` to `NiftyBacktestEngine.run_datasets()`; identical inputs always produce an identical `result_fingerprint`.
- **Recommended L9.3 Scope (Awaiting Approval):** Run controlled Exploratory (`2024–2025`) vs Confirmation (`2026`) backtests for **`L9-H-01` through `L9-H-04`** with `1×`/`2×`/`3×` cost sensitivity and Holm multiple-testing correction, preserving all negative/falsified outcomes.
