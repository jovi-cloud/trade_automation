# L10.4: NIFTY Index-Point Shadow Paper Trading and Daily Points Reporter

**Programme:** L10 — Operational AI Trading Desk Readiness
**Stage:** L10.4 — Shadow paper-trading engine and daily performance reporter
**Status:** Implemented, DB-free tests passing. Database integration test written but **not run** (migration 006 not applied; see Section 7).
**Frozen baselines untouched:** L4 (`bf89b0b`), L5 (`d679a4b`), L6 (`4502356`), L7 (`17e3802`)

---

## 1. Scope and Units

- Instrument: `NSE:NIFTY 50` (instrument token 256265).
- **All prices and P&L are NIFTY INDEX POINTS.** Nothing converts points to rupees. The reporter says so in its output.
- No orders are placed. No broker call is made.
- The L10.2 monetary guard (`PersistentOperationalRiskGuard`) is **not** used for sizing. It rejects `NSE:NIFTY 50` by design, because no verified tradable contract spec exists. Shadow trades do not pass through it, and the guard was not bypassed or changed.

## 2. Files Added

| File | Purpose |
|---|---|
| `migrations/006_paper_shadow_trades.sql` | Additive migration: one new table `paper_shadow_trades` plus an index. |
| `migrations/006_paper_shadow_trades_rollback.sql` | Drops only `paper_shadow_trades`. |
| `src/paper_trading/__init__.py` | Public exports. |
| `src/paper_trading/errors.py` | `PaperTradingError`, `InvalidPaperSignalError`, `PaperTradingPersistenceError`. |
| `src/paper_trading/models.py` | `PaperSignal`, `PaperTradeResult`, `PaperRejection`, constants, validation. |
| `src/paper_trading/engine.py` | `simulate_paper_trade` (one signal) and `simulate_paper_session` (one day). |
| `src/paper_trading/reporter.py` | `build_points_report`, `format_points_report`. |
| `src/paper_trading/repository.py` | `PostgresPaperTradeRepository` (caller owns the transaction). |
| `tests/test_paper_trading_engine.py` | 22 DB-free tests. |
| `tests/test_paper_trading_repository.py` | 1 PostgreSQL integration test (TEST rows, rolled back). |

Reused, not modified: `src/backtest/costs.py` (`PointCostModel`), `src/market_data/models.py` (`MarketBar`), `src/market_data/session.py` (`IST`).

## 3. Simulation Rules

1. **Entry:** the first 1m bar whose open time is at or after `signal_time` fills at its open plus adverse slippage.
   - Rejected if that bar is at or after the 15:10 IST cutoff (`AFTER_EOD_CUTOFF`) or no bar exists (`NO_ENTRY_BAR`).
   - Rejected if the entry open is already beyond the stop (`ENTRY_OPEN_BEYOND_STOP`).
2. **Levels:** stop and target sit at fixed point distances from the fill price.
3. **Exits, checked on 1m bars starting with the entry bar:**
   - Gap through stop or target fills at the bar open (`GAP_STOP` / `GAP_TARGET`).
   - If stop and target are both touched in one bar, the stop is assumed first (`same_bar_conflict = True`).
   - Otherwise the level is hit: `STOP` or `TARGET`.
4. **EOD:** an open trade exits at the open of the first bar at or after 15:10 IST (`EOD`). If data ends first, it exits at the last close (`DATA_END`).
5. **Slippage:** every exit pays adverse slippage. Entry slippage is included in the fill price.
6. **Costs:** `PointCostModel.round_trip_cost_points` is charged once per trade.
7. **Session limits:** at most one open position (a signal arriving before the prior exit is rejected `POSITION_OPEN`), and at most `max_trades_per_day` entries (default 3, rejected `MAX_TRADES_PER_DAY`). Bars must be strictly increasing in time.

**Decision (recorded):** there is no daily points-loss cap in this stage. The ₹400 daily loss limit is a rupee rule and cannot be applied to index points without an invented contract multiplier. The points report shows the drawdown instead.

## 4. Storage

`paper_shadow_trades` holds one row per closed shadow trade. Its `unit` column is constrained to `INDEX_POINTS`. `signal_id` is unique, so re-recording a trade is a no-op. The existing `trades`, `trade_signals`, `trade_events`, and `daily_risk_state` tables are not touched.

## 5. Reporter Output

`build_points_report` returns trades, wins, losses, breakevens, gross points, cost points, net points, win rate, expectancy per trade, max drawdown (peak to trough on cumulative net points), and rejection counts by reason. `format_points_report` prints these with `unit: INDEX_POINTS` and the disclaimer "not rupees".

## 6. Test Results

Run with the project venv (Python 3.13.7), DB-free:

```
python -B -m unittest tests.test_paper_trading_engine tests.test_backtest_engine
Ran 27 tests in 0.058s — OK
```

- 22 new paper-trading tests cover: long target, short stop, stop-first conflict, gap stop, costs and slippage applied once, EOD exit, data-end exit, no bar, at/after cutoff, entry beyond stop, max 3 trades per day, single open position, unsorted-bar refusal, input validation, reporter arithmetic (drawdown 8 on the test path), empty report, and points labelling.
- 8 existing `tests/test_backtest_engine.py` tests still pass.
- One of my own new tests initially had the wrong expectation for the entry-beyond-stop case. I corrected the test, not the engine (see Section 8).

## 7. Not Yet Verified

- **Migration 006 is not applied** to the `trading_desk` database. I did not run DDL against it.
- **`tests/test_paper_trading_repository.py` has not been run.** It needs migration 006 applied first.
- Frozen L4–L7 code: verified unchanged (`git diff --stat 17e3802` over `src/risk`, `src/database`, `src/market_data`, `src/integrations`, `src/research`, `src/agents`, `src/application`, `src/orchestration`, `src/desk_control` shows no changes).
- The L10.2 and L10.3 suites (61 tests) and the full discovery run were not re-run in this stage.

To apply migration 006 yourself (after review), run the SQL file in your PostgreSQL client against `trading_desk`. Use the rollback file to undo it. Then run:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_paper_trading_repository -v
```

## 8. Notes and Limitations

- Stops and targets are relative to the fill, so the "entry beyond stop" check only fires when slippage is larger than the stop distance. The test covers that case.
- Stop-first on a same-bar conflict is conservative but still an assumption. A 1m bar cannot show the sequence of its high and low.
- No strategy is included. L9 found no validated strategy, so the engine takes signals from the caller. Tests use fixtures only.
- No daily points-loss stop and no rupee conversion (see Section 3).
- Git: all new files are untracked. Nothing has been committed or pushed.

## 9. Recommended Next Stage

L10.5 (per the earlier roadmap): read-only operational dashboard and daily runbook. Scope and approval needed before starting.
