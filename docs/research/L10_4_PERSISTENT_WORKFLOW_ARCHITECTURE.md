# L10.4 Remediation Phase 2 — Checkpoint A (Revision 2): Persistent Paper-Trading Workflow Architecture

**Date:** 2026-12-10
**Checkpoint:** A, revision 2, responding to the review in `<pasted_content id="5533">`.
**Migration 007: DRAFT v3 (D-3 and D-5 implemented), NOT APPLIED to `trading_desk`. A-1 APPROVED; A-2 NOT YET APPROVED.** It has been applied and rolled back only in a disposable local cluster (Section 8).
**Migration 006: applied and accepted; unchanged.**
**Nothing committed or pushed. No frozen L4–L7 path changed.**

---

## 0. Summary of changes from revision 1

| Review point | Change in revision 2 |
|---|---|
| Completed-trade duplication | Exit price, exit reason, costs and P&L are no longer stored in `paper_positions`. They live only in `paper_shadow_trades` (006). A closed position links to its trade by `closed_trade_id`. Events carry no prices. |
| Open-position representation | Active positions are rows in `paper_positions` with `closed_trade_id IS NULL`. Closing sets the link in the same transaction as the trade insert. |
| One decision per signal | `paper_signal_decisions` now has `UNIQUE(signal_key)`, so a signal is decided exactly once and the decision is append-only. |
| Triggers | Added a `TRUNCATE` guard (row-level triggers do not stop `TRUNCATE`). Added fail-fast preconditions and a function that cannot be silently overwritten. |
| Lookahead | Signals must be registered before the entry bar opens (`registered_at <= entry bar open`). A late registration is rejected and recorded. |
| Rollback safety | Rollback refuses to run while any active position exists. The rollback test now runs in an isolated disposable cluster, not in `trading_desk`. |
| Migration SQL defects found in testing | Fixed two defects (Section 8.3): an evaluation-order bug in the rollback precheck, and a test-harness mistake. |

---

## 1. Database design

### 1.1 Object list

| Table | Kind | Mutable | Holds | Relationship to 006 |
|---|---|---|---|---|
| `paper_signals` | new | no (written once) | the definition of each signal presented to the runner | none |
| `paper_signal_decisions` | new | **append-only** | the single final decision per signal | none |
| `paper_positions` | new | yes (state transitions) | active positions and their link to a completed trade | `closed_trade_id` → `paper_shadow_trades.trade_id` |
| `paper_trade_events` | new | **append-only** | lifecycle transitions | `trade_id` → `paper_shadow_trades.trade_id` (EXIT only) |
| `paper_runner_state` | new | yes | restart checkpoint, one row per session | none |
| `paper_feed_incidents` | new | yes (open → resolved) | feed-health and reconciliation incidents | none |
| `paper_daily_reports` | new | regenerable cache | persisted daily report, `INDEX_POINTS` | derived from 006 and the tables above |
| `paper_shadow_trades` | **existing (006), unchanged** | (006) | completed trades, the only place exit and P&L data exists | referenced |

### 1.2 `paper_signals` — signal definitions

- **Purpose:** immutable record of each signal given to the runner. Its key is later reused as `signal_id` in 006, so the two link by value.
- **Columns:**

| Column | Type | Null | Default |
|---|---|---|---|
| `signal_key` | VARCHAR(128) | NO | — (**PK**) |
| `symbol` | VARCHAR(30) | NO | — (**FK** → `instruments.symbol`; CHECK `= 'NIFTY'`) |
| `session_date` | DATE | NO | — |
| `direction` | VARCHAR(5) | NO | — (CHECK `IN ('LONG','SHORT')`, case-sensitive) |
| `signal_time` | TIMESTAMPTZ | NO | — |
| `registered_at` | TIMESTAMPTZ | NO | — (CHECK `>= signal_time`) |
| `stop_distance_points` | NUMERIC(18,4) | NO | — (CHECK `> 0`) |
| `target_distance_points` | NUMERIC(18,4) | NO | — (CHECK `> 0`) |
| `content_hash` | CHAR(64) | NO | — |
| `source` | VARCHAR(64) | NO | — |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` |

- **Unique constraints:** `uq_paper_signals_session_content (session_date, content_hash)`.
- **Indexes:** primary key; the unique constraint above (it is the index).
- **Lifecycle:** inserted once when the signal is registered. Never updated. Parent of decisions, positions and events.
- **Duplicate prevention:** the same signal content cannot be stored twice in one session, even under a different `signal_key`. `content_hash` is SHA-256 over (session date, direction, signal time, stop distance, target distance, symbol), computed in Python.

### 1.3 `paper_signal_decisions` — evaluation outcome (append-only)

- **Purpose:** the single final decision for a signal: accepted for entry, or rejected with a reason. Written on the bar that resolves the signal.
- **Columns:**

| Column | Type | Null | Default |
|---|---|---|---|
| `decision_id` | BIGINT identity | NO | **PK** |
| `signal_key` | VARCHAR(128) | NO | **UNIQUE**, **FK** → `paper_signals.signal_key` |
| `observation_time` | TIMESTAMPTZ | NO | — (bar time at which the decision was made) |
| `decision` | VARCHAR(12) | NO | — (CHECK `IN ('ACCEPTED','REJECTED')`) |
| `reason_code` | VARCHAR(64) | NO | — |
| `feed_state` | VARCHAR(40) | NO | — (feed state used for the decision) |
| `details` | JSONB | YES | — |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` |

- **Unique constraints:** `uq_paper_signal_decisions_signal (signal_key)`: one decision per signal.
- **Indexes:** primary key and the unique index on `signal_key`.
- **Lifecycle:** written once, when the signal is accepted or rejected. A signal with no row here is **unresolved**.
- **Duplicate prevention:** the unique constraint. Re-processing a bar after a crash attempts the same insert, which is a no-op with `ON CONFLICT DO NOTHING`.

### 1.4 `paper_positions` — active positions and closure link

- **Purpose:** the mutable state of each position while it is active (`OPEN`, `RECONCILE_REQUIRED`), plus the link to its completed trade once `CLOSED`.
- **Columns:**

| Column | Type | Null | Default |
|---|---|---|---|
| `position_id` | BIGINT identity | NO | **PK** |
| `signal_key` | VARCHAR(128) | NO | **UNIQUE**, **FK** → `paper_signals` |
| `symbol` | VARCHAR(30) | NO | **FK** → `instruments.symbol`; CHECK `= 'NIFTY'` |
| `session_date` | DATE | NO | — |
| `direction` | VARCHAR(5) | NO | CHECK `IN ('LONG','SHORT')` |
| `state` | VARCHAR(24) | NO | CHECK `IN ('OPEN','RECONCILE_REQUIRED','CLOSED')` |
| `entry_time` | TIMESTAMPTZ | NO | — |
| `entry_price` | NUMERIC(18,4) | NO | — (fill price; identity of the position, not an exit) |
| `stop_price` | NUMERIC(18,4) | NO | — |
| `target_price` | NUMERIC(18,4) | NO | — |
| `last_observation_time` | TIMESTAMPTZ | NO | — |
| `closed_trade_id` | BIGINT | YES | **UNIQUE**, **FK** → `paper_shadow_trades.trade_id` |
| `closed_at` | TIMESTAMPTZ | YES | — |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` |
| `updated_at` | TIMESTAMPTZ | NO | `NOW()` |

- **Checks:**
  - `(state = 'CLOSED') = (closed_trade_id IS NOT NULL AND closed_at IS NOT NULL)`. A position is closed exactly when it is linked to a trade.
  - Stop and target lie on the correct sides of the entry for the direction (LONG: stop < entry < target; SHORT: target < entry < stop).
- **Unique constraints:** `signal_key`; `closed_trade_id`; and the partial index below.
- **Indexes:**
  - `uq_paper_positions_one_active_per_symbol (symbol) WHERE state IN ('OPEN','RECONCILE_REQUIRED')`: at most one active position per symbol. This is the database form of "one open position".
  - `idx_paper_positions_session_state (session_date, state)`.
- **Lifecycle:** `OPEN` → `RECONCILE_REQUIRED` → `OPEN` (any number of times) → `CLOSED` (terminal). Only the transition to `CLOSED` sets `closed_trade_id` and `closed_at`, in the same transaction as the 006 trade insert and the EXIT event.
- **Open positions versus completed trades:**
  - An open position has no trade row. `closed_trade_id IS NULL`.
  - A completed trade has exactly one row in 006, linked from its position by `closed_trade_id`.
  - Exit price, exit reason, gross, costs and net points are read from `paper_shadow_trades` only.
- **Remaining duplication, stated plainly:** a closed position row still holds `entry_price`, `stop_price` and `target_price`, which the 006 row also holds. They are the position's identity, needed to prove the trade's levels were valid. No exit information is copied. Decision D-2 (Section 10) asks whether to keep this or to null those columns on close.

### 1.5 `paper_trade_events` — lifecycle history (append-only)

- **Purpose:** an audit trail of every lifecycle transition, in order. It carries transitions, not prices.
- **Columns:**

| Column | Type | Null | Default |
|---|---|---|---|
| `event_id` | BIGINT identity | NO | **PK** |
| `event_key` | VARCHAR(192) | NO | **UNIQUE** |
| `signal_key` | VARCHAR(128) | NO | **FK** → `paper_signals.signal_key` |
| `event_type` | VARCHAR(40) | NO | CHECK `IN ('ENTRY','EXIT','RECONCILE_REQUIRED','RECONCILED','RECOVERED')` |
| `event_time` | TIMESTAMPTZ | NO | — (bar time that caused the transition) |
| `state_after` | VARCHAR(24) | NO | CHECK `IN ('OPEN','RECONCILE_REQUIRED','CLOSED')` |
| `trade_id` | BIGINT | YES | **FK** → `paper_shadow_trades.trade_id` |
| `details` | JSONB | YES | — (e.g. gap start and end for RECONCILE_REQUIRED) |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` |

- **Checks:** `(event_type = 'EXIT') = (trade_id IS NOT NULL)`. Only an EXIT event references a completed trade.
- **Indexes:** primary key; unique `event_key`; `idx_paper_trade_events_signal (signal_key, event_id)`.
- **Key format:** `event_key = signal_key || '|' || event_type || '|' || event_time in UTC (ISO 8601)`. It is deterministic: the same bar and transition always produce the same key.
- **Lifecycle:** appended in the same transaction as the position change it records. Never updated or deleted.
- **Duplicate prevention:** the unique `event_key`. A replayed transition conflicts and is ignored.

### 1.6 `paper_runner_state` — restart checkpoint

- **Purpose:** where the runner stopped and what it last knew. One row per session.
- **Columns:**

| Column | Type | Null | Default |
|---|---|---|---|
| `session_date` | DATE | NO | **PK** |
| `symbol` | VARCHAR(30) | NO | **FK** → `instruments.symbol`; CHECK `= 'NIFTY'` |
| `last_processed_bar_time` | TIMESTAMPTZ | YES | — (NULL before the first bar) |
| `feed_state` | VARCHAR(40) | NO | `'UNKNOWN'` |
| `reconciliation_state` | VARCHAR(24) | NO | `'CLEAN'` (CHECK `IN ('CLEAN','RECONCILE_REQUIRED','RECONCILED')`) |
| `run_status` | VARCHAR(16) | NO | `'ACTIVE'` (CHECK `IN ('ACTIVE','COMPLETED','HALTED')`) |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` |
| `updated_at` | TIMESTAMPTZ | NO | `NOW()` |

- **Lifecycle:** created when a session starts. Updated in the same transaction as each observation's changes, so `last_processed_bar_time` advances only when the work it describes has committed.
- **Trades per day:** not stored here. Derived by counting `paper_positions` for the session, under the row lock on this table (Section 3.4).

### 1.7 `paper_feed_incidents` — feed and reconciliation incidents

- **Purpose:** durable record of feed-health and reconciliation incidents: opened when a problem starts, resolved when it clears.
- **Columns:**

| Column | Type | Null | Default |
|---|---|---|---|
| `incident_id` | BIGINT identity | NO | **PK** |
| `incident_key` | VARCHAR(192) | NO | **UNIQUE** (deterministic: session, kind, type, start time) |
| `session_date` | DATE | NO | — |
| `incident_kind` | VARCHAR(24) | NO | CHECK `IN ('FEED_HEALTH','RECONCILIATION','DATA_QUALITY')` |
| `incident_type` | VARCHAR(48) | NO | — |
| `started_at` | TIMESTAMPTZ | NO | — |
| `resolved_at` | TIMESTAMPTZ | YES | — (CHECK `resolved_at >= started_at`) |
| `status` | VARCHAR(12) | NO | `'OPEN'` (CHECK `IN ('OPEN','RESOLVED')`) |
| `details` | JSONB | YES | — |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` |

- **Checks:** `(status = 'RESOLVED') = (resolved_at IS NOT NULL)`.
- **Unique constraints:** `incident_key`.
- **Indexes:** `uq_paper_feed_incidents_one_open (session_date, incident_kind, incident_type) WHERE status = 'OPEN'`. At most one open incident per type per session. A reconnect that re-reports the same outage cannot open a second copy.
- **Lifecycle:** `OPEN` → `RESOLVED`. Mutable by design. Each status change emits one alert (Section 3.6).

### 1.8 `paper_daily_reports` — derived report cache

- **Purpose:** the persisted daily report for each session. It is **derived**: it can be regenerated from 006 and the tables above, and `source_fingerprint` lets a regeneration be compared.
- **Columns:** `session_date` DATE **PK**; `unit` VARCHAR(20) NOT NULL DEFAULT `'INDEX_POINTS'` (CHECK `= 'INDEX_POINTS'`); `report_payload` JSONB NOT NULL; `source_fingerprint` CHAR(64) NOT NULL; `generated_at` TIMESTAMPTZ NOT NULL DEFAULT `NOW()`.
- **Duplication:** its aggregates repeat 006 figures by design. It is a cache, not a source. Nothing reads it to make a trading decision.

### 1.9 Cross-table rules enforced by the database

- A signal has at most one decision, and at most one position.
- A position has at most one completed trade, and a trade has at most one position (`closed_trade_id` unique).
- At most one active position per symbol (partial unique index).
- Every event references a signal that exists, and EXIT events reference a trade.
- Every symbol is `NIFTY`. No table stores `NSE:NIFTY 50`. Foreign keys to `instruments.symbol` (its primary key, verified) enforce identity.
- No rupee column exists in any table created here.

---

## 2. Append-only triggers

### 2.1 Which tables are append-only, and why these two

| Table | Append-only | Reason |
|---|---|---|
| `paper_signal_decisions` | **yes** | Decisions are facts about what happened. Changing one would rewrite history. |
| `paper_trade_events` | **yes** | Lifecycle audit trail. |
| `paper_positions` | no | Its state legitimately changes (`OPEN` ↔ `RECONCILE_REQUIRED`, then `CLOSED`). |
| `paper_signals` | no | Written once by convention, not enforced. Option D-3 (Section 10) would make it append-only. |
| `paper_runner_state`, `paper_feed_incidents`, `paper_daily_reports` | no | Mutable checkpoint, status and cache rows by design. |

### 2.2 Exact trigger and function SQL (identical to migration 007)

```sql
CREATE FUNCTION paper_append_only_guard() RETURNS trigger
LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION 'paper_append_only: % on % is not permitted', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'insufficient_privilege';
END;
$guard$;

CREATE TRIGGER trg_paper_signal_decisions_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_signal_decisions
    FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_signal_decisions_no_truncate
    BEFORE TRUNCATE ON paper_signal_decisions
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_trade_events_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_trade_events
    FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_trade_events_no_truncate
    BEFORE TRUNCATE ON paper_trade_events
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();
```

### 2.3 Answers to the review questions

- **Which event tables are append-only?** `paper_trade_events` and `paper_signal_decisions`.
- **Are UPDATE and DELETE blocked?** Yes, per row, by `BEFORE UPDATE OR DELETE ... FOR EACH ROW`. Tested: the database raised `paper_append_only` for each.
- **Is TRUNCATE blocked?** Yes. A row-level trigger does not fire on TRUNCATE, so a separate statement-level `BEFORE TRUNCATE` trigger was added. Tested.
- **Do legitimate position-state transitions remain supported?** Yes. `paper_positions` has no trigger. Tested: `OPEN → RECONCILE_REQUIRED → OPEN → CLOSED` succeeds.
- **Do idempotent inserts still work?** Yes. `INSERT ... ON CONFLICT DO NOTHING` does not fire the UPDATE trigger, so replays are safe.
- **Are events inserted transactionally with state changes?** Yes. Each observation is one database transaction. The position change, the event row, the decision row, the 006 trade row (on exit) and the runner checkpoint commit together or not at all. Tested: the close step inserts the trade, updates the position and inserts the EXIT event inside one transaction.
- **Can the triggers be safely rolled back?** Yes. The rollback runs `DROP TABLE`, which does not fire row or statement triggers, so the guard does not block it. The triggers are dropped with their tables, then `paper_append_only_guard()` is dropped. Tested: the rollback removed all seven tables and the function, and left 006 and its rows intact.

### 2.4 Limitation to decide on (D-1)

These triggers stop application code and ad-hoc sessions that connect as `trading_app`. They do **not** stop the table owner. `trading_app` owns the tables, so it can run `ALTER TABLE ... DISABLE TRIGGER` or `DROP TABLE`. A superuser can do anything. Stronger enforcement needs a separate owner role, with `trading_app` granted only `SELECT`, `INSERT` and `UPDATE` on the mutable tables. That is a database-administration change which needs your action, so it is not in this migration. Decision D-1 (Section 10).

---

## 3. Restart and recovery design

### 3.1 Single-runner guarantee
On start, the runner takes a session-level PostgreSQL advisory lock: `pg_try_advisory_lock(hashtext('paper_runner:NIFTY'))`. If it is held, the second process exits without writing. The lock is held on a dedicated connection for the life of the process.

### 3.2 Reconstruction, in order
All steps run in one read transaction, with the runner-state row locked (Section 3.4).

1. **Latest runner checkpoint.** Read `paper_runner_state` for the session. If absent, insert it (`ON CONFLICT DO NOTHING`) and start from no state. Gives `last_processed_bar_time`, last `feed_state` and `reconciliation_state`.
2. **Open positions.** `SELECT ... FROM paper_positions WHERE state IN ('OPEN','RECONCILE_REQUIRED')`. Restores entry, stop, target and last observation time exactly. Also reads positions from earlier sessions, which are handled in 3.5.
3. **Latest lifecycle state per position.** For each open position, read its most recent event (`ORDER BY event_id DESC LIMIT 1`). Consistency rule: the latest event's `state_after` must equal `paper_positions.state`. A mismatch is a corrupted state: the runner sets `run_status = 'HALTED'`, emits an alert, and processes nothing.
4. **Unresolved signals.** Signals in the session with no row in `paper_signal_decisions`. These are re-queued for evaluation on their entry bar. Signals with a decision are never re-evaluated.
5. **Feed interruption state.** `paper_runner_state.feed_state`, plus any `OPEN` row in `paper_feed_incidents` for the session. Used only to keep alerts continuous. The live health check is authoritative on resume.
6. **Pending reconciliation.** `paper_runner_state.reconciliation_state <> 'CLEAN'`, or any position in `RECONCILE_REQUIRED`, or any open `RECONCILIATION` incident. Any of these keeps new entries blocked until reconciliation completes (Section 3.5).
7. **Resume point.** Read only bars from `market_bars` strictly after `last_processed_bar_time`, ordered by time, and feed them to the state machine (Section 4).
8. **Recovery record.** For each restored open position, write one `RECOVERED` event. Its key includes the resume bar time, so restarting twice at the same bar cannot duplicate it.

### 3.3 Duplicate-entry prevention after restart

An entry is one transaction that inserts, in this order: the signal's decision (`ACCEPTED`), the position (`OPEN`) and the `ENTRY` event. There are three outcomes for a crash at any point:

- **Before commit:** nothing exists. Recovery sees the signal as unresolved and evaluates it again. The same keys result.
- **After commit:** the decision exists, so the signal is never re-evaluated. The position exists and is restored.
- **Concurrent runner:** the advisory lock (3.1) prevents it. If the lock were bypassed, the unique constraints (`uq_paper_signal_decisions_signal`, `uq_paper_positions_signal`, `uq_paper_positions_one_active_per_symbol`) would still refuse a second entry.

The trade limit (three per day) is checked by counting `paper_positions` for the session inside the same transaction, under the runner-state row lock.

### 3.4 Concurrency control

Each observation's transaction begins with `SELECT ... FROM paper_runner_state WHERE session_date = $1 FOR UPDATE`. That serialises all writes for the session, so the trade count and the active-position check cannot be raced. The advisory lock (3.1) is the outer guard; the row lock is the inner one.

### 3.5 Feed interruption, reconciliation and prior-session positions

- **Interruption detected** (stale or disconnected feed, or a gap in bar times during the session): one transaction opens a `FEED_HEALTH` incident (if not already open), sets `feed_state`, moves each `OPEN` position to `RECONCILE_REQUIRED` with a `RECONCILE_REQUIRED` event, and emits an alert. No exit is recorded.
- **While interrupted:** no new entries. A signal arriving now is rejected with reason `FEED_UNHEALTHY` and a decision is written. (Decision is final, so the signal does not later become a late entry.)
- **Reconciliation:** the historical reconciler backfills the missing bars into `market_bars`. The runner then reads them in order, exactly as normal bars. Each gap bar is judged against the position's levels with the same rules as the engine (gap-through fills at the bar open). If an exit occurs, it is recorded at the real bar price. When the position's last required bar has been processed and the feed is healthy, the position returns to `OPEN` with a `RECONCILED` event, and the incident is resolved.
- **No fabricated prices:** an exit is only ever a real bar's price. A position whose bars never arrive stays `RECONCILE_REQUIRED`.
- **EOD during a gap:** if the 15:10 cutoff falls inside the gap, the position is closed at the real 15:10 bar's open once that bar is available, with reason `EOD`.
- **Prior-session positions:** an active position from an earlier session that is still unresolved blocks new entries for the symbol (the one-active index guarantees this). It is alerted at startup. **Open question D-5:** the design has no terminal state for a position whose bars never arrive. Adding one (e.g. `ABANDONED`, recorded as an incident) needs your approval; it is not added here.

### 3.6 Alerts

Each status transition emits exactly one alert, keyed by the incident or event that caused it, so a replay after restart does not re-alert. Types: `PAPER_ENTRY_BLOCKED`, `PAPER_ENTRY_RESUMED`, `PAPER_POSITION_RECONCILE_REQUIRED`, `PAPER_POSITION_RECONCILED`, `PAPER_RUNNER_RECOVERED`, `PAPER_RUNNER_HALTED`, `PAPER_DATA_REJECTED`. Delivery goes through the existing `AlertManager` (structured log and JSONL). No external channel is configured, so none is claimed.

---

## 4. Incremental paper-engine execution architecture

### 4.1 Why the current engine cannot run live
`src/paper_trading/engine.py` replays a complete day in one call. Live operation sees one completed bar at a time and must decide using only what it has seen.

### 4.2 Design: a pure, deterministic state machine

```
PaperState  --(observation, now)-->  PaperState', [Effect...]
```

- **`PaperState`:** `session_date`, `last_processed_bar_time`, `feed_state`, `reconciliation_state`, `pending_signals` (unresolved), `position` (at most one, or none), `trades_taken`.
- **Transition function:** pure. No I/O, no clock reads (the caller passes `now`). Same state and same observation always yield the same new state and effects.
- **Effects:** a list of persistence operations (insert decision, insert/update position, insert event, insert 006 trade on exit, update runner state, open/resolve incident, emit alert). The caller applies them in one transaction per observation.
- **Reuse:** the exit rules are the same functions the whole-day engine uses (stop-first on conflict, gap fills at open, adverse slippage, point costs, EOD cutoff). The state machine calls them one bar at a time; it does not duplicate them.

### 4.3 Observation contract

| Rule | Behaviour |
|---|---|
| Identity | `symbol = NIFTY`, `exchange = NSE`. Otherwise reject and alert `PAPER_DATA_REJECTED`. |
| Completeness | `is_complete = TRUE`. Otherwise reject. |
| Order | Strictly increasing bar time. Equal time with identical OHLC is a no-op (replay). Equal time with different OHLC halts the runner (data conflict). Earlier time is rejected. |
| Session | Only bars inside a verified trading session are processed for entries. Exits and reconciliation proceed on any session bar. |
| Live staleness | If the live feed's latest tick is older than the freshness threshold (D-4), `feed_state` becomes `STALE`: entries are blocked and open positions go to `RECONCILE_REQUIRED`. Backfilled historical bars are not "stale"; they are judged by the rules above. |

### 4.4 No lookahead

- A bar is processed only after it is complete (its close time has passed and the bar is in `market_bars` with `is_complete = TRUE`).
- A signal is eligible for entry on the first bar whose open is at or after `signal_time`, and only if `registered_at <= that bar's open`. Otherwise the signal is rejected with `LATE_REGISTRATION` and that decision is recorded.
- Entry price is the entry bar's **open**, the same as the engine. Exits use the bar's own high, low and open, all known once the bar completes. Within a bar, stop is checked before target (conservative).
- **Contract for the signal producer (not checked by the runner):** the producer must derive `signal_time` only from bars completed by `registered_at`. The runner cannot verify this; it is a condition of the signal source.

### 4.5 Processing once, and resuming

- Each bar is processed once. `last_processed_bar_time` advances in the same transaction as the bar's effects. A crash before commit leaves the bar unprocessed; a restart re-processes it and produces identical keys, so the unique constraints absorb any repeats.
- On restart, processing resumes at the first bar after the checkpoint (Section 3.2).

### 4.6 Determinism tests (planned for checkpoint C; not yet written)

- **Equivalence with the whole-day engine:** for stored NIFTY sessions, the incremental machine's completed trades equal `simulate_paper_session` output, when signals are registered at their own signal time.
- **Restart invariance:** running a session in one pass and running it with a stop, persist, and resume at every bar boundary must produce identical events, decisions and trades. This is the strongest test that recovery is correct.

---

## 5. Migration 007 — contents

- **File:** `migrations/007_paper_persistent_workflow.sql`. **Rollback:** `migrations/007_paper_persistent_workflow_rollback.sql`.
- Both are full text in the appendix to this document, generated from the files.
- Preconditions: 006 and `instruments` must exist, and none of the seven 007 tables, nor the function, may exist. Any failure raises before any DDL, so the transaction changes nothing.
- No `IF NOT EXISTS`: a partial earlier apply is refused rather than silently accepted.
- Objects: 7 tables, 4 explicit indexes (two of them partial unique indexes), plus the primary-key and unique-constraint indexes those tables define, 1 function, 4 triggers.
- Foreign keys reference `instruments(symbol)`, `paper_signals`, `paper_shadow_trades(trade_id)` and `paper_positions`. None points from 006 into 007.
- Rollback refuses to run while any `OPEN` or `RECONCILE_REQUIRED` position exists, and only then drops the seven tables and the function. It does not touch 006 or `instruments`.

---

## 6. Feed, calendar and alerts — unchanged from revision 1 except as above

- Feed health: `OperationalFeedHealthMonitor` (L10.3) and `OperationalFeedMonitor.assess()` are reused. The runner passes `NIFTY` explicitly. The default `NSE:NIFTY 50` in L10.3 remains a known display-form default, pending approval (A5).
- Calendar: `NseMarketCalendar` (verified 2024–2026) is reused. Holidays and unverified dates mean no session is started.
- The L10.2 monetary guard is not called, imported or modified by any of this design.

---

## 7. Migration 006 — accepted, unchanged

Migration 006 remains applied to `trading_desk` and is not modified. Its `paper_shadow_trades` table is the sole source of exit, cost and P&L data. Migration 007 references it; it does not reference or alter it.

---

## 8. Testing database strategy

### 8.1 Constraint and what was done
- `trading_app` has no database-creation privilege and was **not** granted any. No privilege was added for testing.
- `trading_desk` was **not** used for any rollback test.
- A **disposable local PostgreSQL 18 cluster** was created for this purpose: its own data directory in the scratchpad, listening only on `127.0.0.1:55432`, with its own admin role `paper_test_admin` (created by `initdb` for that cluster only). It contains a database `paper_test`, a stub `instruments` table (only the primary key on `symbol` matters for the foreign key) and migration 006.
- The verification script refuses to run unless it is connected to database `paper_test` on port 55432.
- The cluster has been **stopped**. Its data directory is a scratch artifact, not a project file.

### 8.2 Results (run on the disposable cluster)

**38 of 38 checks passed.** Script: `C:\Users\jovin\AppData\Local\Temp\claude\s\286781598395\scratchpad\verify007.py`.

- Apply 007 succeeds; re-applying it is refused by the precheck.
- Positive lifecycle: entry, `OPEN ↔ RECONCILE_REQUIRED`, close with a trade link, all in one transaction.
- Append-only: UPDATE, DELETE and TRUNCATE each refused on both append-only tables.
- Duplicate prevention: duplicate signal content, second decision for a signal, replayed event key, second position for a signal, second active position for a symbol, second open incident of a type.
- Constraints: CLOSED without trade link; stop above entry for LONG; display-form symbol; lowercase direction; EXIT event without trade link; other-symbol runner row; resolved incident without timestamp; non-`INDEX_POINTS` report unit; position for unknown signal.
- Rollback refused while an active position exists; succeeds when none exist; removes all seven tables and the function; leaves 006 rows and `instruments` intact; is re-runnable as a no-op; 007 re-applies cleanly afterwards.
- Each negative test asserts the **specific constraint or trigger name**, so a refusal for the wrong reason fails the check.

### 8.3 Defects found and fixed in this checkpoint
1. **Rollback precheck evaluation order.** The check referenced `paper_positions` in the same expression as a `to_regclass` test. PL/pgSQL evaluated the reference when the table was already gone, so a re-run failed with `relation does not exist` instead of succeeding as a no-op. Fixed by nesting the check. This was a real defect in my draft; it was found by the disposable-cluster test, not by review.
2. **Test-harness mistakes (not migration defects):** my first test sequence inserted an OPEN position while another was still active, and asserted the wrong error. Corrected, and each negative test now asserts the constraint name.

### 8.4 What is not verified
- Migration 007 has **not** been applied to `trading_desk`. Production has 12 tables (the 11 original plus `paper_shadow_trades`) and no 007 object, confirmed read-only after the test run.
- The disposable `instruments` table is a stub. Production `instruments` has more columns; the foreign keys depend only on its primary key, which was confirmed (`instruments_pkey PRIMARY KEY (symbol)`).
- Triggers bypassed by the table owner or a superuser are not tested (Section 2.4).

### 8.5 Proposed permanent test (for checkpoint B, not added yet)
The 38 checks should become a repository test that runs only when `PAPER_TEST_DATABASE_URL` points to a disposable database, and that **reports skipped** (not passed) otherwise, so the 594-test baseline is not silently reduced.

---

## 9. Changed-file inventory for this revision

| Status | Path | Change |
|---|---|---|
| Modified (draft, unapplied) | `migrations/007_paper_persistent_workflow.sql` | Revised: state-based positions, TRUNCATE guards, precheck, unique incident index |
| Modified (draft, unapplied) | `migrations/007_paper_persistent_workflow_rollback.sql` | Revised: active-position refusal; nested precheck (defect fix) |
| Modified | `docs/research/L10_4_PERSISTENT_WORKFLOW_ARCHITECTURE.md` | This document |
| Scratch (outside repo) | `C:\Users\jovin\AppData\Local\Temp\claude\s\286781598395\scratchpad\verify007.py`, `pg007\`, `pg007.log`, `prod_check.py` | Test harness and disposable cluster (stopped) |

No `src/` or `tests/` file was changed. No frozen L4–L7 path was changed. Production database was not modified. Nothing committed or pushed.

---

## 10. Decisions requested

| ID | Decision | Recommendation |
|---|---|---|
| A-1 | Approve the schema (Sections 1.2–1.8), including state-based `paper_positions` with `closed_trade_id` and one decision per signal. | Approve. |
| A-2 | Approve the append-only triggers, including TRUNCATE guards (Section 2.2). | Approve. |
| D-1 | Stronger enforcement: a separate owner role, with `trading_app` restricted to SELECT, INSERT and UPDATE on mutable tables. Requires database-administration action by you. | Decide now or before production use; not required to apply 007. |
| D-2 | Closed position rows keep `entry_price`, `stop_price`, `target_price` (duplicating 006 levels), or those columns are nulled at close. | Keep, as an identity record. |
| D-3 | Make `paper_signals` append-only too. | Yes; it is currently convention only. |
| D-4 | Freshness threshold for live staleness (the L10.3 defaults: 15 s tick freshness, 5 s candle grace). | Confirm defaults. |
| D-5 | Terminal state for a position whose bars never arrive (e.g. `ABANDONED`). | Needs your decision; not added. |
| T-1 | Rollback test method: this disposable cluster (done, 38/38), versus a `postgres`-created test database. | Accept the disposable cluster. No privilege was granted to `trading_app`. |
| A-5 | Optional L10.2 and L10.3 changes from the identity review. | Still pending. |

**Migration 007 is not applied.** It will be applied to `trading_desk` only after you approve A-1, A-2 and the migration file, and after D-1 and D-5 are decided or deferred explicitly. Checkpoint B covers that.

---

## 11. Decisions D-1 to D-5 and A-5: recommendations and justification

Status of every item below: **recommendation only. Nothing has been implemented or changed.** Migration 007 and the L10.2/L10.3 code are unchanged by this section.

| ID | Question | Recommendation | Technical justification | Implementation impact if approved |
|---|---|---|---|---|
| **D-1** | Separate owner role so `trading_app` cannot disable triggers or drop tables | **Defer, but record as a known limitation.** Do the owner separation before any non-paper use of these tables. | The triggers are owned by the same role that writes the data. A separate owner would close that gap. It requires creating a NOLOGIN owner role and transferring ownership, which needs database-administration rights the application role does not have. The paper-only phase has no broker orders and no monetary effect, so the residual risk is bounded. | Admin SQL, run by you: `CREATE ROLE paper_owner NOLOGIN; ALTER TABLE ... OWNER TO paper_owner;` for the seven tables and the function; grant `trading_app` only the DML it needs (INSERT/SELECT on append-only tables; UPDATE on mutable tables; no UPDATE/DELETE/TRUNCATE on decisions and events). Testable in the disposable cluster: a test that `trading_app` cannot `ALTER TABLE ... DISABLE TRIGGER`. |
| **D-2** | Closed position rows keep `entry_price`, `stop_price`, `target_price` (duplicating 006) or null them on close | **Keep them.** | They are the position's identity. `chk_paper_positions_levels` and the restart consistency check depend on them, and keeping them lets a checkpoint-C test compare 007 levels against the 006 row for every closed trade. Nulling them would need a relaxed CHECK and an UPDATE on closed rows, which weakens the schema for no safety gain. No exit information is duplicated. | None now. Checkpoint C adds a consistency test: for every closed position, its levels equal the linked 006 row's levels. |
| **D-3** | Make `paper_signals` append-only | **Yes, approve**, provided you also approve it in A-2. | A signal is a fact about the market at a point in time. Nothing in the design updates it, so making it append-only costs nothing and removes a possible silent change to the definition a decision was based on. | Adds a `BEFORE UPDATE OR DELETE` row trigger and a `BEFORE TRUNCATE` statement trigger on `paper_signals`, reusing `paper_append_only_guard()`. This changes migration 007 and the expected catalog specification (+2 triggers), so I will make that change only after your approval. |
| **D-4** | Freshness thresholds for live staleness | **Confirm the existing L10.3 values:** tick staleness 15 s, candle completion grace 5 s. | Verified in code: `DEFAULT_STALE_AFTER = timedelta(seconds=15)` in `src/integrations/kite/live_quality.py`, and `candle_completion_grace = timedelta(seconds=5)` in `src/integrations/kite/feed_health.py`. Reusing them means the paper path and the L10.3 monitor agree. 15 s is well inside a one-minute bar, so a stall is detected before the next bar is due. | None. The runner reads these values from the existing L10.3 configuration rather than defining new ones. |
| **D-5** | Terminal state for a position whose bars never arrive | **Add an operator-recorded `ABANDONED` state, never automatic.** | Without a terminal state, such a position blocks its symbol indefinitely, which the schema currently makes a manual DB edit. Auto-abandoning would hide a data gap. An operator decision, recorded as an incident and an event, keeps the audit trail honest and creates no fabricated price. `ABANDONED` produces no completed trade in 006, so it is not a P&L figure, and it must be reported as an incident in the daily report. | Migration 007 change: extend `chk_paper_positions_state` to include `ABANDONED`; require `closed_at` and a linked `paper_feed_incidents` reference for `ABANDONED` rows; add `ABANDONED` to the event-type list. Needs your approval; it changes the catalog specification. |
| **A-5(a)** | Add bare `NIFTY` to `INDEX_ONLY_SYMBOLS` in `src/operational_risk/sizing.py` (L10.2) | **Decline.** | The standing constraint is that the L10.2 monetary guard must not be modified. Bare `NIFTY` already fails closed (`UNVERIFIED_INSTRUMENT_SIZING`), so the change adds no safety. The paper path never calls the monetary guard, so the list does not affect paper trades at all. | None. |
| **A-5(b)** | Change L10.3 default symbol `NSE:NIFTY 50` to `NIFTY` in `src/monitoring/health.py` | **Decline for now.** The runner passes the canonical key `NIFTY` explicitly. | The default is only a hazard if a caller omits the argument. The runner never does, so changing it is unnecessary for this design. Modifying the monitor now widens the change set without a paper-path benefit. | Checkpoint C adds a test that the runner always passes `NIFTY`, and records the default as a known display-form inconsistency. |

**Decisions you must make before approving A-1 and A-2:**
- **D-3** changes the migration, so it must be decided now.
- **D-5** changes the migration, so it must be decided now.
- **D-1, D-2, D-4** and **A-5** do not change the migration.

If you approve D-3 and D-5, I will update migration 007 and its rollback, the expected catalog specification, and rerun the full verification before asking for A-1 and A-2 again.

## 12. Verification evidence

All evidence is from the disposable local cluster (PostgreSQL 18.7, `127.0.0.1:55432`, database `paper_test`, admin role `paper_test_admin`). It was started and stopped by this work; its data directory is in the scratchpad. `trading_app` received no privileges. `trading_desk` was not used for any rollback or apply test.

| Evidence | Command | Result | Saved to |
|---|---|---|---|
| Catalog and behaviour verification | `python -B scripts/paper_007/catalog_check.py` | **13/13 stage checks passed**; the embedded behaviour suite **38/38 passed** | `docs/research/evidence/L10_4_paper_007_disposable_catalog_run.txt` |
| Mutation test of the catalog checker | three deliberate breakages (dropped TRUNCATE trigger, NOT NULL removed, partial unique index dropped), each restored | **all 3 caught**; spec passes again after restore | run in-session (scratch file) |
| Full repository regression | `python -B -m unittest discover -s tests` | **594 tests, OK** (baseline preserved; no test added) | `docs/research/evidence/L10_4_paper_007_full_regression_run.txt` |
| Production, read-only | catalog query against `trading_desk` | 12 tables; `paper_shadow_trades` (006) is the only `paper_*` table; guard function absent | in-session |

**What the catalog verification compares** (`scripts/paper_007/catalog_check.py`):
- The expected specification is written by hand from the design, not copied from the SQL. It covers 7 tables and every column (type, nullability, default, identity).
- Every constraint by name and type: primary key, foreign key, unique, check, and the generated NOT NULL constraints. Check and foreign-key definitions are compared against expected fragments.
- Every index by name, uniqueness, column list and partial predicate, with the set of index names per table compared exactly.
- Every trigger by table, level (row or statement), timing, events and function.
- The guard function's return type and language.
- The identity sequences, compared exactly.
- Pre-existing objects (006 and the instruments stub) are unchanged by 007 (exact equality).
- After rollback, the whole catalog equals the pre-007 snapshot exactly. After re-apply, it equals the first post-007 snapshot exactly.

**Transaction consistency tested** (in the same run): a failed transaction that changes a position and inserts its event leaves neither; a committed one leaves both; an invalid close inside a transaction is refused by constraint and nothing persists; a legitimate close persists the position, the 006 trade and the EXIT event together.

**Limits of this evidence:**
- The `instruments` table in the disposable cluster is a stub with the primary key on `symbol`. The foreign keys depend only on that key, which I confirmed in production (`instruments_pkey PRIMARY KEY (symbol)`).
- The expected specification is checked against the disposable cluster's PostgreSQL 18.7. Production runs the same major version, but it has not been compared in production.
- Owner-level bypass of triggers (D-1) is not tested, because the disposable cluster's admin role is the owner.

## 13. Changed-file inventory for this revision

| Status | Path | Change |
|---|---|---|
| Modified (draft, unapplied) | `migrations/007_paper_persistent_workflow.sql` | Header comment corrected. No SQL changed. |
| Modified (draft, unapplied) | `migrations/007_paper_persistent_workflow_rollback.sql` | Header comment corrected. No SQL changed. |
| New | `scripts/paper_007/catalog_check.py` | Disposable catalog and transaction verifier |
| New | `scripts/paper_007/verify_behaviour.py` | Behaviour suite (38 checks), copied from the scratch harness |
| New | `docs/research/evidence/L10_4_paper_007_disposable_catalog_run.txt` | Saved verifier output |
| New | `docs/research/evidence/L10_4_paper_007_full_regression_run.txt` | Saved regression output |
| Modified | `docs/research/L10_4_PERSISTENT_WORKFLOW_ARCHITECTURE.md` | This document |

No `src/` or `tests/` file was changed. No frozen L4–L7 path changed (`git diff` against baseline `17e3802` is empty for all frozen paths). Migration 006 and all existing data are unchanged. Production was read, not modified. Nothing committed or pushed.

**Pre-existing untracked work, not created or changed in this session:** `src/backtest/`, `src/monitoring/`, `src/operational_risk/`, `src/paper_trading/`, `src/trade_journal/`, and the L8–L10 research documents listed in the initial Git status.

## 14. Decisions requested (summary)

- **A-1** approve the schema (Sections 1.2–1.8), with D-2 kept as written.
- **A-2** approve the append-only triggers, with D-3 decided.
- **D-3 and D-5:** decide, because each changes the migration. Recommended: approve both.
- **D-1, D-4, A-5:** decide. Recommended: defer D-1 as a documented limitation, confirm D-4, decline A-5(a) and A-5(b).

**Migration 007 is not applied.** It will be applied only after explicit approval.

## 15. D-3 and D-5 implementation (approved; D-5 with safeguards)

**Section 11 status:** its D-3 and D-5 entries are superseded by this section. D-1, D-2, D-4, A-5(a) and A-5(b) remain recommendations, not yet approved, and are unchanged.

### 15.1 D-3: `paper_signals` is append-only (approved)
- Triggers, using the existing `paper_append_only_guard()` function:
  - `trg_paper_signals_no_update_delete`: BEFORE UPDATE OR DELETE, row level.
  - `trg_paper_signals_no_truncate`: BEFORE TRUNCATE, statement level.
- Note on TRUNCATE: PostgreSQL refuses `TRUNCATE paper_signals` before the trigger runs, because `paper_positions` and `paper_trade_events` reference it. The trigger is therefore a backstop, not the first line of defence. The test accepts either refusal.

### 15.2 D-5: `ABANDONED` terminal state with safeguards

Each requirement from your review, and how it is enforced:

| # | Requirement | Enforcement | Where |
|---|---|---|---|
| 1 | Only through an explicit operator-authorised action | The `ABANDONED` event must carry `operator_id`, a `reason_code` from a closed vocabulary, and `reason_text`, all non-null and non-empty. An automatic process with no operator can only be refused by the vocabulary, not by identity. | `chk_paper_trade_events_abandon_audit` (DB); the authorisation procedure itself is checkpoint C (app) |
| 2 | Audit: operator, reason, incident reference, timestamp | Operator and reason are in `paper_trade_events.details` (JSONB). Timestamp is `event_time`. Incident reference is `paper_positions.abandoned_incident_id` (FK). See 15.3. | Event row (append-only) and position row |
| 3 | `ABANDONED` event in the same transaction as the state change | Deferred constraint trigger checks at COMMIT that an `ABANDONED` event exists for the signal and that the incident is `RESOLVED` and of kind `RECONCILIATION`. If either is missing, the whole transaction is refused. | `trg_paper_positions_abandonment_consistency` → `paper_abandonment_consistency()` |
| 4 | No exit price, trade or realised P&L | The abandoned row has `closed_trade_id IS NULL`, and no price column records an exit. Event `trade_id` is NULL for every non-EXIT event. A completed trade cannot be attached to an abandoned position. | `chk_paper_positions_abandoned`, `chk_paper_positions_closed_link`, `chk_paper_trade_events_exit_trade` |
| 5 | Permanently visible | Terminal position rows (CLOSED or ABANDONED) cannot be updated or deleted, and no statement may truncate `paper_positions`. Events are append-only. Daily-report inclusion is checkpoint E. | `trg_paper_positions_terminal_no_update_delete`, `trg_paper_positions_no_truncate`, event triggers |
| 6 | Late observations must not silently convert an abandoned position | The position cannot be changed after abandonment (requirement 5 trigger). A late completed trade for the signal in migration 006 is **flagged**, not blocked: migration 006 is not modified, so the database cannot refuse that insert. | View `paper_abandoned_conflicts` (read-only) |
| 7 | Never automatic on timeout or disconnection | No timer, no SQL job and no trigger can produce an `ABANDONED` event: the event trigger requires operator fields, and the DB has no clock-driven path. The runner has no abandonment code path until checkpoint C, which must be approved separately. | Design and checkpoint C; the DB cannot prove a human acted (see 15.4) |
| 8 | Not an active position after commit | The one-active-per-symbol partial index covers only `OPEN` and `RECONCILE_REQUIRED`. | `uq_paper_positions_one_active_per_symbol` |

### 15.3 Persistence decision: no duplicate columns
I inspected the existing schemas before deciding:
- `paper_trade_events` already has a `details JSONB` column for event-specific data, and `event_time` for the timestamp.
- `paper_feed_incidents` already holds the incident (kind, type, status, `resolved_at`, `details`).

So the audit content needs no new table and no new columns beyond one foreign key:
- **Operator identity and reason:** `paper_trade_events.details` for the `ABANDONED` event. The event row is append-only, so the audit record cannot be changed later.
- **Incident reference:** one foreign key, `paper_positions.abandoned_incident_id`. It is not copied into the event, so there is a single source of truth. The position is terminal, so the link cannot change afterwards.
- **Timestamp:** `event_time` (the event) and `closed_at` (the terminal time on the position).

Trade-off: the audit fields are inside JSONB, so they are not individually typed. The CHECK constraint enforces presence, non-emptiness and the reason vocabulary, which gives most of the safety of typed columns without duplicating data.

### 15.4 Limitations
- The database cannot verify that a human authorised an abandonment. It requires a named operator and a reason in the vocabulary. Authorisation must be enforced in checkpoint C.
- A late completed trade in migration 006 is flagged, not refused. Blocking it would require modifying migration 006, which is excluded.
- Table-owner bypass (D-1) applies to all triggers and checks, as before.
- `TRUNCATE` of `paper_positions` is blocked by a statement trigger, which the owner could still bypass (D-1).

### 15.5 Exact SQL introduced (the full text is in Appendix A)
- `paper_feed_incidents` created **before** `paper_positions`, because the new foreign key depends on it.
- `paper_positions`: new state value `ABANDONED`; new column `abandoned_incident_id`; new unique, foreign key and check (`chk_paper_positions_abandoned`).
- `paper_trade_events`: new event type and state value `ABANDONED`; new checks `chk_paper_trade_events_abandoned_state` and `chk_paper_trade_events_abandon_audit`.
- Functions: `paper_append_only_guard()` (unchanged) and `paper_abandonment_consistency()` (new).
- Triggers: 9 in total. Two new for `paper_signals` (D-3); one terminal row trigger, one statement truncate trigger and one deferred constraint trigger for `paper_positions` (D-5).
- View: `paper_abandoned_conflicts`.

### 15.6 Rollback dependency order (defect corrected)
The draft rollback dropped `paper_feed_incidents` before `paper_positions`. Once `paper_positions` references it, that order fails, because `DROP TABLE` on a referenced table is refused. The corrected order: drop the view; drop `paper_positions`; then `paper_feed_incidents`; then the other tables; then the two functions. The rollback test in the disposable cluster exercises this order and passes.

## 16. Verification evidence (D-3 and D-5 implementation)

All runs against the disposable local cluster, PostgreSQL 18.7, `127.0.0.1:55432`, database `paper_test`. The cluster was started and stopped by this work. `trading_app` received no privileges.

| Check | Result | Evidence file |
|---|---|---|
| Behaviour suite (apply, triggers, transactions, D-3 and D-5, rollback, re-apply) | **60/60 pass** (was 38 before this revision) | `docs/research/evidence/L10_4_paper_007_v3_disposable_catalog_run.txt` |
| Catalog specification (tables, columns, defaults, identity, all constraints, indexes, triggers, functions, view, sequences) | **pass** (after two fixes to my own specification; see 16.2) | same file |
| Transaction consistency (failed, committed, invalid, legitimate close) | **4/4 pass** | same file |
| Catalog after rollback equals pre-007 catalog exactly | **pass** | same file |
| Catalog after re-apply equals first post-007 catalog exactly | **pass** | same file |
| Mutation tests (spec must fail when an object is removed) | **7 of 7 caught**: 3 from the earlier round, plus drop of the abandonment trigger, drop of the audit check, drop of the signals trigger, drop of the audit view | in-session; scratch harness |
| Full repository regression (`discover -s tests`) | **594 tests OK** | `docs/research/evidence/L10_4_paper_007_v3_full_regression_run.txt` |
| Production `trading_desk`, read-only | 12 tables; only `paper_shadow_trades` is a `paper_*` table; no guard or consistency function | in-session |
| Frozen L4–L7 paths and L10.2/L10.3 paths vs baseline | `git diff` empty for all of them | in-session |
| Migration 006 | not edited in this session; applied and unchanged | in-session |

### 16.1 Defects found and corrected in this revision
1. **Rollback dependency order** (Section 15.6): found by reasoning about the new foreign key, corrected, and covered by the rollback test.
2. **Null-passing CHECK:** a `CHECK` whose sub-expressions evaluate to NULL passes silently. The abandonment audit check uses `COALESCE`, and a test with `"operator_id": null` confirms it is refused.
3. **Specification errors (mine, not the schema):** a deferred constraint trigger appears in `pg_constraint` with type `t`, which the specification had not listed; and the view's join order was written in reverse. Both were corrected, and the failing checks were not the migration's fault.
4. **TRUNCATE of `paper_signals`** is refused by a foreign key before the trigger runs. The test accepts either refusal, and the trigger is kept as a backstop (15.1).

### 16.2 What the evidence does not show
- Owner-level bypass of triggers and checks (D-1) is not tested, because the admin role in the disposable cluster is the owner.
- The runner, the abandonment procedure, and the operator-authorisation workflow are not written. They are checkpoint C.
- Migration 007 has not been applied to `trading_desk`, and no production write was made.

## 17. Changed-file inventory (this revision)

| Status | Path | Change |
|---|---|---|
| Modified (draft, unapplied) | `migrations/007_paper_persistent_workflow.sql` | D-3 triggers; D-5 state, column, constraints, audit check, consistency function and trigger; view; table order |
| Modified (draft, unapplied) | `migrations/007_paper_persistent_workflow_rollback.sql` | Dependency order; view drop; consistency function drop |
| Modified | `scripts/paper_007/catalog_check.py` | Specification for D-3 and D-5, view and function checks |
| Modified | `scripts/paper_007/verify_behaviour.py` | 22 new D-3 and D-5 checks (38 → 60) |
| New | `docs/research/evidence/L10_4_paper_007_v3_disposable_catalog_run.txt` | Saved verifier output |
| New | `docs/research/evidence/L10_4_paper_007_v3_full_regression_run.txt` | Saved regression output |
| Modified | `docs/research/L10_4_PERSISTENT_WORKFLOW_ARCHITECTURE.md` | This document |

No `src/` or `tests/` file was changed. No frozen path changed. Nothing committed or pushed. Migration 007 is not applied.

## 18. Decisions requested

- **A-1:** **APPROVED by the project owner** for the schema as revised (Sections 1, 15 and 16). Approval recorded; migration 007 not applied.
- **A-2:** approve the append-only triggers, as revised.

**Migration 007 remains unapplied.** It will be applied to `trading_desk` only after A-1 and A-2 are approved explicitly.

## 19. A-2 final verification: append-only triggers (evidence for approval)

**Status (historical):** the findings in 19.4 (F1 to F3) were fixed in migration 007 draft v4. See Section 20 for the current status and evidence.

### 19.1 Trigger inventory (all in migration 007)

Functions: `paper_append_only_guard()` (raises `paper_append_only: % on % is not permitted`); `paper_abandonment_consistency()` (deferred check of the ABANDONED transition).

| # | Trigger | Table | Operation | Timing / level | Purpose | Blocks legitimate transitions? |
|---|---|---|---|---|---|---|
| 1 | `trg_paper_signal_decisions_no_update_delete` | `paper_signal_decisions` | UPDATE, DELETE | BEFORE, ROW | Decisions are history | No (no position effect) |
| 2 | `trg_paper_signal_decisions_no_truncate` | `paper_signal_decisions` | TRUNCATE | BEFORE, STATEMENT | Same | No |
| 3 | `trg_paper_trade_events_no_update_delete` | `paper_trade_events` | UPDATE, DELETE | BEFORE, ROW | Lifecycle events are append-only | No |
| 4 | `trg_paper_trade_events_no_truncate` | `paper_trade_events` | TRUNCATE | BEFORE, STATEMENT | Same | No |
| 5 | `trg_paper_signals_no_update_delete` | `paper_signals` | UPDATE, DELETE | BEFORE, ROW | D-3: signals are append-only | No |
| 6 | `trg_paper_signals_no_truncate` | `paper_signals` | TRUNCATE | BEFORE, STATEMENT | D-3 backstop (a foreign key refuses first) | No |
| 7 | `trg_paper_positions_terminal_no_update_delete` | `paper_positions` | UPDATE, DELETE, **only when OLD.state is CLOSED or ABANDONED** | BEFORE, ROW | Terminal positions are permanent | No: it blocks only moves out of a terminal state |
| 8 | `trg_paper_positions_no_truncate` | `paper_positions` | TRUNCATE | BEFORE, STATEMENT | Positions cannot be wiped | No |
| 9 | `trg_paper_positions_abandonment_consistency` | `paper_positions` | INSERT, UPDATE | AFTER, ROW, **DEFERRABLE INITIALLY DEFERRED** constraint trigger | An ABANDONED position needs its ABANDONED event and a resolved RECONCILIATION incident, checked at COMMIT | No: it fires only for ABANDONED |

View: `paper_abandoned_conflicts` (read-only; flags late 006 trades for abandoned signals).

Trigger SQL, exactly as in the migration:

```sql
CREATE TRIGGER trg_paper_signals_no_update_delete BEFORE UPDATE OR DELETE ON paper_signals FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();
CREATE TRIGGER trg_paper_signals_no_truncate BEFORE TRUNCATE ON paper_signals FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();
CREATE TRIGGER trg_paper_signal_decisions_no_update_delete BEFORE UPDATE OR DELETE ON paper_signal_decisions FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();
CREATE TRIGGER trg_paper_signal_decisions_no_truncate BEFORE TRUNCATE ON paper_signal_decisions FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();
CREATE TRIGGER trg_paper_trade_events_no_update_delete BEFORE UPDATE OR DELETE ON paper_trade_events FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();
CREATE TRIGGER trg_paper_trade_events_no_truncate BEFORE TRUNCATE ON paper_trade_events FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();
CREATE TRIGGER trg_paper_positions_terminal_no_update_delete BEFORE UPDATE OR DELETE ON paper_positions FOR EACH ROW WHEN (OLD.state IN ('CLOSED', 'ABANDONED')) EXECUTE FUNCTION paper_append_only_guard();
CREATE TRIGGER trg_paper_positions_no_truncate BEFORE TRUNCATE ON paper_positions FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();
CREATE CONSTRAINT TRIGGER trg_paper_positions_abandonment_consistency AFTER INSERT OR UPDATE OF state ON paper_positions DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION paper_abandonment_consistency();
```

### 19.2 Position lifecycle compatibility

| Transition | Result | Evidence |
|---|---|---|
| OPEN → RECONCILE_REQUIRED | **Permitted** | PASS (valid transitions) |
| RECONCILE_REQUIRED → OPEN (reconciliation succeeded) | **Permitted** | PASS |
| OPEN → CLOSED (trade + EXIT event) | **Permitted** | PASS |
| RECONCILE_REQUIRED → CLOSED | **Permitted** | PASS |
| RECONCILE_REQUIRED → ABANDONED (operator, reason, incident, event) | **Permitted** | PASS |
| OPEN → ABANDONED | Refused when the event or resolved incident is missing (COMMIT). **Not tested with all conditions met**, so it is not confirmed as permitted | PASS (refusal cases) |

Terminal states are immutable. Refused, each with a PASS:
- CLOSED → OPEN, CLOSED → RECONCILE_REQUIRED, CLOSED → ABANDONED
- ABANDONED → OPEN, ABANDONED → CLOSED
- DELETE of a CLOSED position and of an ABANDONED position
- A late observation update on an ABANDONED position

Invalid transitions that are refused: OPEN → CLOSED without a completed trade (CHECK `chk_paper_positions_closed_link`); a second active position for the same symbol (`uq_paper_positions_one_active_per_symbol`).

### 19.3 Event integrity

| Property | Result |
|---|---|
| Lifecycle events append-only (UPDATE, DELETE, TRUNCATE) | PASS (paper_trade_events) |
| Decisions append-only (UPDATE, DELETE, TRUNCATE) | PASS (paper_signal_decisions) |
| Signals append-only (UPDATE, DELETE, TRUNCATE) | PASS (paper_signals, D-3) |
| Position-state change and event in one transaction | Verified for ABANDONED only (see 19.4, F1 and F2) |
| Deferred constraint trigger validates at COMMIT | PASS: abandonment without event is refused at COMMIT; the position stays OPEN afterwards |
| Invalid or incomplete transition rolls back the whole transaction | PASS: the failed abandonment left no partial state |
| ABANDONED event requires operator identity | PASS: missing operator refused; JSON null refused |
| ABANDONED event requires reason code (closed vocabulary) and reason text | PASS: automatic reason code refused; missing reason text refused |
| ABANDONED requires incident reference | PASS: NULL `abandoned_incident_id` refused (`chk_paper_positions_abandoned`) |
| ABANDONED requires the incident resolved at COMMIT | PASS: unresolved incident refused at COMMIT |
| Late observation cannot change an abandoned position | PASS (update refused) |
| Late completed trade cannot convert an abandoned position | PASS (position stays ABANDONED; view flags the trade) |

**Note on "incident reference in the event":** the incident reference is stored on the position (`abandoned_incident_id`), not in the event's details. This is intentional (A-1 requires one source of truth). The event is linked by the same transaction.

### 19.4 Findings (design gaps found by this verification)

These are real gaps. The verifier reports them as **FINDING**, not PASS. Each was confirmed by a probe that was rolled back.

- **F1. OPEN → RECONCILE_REQUIRED is accepted at COMMIT with no lifecycle event.** The deferred consistency trigger checks only ABANDONED. Any non-abandonment state change can therefore be committed without its audit event. This contradicts requirement 3 of the A-2 review ("position-state changes and corresponding events occur in the same transaction").
- **F2. OPEN → CLOSED is accepted at COMMIT with no EXIT event.** Same cause as F1. A trade is linked, but no EXIT event is required.
- **F3. An ABANDONED event with no matching position change is accepted.** The consistency trigger is on `paper_positions` only, so an orphan ABANDONED event passes COMMIT. This is an audit-trail gap, not a state change.

**Recommended fix (not implemented; needs your decision):** extend the deferred trigger so that, at COMMIT, every position-state change has a matching event with the same `state_after`, and every ABANDONED or EXIT event has a matching position change. It would be a further change to migration 007 only (006 is untouched). It would then need re-running all of the checks in this section.

### 19.5 Rollback review

Rollback (complete SQL in Appendix B) drop statements, in execution order:

```sql
DROP TABLE does not fire row or -- statement triggers, so none of the append-only or terminal guards block this rollback. -- Migration 006 (paper_shadow_trades) and all L1-L10.2 objects are not touched. -- -- Dependency order: paper_positions references paper_feed_incidents, so positions are -- dropped BEFORE incidents. The view depends on paper_positions and paper_shadow_trades, -- so it is dropped first. -- -- Safety: refuses to run while any paper position is still active (OPEN or -- RECONCILE_REQUIRED). ABANDONED and CLOSED rows are not active and do not block rollback, -- but rollback deletes them. Take a logical dump first if the history must be kept. BEGIN;
DROP VIEW IF EXISTS paper_abandoned_conflicts;
DROP TABLE IF EXISTS paper_daily_reports;
DROP TABLE IF EXISTS paper_runner_state;
DROP TABLE IF EXISTS paper_trade_events;
DROP TABLE IF EXISTS paper_positions;
DROP TABLE IF EXISTS paper_feed_incidents;
DROP TABLE IF EXISTS paper_signal_decisions;
DROP TABLE IF EXISTS paper_signals;
DROP FUNCTION IF EXISTS paper_abandonment_consistency();
DROP FUNCTION IF EXISTS paper_append_only_guard();
```

- **Foreign-key dependencies respected:** `paper_positions` (which references incidents and trades) is dropped before `paper_feed_incidents`. Verified by the rollback run.
- **Triggers before functions:** triggers belong to their tables, so they are removed with the tables, before the two functions are dropped at the end.
- **Functions removed safely:** `DROP FUNCTION` names exact signatures with no CASCADE. It fails rather than removing unrelated objects.
- **No CASCADE anywhere:** confirmed by a text search of the rollback file (no match).
- **Migration 006 untouched:** the pre-007 catalog snapshot (including every 006 table, column, constraint, index and trigger) equals the post-rollback catalog exactly.
- **Rollback and re-application:** after rollback the catalog equals the pre-007 catalog; after re-application it equals the first post-007 catalog. Both PASS.

### 19.6 Test evidence (commands actually run)

| Command | Result | Evidence file |
|---|---|---|
| `.\.venv\Scripts\python.exe -B scripts/paper_007/catalog_check.py` (rebuilds the disposable DB: 006, 007, behaviour suite, transactions, rollback, re-apply, complete catalog comparison) | Behaviour 60/60; catalog and transaction checks 13/13 | `docs/research/evidence/L10_4_paper_007_a2_baseline_catalog_run.txt` |
| `.\.venv\Scripts\python.exe -B scripts/paper_007/verify_a2_triggers.py` (dedicated A-2 trigger tests) | **39/39 checks pass; 3 FINDINGS (19.4)** | `docs/research/evidence/L10_4_paper_007_a2_trigger_run.txt` |
| `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` | **594 tests OK** | `docs/research/evidence/L10_4_paper_007_a2_full_regression_run.txt` |
| `scratch prod_check.py` (read-only, `trading_desk`) | 12 tables; only `paper_shadow_trades` is a `paper_*` table; no guard or consistency function | in-session |

Mutation testing (earlier in this session): removing any tracked object (including the abandonment trigger, the audit check and the audit view) makes the specification fail.

### 19.7 Remaining limitations

1. **F1–F3 above** (unless fixed before approval).
2. **Owner bypass (D-1):** the table owner `trading_app` can disable triggers or drop constraints. Not tested, because the admin role in the disposable cluster is the owner.
3. **TRUNCATE on `paper_signals`** is refused by a foreign key before the trigger, so the trigger is a backstop.
4. **OPEN → ABANDONED** is not forced through RECONCILE_REQUIRED by the database. Whether it should be is a design question.
5. **Late 006 trades are flagged, not blocked**, because migration 006 cannot be modified.
6. **The database cannot prove a human authorised an abandonment.** It requires a named operator and a reason, and the procedure that enforces authorisation is checkpoint C.
7. **Untested:** the `CHECK` on `state` values beyond the transitions above, and the `chk_paper_positions_levels` constraint, were covered only by the earlier catalog run.

### 19.8 Safeguards

- Migration 006: applied; not modified; its file is unchanged in this session.
- Migration 007: **not applied** to `trading_desk`; the production database has no 007 objects.
- Frozen L4–L7 paths: `git diff` against `17e3802` is empty.
- L10.2 and L10.3 tracked paths: no diff.
- Nothing was committed or pushed. Existing uncommitted work was not reset, cleaned, stashed or deleted. The only tracked change is the pre-existing `config/nse_calendar.json`.
- The disposable PostgreSQL cluster was stopped after verification.

### 19.9 Recommendation

**Do not approve A-2 yet.** The triggers that were specified are verified and behave correctly. However, requirement 3 (position-state changes and their events occur in the same transaction) is not met for F1 and F2, and F3 leaves an orphan audit event possible. Recommended: fix F1–F3 in migration 007 and re-run the full verification (Section 19.6). After that, approve A-2, and then A-1 and A-2 together gate migration 007 application.

Rollback SQL remains as in Appendix B.

## 20. A-2 remediation: fixes F1, F2 and F3 (current status)

**Status:** F1, F2 and F3 are fixed in migration 007 (draft v4) and its rollback. All verification passed in the disposable cluster (Section 20.6). **A-2 APPROVED by the project owner**, with decisions D-6 (OPEN -> CLOSED permitted directly), RECOVERED reserved, and the table-owner limitation accepted for the paper phase (Section 20.5). Approval covers the trigger design only. Migration 007 is NOT applied to `trading_desk`; applying it needs its own approval. Migration 006 is not modified.

### 20.1 The lifecycle (decided and enforced)

| From | To | Event required in the same transaction | Status |
|---|---|---|---|
| (insert) | OPEN | `ENTRY` (state OPEN) | Permitted |
| OPEN | RECONCILE_REQUIRED | `RECONCILE_REQUIRED` | Permitted (F1) |
| RECONCILE_REQUIRED | OPEN | `RECONCILED` (state OPEN): reconciliation succeeded | Permitted |
| OPEN | CLOSED | `EXIT` with the completed trade | **Permitted (decision D-6, Section 20.7)** |
| RECONCILE_REQUIRED | CLOSED | `EXIT` with the completed trade (F3) | Permitted |
| RECONCILE_REQUIRED | ABANDONED | `ABANDONED` with operator, reason and incident | Permitted (operator-authorised only) |
| OPEN | ABANDONED | — | **Refused.** Needs a documented operational requirement and separate approval |
| CLOSED, ABANDONED | anything | — | **Refused.** Terminal and immutable |

An update that does not change state (for example `last_observation_time`) needs no event.

### 20.2 What changed in migration 007 (draft v4)

- **New function `paper_position_transition_check()`** (deferred, per row of `paper_positions`, after insert or update). It refuses any change outside the table above, and it requires the matching event with the new state, written in the same transaction (F1, F2, F3). Message examples: `illegal position transition OPEN -> ABANDONED`; `lacks its EXIT event in the same transaction`.
- **New function `paper_event_transition_check()`** (deferred, per row of `paper_trade_events`, after insert). It requires that the event's position was changed in the same transaction (this refuses orphan events, F7). It also requires that the event leads to the position's state at COMMIT, either directly or through a later event in the same transaction. This is what allows OPEN -> RECONCILE_REQUIRED -> CLOSED in one transaction.
- **New CHECK `chk_paper_trade_events_type_state`.** It fixes each event type to one state: ENTRY and RECONCILED to OPEN; RECONCILE_REQUIRED to RECONCILE_REQUIRED; EXIT to CLOSED; ABANDONED to ABANDONED. RECOVERED matches none of these, so it is refused.
- **`paper_abandonment_consistency()` (existing) now matches the ABANDONED event by transaction** as well (the event must have been written by this transaction, not an earlier one).
- Triggers added: `trg_paper_positions_transition_events` (AFTER INSERT OR UPDATE, deferred) and `trg_paper_trade_events_transition_consistency` (AFTER INSERT, deferred). Both are `CREATE CONSTRAINT TRIGGER ... DEFERRABLE INITIALLY DEFERRED`, so they run at COMMIT.
- Append-only protections are unchanged, and no existing trigger was altered.

**How "same transaction" is checked.** Each row carries the transaction id that wrote it (`xmin`). The checks compare that id with `pg_current_xact_id()`. A row written by an earlier, committed transaction therefore cannot satisfy a check.

**Limitation of that mechanism:** rows written inside a `SAVEPOINT` carry a sub-transaction id and are not recognised. The runner must not wrap lifecycle writes in savepoints. This failure is safe: the transaction is refused and rolled back, so no state is lost or invented.

### 20.3 Multi-step transactions (not broken by the checks)

- OPEN -> RECONCILE_REQUIRED -> OPEN -> RECONCILE_REQUIRED in one transaction: accepted (test "multi-event accept").
- OPEN -> RECONCILE_REQUIRED -> CLOSED in one transaction, with the RECONCILE_REQUIRED and EXIT events: accepted (test "multi-step accept").
- Each state change is checked against its own event. Each event is checked against a position change and against the final state (through a later event if needed). Both checks run at COMMIT.

### 20.4 Rollback and the other requirements

- Rollback (Appendix B) drops the two new functions after the tables. Triggers are removed with their tables, so no guard fires during the rollback. The behaviour suite confirms that both functions are removed and that re-running the rollback is a no-op.
- Catalog comparison: after rollback, the catalog equals the pre-007 catalog exactly; after re-application, it equals the first post-007 catalog exactly (checked by `catalog_check.py`).
- Migration 006 is unmodified (hash `78f792bf055a9795...`, unchanged from the previous verification).

### 20.5 Table-owner limitation (requested explanation)

**The practical limitation.** The database objects are owned by `trading_app`, which is also the role the application connects as. A table owner can always `ALTER TABLE`, `DROP CONSTRAINT`, `DROP TRIGGER` or `DISABLE TRIGGER`. So any code running as `trading_app`, whether a bug, a bad migration or a compromised process, can rewrite the history these rules protect, and the database will not record that it happened. The rules guard against accidental and application-level corruption. They do not guard against the owner role itself.

**What this verification did and did not test.** The disposable cluster's admin role is also the owner, so bypass was not tested and no claim is made that it is blocked. The verification here shows the rules work for the application's own DML.

**Mitigations available (none implemented; each needs your approval):**
1. **Separate the owner from the runtime role.** Migration 007 would create the objects owned by a non-login owner role (for example `paper_owner`), and `trading_app` would receive only the `SELECT`, `INSERT`, `UPDATE` and `DELETE` grants it needs. The table-level trigger rules still apply to `trading_app`. The owner role would be used only for migrations. This is the strongest option, and it is a privilege change in production, so it needs separate approval.
2. **Revoke `TRUNCATE`, `REFERENCES`, `TRIGGER`** from `trading_app` on these tables. This blocks some bypasses without changing ownership.
3. **Detect rather than prevent.** Log DDL with an event trigger, and reconcile the event log against positions at the end of each session. Tampering becomes visible, though it is not blocked.

**Recommendation.** Accept this limitation for the paper-trading phase, which uses index points and no live orders. Decide option 1 before any live use, as a separate change.

### 20.6 Verification evidence (commands actually run, disposable cluster only)

| Command | Result | Evidence file |
|---|---|---|
| `.\.venv\Scripts\python.exe -B scripts/paper_007/catalog_check.py` (rebuilds the disposable database: 006, 007, behaviour suite, transactions, rollback, re-application, full catalog comparison) | Behaviour **81/81**; catalog and transaction **13/13** | `docs/research/evidence/L10_4_paper_007_a2r_catalog_run.txt` |
| `.\.venv\Scripts\python.exe -B scripts/paper_007/verify_a2_triggers.py` (run on the freshly rebuilt database) | **74/74 pass** | `docs/research/evidence/L10_4_paper_007_a2r_trigger_run.txt` |
| `.\.venv\Scripts\python.exe -B scripts/paper_007/mutation_a2.py` (rebuild, remove one rule, require the specification AND the A-2 suite to fail) | **3 of 3 caught** (see 20.6.1) | `docs/research/evidence/L10_4_paper_007_a2r_mutation_run.txt` |
| `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` | **594 tests OK** | `docs/research/evidence/L10_4_paper_007_a2r_full_regression_run.txt` |
| `scratch prod_check.py` (read-only, `trading_desk`) | 12 tables; only `paper_shadow_trades` is a `paper_*` table; no guard or consistency function | in-session |
| `git diff --stat 17e3802 -- <frozen L4-L7 paths>` | empty | in-session |
| `git diff --stat -- src/operational_risk src/monitoring` (L10.2 and L10.3) | empty | in-session |
| `git status --short` (tracked) | only `config/nse_calendar.json`, which was already modified before this work | in-session |

**20.6.1 Mutation results**
- M1, drop `trg_paper_positions_transition_events`: specification fails; A-2 suite fails 11 checks (for example F1 and F2 refusals are committed).
- M2, drop `trg_paper_trade_events_transition_consistency`: specification fails; A-2 suite fails the orphan ABANDONED event check (F7).
- M3, drop `chk_paper_trade_events_type_state`: specification fails; A-2 suite fails 2 checks. RECOVERED and a mismatched ENTRY are still refused, by the event trigger. The CHECK is therefore defence in depth.

**Process note.** The A-2 suite is not re-runnable on a database it has already used (its signals are unique). Each run therefore starts from a fresh rebuild. The earlier failing run was caused by this, not by the rules.

**Test-harness changes.** Every lifecycle write in the test scripts now sits in one transaction with its event, as the rules require. Earlier versions of the scripts wrote them separately, which the rules now correctly refuse. The expected outcomes of the scenarios were not weakened.

### 20.7 Decisions for your A-2 approval

1. **D-6: OPEN -> CLOSED is permitted directly**, with its EXIT event. Your brief listed only the path through RECONCILE_REQUIRED. I kept the direct path because the normal stop or target exit of an open position should not require reconciliation. If you want every close to pass through RECONCILE_REQUIRED, say so and I will remove the direct path.
2. **OPEN -> ABANDONED is refused**, as you asked.
3. **RECOVERED cannot be recorded** until a transition for it is defined. It stays in the event-type list, so the schema from A-1 is unchanged.
4. **Table-owner limitation (20.5)** is accepted for the paper phase, with the ownership split recorded as a required change before any live use.

### 20.8 Remaining limitations

1. Savepoints inside a lifecycle transaction are refused, not supported (20.2).
2. Owner bypass (20.5). Not tested, and not blocked.
3. An event is matched to a transition by type and state, not by order. Two events of the same type in one transaction cannot be told apart by the database.
4. The transaction-id comparison uses the low 32 bits of the transaction id. The risk of a false match is theoretical; PostgreSQL freezes old rows, and this was not tested.
5. Authorisation of an abandonment is still procedural: the database requires a named operator and a reason in the vocabulary, but cannot prove that a human acted. The procedure is checkpoint C.
6. Migration 007 has not been applied to `trading_desk`. Application would need its own approval.

### 20.9 Recommendation

**Approve A-2 with decisions D-6, RECOVERED reserved, and the table-owner limitation accepted for the paper phase.** After approval, A-1 and A-2 together would allow migration 007 to be applied as a separate step, which still needs its own approval.

## Appendix A — `migrations/007_paper_persistent_workflow.sql` (complete, as reviewed)

```sql
-- Version 7: L10.4 persistent paper-trading workflow
-- STATUS: DRAFT v4 - D-3, D-5 and A-2 remediation (F1, F2, F3) IMPLEMENTED.
--         A-2 approval NOT YET GIVEN. A-1 approved. NOT APPLIED TO trading_desk.
--         Verified ONLY in a disposable local cluster (see docs/research/L10_4_PERSISTENT_WORKFLOW_ARCHITECTURE.md).
--
-- Purpose: persist paper signals, their decisions, open and reconciling paper
-- positions, append-only lifecycle events, runner restart state, feed/reconciliation
-- incidents, operator-authorised abandonment, and persisted daily reports.
-- Completed trades remain in paper_shadow_trades (migration 006) and are referenced, never copied.
--
-- Properties:
--   * Additive: creates new tables, one view, two functions and triggers. Alters nothing existing.
--   * Transactional: one BEGIN/COMMIT. Any failure leaves the database unchanged.
--   * Fail-fast: no IF NOT EXISTS. If any object already exists, or 006 is missing,
--     the migration raises and changes nothing.
--   * Index points only. No rupee column exists in any table created here.
--   * Canonical identity: symbol is constrained to 'NIFTY' and references instruments(symbol).
--   * Abandonment (D-5) is terminal, operator-authorised, audited in paper_trade_events.details,
--     and enforced at commit by a deferred constraint trigger.

BEGIN;

-- Preconditions. Run before any DDL; any RAISE aborts the whole transaction.
DO $precheck$
BEGIN
    IF to_regclass('public.paper_shadow_trades') IS NULL THEN
        RAISE EXCEPTION 'migration 007 requires migration 006 (paper_shadow_trades); not applied';
    END IF;
    IF to_regclass('public.instruments') IS NULL THEN
        RAISE EXCEPTION 'migration 007 requires table instruments; not applied';
    END IF;
    IF to_regclass('public.paper_signals') IS NOT NULL
       OR to_regclass('public.paper_signal_decisions') IS NOT NULL
       OR to_regclass('public.paper_positions') IS NOT NULL
       OR to_regclass('public.paper_trade_events') IS NOT NULL
       OR to_regclass('public.paper_runner_state') IS NOT NULL
       OR to_regclass('public.paper_feed_incidents') IS NOT NULL
       OR to_regclass('public.paper_daily_reports') IS NOT NULL
       OR to_regclass('public.paper_abandoned_conflicts') IS NOT NULL THEN
        RAISE EXCEPTION 'migration 007 objects already exist; refusing to apply over them';
    END IF;
    IF to_regprocedure('public.paper_append_only_guard()') IS NOT NULL
       OR to_regprocedure('public.paper_abandonment_consistency()') IS NOT NULL
       OR to_regprocedure('public.paper_position_transition_check()') IS NOT NULL
       OR to_regprocedure('public.paper_event_transition_check()') IS NOT NULL THEN
        RAISE EXCEPTION 'migration 007 functions already exist; refusing to apply over them';
    END IF;
END
$precheck$;

-- 1. paper_signals: immutable definition of each signal (D-3: append-only, see triggers).
--    signal_key is the same value later stored as signal_id in paper_shadow_trades.
CREATE TABLE paper_signals (
    signal_key              VARCHAR(128)  NOT NULL,
    symbol                  VARCHAR(30)   NOT NULL,
    session_date            DATE          NOT NULL,
    direction               VARCHAR(5)    NOT NULL,
    signal_time             TIMESTAMPTZ   NOT NULL,
    registered_at           TIMESTAMPTZ   NOT NULL,
    stop_distance_points    NUMERIC(18,4) NOT NULL,
    target_distance_points  NUMERIC(18,4) NOT NULL,
    content_hash            CHAR(64)      NOT NULL,
    source                  VARCHAR(64)   NOT NULL,
    created_at              TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_signals PRIMARY KEY (signal_key),
    CONSTRAINT fk_paper_signals_symbol FOREIGN KEY (symbol) REFERENCES instruments (symbol),
    CONSTRAINT uq_paper_signals_session_content UNIQUE (session_date, content_hash),
    CONSTRAINT chk_paper_signals_symbol CHECK (symbol = 'NIFTY'),
    CONSTRAINT chk_paper_signals_direction CHECK (direction IN ('LONG', 'SHORT')),
    CONSTRAINT chk_paper_signals_distances CHECK (stop_distance_points > 0 AND target_distance_points > 0),
    CONSTRAINT chk_paper_signals_registered CHECK (registered_at >= signal_time)
);

-- 2. paper_signal_decisions: exactly one final decision per signal. Append-only.
CREATE TABLE paper_signal_decisions (
    decision_id       BIGINT       GENERATED ALWAYS AS IDENTITY,
    signal_key        VARCHAR(128) NOT NULL,
    observation_time  TIMESTAMPTZ  NOT NULL,
    decision          VARCHAR(12)  NOT NULL,
    reason_code       VARCHAR(64)  NOT NULL,
    feed_state        VARCHAR(40)  NOT NULL,
    details           JSONB,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_signal_decisions PRIMARY KEY (decision_id),
    CONSTRAINT uq_paper_signal_decisions_signal UNIQUE (signal_key),
    CONSTRAINT fk_paper_signal_decisions_signal FOREIGN KEY (signal_key) REFERENCES paper_signals (signal_key),
    CONSTRAINT chk_paper_signal_decisions_decision CHECK (decision IN ('ACCEPTED', 'REJECTED'))
);

-- 3. paper_feed_incidents: feed-health and reconciliation incidents. Mutable open/resolved record.
--    Created before paper_positions because paper_positions references it (D-5).
CREATE TABLE paper_feed_incidents (
    incident_id    BIGINT       GENERATED ALWAYS AS IDENTITY,
    incident_key   VARCHAR(192) NOT NULL,
    session_date   DATE         NOT NULL,
    incident_kind  VARCHAR(24)  NOT NULL,
    incident_type  VARCHAR(48)  NOT NULL,
    started_at     TIMESTAMPTZ  NOT NULL,
    resolved_at    TIMESTAMPTZ,
    status         VARCHAR(12)  NOT NULL DEFAULT 'OPEN',
    details        JSONB,
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_feed_incidents PRIMARY KEY (incident_id),
    CONSTRAINT uq_paper_feed_incidents_key UNIQUE (incident_key),
    CONSTRAINT chk_paper_feed_incidents_kind CHECK (incident_kind IN ('FEED_HEALTH', 'RECONCILIATION', 'DATA_QUALITY')),
    CONSTRAINT chk_paper_feed_incidents_status CHECK (status IN ('OPEN', 'RESOLVED')),
    CONSTRAINT chk_paper_feed_incidents_resolution CHECK ((status = 'RESOLVED') = (resolved_at IS NOT NULL)),
    CONSTRAINT chk_paper_feed_incidents_order CHECK (resolved_at IS NULL OR resolved_at >= started_at)
);

-- At most one open incident of a given kind and type per session (duplicate prevention after reconnect).
CREATE UNIQUE INDEX uq_paper_feed_incidents_one_open
    ON paper_feed_incidents (session_date, incident_kind, incident_type)
    WHERE status = 'OPEN';

-- 4. paper_positions: state of each position. Active states are OPEN and RECONCILE_REQUIRED.
--    Terminal states are CLOSED (linked to a completed trade in paper_shadow_trades) and
--    ABANDONED (operator-authorised, linked to the incident that was resolved; no trade, no price).
--    Terminal rows are immutable (trigger below). Exit price and P&L live only in paper_shadow_trades.
CREATE TABLE paper_positions (
    position_id           BIGINT        GENERATED ALWAYS AS IDENTITY,
    signal_key            VARCHAR(128)  NOT NULL,
    symbol                VARCHAR(30)   NOT NULL,
    session_date          DATE          NOT NULL,
    direction             VARCHAR(5)    NOT NULL,
    state                 VARCHAR(24)   NOT NULL,
    entry_time            TIMESTAMPTZ   NOT NULL,
    entry_price           NUMERIC(18,4) NOT NULL,
    stop_price            NUMERIC(18,4) NOT NULL,
    target_price          NUMERIC(18,4) NOT NULL,
    last_observation_time TIMESTAMPTZ   NOT NULL,
    closed_trade_id       BIGINT,
    closed_at             TIMESTAMPTZ,            -- terminal time: CLOSED or ABANDONED
    abandoned_incident_id BIGINT,
    created_at            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_positions PRIMARY KEY (position_id),
    CONSTRAINT uq_paper_positions_signal UNIQUE (signal_key),
    CONSTRAINT uq_paper_positions_closed_trade UNIQUE (closed_trade_id),
    CONSTRAINT uq_paper_positions_abandoned_incident UNIQUE (abandoned_incident_id),
    CONSTRAINT fk_paper_positions_signal FOREIGN KEY (signal_key) REFERENCES paper_signals (signal_key),
    CONSTRAINT fk_paper_positions_symbol FOREIGN KEY (symbol) REFERENCES instruments (symbol),
    CONSTRAINT fk_paper_positions_closed_trade FOREIGN KEY (closed_trade_id) REFERENCES paper_shadow_trades (trade_id),
    CONSTRAINT fk_paper_positions_abandoned_incident FOREIGN KEY (abandoned_incident_id) REFERENCES paper_feed_incidents (incident_id),
    CONSTRAINT chk_paper_positions_symbol CHECK (symbol = 'NIFTY'),
    CONSTRAINT chk_paper_positions_direction CHECK (direction IN ('LONG', 'SHORT')),
    CONSTRAINT chk_paper_positions_state CHECK (state IN ('OPEN', 'RECONCILE_REQUIRED', 'CLOSED', 'ABANDONED')),
    -- A position is CLOSED exactly when it is linked to a completed trade.
    CONSTRAINT chk_paper_positions_closed_link CHECK (
        (state = 'CLOSED') = (closed_trade_id IS NOT NULL AND closed_at IS NOT NULL)
    ),
    -- A position is ABANDONED exactly when it carries an incident reference and a terminal time,
    -- and has no completed trade. No price or P&L can be attached to an abandoned position.
    CONSTRAINT chk_paper_positions_abandoned CHECK (
        (state = 'ABANDONED') = (abandoned_incident_id IS NOT NULL AND closed_at IS NOT NULL AND closed_trade_id IS NULL)
    ),
    -- Stop and target must sit on the correct sides of the fill for the direction.
    CONSTRAINT chk_paper_positions_levels CHECK (
        (direction = 'LONG'  AND stop_price < entry_price AND target_price > entry_price)
        OR
        (direction = 'SHORT' AND stop_price > entry_price AND target_price < entry_price)
    )
);

-- At most one ACTIVE (OPEN or RECONCILE_REQUIRED) position per symbol. ABANDONED and CLOSED rows
-- are excluded, so an authorised abandonment frees the symbol as soon as it commits.
CREATE UNIQUE INDEX uq_paper_positions_one_active_per_symbol
    ON paper_positions (symbol)
    WHERE state IN ('OPEN', 'RECONCILE_REQUIRED');

CREATE INDEX idx_paper_positions_session_state
    ON paper_positions (session_date, state);

-- 5. paper_trade_events: append-only lifecycle history. Carries transitions, not prices.
--    The ABANDONED event is the authoritative audit record of the operator's decision:
--    operator_id, reason_code and reason_text are stored in details (no duplicate columns).
--    The incident reference lives once, as paper_positions.abandoned_incident_id.
CREATE TABLE paper_trade_events (
    event_id     BIGINT       GENERATED ALWAYS AS IDENTITY,
    event_key    VARCHAR(192) NOT NULL,
    signal_key   VARCHAR(128) NOT NULL,
    event_type   VARCHAR(40)  NOT NULL,
    event_time   TIMESTAMPTZ  NOT NULL,
    state_after  VARCHAR(24)  NOT NULL,
    trade_id     BIGINT,
    details      JSONB,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_trade_events PRIMARY KEY (event_id),
    CONSTRAINT uq_paper_trade_events_key UNIQUE (event_key),
    CONSTRAINT fk_paper_trade_events_signal FOREIGN KEY (signal_key) REFERENCES paper_signals (signal_key),
    CONSTRAINT fk_paper_trade_events_trade FOREIGN KEY (trade_id) REFERENCES paper_shadow_trades (trade_id),
    CONSTRAINT chk_paper_trade_events_type CHECK (event_type IN (
        'ENTRY', 'EXIT', 'RECONCILE_REQUIRED', 'RECONCILED', 'RECOVERED', 'ABANDONED'
    )),
    CONSTRAINT chk_paper_trade_events_state CHECK (state_after IN ('OPEN', 'RECONCILE_REQUIRED', 'CLOSED', 'ABANDONED')),
    -- EXIT events, and only EXIT events, reference the completed trade.
    CONSTRAINT chk_paper_trade_events_exit_trade CHECK (
        (event_type = 'EXIT') = (trade_id IS NOT NULL)
    ),
    -- ABANDONED is the only event that sets state ABANDONED, and vice versa.
    CONSTRAINT chk_paper_trade_events_abandoned_state CHECK (
        (state_after = 'ABANDONED') = (event_type = 'ABANDONED')
    ),
    -- Audit content of an abandonment. COALESCE makes a NULL value fail the check instead of passing it.
    CONSTRAINT chk_paper_trade_events_abandon_audit CHECK (
        event_type <> 'ABANDONED' OR (
            details IS NOT NULL
            AND details ? 'operator_id'
            AND details ? 'reason_code'
            AND details ? 'reason_text'
            AND COALESCE(length(btrim(details->>'operator_id')) > 0, false)
            AND COALESCE(length(btrim(details->>'reason_text')) > 0, false)
            AND COALESCE((details->>'reason_code') IN ('PERSISTENT_NO_BARS', 'UNRESOLVABLE_DATA_GAP', 'OPERATOR_DECISION'), false)
        )
    ),
    -- Each event type maps to exactly one state. RECOVERED has no defined position transition
    -- in this lifecycle, so it cannot be recorded until one is defined.
    CONSTRAINT chk_paper_trade_events_type_state CHECK (
        (event_type IN ('ENTRY', 'RECONCILED') AND state_after = 'OPEN')
        OR (event_type = 'RECONCILE_REQUIRED' AND state_after = 'RECONCILE_REQUIRED')
        OR (event_type = 'EXIT' AND state_after = 'CLOSED')
        OR (event_type = 'ABANDONED' AND state_after = 'ABANDONED')
    )
);

CREATE INDEX idx_paper_trade_events_signal
    ON paper_trade_events (signal_key, event_id);

-- 6. paper_runner_state: one row per session. Mutable restart checkpoint.
CREATE TABLE paper_runner_state (
    session_date            DATE         NOT NULL,
    symbol                  VARCHAR(30)  NOT NULL,
    last_processed_bar_time TIMESTAMPTZ,
    feed_state              VARCHAR(40)  NOT NULL DEFAULT 'UNKNOWN',
    reconciliation_state    VARCHAR(24)  NOT NULL DEFAULT 'CLEAN',
    run_status              VARCHAR(16)  NOT NULL DEFAULT 'ACTIVE',
    created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_runner_state PRIMARY KEY (session_date),
    CONSTRAINT fk_paper_runner_state_symbol FOREIGN KEY (symbol) REFERENCES instruments (symbol),
    CONSTRAINT chk_paper_runner_state_symbol CHECK (symbol = 'NIFTY'),
    CONSTRAINT chk_paper_runner_state_reconciliation CHECK (
        reconciliation_state IN ('CLEAN', 'RECONCILE_REQUIRED', 'RECONCILED')
    ),
    CONSTRAINT chk_paper_runner_state_run_status CHECK (run_status IN ('ACTIVE', 'COMPLETED', 'HALTED'))
);

-- 7. paper_daily_reports: derived, regenerable report cache. Index points only.
CREATE TABLE paper_daily_reports (
    session_date       DATE        NOT NULL,
    unit               VARCHAR(20) NOT NULL DEFAULT 'INDEX_POINTS',
    report_payload     JSONB       NOT NULL,
    source_fingerprint CHAR(64)    NOT NULL,
    generated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT pk_paper_daily_reports PRIMARY KEY (session_date),
    CONSTRAINT chk_paper_daily_reports_unit CHECK (unit = 'INDEX_POINTS')
);

-- 8. Functions.

-- 8a. Append-only guard. Raises unconditionally; attached to tables and to terminal rows.
CREATE FUNCTION paper_append_only_guard() RETURNS trigger
LANGUAGE plpgsql AS $guard$
BEGIN
    RAISE EXCEPTION 'paper_append_only: % on % is not permitted', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'insufficient_privilege';
END;
$guard$;

-- 8b. Commit-time checks (A-2 remediation). Each compares a row's xmin with the current
--     transaction id (low 32 bits), so only rows written by THIS transaction count.
--     Limitation: rows written inside a SAVEPOINT carry a sub-transaction id and are not
--     recognised. The runner must not wrap lifecycle writes in savepoints. A failure is safe:
--     the transaction is refused and rolled back.

-- ABANDONED: the ABANDONED event and a resolved RECONCILIATION incident must be in the same transaction.
CREATE FUNCTION paper_abandonment_consistency() RETURNS trigger
LANGUAGE plpgsql AS $abandon$
DECLARE
    cur_xid bigint := (pg_current_xact_id()::text::bigint % 4294967296);
BEGIN
    IF NEW.state = 'ABANDONED' THEN
        IF NOT EXISTS (
            SELECT 1 FROM paper_trade_events e
            WHERE e.signal_key = NEW.signal_key
              AND e.event_type = 'ABANDONED'
              AND e.state_after = 'ABANDONED'
              AND e.xmin::text::bigint = cur_xid
        ) THEN
            RAISE EXCEPTION 'abandonment of % lacks its ABANDONED event in the same transaction', NEW.signal_key;
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM paper_feed_incidents i
            WHERE i.incident_id = NEW.abandoned_incident_id
              AND i.incident_kind = 'RECONCILIATION'
              AND i.status = 'RESOLVED'
        ) THEN
            RAISE EXCEPTION 'abandonment of % lacks a resolved RECONCILIATION incident', NEW.signal_key;
        END IF;
    END IF;
    RETURN NULL;
END;
$abandon$;

-- Position-state transitions. The lifecycle is:
--   (insert) -> OPEN                      requires ENTRY           (state OPEN)
--   OPEN -> RECONCILE_REQUIRED            requires RECONCILE_REQUIRED
--   RECONCILE_REQUIRED -> OPEN            requires RECONCILED      (state OPEN)
--   OPEN -> CLOSED                        requires EXIT            (normal stop/target exit)
--   RECONCILE_REQUIRED -> CLOSED          requires EXIT
--   RECONCILE_REQUIRED -> ABANDONED       requires ABANDONED       (operator-authorised)
--   any other change, including OPEN -> ABANDONED, is refused. CLOSED and ABANDONED are terminal.
--   An UPDATE that does not change state (e.g. last_observation_time) needs no event.
CREATE FUNCTION paper_position_transition_check() RETURNS trigger
LANGUAGE plpgsql AS $pos_tx$
DECLARE
    cur_xid        bigint := (pg_current_xact_id()::text::bigint % 4294967296);
    required_event text;
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.state <> 'OPEN' THEN
            RAISE EXCEPTION 'position % must be created OPEN, not %', NEW.signal_key, NEW.state;
        END IF;
        required_event := 'ENTRY';
    ELSIF NEW.state IS NOT DISTINCT FROM OLD.state THEN
        RETURN NULL;
    ELSIF OLD.state = 'OPEN' AND NEW.state = 'RECONCILE_REQUIRED' THEN
        required_event := 'RECONCILE_REQUIRED';
    ELSIF OLD.state = 'RECONCILE_REQUIRED' AND NEW.state = 'OPEN' THEN
        required_event := 'RECONCILED';
    ELSIF OLD.state IN ('OPEN', 'RECONCILE_REQUIRED') AND NEW.state = 'CLOSED' THEN
        required_event := 'EXIT';
    ELSIF OLD.state = 'RECONCILE_REQUIRED' AND NEW.state = 'ABANDONED' THEN
        required_event := 'ABANDONED';
    ELSE
        RAISE EXCEPTION 'illegal position transition % -> % for %', OLD.state, NEW.state, NEW.signal_key;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM paper_trade_events e
        WHERE e.signal_key = NEW.signal_key
          AND e.event_type = required_event
          AND e.state_after = NEW.state
          AND e.xmin::text::bigint = cur_xid
    ) THEN
        RAISE EXCEPTION 'position % transition to % lacks its % event in the same transaction',
            NEW.signal_key, NEW.state, required_event;
    END IF;
    RETURN NULL;
END;
$pos_tx$;

-- Lifecycle events. An event must belong to a position change made in the same transaction, and
-- its state must lead to the position's state at COMMIT (directly, or through a later event in the
-- same transaction). This permits multi-step transactions such as OPEN -> RECONCILE_REQUIRED -> CLOSED.
CREATE FUNCTION paper_event_transition_check() RETURNS trigger
LANGUAGE plpgsql AS $evt_tx$
DECLARE
    cur_xid       bigint := (pg_current_xact_id()::text::bigint % 4294967296);
    current_state VARCHAR(24);
BEGIN
    SELECT p.state INTO current_state FROM paper_positions p WHERE p.signal_key = NEW.signal_key;
    IF current_state IS NULL THEN
        RAISE EXCEPTION 'event % lacks a position for %', NEW.event_key, NEW.signal_key;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM paper_positions p
        WHERE p.signal_key = NEW.signal_key AND p.xmin::text::bigint = cur_xid
    ) THEN
        RAISE EXCEPTION 'event % (%) lacks a matching position transition in the same transaction',
            NEW.event_key, NEW.event_type;
    END IF;
    IF NEW.state_after <> current_state AND NOT EXISTS (
        SELECT 1 FROM paper_trade_events e
        WHERE e.signal_key = NEW.signal_key
          AND e.state_after = current_state
          AND e.xmin::text::bigint = cur_xid
    ) THEN
        RAISE EXCEPTION 'event % (%) does not lead to position state % in the same transaction',
            NEW.event_key, NEW.event_type, current_state;
    END IF;
    RETURN NULL;
END;
$evt_tx$;

-- 9. Triggers.

-- D-3: paper_signals is append-only.
CREATE TRIGGER trg_paper_signals_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_signals
    FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_signals_no_truncate
    BEFORE TRUNCATE ON paper_signals
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();

-- Decisions and events are append-only.
CREATE TRIGGER trg_paper_signal_decisions_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_signal_decisions
    FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_signal_decisions_no_truncate
    BEFORE TRUNCATE ON paper_signal_decisions
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_trade_events_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_trade_events
    FOR EACH ROW EXECUTE FUNCTION paper_append_only_guard();

CREATE TRIGGER trg_paper_trade_events_no_truncate
    BEFORE TRUNCATE ON paper_trade_events
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();

-- Terminal positions (CLOSED or ABANDONED) are immutable and cannot be deleted.
-- Active positions (OPEN, RECONCILE_REQUIRED) remain mutable for legitimate state transitions.
CREATE TRIGGER trg_paper_positions_terminal_no_update_delete
    BEFORE UPDATE OR DELETE ON paper_positions
    FOR EACH ROW WHEN (OLD.state IN ('CLOSED', 'ABANDONED'))
    EXECUTE FUNCTION paper_append_only_guard();

-- Positions are durable history: no statement may truncate the table.
CREATE TRIGGER trg_paper_positions_no_truncate
    BEFORE TRUNCATE ON paper_positions
    FOR EACH STATEMENT EXECUTE FUNCTION paper_append_only_guard();

-- Deferred: an ABANDONED state must be accompanied by its event and resolved incident at COMMIT.
CREATE CONSTRAINT TRIGGER trg_paper_positions_abandonment_consistency
    AFTER INSERT OR UPDATE OF state ON paper_positions
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION paper_abandonment_consistency();

-- Deferred: every position-state transition has its lifecycle event in the same transaction.
CREATE CONSTRAINT TRIGGER trg_paper_positions_transition_events
    AFTER INSERT OR UPDATE ON paper_positions
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION paper_position_transition_check();

-- Deferred: every lifecycle event belongs to a position transition in the same transaction.
CREATE CONSTRAINT TRIGGER trg_paper_trade_events_transition_consistency
    AFTER INSERT ON paper_trade_events
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION paper_event_transition_check();

-- 10. Late-arrival audit view (D-5 requirement 6). Read-only; flags, never converts.
--     Lists completed trades in migration 006 that were written for a signal whose position was
--     ABANDONED. Migration 006 is not modified, so the database cannot block such an insert;
--     this view makes it visible for audit and for the daily report.
CREATE VIEW paper_abandoned_conflicts AS
SELECT p.position_id,
       p.signal_key,
       p.abandoned_incident_id,
       t.trade_id   AS late_trade_id,
       t.exit_time  AS late_exit_time,
       t.exit_reason AS late_exit_reason
FROM paper_positions p
JOIN paper_shadow_trades t ON t.signal_id = p.signal_key
WHERE p.state = 'ABANDONED';

COMMIT;
```

## Appendix B — `migrations/007_paper_persistent_workflow_rollback.sql` (complete, as reviewed)

```sql
-- Rollback for Version 7: L10.4 persistent paper-trading workflow
-- STATUS: DRAFT v4 (A-2 remediation) - NOT RUN ON trading_desk.
--         Executed and verified ONLY in a disposable local cluster (see
--         docs/research/L10_4_PERSISTENT_WORKFLOW_ARCHITECTURE.md, Sections 15-16).
--
-- Removes only objects created by migration 007, dependents first.
-- Triggers are dropped with their tables. DROP TABLE does not fire row or
-- statement triggers, so none of the append-only or terminal guards block this rollback.
-- Migration 006 (paper_shadow_trades) and all L1-L10.2 objects are not touched.
--
-- Dependency order: paper_positions references paper_feed_incidents, so positions are
-- dropped BEFORE incidents. The view depends on paper_positions and paper_shadow_trades,
-- so it is dropped first.
--
-- Safety: refuses to run while any paper position is still active (OPEN or
-- RECONCILE_REQUIRED). ABANDONED and CLOSED rows are not active and do not block rollback,
-- but rollback deletes them. Take a logical dump first if the history must be kept.

BEGIN;

DO $precheck$
BEGIN
    IF to_regclass('public.paper_shadow_trades') IS NULL THEN
        RAISE EXCEPTION 'rollback 007 refused: migration 006 table paper_shadow_trades is missing';
    END IF;
    -- Nested so the query is never evaluated when the table is already gone (re-run case).
    IF to_regclass('public.paper_positions') IS NOT NULL THEN
        IF EXISTS (
            SELECT 1 FROM paper_positions
            WHERE state IN ('OPEN', 'RECONCILE_REQUIRED')
        ) THEN
            RAISE EXCEPTION 'rollback 007 refused: active paper positions exist; close or reconcile them first';
        END IF;
    END IF;
END
$precheck$;

DROP VIEW IF EXISTS paper_abandoned_conflicts;

DROP TABLE IF EXISTS paper_daily_reports;
DROP TABLE IF EXISTS paper_runner_state;
DROP TABLE IF EXISTS paper_trade_events;
DROP TABLE IF EXISTS paper_positions;        -- references paper_feed_incidents and paper_signals
DROP TABLE IF EXISTS paper_feed_incidents;   -- referenced by paper_positions, so dropped after it
DROP TABLE IF EXISTS paper_signal_decisions;
DROP TABLE IF EXISTS paper_signals;

DROP FUNCTION IF EXISTS paper_abandonment_consistency();
DROP FUNCTION IF EXISTS paper_position_transition_check();
DROP FUNCTION IF EXISTS paper_event_transition_check();
DROP FUNCTION IF EXISTS paper_append_only_guard();

COMMIT;
```
