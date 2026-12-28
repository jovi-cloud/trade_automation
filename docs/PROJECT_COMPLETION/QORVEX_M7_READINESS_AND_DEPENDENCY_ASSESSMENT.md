# QORVEX M7 Readiness and Dependency Assessment

**Date:** 26 Dec 2026  
**Scope:** Read-only engineering assessment of the next milestone. M7 was **not** implemented.  
**Method:** Source, tests and current fail-closed runtime state only. Credentials, `.kite/` contents and live account APIs were not accessed. `LIVE_BROKER_AUTH_ENABLED` remains False.

Approved risk-profile SHA-256 remains:

`7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

---

## 1. Purpose of M7

M6/M6R established fail-closed readiness and a visible desktop presentation. Genuine account evidence is still missing, so account-data readiness remains `NOT_READY — broker_account_unavailable`.

M7 should obtain a genuine **read-only** Zerodha account snapshot and present it without enabling order mutation, real execution, or production PAPER OMS.

M6 defined M7 acceptance around:

- `KiteReadOnlyAccountProvider` producing `source=KITE_READ_ONLY`
- identity, funds, margin, positions, open orders, realised/unrealised P&L and a timezone-aware timestamp
- fail-closed handling of missing, stale, mock or PAPER evidence
- continued `NOT_READY` overall execution readiness while the four safety switches remain False

---

## 2. Existing implementation

### 2.1 Account providers

`src/execution/broker_account.py` already separates three sources:

| Provider | Source | Genuine? | Current use |
|---|---|---|---|
| `MockOfflineAccountProvider` | `MOCK_OFFLINE` | No | Isolated tests |
| `PaperSimulationAccountProvider` | `PAPER_SIMULATION` | No | PAPER OMS route |
| `KiteReadOnlyAccountProvider` | `KITE_READ_ONLY` | Yes | Implemented, not wired to the live engine or UI |

`KiteReadOnlyAccountProvider.snapshot()` already:

- wraps the client in `ReadOnlyKiteClient`
- reads `profile()`, `margins()`, `positions()` and `orders()`
- requires `user_id` / `user`
- parses equity available funds, available margin and used margin
- extracts net/day positions and realised/unrealised P&L
- keeps non-terminal orders as open orders
- stamps `observed_at` in UTC
- fails closed on missing identity, malformed margins, missing funds, or client exceptions

Mutation methods are refused by `src/operations/read_only_kite.py`.

### 2.2 Read-only Kite stack

Existing pieces:

- `AuthenticatedKiteClientProvider` in `src/execution/kite_read_provider.py` can report `session_present()` / `connection_state()` without returning a token.
- `compose_kite_read_stack()` builds `KiteBrokerReadClient` from the existing local token store.
- `KiteBrokerReadClient` currently exposes `orders()`, `trades()`, `positions()` and `order_history()` only.
- OMS reconciliation in `src/execution/oms/reconciliation.py` compares the OMS book with a read-only broker snapshot. It never places, modifies or cancels orders.

### 2.3 Safety gate consumption

`ExecutionSafetyGate` already requires an account provider and refuses:

- missing snapshot
- missing provenance
- non-genuine source when `require_genuine_account=True`
- unverified identity
- disconnected status
- stale snapshot older than `DEFAULT_MARGIN_MAX_AGE_SECONDS = 60`
- missing funds/margin, unverified positions, unreconciled orders, or missing P&L on entry

PAPER OMS currently injects `PaperSimulationAccountProvider`. That path must remain labelled non-genuine.

### 2.4 Readiness and UI

- `assess_execution_readiness()` can mark account data READY only for a complete `KITE_READ_ONLY` snapshot.
- Live `/api/health` still calls `default_offline_readiness()`, so the running engine never attaches account evidence.
- The desktop UI already renders Account Data, Funds/Margin, Genuine Account and Account Evidence from the health payload.
- Broker Connection panel shows session state, masked account and expiry. It does not show funds, positions, orders or P&L.
- Dashboard PAPER equity/P&L remain local PAPER journal values and must not be reused as Zerodha account figures.

### 2.5 Tests already present

`tests/test_m6_risk_and_broker_readiness.py` covers:

- mock and PAPER sources are not genuine
- synthetic `KiteReadOnlyAccountProvider` success path
- mutation refusal
- client failure fail-closed
- mock account cannot make the account pillar READY

These tests use `FakeKite`. They do not call a live account API.

---

## 3. Missing implementation

1. **No live wiring.** `KiteReadOnlyAccountProvider` is not constructed by the paper engine, remote boundary or desktop UI.
2. **Client surface gap.** `KiteBrokerReadClient` has no `profile()` or `margins()`. The account provider expects those methods on the injected client. A read-only adapter for profile/margins is still required.
3. **Health path is static.** `/api/health.execution_readiness` always uses offline defaults. Even a successful future snapshot would not appear until the engine health path consumes it.
4. **Freshness is incomplete at provider level.** A successful snapshot sets `positions_verified=True` and `orders_reconciled=True` without an independent reconciliation result. Age is stamped at call time; the 60-second gate exists in `ExecutionSafetyGate`, but health/UI do not yet re-evaluate account age.
5. **Reconciliation is not joined.** Broker positions/orders are not compared with internal PAPER/OMS books for the readiness pillar.
6. **UI account surface is incomplete.** There is no genuine funds, margin, positions, open-orders or broker P&L panel. Broker Connection remains session-only.
7. **Identity display is session-oriented.** Masked account on the auth panel is not the same object as `BrokerAccountSnapshot.account_id`.
8. **Error taxonomy is coarse.** Provider failures collapse to `broker_account_unavailable:<ExceptionType>`. Session-missing, expired, malformed and timeout cases need distinct fail-closed reasons for UI and audit.
9. **No engine account endpoint.** There is no read-only `/api/account` or equivalent health field for genuine snapshot metadata.

---

## 4. Dependency map

```text
Owner-approved stored Kite session
        │  [authorization: session use / live auth]
        ▼
AuthenticatedKiteClientProvider  ── existing, currently unused by account readiness
        │
        ▼
ReadOnlyKiteClient               ── existing mutation block
        │
        ├── KiteBrokerReadClient     orders/trades/positions/history     [exists]
        └── profile() + margins()    required by account provider       [missing adapter]
        │
        ▼
KiteReadOnlyAccountProvider      ── implemented, mock-tested, unwired
        │
        ├── BrokerAccountSnapshot source=KITE_READ_ONLY
        ├── ExecutionSafetyGate account checks                         [exists]
        ├── assess_execution_readiness(account=...)                    [exists, unused live]
        └── OMS reconciliation vs internal book                        [exists separately]
        │
        ▼
Engine health / optional account API  ── missing live attachment
        │
        ▼
Desktop UI account presentation       ── readiness rows exist; genuine figures missing
```

| Item | Status | Notes |
|---|---|---|
| Read-only mutation block | Exists | Keep mandatory |
| Account snapshot model | Exists | Provenance required |
| Kite read-only account provider | Exists | Unwired |
| Profile/margins read adapter | Missing | Needed before live snapshot |
| Session presence probe without secret echo | Exists | Do not print tokens |
| Live health attachment | Missing | Engine still offline-default |
| 60s account freshness gate | Exists in safety gate | Not on health/UI path |
| Broker vs internal reconciliation for readiness | Partial | OMS reconcile exists; account pillar does not consume it |
| UI genuine account figures | Missing | Must not reuse PAPER/mock values |
| Isolated synthetic tests | Partial | Need wiring, freshness, UI and refusal tests |
| Live read-only account call | Not authorised here | Requires separate owner approval |

---

## 5. Security constraints

M7 must keep these boundaries:

1. `REAL_EXECUTION_AVAILABLE`, `order_mutation_enabled()`, `LIVE_BROKER_AUTH_ENABLED` and `broker_cancel_all_enabled()` stay False unless a later milestone separately authorises a change.
2. Account access is read-only. `place_`, `modify_`, `cancel_`, `exit_`, GTT and session-invalidation calls remain refused.
3. Tokens, API secrets and raw `.kite/session.json` contents must never be logged, returned by APIs, or shown in the UI.
4. Mock and PAPER snapshots must never be labelled `KITE_READ_ONLY` or displayed as genuine funds.
5. Missing, stale, malformed or unauthenticated account evidence remains UNAVAILABLE / NOT_READY.
6. Kite live market data remains `TRANSIENT_KITE_MEMORY` and unpersisted.
7. The UI remains presentation-only. The engine remains the sole writer of readiness/execution state.
8. Collector import-closure modules stay untouched unless a collector restart is separately approved.
9. Approved risk settings and hash stay unchanged.
10. Observational analysis remains available while execution readiness stays `NOT_READY`.

A stored session file existing on disk is not itself authorisation to call live account APIs.

---

## 6. Test requirements

M7 should add isolated synthetic tests for:

1. Read-only adapter exposes profile/margins/positions/orders and refuses mutation.
2. Provider success path with `source=KITE_READ_ONLY` and timezone-aware `observed_at`.
3. Missing identity, missing funds, malformed margins/positions/orders fail closed.
4. Snapshot older than 60 seconds is stale and cannot make account readiness READY.
5. Mock and PAPER snapshots cannot satisfy genuine-account checks or UI “genuine” labels.
6. Health/UI show UNAVAILABLE when the engine is disconnected or the snapshot is absent.
7. Reconciliation mismatch keeps account/position readiness unverified.
8. Readiness overall remains NOT_READY while any safety switch is False, even if a synthetic genuine snapshot is injected in tests.
9. UI renders funds, margin, positions, open orders and P&L only from genuine evidence, otherwise UNAVAILABLE.
10. No test reads production `.kite/` contents or calls a live account API unless the owner separately authorises a live read-only probe.

Existing M6 provider tests should remain and be extended rather than replaced.

---

## 7. Authorization boundaries

Already available without new execution authority:

- code inspection
- synthetic provider/tests
- UI presentation of UNAVAILABLE account evidence
- fail-closed health defaults

Requires separate owner authorization before M7 implementation proceeds into live evidence:

1. Use of the stored Kite session for read-only account calls.
2. Any live `profile` / `margins` / `positions` / `orders` request.
3. Enabling `LIVE_BROKER_AUTH_ENABLED` or changing broker authentication state.
4. Engine restart, if required to load account-backed health.
5. Collector or supervisor restart.
6. Production PAPER OMS activation.
7. Any order placement, modification or cancellation.
8. Risk-profile change.

This M6R+ assignment did not grant those live-account actions. They were not performed.

---

## 8. Recommended consolidated M7 scope

Implement one read-only account-evidence milestone:

1. Add a read-only profile/margins surface beside the existing orders/positions reader, still wrapped by `ReadOnlyKiteClient`.
2. Wire `KiteReadOnlyAccountProvider` behind an engine-owned, fail-closed account snapshot cache.
3. Attach that snapshot to readiness assessment and a read-only health/account payload. Do not enable execution.
4. Enforce 60-second freshness, identity, funds, positions and reconciliation before account data can be READY.
5. Keep overall execution readiness NOT_READY while the four switches remain False.
6. Show genuine account figures in the existing Broker Connection / Safety surfaces only when `source=KITE_READ_ONLY`. Otherwise show UNAVAILABLE.
7. Add isolated tests listed above.
8. Stop before live session use unless the owner separately authorises a read-only live probe.

Out of scope for M7:

- real order placement, modification or cancellation
- enabling the four safety switches
- production PAPER OMS activation
- risk-profile edits
- Kite market-data persistence
- using mock or PAPER balances as broker funds

---

## 9. Current runtime baseline for M7

Observed at M6R+ close:

- Engine PID 5248, UI connected, overall readiness `NOT_READY`
- Account pillar `broker_account_unavailable`
- Funds/margin UNAVAILABLE
- Genuine account UNAVAILABLE
- Observational analysis AVAILABLE
- Four safety switches False
- Runtime risk confirmation false
- `orders_placed=0`

M7 may start only after owner review of this assessment and a separate implementation authorisation. No M7 code was written in this assignment.
