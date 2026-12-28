# QORVEX M4.4 — Reconciliation: Architecture Audit and Implementation Plan

Status: **PLAN ONLY. Reconciliation is NOT operational against the M4.2 OMS.** Implementation has
not started, because the programme requires M4.2 and M4.3 to be accepted by the owner first.
Nothing here performs a broker read; every check below runs against injected read ports.

## 1. Audit of existing reconciliation assets

| Asset | Location | What it does | Gap against the M4.2/M4.3 architecture |
|---|---|---|---|
| `OrderReconciliationEngine` | `src/execution/reconciliation.py` | Compares the **legacy** `BrokerOrderLedger` with a `BrokerReadSnapshot`. Discrepancy codes: incomplete snapshot, read error, local missing at broker, unknown broker order, filled-qty mismatch, average-price mismatch, position mismatch, duplicate order id, duplicate trade id, ACK-implies-fill, state mismatch, trade-vs-fill qty mismatch. Produces `VerifiedRecovery` entries for UNCERTAIN/SUBMITTED orders and sets a ledger mismatch flag that blocks admissions | Bound to the legacy ledger, not `OmsStore`. Matches by `client_order_id`, whereas the OMS sends a hashed 20-character `broker_tag`. No trade-level comparison against OMS `oms_trades`. Positions are compared with ledger-derived expectations, not fills-derived OMS positions. No unmanaged-position concept. Recoveries call `ledger.apply_broker_update` directly instead of going through the OMS transition table |
| `KiteBrokerReadClient` | `src/integrations/kite/order_read.py` (outside the collector closure; verified) | Read-only adapter: `orders()`, `trades()`, `positions()`, `order_history()`. Maps the Kite `tag` to `BrokerOrderView.client_order_id`, so it can carry the OMS `broker_tag`. Returns an incomplete snapshot on any read error | No margins or funds. No pagination or size checks. A real-payload mapping is not verified against current Kite responses (needs a read-only capture, owner-gated). The client factory now returns a `ReadOnlyKiteClient` (M4.3) |
| `MockBrokerReadClient` | `src/execution/mock_broker_read.py` | Scripted snapshots for tests | It and the OMS `DeterministicMockBroker` keep separate state, so no single mock serves both the OMS port and the read port |
| `ReconciliationSchedulePolicy`, `run_reconciliation_cycle` | `src/execution/reconciliation_schedule.py` | Trigger vocabulary (startup, after-uncertain, periodic, after-restart, before-admission-after-discrepancy). PAPER policy is inactive; REAL policy is 30 s periodic | Policy only: there is no runner, no persistence of runs, and no link to the OMS or `ExecutionSafetyGate` |
| OMS primitives | `src/execution/oms/service.py` | `sync_order`, `recover_stranded`, `resolve_not_at_broker`, `admissions_blocked` | Per-order pull only. No whole-book comparison, no detection of broker orders or positions QORVEX did not create |
| Integrity checks | `EmergencyStopController.verify_integrity`, `OmsStore.verify_event_chain`, `AuditTrailStore.verify_integrity` | Detect tampering or rollback | Not scheduled; nothing acts on their results |

Conclusion: the discrepancy taxonomy and the read adapter are reusable. The comparison engine
must be re-targeted at `OmsStore`, and scheduling, persistence, admission integration and the
operator workflow are missing.

## 2. Target architecture

```
                 ┌────────────── engine process (sole writer) ──────────────┐
 BrokerReadPort ─►  OmsReconciliationService                                 │
 (read-only)     │   1 snapshot (orders, trades, positions, margins)         │
                 │   2 integrity (estop anchor, OMS chain, audit chain)      │
                 │   3 compare (orders by tag, trades by id, positions)      │
                 │   4 classify → BLOCK / ALERT / INFO                       │
                 │   5 auto-resolve verified cases via OMS.sync_order        │
                 │   6 persist run + discrepancies (hash-chained) + audit    │
                 │   7 publish ReconciliationStatus                          │
                 │                    │                                      │
                 │   ExecutionSafetyGate.admit ◄── status (fresh, no BLOCK)  │
                 └──────────────────────────────────────────────────────────┘
 UI: read-only display of status and discrepancies; resolution commands go to the engine.
```

### 2.1 Comparison rules (implementation-ready)

**Orders.** Join OMS orders to broker orders by `broker_tag`, falling back to `broker_order_id`.

| Condition | Code | Severity | Auto-resolution |
|---|---|---|---|
| OMS open order (not AUTHORISED) absent at broker, complete snapshot | `LOCAL_ORDER_MISSING_FROM_BROKER` | BLOCK | None; operator via `resolve_not_at_broker` |
| Broker order with a `QX…` tag unknown to the OMS | `UNKNOWN_QORVEX_TAGGED_ORDER` | BLOCK | None |
| Broker order without a QORVEX tag on an F&O instrument | `UNMANAGED_BROKER_ORDER` | BLOCK (entries) | None; operator acknowledges |
| Two broker orders with the same tag | `TAG_COLLISION` | BLOCK | None |
| Broker status maps to a state that differs from the OMS state | `ORDER_STATE_MISMATCH` | BLOCK until resolved | `OMS.sync_order` (transition table enforced). If the transition is illegal (for example OMS FILLED, broker OPEN), stay BLOCK |
| OMS UNCERTAIN or SUBMITTED older than `uncertain_max_age` (default 120 s) | `UNCERTAIN_UNRESOLVED_TIMEOUT` | BLOCK plus alert | `sync_order`; never resubmit |

**Trades.** Join on `trade_id`.

| Condition | Code | Severity | Auto-resolution |
|---|---|---|---|
| Broker trade for a known order, missing in `oms_trades` | `TRADE_MISSING_LOCALLY` | BLOCK | `sync_order` records it (fills-only positions) |
| OMS trade absent at broker (complete snapshot) | `TRADE_UNKNOWN_AT_BROKER` | BLOCK | None |
| Quantity, price, side or instrument differs for the same `trade_id` | `TRADE_FIELD_MISMATCH` | BLOCK | None |

**Positions.** Compare broker net quantity per instrument with OMS `oms_positions.net_qty`.

| Condition | Code | Severity |
|---|---|---|
| Quantities differ, and the difference is explained by trades not yet synced | — | Resolve trades first, then re-compare |
| Quantities still differ after trade sync | `POSITION_MISMATCH` | BLOCK |
| Broker position on an instrument with no OMS history | `UNMANAGED_BROKER_POSITION` | BLOCK (entries); exits for unmanaged positions stay manual |

**Margins.** Compare broker available margin with the margin snapshot used by the safety gate.
A drift above a threshold is `MARGIN_SNAPSHOT_DRIFT` (ALERT), and the gate's `MarginPort` is
refreshed.

**Integrity.** These are checked in every run:

| Failure | Code |
|---|---|
| Emergency-stop `verify_integrity()` returns issues | `ESTOP_INTEGRITY` |
| `OmsStore.verify_event_chain()` returns issues | `OMS_EVENT_CHAIN_BROKEN` |
| `AuditTrailStore.verify_integrity()` is not valid | `AUDIT_CHAIN_BROKEN` |

All three are BLOCK.

**Snapshot quality.**

| Condition | Code | Severity | Notes |
|---|---|---|---|
| Incomplete snapshot | `INCOMPLETE_BROKER_SNAPSHOT` | BLOCK | An empty but complete snapshot is valid only when the OMS also has no open orders or positions |
| Broker timestamps more than 30 s from local UTC | `CLOCK_SKEW` | ALERT | |

### 2.2 Triggers and cadence

| Trigger | When | Notes |
|---|---|---|
| `SESSION_STARTUP` | Engine start, **before** admissions open | `recover_stranded()` first, then full reconciliation. Entries stay closed until it succeeds with no BLOCK |
| `AFTER_UNCERTAIN` | Immediately after any UNCERTAIN outcome, then every 5 s up to `uncertain_max_age` | Per-order `sync_order`, then a full run |
| `PERIODIC` | Every 30 s while there are open orders or positions in market hours; otherwise every 5 min | One orders, one trades and one positions call per run, well inside broker read limits (confirm the published limits, M4.6 §6) |
| `AFTER_RESUME` / `AFTER_RECONNECT` | M4.1 `ClockJumpDetector` resume, or an auth renewal | Treated as startup |
| `BEFORE_ADMISSION_AFTER_DISCREPANCY` | The gate sees a non-fresh status | Synchronous run, bounded at 10 s; on timeout, refuse |
| `END_OF_DAY` | After 15:30 IST | All DAY orders must be terminal; NRML positions carried; EOD report persisted and audited |

### 2.3 Persistence

New SQLite store `reconciliation.sqlite`, next to the OMS store:

- **`recon_runs`:** run_id, trigger, started_at, finished_at, snapshot_complete, counts, outcome (`CLEAN` / `BLOCKED` / `FAILED`), `prev_hash`, `run_hash`.
- **`recon_discrepancies`:** run_id, code, severity, client_order_id, broker_order_id, tag, trade_id, tradingsymbol, local_value, broker_value, auto_resolved, resolution, resolved_by, resolved_at.

Every run also appends a `COMPLIANCE_DECISION` audit event (`control=RECONCILIATION`). Raw broker
payloads are never stored; only normalised fields are kept.

### 2.4 Admission integration

- `ExecutionSafetyGate` gains a mandatory `reconciliation: ReconciliationStatusPort` dependency.
- Entries are refused unless the last run is `CLEAN` and younger than `reconciliation_max_age_seconds` (default 60 s), and no unresolved BLOCK discrepancy exists.
- Exits and cancellations are refused only for `ESTOP_INTEGRITY`. For orders and positions in mismatch, exits are limited to the lesser of the OMS and broker quantities.

### 2.5 Operator workflow

- **UI** (read-only, no trading logic): reconciliation pill (CLEAN / BLOCKED / STALE / FAILED), discrepancy list and last-run time.
- **Resolution commands** are sent to the engine via the existing command channel. Each needs an operator identity and a reason, and is audited:
  - `ACK_UNMANAGED_POSITION`;
  - `RESOLVE_NOT_AT_BROKER` (exists in the OMS);
  - `ACCEPT_BROKER_TRADE` (only after a `sync_order` attempt).
- There is no "force clear". A BLOCK is cleared only by a later CLEAN run.

## 3. Work packages

| WP | Deliverable | Files (planned) | Acceptance tests |
|---|---|---|---|
| R1 | Unified deterministic mock that serves both the OMS port and the read port from one state | `src/execution/oms/mock_broker.py` (add `as_read_port()` producing `BrokerReadSnapshot`) | Orders, trades and positions in snapshots equal the mock's internal state after scripted fills, partials, cancels and expiries |
| R2 | `OmsReconciliationService` comparison core (§2.1) | `src/execution/oms/reconciliation.py` | One test per discrepancy code, including a negative test proving that an incomplete snapshot never reads as a flat book |
| R3 | Auto-resolution via `sync_order` only; never resubmits or mutates | same | Missing local trade is recorded and the position is corrected; an illegal transition stays BLOCK; zero `submit` / `request_*` calls on the mock during reconciliation |
| R4 | Persistence and hash-chained runs, plus audit | `src/execution/oms/reconciliation_store.py` | Restart reload; tamper detection; audit event per run |
| R5 | Integrity checks folded into runs | uses existing `verify_*` | Rollback of the emergency-stop DB, OMS event tamper and audit tamper each produce BLOCK |
| R6 | `ReconciliationStatusPort` in `ExecutionSafetyGate` (mandatory) | `src/execution/execution_safety.py` | Stale, blocked or failed status refuses entries; exits are limited per §2.4 |
| R7 | Runner with triggers (§2.2), in the engine process only | `src/execution/oms/reconciliation_runner.py` | Fake clock drives startup, periodic, after-uncertain, resume and EOD; bounded synchronous run on admission |
| R8 | Read-only UI pill and discrepancy view; engine-side resolution commands | `src/desktop_app/boundary.py`, `src/qorvex_ui/*`, engine command handler | UI never writes; commands require operator id and reason; audited |
| R9 | Real-payload mapping verification for `KiteBrokerReadClient` | tests with **owner-provided, redacted** read-only captures | **Blocked** until the owner authorises a read-only capture session; no fabricated payloads |

R1–R7 are fully testable offline. R8 needs a UI restart to take effect. R9 needs owner
authorisation and a live read-only session.

## 4. Definition of done for M4.4

1. All R1–R7 tests pass. The related regression shows no new failures against the M4.0 baseline.
2. A fault-injection matrix passes:
   - incomplete snapshot;
   - read timeout;
   - duplicate tag;
   - unknown trade;
   - unmanaged position;
   - stale status;
   - emergency-stop rollback;
   - OMS chain tamper;
   - process restart mid-run.
3. Zero broker write calls during any reconciliation path (enforced by mock call log and a source scan).
4. Safety evidence is unchanged (risk hash, gates, PIDs) and the collector closure is unmodified.
5. The R9 real-payload verification is recorded as **EXTERNAL / OWNER-GATED** until performed.
