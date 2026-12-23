# L10.2: NIFTY Operational Risk Guard & PostgreSQL Trade Journal

**Programme:** L10 — Operational AI Trading Desk Readiness  
**Stage:** L10.2 — Persistent Operational Risk Guard & PostgreSQL Trade Journal  
**Project Path:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Date:** 2026-12-10  
**Frozen Baselines Preserved:** L4 (`bf89b0b`), L5 (`d679a4b`), L6 (`4502356`), L7 (`17e3802`)

---

## 1. Architecture and Module Inventory

All L10.2 components were implemented in isolated packages without modifying any frozen L4–L7 modules (`src/risk/`, `src/database/`, etc.), L8/L9 artifacts, or the L9 backtesting engine (`src/backtest/`):

- **`migrations/005_operational_risk_and_trade_journal.sql`** (+ `migrations/005_operational_risk_and_trade_journal_rollback.sql`): Additive schema migration applied to PostgreSQL `trading_desk`.
- **`src/trade_journal/`**:
  - `errors.py`: `TradeJournalError`, `InvalidJournalInputError`, `DuplicateEntityError`, `InvalidLifecycleTransitionError`, `JournalNotFoundError`, `JournalPersistenceError`.
  - `models.py`: Lifecycle constants (`SIGNAL_CREATED`, `RISK_APPROVED`, `PAPER_ENTRY`, `PAPER_EXIT`, `JOURNALED`, `REJECTED`, `CANCELLED`, `FAILED`), transition validator, `Decimal` & timezone-aware validators, `TradeSignalRecord`, `TradeRecord`, `TradeEventRecord`, `DailyTradeSummary`.
  - `repository.py`: `PostgresTradeJournalRepository` for transactional CRUD and auditing on `trade_signals`, `trades`, and `trade_events`.
  - `__init__.py`: Public exports.
- **`src/operational_risk/`**:
  - `errors.py`: `OperationalRiskError`, `InvalidRiskConfigError`, `RiskDatabaseUnavailableError`, `InconsistentRiskStateError`.
  - `config.py`: `OperationalRiskConfig` (`DEFAULT_OPERATIONAL_RISK_CONFIG`).
  - `sizing.py`: `TradableInstrumentSpec`, `SizedTradeRisk`, `SizingEvaluation`, `InstrumentSizingRegistry` (reuses `TradeCosts` from `src.risk.config`).
  - `models.py`: `DailyRiskState`, `EntryAuthorizationRequest`, `EntryAuthorizationDecision`, and machine-readable reason codes.
  - `guard.py`: `PersistentOperationalRiskGuard`.
  - `__init__.py`: Public exports.
- **Tests:**
  - `tests/test_trade_journal.py` (4 integration tests against isolated PostgreSQL test rows).
  - `tests/test_operational_risk_guard.py` (7 integration/concurrency/unit tests against isolated PostgreSQL test rows).

---

## 2. Risk-State Model

`OperationalRiskConfig` defines the approved provisional limits using exact `Decimal` rupees (never binary floats):

| Parameter | Default Value |
|---|---|
| `starting_capital` | `Decimal("10000.00")` (₹10,000) |
| `max_risk_per_trade` | `Decimal("100.00")` (₹100) |
| `max_daily_net_loss` | `Decimal("400.00")` (₹400) |
| `max_trades_per_day` | `3` |
| `max_open_positions` | `1` |
| `timezone_name` | `"Asia/Kolkata"` |
| `max_data_age_seconds` | `30` |
| `max_signal_age_seconds` | `60` |

`daily_risk_state` persists per-session (`session_date DATE PRIMARY KEY`):
- `starting_capital`, `realized_gross_pnl`, `realized_charges`, `realized_net_pnl`, `open_risk_reserved`, `entries_count`, `open_positions_count`, `active_trade_id`, `is_locked`, `lock_reason`, `updated_at`.
- Restarting the application reloads the exact persisted state for the current `Asia/Kolkata` NSE session date; daily counters reset only when a new `session_date` row is initialized.

---

## 3. Entry Authorization Rules

`PersistentOperationalRiskGuard.authorize_entry()` and `authorize_and_open_paper_trade()` enforce all 9 checks fail-closed:

1. **NSE Session Validity (`INVALID_NSE_SESSION`):** `NseMarketCalendar.get_session(session_date)` must be `is_verified=True`, `is_trading_day=True`, and `contains(timestamp)`.
2. **Freshness (`STALE_MARKET_DATA`, `STALE_SIGNAL`):** `0 <= data_age_seconds <= 30` and `0 <= signal_age_seconds <= 60`.
3. **Instrument Support (`UNSUPPORTED_INSTRUMENT`, `UNVERIFIED_INSTRUMENT_SIZING`):** Evaluated via `InstrumentSizingRegistry`.
4. **Position Sizing (`INVALID_POSITION_SIZING`):** Positive integer quantity, multiple of verified `lot_size`, valid `LONG`/`SHORT` stop placement, explicit `TradeCosts`.
5. **Per-Trade Risk Cap (`TRADE_RISK_LIMIT_EXCEEDED`):** `worst_case_total_loss <= Decimal("100.00")`.
6. **Daily Risk Lock (`DAILY_RISK_LOCKED`):** `not state.is_locked`.
7. **Max Daily Trades (`MAX_DAILY_TRADES_REACHED`):** `state.entries_count < 3`.
8. **Max Open Positions (`OPEN_POSITION_EXISTS`):** `state.open_positions_count < 1`.
9. **Daily Net-Loss Cap (`DAILY_LOSS_LIMIT_EXCEEDED`):** `(-realized_net_pnl) + open_risk_reserved + worst_case_total_loss <= Decimal("400.00")`.

On any PostgreSQL error or inconsistent state, the guard fails closed with `DATABASE_UNAVAILABLE` or `INCONSISTENT_RISK_STATE` and never assumes zero loss or zero open positions.

---

## 4. Daily Loss and Charges Calculations

- **Closed Trade Net P&L:** `net_pnl = gross_pnl - total_costs` (exact `Decimal`).
- **Session Realized Net P&L:** `realized_net_pnl = realized_gross_pnl - realized_charges`.
- **Open-Position Risk Reservation:** Opening a trade adds `worst_case_total_loss` (stop-loss rupee distance + estimated `TradeCosts`) to `open_risk_reserved`. Closing or cancelling the trade releases that reservation.
- **Auto-Lock:** When `realized_net_pnl <= -Decimal("400.00")`, `is_locked` is set to `True` (`lock_reason = "DAILY_LOSS_LIMIT_REACHED"`), persisting across restarts.

---

## 5. Position Sizing Limitations

- NIFTY 50 index points (`NSE:NIFTY 50`, `NIFTY 50`, `NIFTY50`) cannot directly convert into rupee risk without a verified tradable contract and sizing model.
- `InstrumentSizingRegistry` contains **no** invented options lot sizes, contract multipliers, premiums, brokerage schedules, or bid/ask spreads.
- Raw index symbols and unregistered symbols are rejected fail-closed (`UNSUPPORTED_INSTRUMENT` / `UNVERIFIED_INSTRUMENT_SIZING`).

---

## 6. Database Repository Design

`PostgresTradeJournalRepository` (`src/trade_journal/repository.py`) operates over `trade_signals`, `trades`, and `trade_events`:
- Signal operations: `create_signal` (idempotent on `idempotency_key`), `get_signal`, `update_signal_status`.
- Trade operations: `create_trade` (idempotent on `client_trade_id`), `get_trade`, `get_trade_by_client_id`, `record_entry`, `record_exit`, `cancel_trade`, `mark_trade_journaled`, `mark_trade_failed`.
- Query & audit operations: `list_trades_by_date_and_status`, `reconstruct_open_positions`, `get_daily_summary` (`DailyTradeSummary` in `Decimal`), `list_trade_events`.
- Historical records are never deleted or overwritten; `trade_events` is append-only with unique `idempotency_key`.

---

## 7. Transaction and Concurrency Guarantees

- `authorize_and_open_paper_trade`, `record_paper_trade_exit`, and `cancel_paper_trade` execute inside a single PostgreSQL transaction (`with conn.transaction():`).
- `SELECT ... FROM daily_risk_state WHERE session_date = %s FOR UPDATE` serializes concurrent entry/exit attempts for the same trading session, preventing simultaneous open positions, >3 entries, or double-counted charges/P&L.
- `client_trade_id` and `trade_events.idempotency_key` unique constraints ensure idempotent replay.

---

## 8. Paper-Trade Lifecycle

Supported auditable lifecycle transitions in `src/trade_journal/models.py`:
- `SIGNAL_CREATED → RISK_APPROVED → PAPER_ENTRY → PAPER_EXIT → JOURNALED`
- Failure/rejection/cancellation paths: `REJECTED`, `CANCELLED`, `FAILED`.
- Invalid transitions (e.g., exiting a `CANCELLED` trade) raise `InvalidLifecycleTransitionError`.
- No live order placement or automated execution is connected.

---

## 9. Unit and Integration Test Results

- **`tests.test_trade_journal` + `tests.test_operational_risk_guard`** (`.\.venv\Scripts\python.exe -m unittest tests.test_trade_journal tests.test_operational_risk_guard -v`):
  - **11/11 passed** (`5.195s`) against live PostgreSQL using isolated `TEST:*` symbols and `2099-*` test-only session dates (cleaned up in `tearDown` / `tearDownClass`).
  - Covered: ₹100 trade risk cap, ₹400 daily net-loss cap with charges, 3-trade daily limit + 4th rejected, simultaneous 2nd position rejected, concurrent 2-thread entry race (1 approved, 1 `OPEN_POSITION_EXISTS`), restart recovery, NSE session boundary reset, idempotent replay, holiday & stale-data rejection, DB outage fail-closed (`DATABASE_UNAVAILABLE`), unsupported `NSE:NIFTY 50` rejection, signal/trade/event CRUD, charges applied once, lifecycle transitions, daily summary, and transaction rollback on simulated failure.
- **`tests.test_backtest_engine`:** **8/8 passed** (`0.077s`).
- **Frozen Isolation Check (`git diff --stat 17e3802 -- ...`):** Zero modifications to any frozen L4–L7 source or test files (only `config/nse_calendar.json` from L8.2B).

---

## 10. Migration Details

- **Applied Migration:** `migrations/005_operational_risk_and_trade_journal.sql`
  - Additively extends `trade_signals` (`idempotency_key`, `session_date`, `metadata`), `trades` (`client_trade_id`, `session_date`, `risk_at_entry`, `setup_name`, `rationale`, `lifecycle_state`, `is_paper`, `created_at`, `updated_at`, `metadata`), and `trade_events` (`idempotency_key`, `lifecycle_state`).
  - Adds `daily_risk_state` and `risk_decision_log` tables.
- **Rollback Script:** `migrations/005_operational_risk_and_trade_journal_rollback.sql` (drops the L10.2 tables, constraints, indexes, and additive columns without touching L1–L9 data).

---

## 11. Known Limitations

1. **NIFTY Tradable Contract Sizing:** No verified NIFTY options/futures contract specification or brokerage/spread schedule is registered yet; raw `NSE:NIFTY 50` index entries fail closed until a verified tradable instrument spec is provided.
2. **No Paper Fill Simulator Yet:** `L10.2` provides the risk gate and journal persistence; simulated bar/tick fill execution and EOD paper square-off belong to `L10.3`.

---

## 12. Recommended L10.3 Scope

**Stage L10.3: Paper-Trading Execution Engine & Daily Performance Reporter**
1. Build a manual/paper trade lifecycle service (`src/paper_trading/`) wired to `PersistentOperationalRiskGuard` and `PostgresTradeJournalRepository`.
2. Support paper entry/exit against verified live/historical `market_bars` with explicit `TradeCosts` and stop/target monitoring.
3. Implement daily and multi-day historical journal performance reporting (win rate, expectancy, realized gross/net P&L, charges, max drawdown) from PostgreSQL `trades`.
