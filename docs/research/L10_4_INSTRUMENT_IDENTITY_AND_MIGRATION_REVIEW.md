# L10.4 Instrument Identity Audit and Migration 006 Final Review

**Date:** 2026-12-10
**Status:** Canonical identity **approved and implemented** in L10.4 paper-trading code (Section 0). Migration 006 **approved for review only, NOT applied**. Nothing committed or pushed.

---

## 0. Approval Record (kept separate)

| Decision | Status | Date | Scope |
|---|---|---|---|
| **Canonical instrument identity** | **APPROVED AND IMPLEMENTED** | 2026-12-10 | Exchange `NSE`; canonical key `NIFTY`; display `NSE:NIFTY 50`. Applied to `src/paper_trading/` and its tests only. |
| **Migration 006 (`paper_shadow_trades`)** | **PENDING. Not approved for application.** | — | Requires a separate, explicit approval. The identity approval does not extend to it. |
| Optional changes to L10.2 (`src/operational_risk/sizing.py`, bare `NIFTY` exclusion) | **NOT approved, NOT implemented** | — | Requires explicit approval. |
| Optional change to L10.3 (`src/monitoring/health.py`, default symbol) | **NOT approved, NOT implemented** | — | Requires explicit approval. |
| Optional `CHECK (symbol = 'NIFTY')` in migration 006 | **NOT approved, NOT implemented** | — | Would change the migration file and needs re-review. |

### 0.1 What was implemented under the identity approval

- **New:** `src/paper_trading/instrument.py`. Constants `CANONICAL_SYMBOL = "NIFTY"`, `CANONICAL_EXCHANGE = "NSE"`, `DISPLAY_SYMBOL = "NSE:NIFTY 50"`, `KITE_TRADINGSYMBOL = "NIFTY 50"`. Functions `is_canonical`, `require_canonical`, `to_display`. Exact match after strip and upper. No fuzzy matching.
- **Modified:** `src/paper_trading/models.py` (stored key is now `NIFTY`; the display form is no longer stored), `src/paper_trading/engine.py` (refuses any bar whose symbol or exchange is not canonical), `src/paper_trading/reporter.py` (label uses `to_display()`).
- **Modified (tests):** `tests/test_paper_trading_engine.py` (bar fixtures now use `NIFTY`; monetary-guard tests still use `NSE:NIFTY 50`, which is correct because they test the L10.2 guard).
- **New (tests):** `tests/test_paper_trading_identity.py` (11 tests: 6 mapping, 4 engine, 1 read-only stored-data).
- **Not modified:** migration 006 and its rollback; `src/operational_risk/`; `src/monitoring/`; `src/trade_journal/`; all frozen L4–L7 code; all stored data.

### 0.2 Verification of the identity implementation

| Check | Result |
|---|---|
| Paper-trading engine, identity and backtest tests (DB-free + read-only DB) | **43 tests, OK** |
| Full project discovery (`python -B -m unittest discover -s tests`) | **594 tests run; 593 pass; 1 error**: `test_paper_trading_repository` (table `paper_shadow_trades` does not exist, because migration 006 is not applied). Infrastructure, not a code defect. No skipped tests reported. |
| Stored NIFTY observations recognised by the engine | **Verified.** A full stored 1m session read from `market_bars` (`symbol='NIFTY'`, `exchange='NSE'`) was simulated with no error, entry at the 09:20 bar's open. Read-only transaction. |
| Stored data unchanged | **Verified.** Read-only row counts: `market_bars` 324,966; `instruments` 1; `trades`, `trade_signals`, `trade_events`, `daily_risk_state` 0. Same as before. |
| `paper_shadow_trades` still absent | **Verified** (`to_regclass` returns NULL). Migration not applied. |
| Frozen L4–L7 paths unchanged | Verified by `git diff --stat 17e3802` over frozen paths (see Section 7). |

---

## 1. Instrument Identity Findings

### 1.1 Where each representation is used

| Representation | Where it appears | What it is |
|---|---|---|
| `NIFTY` | `instruments.symbol` (DB primary key, row present, `exchange='NSE'`, `is_active=TRUE`); `market_bars.symbol` (270,804 1m + 54,162 5m rows, all `NIFTY`); `src/integrations/kite/persistence.py` (registers `"NIFTY"`); `live_feed.py` (`SYMBOL = "NIFTY"`); `candle_builder.py` (`allowed_symbols=("NIFTY",)`); `feed_health.py` (default `"NIFTY"`, normalises and keys candle/monitor lookups); `reconciler.py` (`NIFTY_SYMBOL = "NIFTY"`); `instruments.py` (`BENCHMARK_ALIASES["NIFTY"]`); `historical.py` and `instruments.py` (`benchmark_symbol="NIFTY"`); research `SUPPORTED_RESEARCH_SYMBOLS = ("NIFTY",)` (L7 frozen), `dataset_builder.py`, `coverage_analyzer.py`, `lab/protocol.py`, `lab/refinement.py`; `desk_control/dataset.py`; `agents/momentum/config.py` (`DEFAULT_BENCHMARK = "NIFTY"`). | Internal canonical key for the NIFTY 50 index. |
| `NSE:NIFTY 50` | `src/monitoring/health.py` (`assess()` default `symbol`, stored into snapshot only); `src/operational_risk/sizing.py` (`INDEX_ONLY_SYMBOLS`, L10.2); `src/paper_trading/models.py` (`SYMBOL_NIFTY_50`, default for `PaperTradeResult.symbol`); `src/paper_trading/reporter.py` (label text); `live_feed.py` / `collector_cli.py` / `supervisor_cli.py` (docstrings, CLI descriptions); `tests/test_operational_risk_guard.py` (line 189); `tests/test_paper_trading_engine.py` (bar fixtures). | Kite exchange-qualified display form (`exchange:tradingsymbol`). Not a database key. |
| `NIFTY 50` | `instruments.py` `BENCHMARK_ALIASES` (Kite `tradingsymbol`); `INDEX_ONLY_SYMBOLS`; `reporter.py` label. | Kite `tradingsymbol` for the index. |
| `256265` | **Not present in `src/` or `config/`.** Resolved at runtime from the Kite instrument catalog: `live_feed.py` line 179 reads `self.nifty_instrument.instrument_token`. | Kite instrument token. Authoritative for the WebSocket and historical API. |

### 1.2 Which identifier is authoritative

- **Database and all data-path code (L4–L10):** `NIFTY` on exchange `NSE`. This is the key stored in `instruments` and `market_bars`, used by persistence, the candle builder, feed health, reconciliation, research (L6/L7/L8/L9) and the existing benchmark defaults.
- **Kite (broker boundary):** the instrument is identified by token `256265`, with exchange `NSE`, tradingsymbol `NIFTY 50` and segment `INDICES`. The catalog mapping `BENCHMARK_ALIASES["NIFTY"] = ("NSE", "NIFTY 50", "EQ", "INDICES")` is the only place these four values are joined to the internal key.
- **`NSE:NIFTY 50`:** a display or subscription label. It is never a database key in the existing architecture.

**Conclusion:** `NIFTY` is the canonical internal identifier. `NSE:NIFTY 50` is a display form introduced in documentation and in several L10 modules. The paper-trading package is the only component that stores it as data.

### 1.3 Case sensitivity

- Python layer: case-insensitive in practice. `MarketBar`, `PostgresMarketDataRepository`, `register_instrument`, `LiveCandleBuilder`, `feed_health`, the Kite catalog and `InstrumentSizingRegistry` all apply `strip().upper()` before comparing or storing.
- SQL layer: case-sensitive. `instruments.symbol` and `market_bars.symbol` compare exact strings. This is safe only because every writer normalises to uppercase first.
- The paper package does **not** normalise: `PaperSignal` and `PaperTradeResult` store the symbol as given, and `simulate_paper_trade` never reads `bar.symbol`. A lowercase or mismatched symbol would therefore not be caught.

### 1.4 Components that depend on each representation

- **`NIFTY` dependents (must not change):** persistence, candle builder, feed health, reconciler, historical backfill, instrument catalog, research lab (frozen), dataset builder, desk dataset, momentum benchmark, and all stored data.
- **`NSE:NIFTY 50` dependents:** monetary guard exclusion list (`INDEX_ONLY_SYMBOLS`) and its test; monitoring snapshot default; paper package (constant, result field, repository column, report label); L10 documentation.

### 1.5 Latent defects found

1. **Monitor symbol mismatch (latent):** `OperationalFeedMonitor.assess()` defaults to `NSE:NIFTY 50`, while `OperationalFeedHealthMonitor` (`feed_health.py`) defaults to and keys on `NIFTY`. The value is stored only in the snapshot today, so no wrong lookup happens. Any future code that passes `snapshot.symbol` into candle or monitor lookups would silently find no data.
2. **Guard gap for bare `NIFTY`:** `INDEX_ONLY_SYMBOLS` contains `NSE:NIFTY 50`, `NIFTY 50` and `NIFTY50`, but **not** `NIFTY`. A bare `NIFTY` request currently returns `UNVERIFIED_INSTRUMENT_SIZING` (still rejected, fail closed), not `UNSUPPORTED_INSTRUMENT`. The outcome is safe, but the reason code is misleading, and the canonical key is the one most likely to be used in future.
3. **Paper package stores an unmatched symbol:** `paper_shadow_trades.symbol` would receive `NSE:NIFTY 50`, so the shadow table cannot be joined to `market_bars` on `symbol`.
4. **No bar identity check:** the engine would simulate on any bars supplied, including another instrument's, without rejecting them.

### 1.6 Other checks

- No row with `NSE:NIFTY 50` or `NIFTY 50` exists in `instruments` or `market_bars` (read-only query: `ILIKE '%NIFTY%'` returned only `NIFTY`).
- `market_bars` rows: `kite_historical` source, volume `UNAVAILABLE`, `is_complete=TRUE`. 1m coverage 2024-01-01 to 2026-12-09; 5m coverage 2024-01-01 to 2026-12-09 15:25.
- Table ownership: `trading_app` owns `market_bars`, `trade_signals`, `trades`, `daily_risk_state`.

---

## 2. Recommended Canonical Identity

### 2.1 Principle

Store and compare **one** canonical key, `NIFTY` on exchange `NSE`. Map to Kite's `NSE / NIFTY 50 / INDICES` and to the display string `NSE:NIFTY 50` only at the boundary, through one explicit, tested mapping. Do not rewrite stored data.

### 2.2 The mapping (proposed, not implemented)

```python
# src/paper_trading/instrument.py  (proposed new file)
CANONICAL_KEY = "NIFTY"            # stored in instruments.symbol, market_bars.symbol
CANONICAL_EXCHANGE = "NSE"
KITE_TRADINGSYMBOL = "NIFTY 50"    # Kite catalog tradingsymbol (not a DB key)
KITE_SEGMENT = "INDICES"
DISPLAY_NAME = "NSE:NIFTY 50"      # Kite exchange:tradingsymbol, display only

def require_canonical(symbol: str, exchange: str) -> None:
    """Exact match after strip/upper. Raise on anything else. No fuzzy matching."""
```

Rules:
- `require_canonical` accepts only `("NIFTY", "NSE")` after normalisation. `"NSE:NIFTY 50"`, `"NIFTY 50"` and `"NIFTY50"` are **rejected** as inputs to the simulator, so a display string can never enter the data path.
- Display text is produced only by `to_display()`.
- The Kite token is never hard-coded. It stays in the runtime catalog (`live_feed.py` path), and the paper package never imports `src.integrations`.
- A test asserts that the paper package's constants equal `BENCHMARK_ALIASES["NIFTY"]` (imported in the **test** only, so the paper package stays free of integration imports).

### 2.3 Why not change the stored data

- 324,966 `market_bars` rows, the `instruments` row and all research artefacts already use `NIFTY`. Renaming would require updating the primary key and all foreign keys, and would change frozen L4–L8 evidence. Rejected.
- Adding a `NSE:NIFTY 50` row to `instruments` would create a second identity for the same index, and reconciler and persistence would have two keys to keep in step. Rejected.

### 2.4 Proposed changes (all require your approval before implementation)

| # | File | Change | Frozen / L10.2–L10.3? | Behaviour change |
|---|---|---|---|---|
| 1 | `src/paper_trading/instrument.py` (new) | Canonical constants and `require_canonical`, `to_display` | No (new) | None |
| 2 | `src/paper_trading/models.py` | Replace `SYMBOL_NIFTY_50 = "NSE:NIFTY 50"` with `NIFTY` default; keep display only in reporter | No (L10.4) | Stored value becomes `NIFTY` |
| 3 | `src/paper_trading/engine.py` | `simulate_paper_trade` and `simulate_paper_session` reject bars whose `symbol`/`exchange` is not canonical | No (L10.4) | Mismatched bars raise `InvalidPaperSignalError` |
| 4 | `src/paper_trading/reporter.py` | Label uses `to_display()` | No (L10.4) | Text only |
| 5 | `tests/test_paper_trading_engine.py` | Fixtures use canonical key; add identity tests (Section 3) | No (L10.4) | — |
| 6 | `tests/test_paper_trading_repository.py` | Expectations use canonical key | No (L10.4) | — |
| 7 | `src/operational_risk/sizing.py` | Add `"NIFTY"` to `INDEX_ONLY_SYMBOLS` | **L10.2 — requires explicit approval** | Bare `NIFTY` reason code changes from `UNVERIFIED_INSTRUMENT_SIZING` to `UNSUPPORTED_INSTRUMENT`; still rejected |
| 8 | `tests/test_operational_risk_guard.py` | Assert bare `NIFTY` → `UNSUPPORTED_INSTRUMENT` | **L10.2 test — requires approval** | — |
| 9 | `src/monitoring/health.py` | Change default `symbol` from `NSE:NIFTY 50` to `NIFTY` | **L10.3 — requires approval** | Snapshot label only |

**Not changed:** `migrations/006_paper_shadow_trades.sql` (see Section 4 — the `symbol` column accepts `NIFTY` unchanged), all frozen L4–L7 files, all stored data, `config/nse_calendar.json`, L8/L9 research and their artefacts.

**Optional (recommended, requires a migration change and approval):** add `CHECK (symbol = 'NIFTY' AND exchange ...)` — but the table has no `exchange` column. Simplest form: `CHECK (symbol = 'NIFTY')` in migration 006. This would make a wrong symbol impossible even from direct SQL. It requires re-reviewing 006 before applying.

### 2.5 Case sensitivity decision

Keep normalisation at the boundary (`strip().upper()`), exactly as the existing modules do. Do not make SQL comparisons case-insensitive, which would deviate from every other table.

---

## 3. Required Regression Tests

DB-free (run now after approval):

1. `require_canonical("NIFTY", "NSE")` passes; `"nifty"`, `" NIFTY "` (after normalisation) pass; `"NSE:NIFTY 50"`, `"NIFTY 50"`, `"NIFTY50"`, `"NIFTY500"`, `""`, `None` are rejected.
2. `to_display()` returns `NSE:NIFTY 50`; nothing else produces that string in the data path.
3. Paper constants equal `BENCHMARK_ALIASES["NIFTY"]` (exchange and `KITE_TRADINGSYMBOL`), asserted in the test only.
4. Simulator refuses a bar with symbol `NSE:NIFTY 50`, `NIFTY 50`, or exchange `BSE`, with `InvalidPaperSignalError`.
5. Simulator accepts `NIFTY/NSE` bars and produces identical results to the existing fixture results (regression).
6. Paper package still imports no `src.integrations`, `src.risk`, `src.operational_risk` (existing scan test).
7. Monetary guard: bare `NIFTY` rejected (after change 7). `NSE:NIFTY 50` still rejected with `UNSUPPORTED_INSTRUMENT`.
8. Monitor default symbol is `NIFTY`, and `feed_health` keys match `assess()` symbol (after change 9).
9. Cross-check: an `OperationalFeedMonitor` snapshot symbol, passed to `LiveCandleBuilder.completed_candles`, finds data written under `NIFTY`.

DB integration (after migration approval):

10. Shadow trade stored with `symbol='NIFTY'` is returned by `list_session_results` and joins to `market_bars` on `symbol` for the same session.
11. Re-insert of the same `signal_id` writes nothing.

Regression: full discovery. Expected after approval: 583 pass, 0 errors once migration 006 is applied; before approval: 582 pass, 1 error (the migration-dependent test). Any L10.2/L10.3 change (items 7–9) also requires the L10.2 guard suite, the L10.3 monitoring suite and feed-health suite to pass.

---

## 4. Migration 006 Final Review

### 4.1 Complete SQL — `migrations/006_paper_shadow_trades.sql`

```sql
-- Version 6: L10.4 NIFTY index-point shadow paper trades
-- Additive migration. Creates one new table only. Does not alter L1-L10.2 tables or data.
-- All P&L in this table is in NIFTY INDEX POINTS, never rupees.

BEGIN;

CREATE TABLE IF NOT EXISTS paper_shadow_trades (
    trade_id BIGSERIAL PRIMARY KEY,
    signal_id VARCHAR(128) NOT NULL,
    symbol VARCHAR(30) NOT NULL,
    session_date DATE NOT NULL,
    direction VARCHAR(5) NOT NULL,
    signal_time TIMESTAMPTZ NOT NULL,
    entry_time TIMESTAMPTZ NOT NULL,
    entry_price NUMERIC(18,4) NOT NULL,
    stop_price NUMERIC(18,4) NOT NULL,
    target_price NUMERIC(18,4) NOT NULL,
    exit_time TIMESTAMPTZ NOT NULL,
    exit_price NUMERIC(18,4) NOT NULL,
    exit_reason VARCHAR(30) NOT NULL,
    gross_points NUMERIC(18,4) NOT NULL,
    cost_points NUMERIC(18,4) NOT NULL,
    net_points NUMERIC(18,4) NOT NULL,
    same_bar_conflict BOOLEAN NOT NULL DEFAULT FALSE,
    unit VARCHAR(20) NOT NULL DEFAULT 'INDEX_POINTS',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_paper_shadow_trades_signal_id UNIQUE (signal_id),
    CONSTRAINT chk_paper_shadow_trades_direction CHECK (direction IN ('LONG', 'SHORT')),
    CONSTRAINT chk_paper_shadow_trades_unit CHECK (unit = 'INDEX_POINTS'),
    CONSTRAINT chk_paper_shadow_trades_exit_reason CHECK (
        exit_reason IN ('STOP', 'TARGET', 'GAP_STOP', 'GAP_TARGET', 'EOD', 'DATA_END')
    )
);

CREATE INDEX IF NOT EXISTS idx_paper_shadow_trades_session
    ON paper_shadow_trades (session_date, entry_time);

COMMIT;
```

### 4.2 Complete SQL — `migrations/006_paper_shadow_trades_rollback.sql`

```sql
-- Rollback for Version 6: L10.4 NIFTY index-point shadow paper trades
-- Drops only the paper_shadow_trades table created by migration 006.
-- Does not touch trades, trade_signals, trade_events, or daily_risk_state.

BEGIN;

DROP INDEX IF EXISTS idx_paper_shadow_trades_session;
DROP TABLE IF EXISTS paper_shadow_trades;

COMMIT;
```

### 4.3 Statement-by-statement explanation

| Statement | Effect |
|---|---|
| `BEGIN;` | Opens one transaction. All DDL commits together or not at all. |
| `CREATE TABLE IF NOT EXISTS paper_shadow_trades (...)` | Creates the table only if no object of that name exists. If one exists with a different shape, it is left untouched and no error is raised. |
| `trade_id BIGSERIAL PRIMARY KEY` | Surrogate key; creates the implicit `paper_shadow_trades_pkey` index and a sequence `paper_shadow_trades_trade_id_seq` owned by the column. |
| `signal_id VARCHAR(128) NOT NULL` + `UNIQUE` | Business key. Creates implicit index `uq_paper_shadow_trades_signal_id`. Duplicate protection. |
| `symbol VARCHAR(30) NOT NULL` | Stores the instrument key. Accepts `NIFTY` unchanged. No foreign key. |
| `session_date DATE`, `signal_time`, `entry_time`, `exit_time`, `created_at` (`TIMESTAMPTZ`) | Stored as absolute instants; the engine converts to Asia/Kolkata before comparing times. |
| `entry_price`, `stop_price`, `target_price`, `exit_price`, `gross_points`, `cost_points`, `net_points` `NUMERIC(18,4)` | Index-point values. Not rupee columns. |
| `same_bar_conflict BOOLEAN DEFAULT FALSE` | Records stop-first resolution. |
| `unit VARCHAR(20) DEFAULT 'INDEX_POINTS'` | Denominator label; constrained below. |
| `CHECK direction IN ('LONG','SHORT')` | Rejects other directions. |
| `CHECK unit = 'INDEX_POINTS'` | Rejects any row that would be labelled as rupees or any other unit. |
| `CHECK exit_reason IN (...)` | Limits exit reasons to the six values the engine produces. |
| `CREATE INDEX IF NOT EXISTS idx_paper_shadow_trades_session ON (session_date, entry_time)` | Supports the daily report and session lookup. Skipped if it already exists. |
| `COMMIT;` | Makes the change visible. If any earlier statement fails, the whole script is rolled back by the server. |

Not present (by design): foreign keys, triggers, grants, row-level security, and any change to other tables.

### 4.4 Verification checklist

| Check | Result |
|---|---|
| Exact new table | `paper_shadow_trades`, 18 columns, no foreign keys |
| Exact new index | `idx_paper_shadow_trades_session` on `(session_date, entry_time)` |
| Implicit objects | `paper_shadow_trades_pkey`, `uq_paper_shadow_trades_signal_id` (unique index), sequence `paper_shadow_trades_trade_id_seq` |
| Ownership | Created by the role running the script. Running as `trading_app` makes `trading_app` the owner. |
| Permissions | `trading_app` owns the existing tables and has `CREATE` on schema `public` (verified read-only). No `GRANT` is needed for the owner. |
| Foreign-key references | None created. None needed. |
| Constraints | 4 `CHECK`s and 2 unique/PK indexes. The `symbol` value is not constrained (see 2.4 optional hardening). |
| Idempotency | Re-running is a no-op because of `IF NOT EXISTS`. Caveat: a same-named object with a different shape would be left as-is. |
| Transaction safety | One `BEGIN`/`COMMIT` block. Works when executed with autocommit on, because the script supplies its own transaction. Executing it inside an already-open transaction would produce a warning and an early commit. |
| Existing data | Not read, not altered, not moved. |
| Existing tables | Not altered. The migration contains no `ALTER`, `UPDATE`, `DELETE`, `TRUNCATE` or `GRANT`. |

### 4.5 Rollback effects

- Drops the index, then the table. The table and its sequence are removed with it (the sequence is owned by the column).
- Data loss: every row in `paper_shadow_trades`. Currently 0 rows (not yet created), so rollback is lossless today. After any shadow-trade write, rollback deletes those rows.
- Does not touch `trades`, `trade_signals`, `trade_events`, `daily_risk_state`, `risk_decision_log`, `market_bars`, or `instruments`.
- Not run. Not to be run without approval.

### 4.6 Permissions and the `trading_app` compatibility check

Read-only checks on 2026-12-10:
- Connected role: `trading_app`, not superuser, no `CREATEDB`.
- `has_schema_privilege(current_user, 'public', 'CREATE') = true`.
- `trading_app` owns `market_bars`, `trade_signals`, `trades`, `daily_risk_state`.

**Conclusion:** running the migration as `trading_app` is compatible. The new table will be owned by `trading_app`, so the application's reads and writes will succeed without extra `GRANT`s. The creation itself has not been performed, so this is inferred from the privilege checks, not from a successful DDL run.

**Practical note:** `psql` is not installed on this machine. Run the file through the project's Python with `autocommit=True`, as `trading_app` (the `.env` credentials), not as a superuser:

```powershell
.\.venv\Scripts\python.exe -c "import os,pathlib; from dotenv import load_dotenv; load_dotenv('.env'); import psycopg; c=psycopg.connect(host=os.getenv('DB_HOST'),port=int(os.getenv('DB_PORT')),dbname=os.getenv('DB_NAME'),user=os.getenv('DB_USER'),password=os.getenv('DB_PASSWORD'),autocommit=True); c.execute(pathlib.Path('migrations/006_paper_shadow_trades.sql').read_text(encoding='utf-8')); print('applied'); c.close()"
```

Verification after applying (read-only):

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_paper_trading_repository -v
```

---

## 5. Approval Checkpoint

### 5.1 Instrument identity findings
- `NIFTY` (exchange `NSE`) is the authoritative internal identifier across the database, collector, candle builder, feed health, reconciliation, research and benchmarks.
- Kite identifies the index by token `256265` (resolved at runtime), with `NSE / NIFTY 50 / INDICES`.
- `NSE:NIFTY 50` is a display form. It is not a database key. It appears in L10 documentation and in four L10 modules, and the paper package is the only place it is stored as data.
- Matching is case-sensitive in SQL and normalised to uppercase in Python. The paper package does not normalise and does not check bar identity.
- Latent defects: monitor default mismatch (1.5.1), bare `NIFTY` not in the guard exclusion list (1.5.2), shadow table would store an unjoinable symbol (1.5.3), and no bar-identity check (1.5.4).

### 5.2 Recommended canonical identity
- Canonical key `NIFTY` / `NSE`. Keep all stored data as it is.
- One explicit mapping module in `src/paper_trading/instrument.py`, which rejects display strings as inputs.
- Display `NSE:NIFTY 50` only through `to_display()`.

### 5.3 Files requiring modification
- **No change required:** migration 006 SQL and rollback (the `symbol VARCHAR(30)` column accepts `NIFTY`).
- **L10.4 files (no frozen code):** `src/paper_trading/instrument.py` (new), `models.py`, `engine.py`, `reporter.py`, and the two paper test files.
- **Need your explicit approval (L10.2/L10.3):** `src/operational_risk/sizing.py` and its test (add bare `NIFTY` to the exclusion list), and `src/monitoring/health.py` (default symbol).
- **Optional, needs migration re-approval:** a `CHECK (symbol = 'NIFTY')` in migration 006.
- **Not modified:** any frozen L4–L7 file, any stored data, `config/nse_calendar.json`, L8/L9 research.

### 5.4 Required regression tests
See Section 3 (9 DB-free tests, 2 DB integration tests, full discovery).

### 5.5 Migration SQL review
See Section 4. Summary: one new table, one new index, no existing object changed, no foreign keys, idempotent, transaction-wrapped, rollback drops only the new table and its rows, compatible with `trading_app` ownership.

### 5.6 Database impact assessment
- **Current state:** `paper_shadow_trades` absent; existing objects present; `trades`, `trade_signals`, `trade_events`, `daily_risk_state` all empty (0 rows); `market_bars` 324,966 rows; `instruments` has `NIFTY`.
- **After applying 006:** one empty table, one index, one sequence, one PK, one unique index, four checks. Existing rows and objects unchanged.
- **Reversibility:** rollback is lossless while the table is empty.
- **Risks:** a same-named object created by someone else before the migration would be left in place; the symbol value is not constrained by the database (only by Python), unless the optional check is added.

---

## 6. Awaiting Your Approval

I have made no changes. Please decide:

1. **Canonical identity:** approve `NIFTY` / `NSE` as canonical, with the mapping module in Section 2.2?
2. **L10.2 and L10.3 changes:** approve changes 7–9 in Section 2.4 (guard exclusion list, guard test, monitor default)? These change behaviour only in reason codes and labels, and both paths still fail closed.
3. **Migration 006:** approve applying the unchanged SQL in Section 4 as `trading_app`? Or first add the optional `CHECK (symbol = 'NIFTY')`, which re-opens the file for review?

---

## 7. Confirmations Requested in the 2026-12-10 Review

### 7.1 Canonical identity mapping checked against
- **Collector:** `live_feed.py` subscribes by runtime token; `persistence.py` registers `NIFTY` on `NSE`; `candle_builder.py` allows `NIFTY`. No collector code changed.
- **Stored market bars:** all 324,966 rows use `NIFTY` / `NSE`. The engine accepts them (Section 0.2).
- **Database queries:** `get_historical_bars` uppercases the symbol and filters on `NIFTY`; the paper repository writes `NIFTY`. No query changed.
- **Paper-trading engine:** refuses any bar not canonical, including `NSE:NIFTY 50` and other exchanges (tests in `test_paper_trading_identity.py`).

### 7.2 Historical data and frozen components
- No historical data was modified, inserted, updated or deleted. Row counts are unchanged (Section 0.2).
- No frozen L4–L7 file was modified (`git diff --stat 17e3802` over frozen paths: empty).
- The only tracked modification in the repository is `config/nse_calendar.json`, which predates this stage (L8.2B).

### 7.3 Migration 006 — strictly additive?
**Yes.** The SQL contains only `BEGIN`, `CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, and `COMMIT`. The single match for the word "alter" in a keyword search is inside a comment ("Does not alter L1-L10.2 tables"). It contains no `ALTER TABLE`, `UPDATE`, `DELETE`, `TRUNCATE`, `GRANT`, `REVOKE`, `DROP`, or foreign-key `REFERENCES`.

### 7.4 Can it be applied using `trading_app`?
**Yes, on the evidence available.** Verified read-only on 2026-12-10:
- The connected role is `trading_app`: not superuser, not `CREATEDB`.
- `trading_app` has `CREATE` on schema `public`.
- `trading_app` owns `market_bars`, `trade_signals`, `trades`, `daily_risk_state`, so the app already works with objects it owns.

Creation itself has **not** been tested, so this is inferred from privileges. The objects it creates will be owned by `trading_app`, so no `GRANT` is needed.

### 7.5 Migration 006 SQL (unchanged from Section 4)
The complete forward and rollback scripts are in Section 4.1 and 4.2. They have not been modified by this review.

### 7.6 Database objects, ownership, permissions, constraints, rollback

| Object | Type | Owner | Permissions | Notes |
|---|---|---|---|---|
| `paper_shadow_trades` | table, 18 columns | `trading_app` | owner: full | No foreign keys |
| `paper_shadow_trades_pkey` | index (PK) | `trading_app` | — | `trade_id` |
| `paper_shadow_trades_trade_id_seq` | sequence | `trading_app` | — | owned by `trade_id` |
| `uq_paper_shadow_trades_signal_id` | unique index | `trading_app` | — | duplicate protection |
| `idx_paper_shadow_trades_session` | index | `trading_app` | — | `(session_date, entry_time)` |
| 3 named `CHECK`s | constraints | — | — | direction, unit, exit reason |

**Rollback:** drops the index, then the table (its sequence and indexes go with it). Deletes every row in `paper_shadow_trades`, currently none. Touches no other object. Not run.

### 7.7 Approval requested (migration only)
Approval is requested **for migration 006 alone**, using the command in Section 4.6. It is not implied by the canonical identity approval. Nothing has been applied.
