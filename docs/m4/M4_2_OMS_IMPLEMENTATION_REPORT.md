# QORVEX M4.2 — Order Management System: Implementation and Test Report

Status: **IMPLEMENTED AND TESTED AGAINST THE DETERMINISTIC MOCK BROKER.** No real broker order
method exists in the OMS code or is invoked by it. The OMS refuses any non-mock broker while
`order_mutation_enabled()` is `False`. Nothing is wired into the running engine. The paper engine
remains the sole decision writer, and its paper fills do not use this OMS.

## 1. Starting point

- `src/execution/ledger.py` (`BrokerOrderLedger`, R1.x) had no transition table:
  - a terminal state could be overwritten;
  - `filled_qty` could decrease;
  - `PARTIAL → ACKED` silently reset fills.
- `ExecutionGateway` supported only submit plus admission checks for modify and cancel. It had no
  modify or cancel lifecycle, no expiry, no wall-clock timeout, no trade de-duplication and no
  positions.
- No production module constructs `ExecutionGateway`, `BrokerOrderLedger` for submission, or any
  execution adapter. The order path was test-only. The new OMS is therefore additive and does not
  replace a live code path.

## 2. Deliverables

| Requirement | Implementation |
|---|---|
| Submission / acknowledgement / pending | `OrderManagementSystem.submit`, using a write-ahead order. The order is persisted AUTHORISED, then SUBMITTED, **before** the broker call. ACKED records the broker order id |
| Partial and complete fills | `sync_order` applies broker order history plus trades. PARTIAL and FILLED are derived from **recorded trades**, not from the status string |
| Rejections | Definitive broker refusal (`BrokerRejectedError`, including 429) → REJECTED. Exchange rejection after acknowledgement → REJECTED on sync |
| Modification | `modify(price/trigger/quantity)`: ACKED/PARTIAL → PENDING_MODIFY → ACKED/PARTIAL. A broker rejection restores the working state. Quantity cannot go at or below the filled quantity; the lot-multiple and market-protection rules are re-validated |
| Cancellation | `cancel`: → PENDING_CANCEL → CANCELLED. A pending-cancel broker mode is supported. Cancel racing a fill ends FILLED. A partial fill followed by cancel keeps the filled quantity. An AUTHORISED order that was never sent is cancelled locally |
| Expiry | Broker end-of-session expiry → EXPIRED (partial fills kept). `expire_unsubmitted(older_than)` expires stale AUTHORISED orders |
| Submission timeout | Wall-clock deadline around every broker write (default 10 s) → UNCERTAIN. A late response is recorded as `LATE_BROKER_RESPONSE` evidence only and never changes state |
| Uncertain responses | Timeouts (before or after acceptance), transport errors after acceptance, or any unexpected exception → UNCERTAIN. **Never resubmitted.** UNCERTAIN and SUBMITTED orders block new entries |
| Duplicate prevention | Idempotent `client_order_id`: a replay returns the existing order with no broker call, and the same id with a different payload raises `IdempotencyConflictError`. A second open ENTRY for the same instrument and side is refused. The broker tag and broker order id are UNIQUE in SQLite. The service lock serialises concurrent submits |
| Broker order IDs | Stored on ACK, or recovered by tag lookup after an ambiguous outcome. Trades for a different broker order id are refused |
| Positions only from confirmed fills | `oms_positions` is updated only inside the transaction that inserts a new `trade_id`. ACK and COMPLETE status without trades change nothing (`awaiting_trades` evidence is recorded) |
| Persistent order events | `oms_events` is append-only and written in the **same transaction** as the state, trade and position change |
| Stranded-order recovery | `recover_stranded()`: AUTHORISED (never sent) → EXPIRED; SUBMITTED (crash mid-call) → UNCERTAIN then broker sync; other open orders → sync. No resubmission. Operator-only `resolve_not_at_broker` (requires an operator identity and a fresh broker lookup proving absence) |
| Enforced transition table | `src/execution/oms/states.py::TRANSITIONS`, checked in `OmsStore.apply`. Terminal states are immutable, including field-only updates. Fill progress is monotonic and bounded |
| Kite tag | `broker_tag_for(client_order_id)` = `"QX"` + SHA-256 hex, truncated to **20 alphanumeric characters**. Deterministic, validated, UNIQUE |
| Rate controls | Every submit, modify and cancel passes `CentralOrderRateController.check_and_consume` (exchange per-second, broker per-second, per-minute and daily limits) before the broker call. The rate controller is mandatory. Per-order modification cap of 25 |
| Market-protection validation | MARKET and SL-M require `market_protection` of `-1` (automatic) or `0 < p ≤ 100`; `0` or absent is refused before persistence. It is refused for LIMIT and SL. The mock broker independently rejects unprotected market orders |
| Admission hook | Every submit, modify and cancel calls a mandatory `OrderAdmission.admit(action, request, order, now)`. M4.3 supplies the production safety implementation |
| Deterministic mock broker | `src/execution/oms/mock_broker.py`. Scripted behaviours: ACCEPT, ACCEPT_PENDING, REJECT, RATE_LIMIT, TIMEOUT_BEFORE_ACCEPT, TIMEOUT_AFTER_ACCEPT, TRANSPORT_AFTER_ACCEPT, HANG_THEN_ACCEPT. Market simulation: fill, exchange_reject, expire, pending cancel, lost order. Mirrors broker-side validation (tag, market protection, 25-modification cap, terminal orders) |
| Legacy ledger hardening | `BrokerOrderLedger.apply_broker_update` now enforces `ALLOWED_TRANSITIONS`, makes terminal states immutable, refuses `filled_qty` regression and refuses ACK resetting fills. No schema change |

Exit orders are limited to the **confirmed** opposite position minus pending exit quantity. They
are allowed while unresolved orders block entries, so risk reduction is never blocked by an
ambiguous entry.

## 3. Files

**New files:**
- `src/execution/oms/__init__.py`
- `src/execution/oms/states.py`
- `src/execution/oms/model.py`
- `src/execution/oms/broker.py`
- `src/execution/oms/mock_broker.py`
- `src/execution/oms/store.py`
- `src/execution/oms/service.py`
- `tests/test_m4_2_oms.py` (44 tests)

**Modified files:**
- `src/execution/ledger.py`: transition table and fill monotonicity.

`src.execution` is outside the collector import closure, so no collector restart concern applies.

## 4. Tests

| Suite | Result |
|---|---|
| `tests.test_m4_2_oms` | **44/44 OK** (6.4 s) |
| Related regression: 24 modules (R1.1–R1.7, P3/P4, P5, P5.1, P6, P7, compliance, M2 admission, F1 ×4, M4.0, M4.1, M4.2, trade decision engine, owner risk config) | 443 tests: 2 failures, 1 error. **All three are in the M4.0 baseline** (`test_07_unified_decision_state…`, `test_required_historical_evidence_must_be_validated`, `test_settled_inputs_and_gates_qualify`). No new failures |

**Coverage highlights:**
- Concurrent identical submissions (4 threads) reach the broker exactly once.
- A hung broker call is cut at the deadline (UNCERTAIN in under 3 s); the late acknowledgement is evidence-only; a subsequent sync resolves it.
- An over-fill is rolled back atomically: no state, trade, position or event change.
- Stranded recovery covers never-sent, sent-but-unacknowledged and lost orders, with zero resubmissions.
- Restart recovery uses a fresh `OmsStore` and OMS on the same database.

**Defect found and fixed during testing:** a modification rebuilt the request without its lot
size, so non-lot-multiple quantities could pass validation. The lot size is now carried from the
persisted request.

## 5. Safety verification

- Risk hash `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged).
- `REAL_EXECUTION_AVAILABLE=False`, `order_mutation_enabled()=False`, `LIVE_BROKER_AUTH_ENABLED=False`.
- PIDs and start times unchanged:
  - engine 24140/29916;
  - supervisor 28120/30912;
  - UI 5820/22580.
- `.kite` tmp count is 8.
- A source scan proves the OMS package contains none of: `place_order`, `modify_order`,
  `cancel_order`, `exit_order`, `kiteconnect`.

## 6. Limitations and blockers

- There is **no real broker adapter** for the OMS port. Writing one is gated behind
  `order_mutation_enabled()` and the M4.6 external confirmations. The mapping of real Kite order
  statuses and postbacks to `BrokerOrderStatus` (including how Kite reports expiry) must be
  verified against real read-only order history before activation. This is
  EXTERNAL CONFIRMATION REQUIRED.
- Broker order-update postbacks or websocket updates are not consumed. Sync is pull-based
  (`sync_order` / `recover_stranded`); M4.4 schedules it.
- Kite's real per-order modification limit and order-rate limits are configured from the existing
  `RateLimitConfig` defaults and the 25-modification constant. Their current published values are
  tracked in M4.6.
- No blockers for M4.3.
