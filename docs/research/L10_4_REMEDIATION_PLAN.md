# L10.4 Remediation Plan

**Programme:** L10 — Operational AI Trading Desk Readiness
**Stage:** L10.4 Remediation Phase 1 — migration review and missing-functionality plan
**Date:** 2026-12-10
**Status:** PLAN ONLY. No implementation code modified. Migration 006 **not applied**. Nothing committed or pushed.
**Prior verdict:** FAIL (`L10_4_VERIFICATION_AND_COMPLETION_REPORT.md`)

---

## 1. Migration 006 Review

### 1.1 Exact SQL

File: `migrations/006_paper_shadow_trades.sql`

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

Rollback file: `migrations/006_paper_shadow_trades_rollback.sql`

```sql
BEGIN;

DROP INDEX IF EXISTS idx_paper_shadow_trades_session;
DROP TABLE IF EXISTS paper_shadow_trades;

COMMIT;
```

### 1.2 Objects created

| Object | Type | Purpose |
|---|---|---|
| `paper_shadow_trades` | new table, 18 columns | One row per closed shadow trade, in index points |
| `paper_shadow_trades_pkey` | implicit PK index on `trade_id` | Surrogate key (`BIGSERIAL`) |
| `uq_paper_shadow_trades_signal_id` | implicit unique index on `signal_id` | Duplicate-signal protection |
| `idx_paper_shadow_trades_session` | new index on `(session_date, entry_time)` | Daily report and session lookup |
| 4 `CHECK` constraints | new | Direction, unit, exit reason |

### 1.3 Constraints and relationships

- **Foreign keys: none.** `symbol` is not linked to `instruments`, and `signal_id` is not linked to `trade_signals`. This keeps the shadow table independent of the L10.2 journal and of instrument registration.
- **Unique:** `signal_id`. Idempotent recording depends on this.
- **Checks:** `direction` in `LONG/SHORT`; `unit` = `INDEX_POINTS`; `exit_reason` in six values.
- **Not checked:** that `entry_price`, `stop_price`, `target_price` are consistent with `direction`; that `net_points = gross_points - cost_points`; that `symbol` is a known instrument. These are enforced only in Python (`PaperSignal`, `simulate_paper_trade`). A bad direct SQL insert would not be caught. Adding these checks is an optional hardening item (Section 5, R6).

### 1.4 Does it modify existing tables?

**No.** The migration contains only `CREATE TABLE`, `CREATE INDEX` and `BEGIN/COMMIT`. It does not `ALTER`, `UPDATE`, `DELETE`, `TRUNCATE`, or touch `trades`, `trade_signals`, `trade_events`, `daily_risk_state`, `risk_decision_log`, `market_bars`, or `instruments`.

### 1.5 Safety for the current `trading_desk` database

Read-only state checked on 2026-12-10:

| Check | Result |
|---|---|
| `paper_shadow_trades` exists? | No (`to_regclass` returns NULL). Creation will not conflict. |
| Connected role | `trading_app` (not superuser, not createdb). |
| Can the role create objects in `public`? | Yes. |
| Owner of existing tables | `trading_app`. The migration's new table will also be owned by `trading_app`, so the app can write to it. |
| Existing row counts | `trades` 0, `trade_signals` 0, `trade_events` 0, `daily_risk_state` 0. `market_bars` 324,966 rows (1m 270,804; 5m 54,162). |
| Lock contention at check time | None. |

**Conclusion: safe to run.** It cannot affect any existing row. The only effect is one empty table and one index.

**Caveat:** `psql` is not on the PATH on this machine. Run the file through the project's Python (see Section 1.8).

### 1.6 Idempotency

- `CREATE TABLE IF NOT EXISTS` and `CREATE INDEX IF NOT EXISTS` make a second run a no-op. The script can be re-run safely.
- **Limitation:** if a table named `paper_shadow_trades` already exists with a different schema, the script succeeds silently and leaves it unchanged. The integration test (`tests/test_paper_trading_repository.py`) would then fail on the first insert, so this would be caught, but not by the migration itself.
- The migration has no migration-history record, because the project does not track applied versions. After applying, record the application in the approval note, or add a small version table in a later stage.

### 1.7 Exact rollback behaviour

- Drops the index, then the table, in one transaction.
- **Data loss:** `DROP TABLE` deletes every shadow-trade row. The table is empty today, so rollback now loses nothing. After any simulation writes rows, rollback permanently deletes them.
- The rollback does not touch any other table and does not cascade (no dependent objects exist).
- Rollback has not been run and must not be run against the database without your approval.

### 1.8 Proposed application command (for your approval, not run)

Because `psql` is not available, run the file with the project's Python. The file's own `BEGIN/COMMIT` provides the transaction boundary.

```powershell
.\.venv\Scripts\python.exe -c "import os,pathlib; from dotenv import load_dotenv; load_dotenv('.env'); import psycopg; c=psycopg.connect(host=os.getenv('DB_HOST'),port=int(os.getenv('DB_PORT')),dbname=os.getenv('DB_NAME'),user=os.getenv('DB_USER'),password=os.getenv('DB_PASSWORD'),autocommit=True); c.execute(pathlib.Path('migrations/006_paper_shadow_trades.sql').read_text(encoding='utf-8')); print('applied'); c.close()"
```

Then verify:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_paper_trading_repository -v
```

### 1.9 Impact in plain English

Applying migration 006 adds one empty table named `paper_shadow_trades` and one index. It does not change or read any existing data. The existing trade journal (L10.2) and the monitoring data are unaffected. If you later want to undo it, the rollback deletes only this new table and anything recorded in it. Because the table is new, nothing depends on it yet.

---

## 2. Key Findings That Change the Plan

These came up during this review and affect Section 3.

### F1 — Symbol mismatch (must fix)
- Stored bars use `symbol = 'NIFTY'`, `exchange = 'NSE'` (verified read-only: 270,804 1m and 54,162 5m rows, all `kite_historical`).
- The paper package labels results as `NSE:NIFTY 50` (`SYMBOL_NIFTY_50` in `models.py`), and the L9/L10 documents use that name.
- The engine does not check `bar.symbol`, so it would accept any bars. A runner that reads `market_bars` with the wrong symbol would silently get no data.
- **Plan:** define one mapping (DB key `NIFTY`, display `NSE:NIFTY 50`) in one place, and make the engine reject bars whose symbol or exchange does not match. See R1.

### F2 — Existing L10.2 journal is rupee-denominated (justifies the separate table)
- `trades.quantity` is `INTEGER CHECK (quantity > 0)`, `gross_pnl`/`total_costs`/`net_pnl` are `NUMERIC(18,2)`, and `symbol` has an FK to `instruments`. Reusing `trades` for points would mix units under the same columns, and would be exposed to the monetary guard's sizing rules.
- **Decision recommended:** keep the separate `paper_shadow_trades` table. The rationale is recorded here so it is not reopened later.

### F3 — Feed-health monitor is not wired to any runner
- `OperationalFeedMonitor.assess()` needs a collector summary, a collector-alive flag, and optional DB and auth probes. Nothing calls it for paper trading.

### F4 — `RiskMonitoringGate` wraps the monetary guard, not the simulator
- `src/monitoring/risk_gate.py` calls `PersistentOperationalRiskGuard`, which rejects NIFTY index sizing. Reusing the gate as-is would make every shadow entry fail with `UNSUPPORTED_INSTRUMENT`.
- The health check it performs (`_check_monitoring`) is reusable. The monetary part is not, and must not be reused for shadow entries.
- **Plan:** extract the health check into a shared, non-monetary gate that both paths use (see Section 3, item 1). The L10.2 guard and its tests stay unchanged.

### F5 — Data gap
- The latest stored 1m bar is 2026-12-09 15:29. There is no 2026-12-10 data in `market_bars`. Live paper simulation today would have no observations until the collector writes them.

### F6 — Known data-quality anomaly
- L8.13 records a zero-range anomaly (`O=H=L=C`) at 15:15–15:29 IST from 2026-08-03 to 2026-12-04. The EOD cutoff at 15:10 avoids it, but any replay that uses these bars for other purposes needs the same exclusion.

### F7 — Test-suite facts
- The full run had no `skipped` count in its summary line, so no test was skipped. The `skipTest` calls in `test_desk_jobs_repository.py` are conditional and did not trigger in this run. Section 4 gives the details.

---

## 3. Missing Functionality Audit

For each requirement: reuse, missing work, files, tests, and migration 006 dependency.

### 3.1 L10.3 feed-health integration and entry gating

| | |
|---|---|
| **Reuse** | `OperationalFeedMonitor` and `SubsystemHealthSnapshot` (`src/monitoring/health.py`); `OperationalFeedHealthMonitor` and the 11 health states (`src/integrations/kite/feed_health.py`); the `_check_monitoring` logic in `risk_gate.py`. |
| **Missing** | A non-monetary entry gate that the simulator calls before every entry. The current gate is coupled to the monetary guard (F4). No health input reaches `simulate_paper_session`. No rule for "block new entries while unhealthy" exists in the paper path. |
| **Files to create** | `src/paper_trading/health_gate.py`: `ShadowEntryGate` with `check(now, snapshot) -> GateDecision`, fail-closed on probe exceptions, returning machine-readable reasons. |
| **Files to modify** | `src/monitoring/health.py` and `risk_gate.py`: **none.** Shared logic is copied only if extraction would touch frozen-adjacent L10.2 code. Preferred: import the reasons and call `snapshot` fields directly, with no edit to L10.2. `src/paper_trading/engine.py`: accept an optional `entry_gate` callable (default: fail closed when none is given in the runner). |
| **Required tests** | DB-free: each unhealthy state (feed stale, disconnected, DB down, auth invalid, reconciliation incomplete, unknown session) blocks entry; probe exception blocks entry; healthy state permits entry; gate never reads or writes `daily_risk_state`. |
| **Migration 006 dependency** | None for the gate itself. Blocked entries are recorded as rejections in the report (in memory); persisting them needs migration 006 or a later table (see 3.4). |

### 3.2 Alert generation for failures and recovery

| | |
|---|---|
| **Reuse** | `AlertManager`, `AlertEvent`, `StructuredLogAlertSink`, `JsonlAlertSink` (`src/monitoring/alerts.py`). The event catalogue already includes `FEED_DISCONNECTED`, `FEED_STALE`, `SESSION_EXPIRED`, `DATABASE_UNAVAILABLE`, `DATABASE_RECOVERED`, `MARKET_SESSION_OPENED/CLOSED`. |
| **Missing** | Paper-specific events are not in the catalogue: `PAPER_ENTRY_BLOCKED`, `PAPER_ENTRY_RESUMED`, `PAPER_POSITION_RECONCILE_REQUIRED`, `PAPER_RUN_FAILED`. No alert is emitted when the gate blocks or resumes. `NullExternalAlertAdapter` means no external delivery. |
| **Files to modify** | `src/monitoring/alerts.py`: add the four event-type constants to the catalogue only (additive). This is a change to L10.3 code, so it needs your approval; the alternative is to define them in `src/paper_trading/alerts.py` and pass them to `AlertManager.emit`, which needs no L10.3 edit. **Recommended: the second option.** |
| **Files to create** | `src/paper_trading/alerts.py` (event-type constants and a small helper). |
| **Required tests** | Blocked entry emits exactly one alert per transition (not per bar); recovery emits one resume alert; duplicate alerts suppressed while state unchanged; sink failure does not abort a run; JSONL sink receives no secrets. |
| **Migration 006 dependency** | None. Alerts are in-process and logged to JSONL. Persisting alert history is optional and would need a separate table. |

### 3.3 NSE trading calendar and session validation

| | |
|---|---|
| **Reuse** | `NseMarketCalendar.from_json_file()` and `get_session()`, `is_trading_day`, `is_verified`, `TradingSession.contains` (`src/market_data/calendar.py`); `config/nse_calendar.json` (verified 2024–2026). |
| **Missing** | The simulator takes `session_date` on trust. Nothing checks that the day is a verified trading day, that bars fall inside the session, or that special sessions are handled. |
| **Files to create** | `src/paper_trading/session_check.py`: `validate_session(calendar, session_date, bars) -> SessionVerdict` returning `TRADING_VERIFIED`, `HOLIDAY`, `UNVERIFIED_DATE`, `SPECIAL_SESSION`, or `OUTSIDE_SESSION`. Refuses to run on holidays and unverified dates (fail closed). |
| **Files to modify** | `src/paper_trading/engine.py`: none beyond calling the check at the runner level. Keep the pure simulator calendar-free so its tests stay DB-free. |
| **Required tests** | Holiday refused; weekend refused; unverified year (e.g., 2027) refused; special session accepted with its own hours; bars outside session refused; a verified normal day accepted. Uses `config/nse_calendar.json` directly, DB-free. |
| **Migration 006 dependency** | None. |

### 3.4 PostgreSQL persistence of paper signals, trades and events

| | |
|---|---|
| **Reuse** | `PostgresPaperTradeRepository` (existing, L10.4). Conventions from `src/trade_journal/repository.py` (caller-owned transaction, idempotency keys, `DuplicateEntityError`). |
| **Missing** | (a) Signals are not persisted: there is no `paper_shadow_signals` table. (b) Events are not persisted: no append-only event log for entry, block, exit, or reconcile. (c) Open positions are not persisted until closure. (d) The repository is not called by any runner. |
| **Design decision** | The approved plan used one table for closed trades. To persist signals, events and open positions, the minimum addition is two more tables. Using `trade_signals` and `trade_events` (L10.2) for these would mix rupee and point records, so they stay separate. |
| **Files to create** | `migrations/007_paper_shadow_events.sql` and rollback (see Section 5, decision D1). `src/paper_trading/repository.py` extended with `record_signal`, `record_event`, `upsert_open_position`, `close_position`. |
| **Files to modify** | `migrations/006_paper_shadow_trades.sql`: **only if** you choose to extend it instead of adding 007 (not recommended; a second migration keeps 006 reviewable as approved). |
| **Required tests** | DB integration (rolled back): signal insert idempotent on `signal_id`; event insert idempotent on `idempotency_key`; open position written and read back; close transitions the row; no `UPDATE` to closed trades; `CHECK` rejects a non-`INDEX_POINTS` unit. |
| **Migration 006 dependency** | **Yes.** All of 3.4 depends on migration 006 (and 007, if approved). |

### 3.5 Open-position restoration after application restart

| | |
|---|---|
| **Reuse** | Persisted open-position record (3.4). The reconciliation pattern from `src/integrations/kite/reconciler.py` and `SessionRenewalWatcher` for "resume from durable state". |
| **Missing** | Nothing persists an open position mid-trade. A restart currently loses it. The simulator replays whole days from bars, so there is no live state. |
| **Files to create** | `src/paper_trading/runner.py`: `ShadowRunner.start(session_date)` loads any `OPEN` position for that session from the DB, rebuilds the in-memory state, and resumes bar processing from the last persisted observation. |
| **Files to modify** | `src/paper_trading/engine.py`: expose a `resume_position(state, bars)` step that continues a partly-known trade. The stored entry is authoritative; the simulator must not re-enter. |
| **Required tests** | Kill-and-restart simulation: open position written, process restarted, position restored with identical entry, stop, target and signal id; resumed exit equals the uninterrupted run's exit (determinism test); no second entry for the same signal after restart. |
| **Migration 006 dependency** | **Yes** (open-position table, 3.4). |

### 3.6 Reconciliation of positions after feed interruption

| | |
|---|---|
| **Reuse** | `FEED_DISCONNECTED`/`FEED_STALE` states and `RECONCILE` semantics from the historical reconciler (`src/integrations/kite/reconciler.py`); `market_bars` backfill (existing collector). |
| **Missing** | When the feed drops with an open paper position: no rule for what happens. The current simulator would close at `DATA_END` at the last close, which is a fabricated-style exit (Section 9 of the verification report). |
| **Rule to implement** | While unhealthy: no new entries (3.1); an open position is **not** exited on fabricated prices, and its state becomes `RECONCILE_REQUIRED`. On recovery: wait for the reconciled historical bars for the missing interval; then resolve the position with the first real bar at or after the gap (gap rule). If the gap crosses the EOD cutoff, close at the cutoff bar's open, marked `EOD_RECONCILED`. Never invent a price. |
| **Files to create** | `src/paper_trading/reconcile.py`: `detect_gaps(bars, expected_bar_times)`, `resolve_after_gap(position, bars)`. |
| **Files to modify** | `src/paper_trading/engine.py`: add a `RECONCILE_REQUIRED` state; `DATA_END` closure should stay only for the final report of a completed replay, never mid-session. |
| **Required tests** | Gap inside an open trade (no bars for 3 minutes) → `RECONCILE_REQUIRED`, no exit recorded; backfill fills gap → resolved with first real bar; gap across 15:10 → `EOD_RECONCILED` at cutoff open; no exit on a forming bar; stale data never produces an exit. All DB-free except persistence. |
| **Migration 006 dependency** | Yes, for persisting `RECONCILE_REQUIRED` state (3.4). The in-memory logic is DB-free. |

### 3.7 Duplicate signal and trade prevention

| | |
|---|---|
| **Reuse** | `signal_id` uniqueness in migration 006 (`uq_paper_shadow_trades_signal_id`); idempotency-key pattern from L10.2 (`trade_events.idempotency_key`). |
| **Missing** | (a) In-session: nothing prevents the same signal being simulated twice in one run, other than list order. (b) Across runs: relies only on the DB unique key, which is untested. (c) No deterministic signal id from the signal's content; the caller supplies it. (d) Trade-level duplicate (same entry bar and direction from two signals) is not checked. |
| **Files to modify** | `src/paper_trading/models.py`: derive `signal_id` as a deterministic hash of `(session_date, direction, signal_time, stop, target)` when not supplied, and reject duplicates within a batch. `engine.py`: reject a second signal with the same entry bar and direction as an existing trade in the session (`DUPLICATE_ENTRY`). |
| **Required tests** | Same signal submitted twice in one session → one trade; same content, different caller id → rejected by hash rule; two signals on the same bar, same direction → one trade; restart replay produces identical ids; DB rerun records no new rows. |
| **Migration 006 dependency** | Yes, for the cross-run DB test (the unique constraint). In-session tests are DB-free. |

### 3.8 Daily performance reporting

| | |
|---|---|
| **Reuse** | `build_points_report` and `format_points_report` (`src/paper_trading/reporter.py`, existing and tested). Calendar session boundaries (3.3). |
| **Missing** | The reporter works on in-memory lists only. Nothing reads persisted results for a session and nothing writes the report out. Rejections are not persisted, so the "Rejected signals" line is always empty on a restart. The report does not state the data-health status of the session (e.g., gap or reconcile counts). |
| **Files to create** | `src/paper_trading/daily_report.py`: `build_daily_report(session_date, repo)` reading `paper_shadow_trades` plus events; writes `reports/paper_shadow/<date>.txt` and `.json` (the `reports/` path is git-ignored). |
| **Files to modify** | `src/paper_trading/reporter.py`: add `reconcile_count`, `blocked_count`, and `data_health` fields (additive). |
| **Required tests** | Report from persisted rows equals report from in-memory results (equivalence test); all money-like fields carry the `points` label; empty day produces a zero report, not an error; no `₹` symbol in any output (static test); report reproducible byte-for-byte on rerun. |
| **Migration 006 dependency** | Yes for the persisted path; the in-memory report is DB-free and already tested. |

---

## 4. Architecture and Safety Review (Section 3 of the brief)

Check status is from the current code.

| Requirement | Status | Evidence |
|---|---|---|
| L10.2 monetary guard unchanged in behaviour | **Verified.** No edit to `src/operational_risk/` or `src/trade_journal/` in L10.4. Guard tests (11) pass. | Git: those paths are untracked from L10.2, unchanged since their audit. Tests pass in this run. |
| Unsupported NIFTY monetary sizing still fails closed | **Verified.** `UNSUPPORTED_INSTRUMENT` returned; index symbols cannot be registered. | `MonetaryGuardIsolationTests` (DB-free). |
| Shadow simulation strictly non-monetary | **Verified in code.** Results carry `unit='INDEX_POINTS'`; the DB `CHECK` enforces it; no `quantity`, no lot size, no rupee field. | `reporter.py`, `models.py`, migration 006 `chk_paper_shadow_trades_unit`. |
| No rupee P&L calculated from index points | **Verified.** No code multiplies points by a lot size or contract multiplier. The `PointCostModel.to_trade_costs` method (L9) can produce rupee-typed `TradeCosts` if called with a multiplier; **the paper path does not call it.** | Import scan: `src/paper_trading/` imports no `src.risk`. Recommend a static test that `to_trade_costs` is not imported by the paper package (R7). |
| No live broker orders possible | **Verified by import scan.** `src/paper_trading/` imports no `kiteconnect`, `src.integrations`, or order module. | `test_paper_package_imports_no_broker_or_monetary_modules`. Limitation: the scan covers direct imports only. |
| L4–L7 frozen components untouched | **Verified.** `git diff --stat 17e3802` over frozen paths is empty. | Verification report Section 3; re-run before any future change. |

**Caveat:** these checks are import-level and static. A runtime guarantee would need a test that the paper runner has no reference to any object with a broker method, which is part of the runner stage.

---

## 5. Decisions Needed From You

| ID | Decision | Recommendation |
|---|---|---|
| D1 | Persist signals, events and open positions in a **new migration 007**, or extend 006? | New migration 007. Keeps 006 as reviewed and avoids re-approving it. |
| D2 | Symbol: store `NIFTY` (DB key) and display `NSE:NIFTY 50`, or change the DB key? | Keep the DB key `NIFTY` (matches 270,804 stored rows). Map display names in one constant. Do not rename stored data. |
| D3 | Alert event types: add to L10.3 `alerts.py`, or define in `paper_trading/alerts.py`? | Define in `paper_trading/alerts.py` (no edit to L10.3). |
| D4 | Entry gate: reuse `RiskMonitoringGate` as-is, or a new shadow-only gate? | New shadow-only gate that reuses health checks. The monetary gate must not be used (F4). |
| D5 | Reconciliation rule for a gap with an open position: hold until backfill, or close at the last price? | Hold in `RECONCILE_REQUIRED`; never close on a fabricated price. Close only at the first real bar or the cutoff. |
| D6 | Are the stored 2026-12-10 bars needed before the runner is tested? | No. Use historical replay and fixtures; live runs need the collector running. |
| D7 | Apply migration 006 now, before the runner is built? | Yes, after your approval. It is needed for the database tests, and it does not block the in-memory work. |

---

## 6. Implementation Sequence

Ordering minimises risk: safety gates and pure logic first, database last, live wiring at the end.

| Step | Work | Depends on | DB needed? |
|---|---|---|---|
| S0 | Approve D1–D7 and migration 006 | — | Apply 006 (your approval) |
| S1 | Symbol constant and bar validation (F1, R1) | — | No |
| S2 | Shadow entry gate (3.1, D4) | S1 | No |
| S3 | Calendar session check (3.3) | S1 | No |
| S4 | Duplicate prevention and deterministic signal id (3.7, in-session) | S1 | No |
| S5 | Gap detection and reconciliation states (3.6, D5) | S1 | No |
| S6 | Shadow alerts (3.2, D3) | S2 | No |
| S7 | Migration 007 (signals, events, open positions) (3.4, D1) | S0 | Apply 007 (approval) |
| S8 | Repository extensions for signals, events, open positions (3.4) | S7 | Yes |
| S9 | Runner with restart restoration and reconciliation wiring (3.5, 3.6) | S2–S8 | Yes |
| S10 | Persisted daily report (3.8) | S8 | Yes |
| S11 | Controlled end-to-end replay on stored `NIFTY` bars for a closed past session (no live feed) | S1–S10 | Read-only |
| S12 | Verification report and verdict | S11 | — |

S1–S6 can be completed and tested without any database change. S7 requires its own approval.

---

## 7. Dependencies on Migration 006

| Requirement | Needs 006 | Notes |
|---|---|---|
| 3.1 gate | No | In-memory |
| 3.2 alerts | No | Log/JSONL |
| 3.3 calendar | No | JSON file |
| 3.4 persistence | **Yes** | Closed trades; plus 007 for the rest |
| 3.5 restart | **Yes** | Open positions persisted |
| 3.6 reconciliation | **Yes** for persisting state | Logic is in-memory |
| 3.7 duplicates | **Yes** for cross-run test | In-session is DB-free |
| 3.8 daily report | **Yes** for persisted path | In-memory path already tested |

---

## 8. Risks

| ID | Risk | Mitigation |
|---|---|---|
| R1 | Symbol mismatch (`NIFTY` vs `NSE:NIFTY 50`) causes empty reads or wrong attribution | One constant; engine rejects bars with a different symbol or exchange; test with stored-data fixture |
| R2 | Restart replays a session and writes duplicate trades | Deterministic signal ids; DB unique key; replay test |
| R3 | Fabricated exit during a feed gap | Reconcile state; no exit without a real bar; tests in 3.6 |
| R4 | Monetary guard accidentally reused for shadow entries | Separate gate; import scan; guard tests unchanged |
| R5 | Migration 006 rollback deletes recorded shadow rows | Rollback only after a dump; table is empty now |
| R6 | DB accepts inconsistent rows (e.g., `net ≠ gross − cost`) from direct SQL | Optional extra `CHECK` in 007, or a repository-level test |
| R7 | Rupee path reached via `PointCostModel.to_trade_costs` | Static test that the paper package does not import it |
| R8 | Data gap or anomaly (F5, F6) gives misleading results | Calendar and gap checks; exclude 15:15–15:29 bars |
| R9 | Live runs before the collector is verified | Keep the runner replay-only until a separate, approved live stage |
| R10 | Migration application by an account other than `trading_app` changes ownership | Apply as `trading_app` (the role that owns existing tables) |
| R11 | Shadow results are read as profit | All labels say INDEX POINTS; the report includes the disclaimer; no rupee field exists |

---

## 9. Testing Plan

### 9.1 DB-free (run without approval)
- All new unit tests for gate, calendar check, duplicate rules, gap logic, alert deduplication, report fields, and symbol validation.
- Existing: `tests.test_paper_trading_engine`, `tests.test_backtest_engine`.

### 9.2 Database integration (after migration approval)
- `tests.test_paper_trading_repository` (existing, 1 test).
- New: signal, event and open-position persistence; restart restoration; daily report equivalence.
- All use `TEST:`-prefixed ids and roll back.

### 9.3 Regression (full project suite)
- Full discovery after each step. Baseline: 583 tests, 582 pass, 1 error (the migration-dependent test).
- Expected after migration approval: 583 pass, 0 error. The L10.2/L10.3/feed-health/restart suites must remain unchanged.

### 9.4 Controlled end-to-end replay (S11)
- Stored 1m `NIFTY` bars for one closed past session (e.g., a verified normal day in 2026, not the anomaly window), read-only.
- Run runner once; kill and restart mid-session; confirm identical output.
- Inject a synthetic feed gap; confirm no exit on fabricated price.

---

## 10. Test Result Review (Section 4 of the brief)

| Question | Answer |
|---|---|
| Result of the last full run | **583 tests run; 582 passed; 1 error.** |
| The 1 error | `tests.test_paper_trading_repository.PaperTradeRepositoryTests.test_insert_is_idempotent_and_reads_back_in_points`: `relation "paper_shadow_trades" does not exist`. Infrastructure failure: migration 006 is not applied. Not a code defect. |
| Were any tests skipped? | **No.** The unittest summary printed no `skipped=` count. Conditional `skipTest` calls exist in `tests/test_desk_jobs_repository.py` (Windows-process and DB-state conditions) and did not trigger. `@unittest.skipUnless(os.name == "nt")` in `tests/test_desk_run_control.py` evaluates true on this Windows machine, so that test ran. |
| Were any tests not executed? | No file was excluded from discovery. Discovery covers `tests/` with `test*.py`. The `tests/__pycache__` entries are compiled files, not tests. |
| Command for PostgreSQL integration tests after approval | `.\.venv\Scripts\python.exe -m unittest tests.test_paper_trading_repository -v` |
| Command for the full regression after approval | `.\.venv\Scripts\python.exe -m unittest discover -s tests` |

---

## 11. Deliverable Status

- Migration 006: reviewed. **Not applied.** Approval requested (Section 12).
- Implementation code: **not modified in this phase.**
- Git: nothing committed, pushed, reset, cleaned or stashed. Existing uncommitted L8–L10 work preserved.
- Stray root files (`ersjovinProjectsai_trading_desk>`, `rc.integrations.kite --timeout-seconds 600`): still present, not opened, not deleted. Recommend you review and delete them yourself.

---

## 12. Approvals Requested

1. **Migration 006:** approve applying `migrations/006_paper_shadow_trades.sql` as `trading_app` using the command in Section 1.8. Creates one empty table and one index; changes no existing data.
2. **Decisions D1–D7** (Section 5). Recommended answers are given there.
3. **Approve the implementation sequence** in Section 6 as the next stage. Each step is a separate approval gate; S7 needs its own database approval.
