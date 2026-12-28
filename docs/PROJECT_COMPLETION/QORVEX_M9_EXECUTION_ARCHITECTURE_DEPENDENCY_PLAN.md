# QORVEX M9 — Execution Architecture Dependency Plan

**Date:** 26 Dec 2026  
**Scope:** Read-only dependency assessment for a future M9 execution milestone.  
**Status:** M9 was **not** implemented. No broker adapter was written. No execution gate was opened. No process was restarted. Credentials, session files, and `.kite/` contents were not accessed.

Approved risk-profile SHA-256 remains:

`7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

Hard gates remain:

- `REAL_EXECUTION_AVAILABLE = False`
- `order_mutation_enabled() = False`
- `LIVE_BROKER_AUTH_ENABLED = False`
- `broker_cancel_all_enabled() = False`

This plan is not authorization to place, modify, or cancel broker orders.

---

## 1. Purpose of M9

M9 would be the first milestone that could introduce a production broker-order path. That path must remain disabled until later owner approvals. M7+M8 prepared observational account and market evidence. M9 must consume that evidence without collapsing read-only observation into mutation.

M9 is blocked until, at minimum:

1. Genuine read-only account integration is owner-authorized and independently verified.
2. Fresh live market evidence is independently verified during a market session.
3. The owner separately authorizes M9 implementation.
4. Regulatory and broker confirmations listed below are closed or explicitly accepted as residual risk by the owner.

---

## 2. Existing reusable functionality

| Component | Location | Reuse for M9 |
|---|---|---|
| OMS state machine, including `PARTIAL` and `UNCERTAIN` | `src/execution/oms/states.py` | Authoritative lifecycle |
| Write-ahead submit, idempotency, duplicate open-entry refusal | `src/execution/oms/service.py` | Keep unchanged unless a defect is found |
| Timeout / transport → `UNCERTAIN`, no automatic retry | `src/execution/oms/service.py` | Required for live adapter |
| Fill application from de-duplicated trades | `src/execution/oms/service.py` | Requires live trade evidence |
| 25-modification cap | `src/execution/oms/service.py` | Keep |
| Order validation: NFO, lot multiple, market protection, SL-M refusal on options | `src/execution/oms/model.py` | Re-validate against current Kite docs before any live order |
| 20-character broker tag | `src/execution/oms/model.py` | Authoritative; do not use legacy 8-character `algo_id.py` |
| `BrokerOrderPort` | `src/execution/oms/broker.py` | Only mock implementations exist |
| Deterministic mock broker and paper venue | `src/execution/oms/mock_broker.py`, `paper_venue.py` | Remain simulation-only |
| PAPER OMS route | `src/execution/oms/paper_route.py` | Must stay inactive in production |
| Client-side safety gate | `src/execution/execution_safety.py` | Must wrap any future real broker |
| Central rate controller: 5 OPS client, 10 OPS exchange, 400/min, 5000/day | `src/compliance/rate_control.py` | Must wrap place/modify/cancel |
| Static-IP verifier | `src/compliance/egress_ip.py` | Mandatory for non-mock OMS; owner IP still unconfigured |
| Emergency stop tier 1: stop new admissions | `src/compliance/emergency_stop.py` | Implemented |
| Emergency cancel-all through OMS | `src/execution/oms/emergency.py` | Refuses non-mock brokers while cancel-all is disabled; never flattens positions |
| OMS hash-chained events | `src/execution/oms/store.py` | Required audit base |
| Compliance audit trail, 1825-day retention | `src/compliance/audit_trail.py` | Reuse |
| Read-only Kite parsers and client | `src/integrations/kite/order_read.py` | Orders, trades, positions, history, and now profile/margins |
| Read-only SDK proxy | `src/operations/read_only_kite.py` | Collector and account reads must keep using this |
| M7 account snapshot, freshness, and reconciliation | `src/execution/account_snapshot_service.py`, `account_reconciliation.py` | Required pre-trade evidence |
| M6/M7 execution readiness | `src/execution/execution_readiness.py` | Must remain fail-closed |
| UI deny-lists for place/modify/cancel | desktop boundary and engine server | Defence in depth; not an adapter |

OMS construction already refuses any non-mock broker while mutation is disabled, and requires `ExecutionSafetyGate` plus an egress verifier for a real broker (`src/execution/oms/service.py:123-131`).

---

## 3. Missing functionality

These remain absent or only partially prepared:

1. **Live `BrokerOrderPort`** that maps `submit` / `request_modification` / `request_cancellation` onto Kite place/modify/cancel. No such class exists.
2. **Live trade-port methods** `fetch_order_trades`, live `fetch_orders`, and live `fetch_order_history` on a mutation-capable port. Read parsers exist; they are not wired as the OMS broker.
3. **Holdings reader.** No `holdings(` call exists. NFO positions remain the likely source of truth, but equity holdings are unimplemented.
4. **Production `MarginPort`, `PnlPort`, and `MarketDataPort` for the safety gate.** M7 can observe funds/margins after auth; the safety gate is not yet fed by a live verified snapshot in the running engine.
5. **Kite error mapping** from HTTP/SDK exceptions onto `BrokerRejectedError`, `BrokerRateLimitedError`, `BrokerTimeoutError`, and `BrokerTransportError`.
6. **Broker-tag lookup after timeout.** Without it, a real `UNCERTAIN` order cannot be closed from Zerodha evidence.
7. **Session-expiry rule on the order path.** A `TokenException` during place/modify/cancel must fail closed and must not retry mutation.
8. **Emergency cancel-all and flatten against Zerodha.** Tiers 2 and 3 remain deferred. Flattening is intentionally not automatic.
9. **Owner attestation key** required to arm the safety gate honestly.
10. **Live OMS reconciliation against Zerodha**, as distinct from M7 observational account reconciliation.
11. **UI order book / trade book / confirmation flow.** Current UI is observational. M9 must not add order tickets until a separately approved execution stage.
12. **Written broker confirmation** on unattended API orders (M4.6 C12).

M5 recorded live `margins()` as absent. M7 added read-only `profile()` and `margins()` on `KiteBrokerReadClient`. That is observational only. It is not a live `MarginPort` and it has not been verified against Zerodha.

---

## 4. Required implementation, if M9 is later authorized

Implementation should proceed in gated stages. None of these stages is authorized now.

### Stage A — adapter scaffolding, still disabled

- Implement `KiteBrokerOrderPort` behind `BrokerOrderPort`.
- Keep `REAL_EXECUTION_AVAILABLE = False`.
- Construct the adapter only in isolated tests with a fake Kite client.
- Map definite rejects, 429, timeout, and transport failure onto existing OMS exceptions.
- Refuse construction unless mutation is enabled **and** the safety gate and egress verifier are present.

### Stage B — read-side completion for execution evidence

- Wire live order book, order history, trades, positions, funds, and margins into OMS reconciliation and the safety gate.
- Keep account reads on the read-only client.
- Never give the collector a mutable client.

### Stage C — recovery and audit

- After timeout, resolve by broker order id or tag; never resubmit automatically.
- Persist broker order ids, exchange timestamps, redacted rejection text, reconciliation discrepancies, and emergency-stop actions.
- Keep OMS SQLite/audit writes separate from Kite market-data persistence. Live Kite bars must remain unpersisted.

### Stage D — owner-authorized dry enablement, still no live orders

- Only after M7 genuine account verification, market-session verification, static IP, and attestation provisioning.
- Gates remain False until a later explicit execution approval.

NIFTY options remain deferred unless a later assignment explicitly enables them. Current OMS validation is NFO-oriented because the existing lifecycle was built for options. Index-only observational scope must not silently become an options execution path.

---

## 5. Testing requirements

M9 tests must remain isolated and synthetic until a later owner-authorized live verification stage.

Required synthetic coverage:

- adapter refuses mutation while gates are False
- read-only client still refuses place/modify/cancel
- definite reject, 429, timeout, transport failure
- write-ahead `SUBMITTED` before broker call
- no automatic retry after `UNCERTAIN`
- partial fill from de-duplicated trades
- duplicate `client_order_id` and duplicate open entry
- 25-modification cap
- rate-limit refusal before broker call
- static-IP missing/mismatch refusal
- session expiry during mutation
- emergency stop blocks admissions
- cancel-all refuses non-mock broker while disabled
- reconciliation discrepancy blocks entries
- no secret/token logging
- no Kite live-bar persistence
- no PAPER OMS consumption of Kite live data

Live verification, if later authorized, must be separate from synthetic tests and must start with read-only evidence, not orders.

---

## 6. Dependencies

| Dependency | Current state | Blocks |
|---|---|---|
| M7 genuine read-only account snapshot | PENDING AUTHORIZATION | Live funds, margin, positions, P&L |
| Fresh in-session NIFTY market evidence | Weekend STALE last-session bars currently observed | Quote freshness and spread gates |
| Engine/UI restart to load M7+M8 observation | Not authorized in M7+M8 | Production consumption of new APIs |
| `LIVE_BROKER_AUTH_ENABLED` | False | Any genuine broker read |
| Static IP provisioning and registration | Owner action; verifier exists | Non-mock OMS construction |
| Attestation key | Not provisioned | Arming live entries |
| Production host decision | Owner action | Static-IP and unattended-operation questions |
| Daily manual Kite login | Owner procedure | Session validity |
| OMS store and audit paths | Implemented for mock/PAPER | Live adapter audit completeness |
| Collector market-data path | Running, waiting for auth | Fresh quotes |

---

## 7. Regulatory and broker requirements

This is an engineering dependency list, not a legal opinion. Source register: `docs/m4/M4_6_REGULATORY_COMPLIANCE_REGISTER.md`.

Blocking or externally confirmed items before any live order:

- tech-savvy retail eligibility and Kite terms undertaking
- static IP registered to the API key; order endpoints only
- client OPS at or below 5, never above the 10 OPS exchange ceiling without registration
- no fabricated exchange `algo_id`
- NFO order-type restrictions, including SL-M on options
- MARKET / IOC permission for this client algo
- market-protection values
- Zerodha RMS remains authoritative; client checks do not replace it
- written Zerodha confirmation on unattended automated placement (C12)
- daily logout / session expectations

QORVEX currently treats fully unattended order placement as not permitted until Zerodha confirms in writing to the owner.

---

## 8. Owner authorization boundaries

M9 implementation itself requires separate owner authorization. Even after implementation, the following remain independently gated:

1. Enable live broker authentication.
2. Restart engine, UI, collector, or supervisor.
3. Provision and verify static IP.
4. Provision the safety-gate attestation key.
5. Activate production PAPER OMS.
6. Enable `REAL_EXECUTION_AVAILABLE` / order mutation.
7. Enable `broker_cancel_all_enabled`.
8. Place, modify, or cancel any real broker order.
9. Enable NIFTY options functionality.

Authentication enablement must never enable order mutation. Market-data authentication must remain separate from order placement.

---

## 9. Recommended next step after owner review

Do not start M9.

The next safe owner decisions are:

1. Review the M7+M8 report.
2. Decide whether to authorize live read-only broker authentication.
3. Decide whether to authorize engine and UI restart so the new observational APIs and screens become the running system.
4. After genuine account and fresh market evidence are independently verified, decide whether to authorize M9 scaffolding with gates remaining False.

Until those decisions, QORVEX remains an observational system with execution disabled.
