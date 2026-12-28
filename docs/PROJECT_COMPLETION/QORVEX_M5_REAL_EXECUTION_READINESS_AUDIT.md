# QORVEX Milestone 5 — Real Zerodha Execution Readiness Audit

**Date:** 26 Dec 2026  
**Scope:** Audit and implementation plan only. No broker adapter was written. No execution gate was opened. No process was restarted. No credential, session, or `.kite/` content was read.  
**Verdict:** QORVEX is **not ready** for genuine Zerodha order execution. The order lifecycle, safety gate, rate limiter, mock broker, read-only Kite parsers, emergency-stop admission block, and audit chain are implemented and tested against simulated brokers. There is **no** production Kite adapter that places, modifies, or cancels orders. All four execution switches remain hard-coded False. Passing synthetic tests does not establish regulatory compliance.

Approved risk-profile file hash, independently recomputed for this audit:

`config/operator/desk_config.json` SHA-256 = `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

---

## 1. Existing architecture

QORVEX currently has three separate broker-facing layers. They must not be collapsed into one client.

| Layer | Role today | Mutates broker orders? |
|---|---|---|
| Market-data collector | Kite WebSocket / historical bars into process memory; loopback read on 127.0.0.1:8766 | No |
| Read-only broker access | `KiteBrokerReadClient` over a `read_only()` wrapped Kite client | No; mutating SDK calls raise |
| Order management | `OrderManagementSystem` against `BrokerOrderPort` | Only if the port is a real adapter **and** gates are open. The only port implementations are mocks. |

The live desk engine (`src/desk_ops/paper_engine_service.py`, `src/desk_ops/live_paper_app.py`) is an observational / legacy PAPER application. `LivePaperApplication.start()` refuses because Kite data may not enter simulation (`src/desk_ops/live_paper_app.py:371-376`). It does not construct a real OMS route.

The only production-shaped OMS assembly is the PAPER route, which wires `PaperVenueBroker` (a `DeterministicMockBroker` subclass) and paper margin/P&L providers (`src/execution/oms/paper_route.py:192-215`). That route is not a live Zerodha path, and production PAPER OMS activation remains prohibited.

Hard gates:

- `REAL_EXECUTION_AVAILABLE = False` — `src/execution/gates.py:13`
- `order_mutation_enabled()` returns that flag — `src/execution/gates.py:33-35`
- `BROKER_CANCEL_ALL_ENABLED = False`; `broker_cancel_all_enabled()` also requires mutation — `src/execution/gates.py:40-44`
- `LIVE_BROKER_AUTH_ENABLED = False` — `src/broker_auth/gates.py:9`
- `EXECUTION_MODE = "PAPER"`, `BROKER_EXECUTION = "disabled"` — `src/execution/gates.py:14-15`

OMS construction refuses any broker that is not a `DeterministicMockBroker` while mutation is disabled (`src/execution/oms/service.py:123-131`). Emergency cancel-all does the same unless `broker_cancel_all_enabled()` (`src/execution/oms/emergency.py:43-46`).

---

## 2. Implemented components

These are genuinely implemented in code. “Implemented” means the control exists; it does **not** mean it has been proven against the live broker.

| Component | Evidence | Nature |
|---|---|---|
| Execution gates | `src/execution/gates.py:13-44` | Hard-coded disabled |
| OMS state machine | `src/execution/oms/states.py:7-38` including `PARTIAL` and `UNCERTAIN` | Real lifecycle logic |
| Write-ahead submit, idempotency, duplicate open-entry refusal | `src/execution/oms/service.py:214-262` | Real, broker-agnostic |
| Timeout / transport → `UNCERTAIN`, no automatic retry | `src/execution/oms/service.py:7-8`, `:307-312`, `:596-617` | Real, broker-agnostic |
| Fill application from trades, partial fills | `src/execution/oms/service.py:346-360` | Real, depends on broker trade evidence |
| Rejected / cancelled / expired mapping | `src/execution/oms/service.py:361-364` | Real, depends on broker status |
| 25-modification cap | `src/execution/oms/service.py:64`, `:117` | Real |
| Order validation: NFO only, lot multiple, market protection, SL-M refused on options | `src/execution/oms/model.py:27-29`, `:134-182` | Real client-side checks |
| 20-character broker tag | `src/execution/oms/model.py:52-59` | Client tag, not exchange algo ID |
| Mandatory safety gate | `src/execution/execution_safety.py:262-308`; quote/spread `:487-506`; per-trade risk, daily loss, trades/day, positions, exposure, margin `:516-584` | Real logic; production providers missing |
| Central rate controller | `src/compliance/rate_control.py:39-48` (5 OPS client, 10 OPS exchange ceiling, 400/min, 5000/day) | Real client-side limiter |
| Egress-IP verifier | `src/compliance/egress_ip.py:1-9`, `:21-26` | Implemented; not wired into the only OMS route (`paper_route.py:199-203` passes no `egress_verifier`) |
| Emergency stop admission block | `src/compliance/emergency_stop.py:1-16`; gate check `execution_safety.py:387-390` | Admission stop implemented; broker cancel/flatten deferred |
| OMS hash-chained events | `src/execution/oms/store.py:68`, `:443-452` | Implemented |
| Compliance audit trail, 1825-day retention | `src/compliance/audit_trail.py:49`, `:167` | Implemented |
| Read-only Kite order/trade/position/history client | `src/integrations/kite/order_read.py:180-226` | Parser + SDK read calls; tests use mocks. No live call was made in this audit. |
| Authenticated client factory that wraps `read_only()` | `src/execution/kite_read_provider.py:143-171` | Implemented for reads |
| Session login, token exchange, profile verify | `src/integrations/kite/auth.py:112-183` | Implemented; desktop live auth remains gated |
| Account mismatch checks | `src/broker_auth/helper.py:181-189` | Implemented for login |
| Read-only SDK proxy | `src/operations/read_only_kite.py:12-21`, `:41-42` | Implemented |
| Deterministic mock broker | `src/execution/oms/mock_broker.py:71` | Simulation only |
| Paper venue | `src/execution/oms/paper_venue.py:111` | Simulation only |

---

## 3. Missing components

| Missing piece | Why it is missing |
|---|---|
| Real `BrokerOrderPort` that calls Kite `place_order` / `modify_order` / `cancel_order` | Repository search of `src/` finds those names only as forbidden surfaces or UI deny-lists. The port docstring states the only implementation is the mock (`src/execution/oms/broker.py:1-4`). |
| Live holdings reader | No `holdings(` call in `src/`. |
| Live funds / margins reader | No `margins(` call in `src/`. `MarginPort` is a protocol only (`execution_safety.py:230-233`). |
| Production `MarketDataPort`, `MarginPort`, `PnlPort` for the safety gate | M4.6 C8 records this as pending. The PAPER route supplies paper stand-ins (`paper_route.py:192-194`). |
| Egress verifier wired and owner static-IP config | Verifier exists; OMS requires it for a non-mock broker (`service.py:130-131`), but no production composition supplies it. |
| Broker cancel-all / flatten on emergency stop | `emergency_stop.py:4-6` marks tiers 2 and 3 deferred. |
| UI order entry, confirmation, live order book, trade book, funds, reconciliation | Positions screen is labelled read-only PAPER (`screens.py:1913`, `:1939`). |
| Owner attestation key and signed approval artefact | Gate requires HMAC attestation (`execution_safety.py:8-10`); key is not provisioned. |
| Written Zerodha confirmation on unattended API orders | M4.6 C12 remains blocking. |

Legacy modules (`src/execution/gateway.py`, `src/execution/paper_adapter.py`, `src/execution/mock_kite.py`, `src/compliance/algo_id.py`) are not the live order path. `algo_id.py:26` still allows only an 8-character tag, which conflicts with the OMS 20-character tag (`model.py:31`). The OMS path must remain authoritative; the legacy module must not be used for live orders.

---

## 4. Seventeen integration-gap findings

Status key: **ABSENT** = no genuine Kite implementation. **READ-ONLY PARTIAL** = read parser/client exists, not a mutation path. **OMS-ONLY** = lifecycle logic exists but has never been connected to Zerodha.

### 1. Place order — ABSENT
`BrokerOrderPort.submit` is defined at `src/execution/oms/broker.py:105`. The OMS calls the port after validation, admission, and rate control (`service.py:214-262`). No class implements `submit` by calling Kite `place_order`. `KiteBrokerReadClient` raises if it itself has `place_order` (`order_read.py:189-191`). The read provider wraps the SDK in `read_only()` (`kite_read_provider.py:168-170`), and `ReadOnlyKiteClient` refuses `place_*` (`read_only_kite.py:12-14`, `:41-42`).

### 2. Modify order — ABSENT
Port method: `broker.py:107-115`. OMS modify path exists (`service.py:407-419`) including the 25-mod cap. No Kite `modify_order` caller exists.

### 3. Cancel order — ABSENT
Port method: `broker.py:117`. OMS cancel exists (`service.py:536`). Cancel-all refuses non-mock brokers while the gate is closed (`emergency.py:43-46`). No Kite `cancel_order` caller exists.

### 4. Retrieve order book — READ-ONLY PARTIAL
`KiteBrokerReadClient.fetch_orders` calls `client.orders()` (`order_read.py:200-205`). The client is injected; this audit did not invoke Zerodha. The UI does not display a live broker order book (`screens.py:822` shows Order Book `UNAVAILABLE` on the dashboard path).

### 5. Retrieve individual order status — READ-ONLY PARTIAL
`fetch_order_history` calls `order_history(order_id)` (`order_read.py:221-226`). OMS `sync_order` consumes history through the port (`service.py:338-344`). There is no live adapter feeding that port.

### 6. Retrieve trade book — READ-ONLY PARTIAL
`fetch_trades` calls `trades()` (`order_read.py:207-212`). OMS fill accounting requires `fetch_order_trades` on the mutation port (`broker.py:123`), which the read client does not implement.

### 7. Retrieve positions — READ-ONLY PARTIAL
`fetch_positions` calls `positions()` and parses the `net` book (`order_read.py:162-177`, `:214-219`). Safety-gate exposure currently uses OMS store positions (`execution_safety.py:548-567`), not a live broker position snapshot.

### 8. Retrieve holdings — ABSENT
`BrokerReadPort` covers orders, trades, positions, and history only (`broker_read.py:22-40`). No holdings fetch exists. For NFO options, holdings are usually not the position source of truth; positions are. Holdings are still required if the account holds equity. Not implemented.

### 9. Retrieve available funds and margins — ABSENT
No `margins()` integration. The gate fails closed if margin is missing or stale (`execution_safety.py:575-584`), which is correct, but a live `MarginPort` does not exist. PAPER uses `PaperBuyingPower` (`paper_route.py:194`).

### 10. Broker-side execution reconciliation — OMS-ONLY
`OmsReconciliationService` compares the OMS book with a `BrokerReadPort` snapshot and never places orders (`oms/reconciliation.py:1-6`). The PAPER route reconciles against the paper venue (`paper_route.py:211-215`). A Kite read stack can be composed (`kite_read_provider.py:175-227`), but it is not the running desk’s order reconciler, and no live reconciliation was executed in this audit.

### 11. Partial-fill handling — OMS-ONLY
State `PARTIAL` exists (`states.py:10`). `_apply_status` advances fills only from de-duplicated trades and keeps the order working while broker `filled_quantity` exceeds recorded trades (`service.py:346-360`). This has been exercised against the mock broker, not Zerodha.

### 12. Rejected-order handling — OMS-ONLY
Broker `REJECTED` maps to OMS `REJECTED` unless trades are still outstanding (`service.py:361-362`). Definite broker refusal is `BrokerRejectedError` (`broker.py:38-39`). Mapping of real Kite rejection payloads and HTTP errors onto that exception is not implemented.

### 13. Duplicate-order prevention — OMS-ONLY
Same `client_order_id` with the same fingerprint returns `DUPLICATE`; a different payload raises `IdempotencyConflictError` (`service.py:221-225`). A second open entry on the same symbol and side is refused (`service.py:231-238`). Unresolved `SUBMITTED`/`UNCERTAIN` orders block new entries (`service.py:228-230`). This does not yet include broker-side tag lookup after a timeout, because there is no live adapter.

### 14. Network timeout and uncertain-order recovery — OMS-ONLY
Ambiguous outcomes become `UNCERTAIN` and are not retried (`service.py:7-8`, `:307-312`). Startup recovery never resubmits; it resolves from broker evidence (`service.py:596-600`). Without a live `fetch_order_history` / tag search, a real timeout cannot be closed.

### 15. Session-expiry handling — PARTIAL
Token errors become `KiteSessionExpiredError` (`auth.py:161-164`). Read composition fails closed when the session is missing (`kite_read_provider.py:155-158`, `:208-211`). Collector runtime auth failure is a market-data concern. There is no order-path rule yet that, on `TokenException` during place/modify/cancel, marks the order `UNCERTAIN` or refuses further mutation. Daily login remains a manual owner procedure (M4.6 C4).

### 16. Broker-side risk validation — NOT A QORVEX CONTROL
Zerodha RMS is external (M4.6 C8). QORVEX has a client-side gate, but it is not connected to live quotes, margins, or broker P&L. Broker RMS parameters for this account are unknown to the application. Client checks do not replace broker checks.

### 17. Complete execution audit trail — PARTIAL
OMS events are hash-chained (`store.py:443-452`). Compliance audit retention defaults to 1825 days (`audit_trail.py:49`). Safety-gate decisions are required to be audited (`execution_safety.py:210` area; M4.6 C8). A complete live trail also needs broker order ids, exchange timestamps, raw rejection text with secrets redacted, reconciliation discrepancies, and emergency-stop actions. Those records cannot be complete until a real adapter and live reconciliation exist. Off-host backup target is still an owner dependency (M4.6 C9).

---

## 5. Compliance readiness matrix

Guidance used: `docs/m4/M4_6_REGULATORY_COMPLIANCE_REGISTER.md`, which records the owner’s Zerodha/SEBI/NSE source set. This audit does not re-fetch those sources and does not treat forum replies as contractual. **A passing software test is not regulatory compliance.**

| Topic | A. In code | B. External broker config | C. Owner action | D. Further engineering |
|---|---|---|---|---|
| Tech-savvy retail eligibility and undertaking | Single-owner design; no third-party order path | Broker must hold the undertaking | Owner must decide eligibility and personally accept Kite terms §13 before static-IP registration (M4.6 C1–C2) | None that can substitute for the undertaking |
| Personal-account-only | Login refuses unexpected or changed account (`helper.py:181-189`) | API key bound to one client | Confirm NFO is enabled; keep credentials personal | Bind the future order adapter to the verified `user_id` on every session |
| Static IP registration | Egress verifier implemented, fail-closed (`egress_ip.py:1-9`) | IP must be registered on the API key | Provision static IP; register primary and optional secondary | Wire verifier into live OMS; require it before mutation (`service.py:130-131` already demands it for non-mock brokers) |
| Primary and secondary IP | `VERIFIED_PRIMARY` / `VERIFIED_SECONDARY` (`egress_ip.py:21-26`) | Both addresses, if used, must be registered | Declare the exact egress addresses, including IPv6 if that is how the host exits | Production observer for public egress IP; stale/mismatch refuses orders |
| Order frequency and 10 OPS | Client limiter 5 OPS, exchange ceiling 10, 400/min, 5000/day (`rate_control.py:42-47`); OMS consumes before broker call (`service.py:250-257`) | Broker enforces 10 OPS / 429 | Do not raise limits | Prove the limiter wraps the real adapter; rejected requests must still count |
| Algo order tagging | OMS 20-char tag (`model.py:52-59`). Tag is not an exchange algo ID (`model.py:56-57`) | Below 10 OPS, exchange registration is not required per the register’s reading; broker sends generic algo treatment | Do not exceed 10 OPS without registration | Do not send a fabricated `algo_id`. Retire or isolate legacy 8-char `algo_id.py:26` |
| Segment order-type restrictions | Exchange allowlist is NFO only (`model.py:29`); SL-M refused on option symbols (`model.py:173-174`) | Broker/exchange may reject additional types | Obtain written SL-M confirmation | Re-validate allowlist against current Kite order docs before enabling mutation |
| Market and IOC restrictions | MARKET and SL-M require market protection; LIMIT/SL must not carry it (`model.py:176-182`). IOC is currently an allowed validity (`model.py:28`, `:150-151`) | Confirm whether client algos may use MARKET and IOC on NFO | Owner decision: prefer LIMIT/DAY for first live stage | If IOC or MARKET is not permitted for this algo, refuse them in `validate_order_request` before any live order |
| Market protection | Required and range-checked (`model.py:38-39`, `:176-180`) | Broker rejects 0 and out-of-range values | None beyond accepting the rule | Real adapter must send `market_protection` exactly as validated |
| Broker RMS | Client gate exists; broker RMS is not visible to QORVEX | Zerodha RMS remains authoritative for funds, exposure, and bans | Learn account RMS limits from the broker | Live margin and position providers; never assume a client pass means the broker will accept |
| Exchange and API requirements | OAuth login path exists; no TOTP automation found in prior register search | Daily manual login; API use in India; static IP for order endpoints | Manual login each trading day; written answers on unattended orders (M4.6 C12) | Order adapter must fail closed on expired session; no unattended placement until C12 is answered in writing |

Blocking external items before any live order: eligibility and undertaking, static IP, host decision, and written Zerodha confirmation on automated placement.

---

## 6. Security findings

1. **Order mutation is unreachable by construction today.** Gates are constant False (`gates.py:13`, `:40`; `broker_auth/gates.py:9`). Non-mock OMS construction raises `ExecutionDisabledError` (`service.py:123-125`).
2. **Read clients cannot place orders.** `read_only()` blocks `place_`, `modify_`, `cancel_`, `exit_`, and session mutation (`read_only_kite.py:12-21`).
3. **Authenticated client acquisition is shared with market data, which is acceptable only if the execution process receives a non-read-only client through a separate, gated factory.** Today `AuthenticatedKiteClientProvider.client_factory` always returns a read-only client (`kite_read_provider.py:168-170`). The future order adapter must not reuse that read-only factory, and the collector must never receive a mutable client.
4. **Secrets stay out of this audit.** Token store paths may be configured; contents were not opened. The read stack status exposes only whether a path is set (`kite_read_provider.py:55-57`).
5. **Account identity is checked at login, not continuously on the order path.** `helper.py:181-189` compares profile `user_id` with the stored session, optional expected account, and previous account. The future adapter should refuse mutation if the live profile `user_id` differs from the confirmed account.
6. **Desktop live authentication remains disabled** (`broker_auth/gates.py:9`). Collector authentication is a separate owner-operated CLI path and must stay separate from order placement.
7. **Egress verification is optional on the gate unless a verifier is injected** (`execution_safety.py:278`, `:395-400`). For a real broker the OMS constructor requires the verifier (`service.py:130-131`). That requirement must stay mandatory.
8. **UI deny-lists exist** for `place_order`, `modify_order`, and `cancel_order` (`desktop_app/boundary.py:100-102`, `live_paper_app_server.py:454-458`). These are defence in depth, not a broker adapter.
9. **Attestation key is not provisioned.** Until it is, the safety gate cannot be honestly armed for live entries.
10. **Loopback market-data authentication (M4B) does not authorise orders.** Port 8766 remains a market-data channel only.

Unintended order placement is currently prevented by absent adapter + closed gates + read-only proxies + OMS mock-only construction. Those controls must remain in force through Stages 1–4 below. Opening a gate is a separate owner decision after acceptance, not part of implementation.

---

## 7. UI changes required

Current UI is an observational terminal with legacy PAPER branding.

| Area | Current evidence | Required change |
|---|---|---|
| Mode branding | `main_window.py:217` `PAPER MODE`; `:348` “PAPER mode only”; `screens.py:1013` “PAPER EXECUTION”; `:1019` Start PAPER; `:1965` “PAPER / Simulated” | Replace with observational / execution-disabled / live-execution states. Do not show PAPER as an available production mode. |
| Broker connection | Header pills cover market, feed, collector, DB, supervisor, engine (`main_window.py:219-224`). No broker-session pill. | Show session present/expired, verified account mask, and read-only vs mutation-disabled. Never show tokens. |
| Account information | Not a dedicated live account panel | Masked client id, broker, segments, funds. No API key or token. |
| Order entry | No live order ticket | Only after Stage 4, and only behind confirmation. First live stage should be owner-confirmed LIMIT orders, not autonomous entry. |
| Order confirmation | Risk confirm exists (`screens.py:1018`) but confirms PAPER risk, not a broker order | Separate “confirm this live order” step showing symbol, side, qty, type, price, protection, tag, and risk result. |
| Open positions | Read-only PAPER positions (`screens.py:1913`, `:1939`) | Broker positions, reconciled to OMS, with stale/unavailable states. |
| Order book | Dashboard order book unavailable (`screens.py:822`) | Live broker order book, read-only until mutation is approved. |
| Trade book | Not present as a broker trade book | Broker trades, matched to OMS fills. |
| Execution history | PAPER trade history (`screens.py:555`) | OMS events plus broker acknowledgements and rejections. |
| Risk status | Risk screens exist; runtime confirm is session-scoped | Show approved file hash separately from runtime fingerprint; show gate refusals. |
| Emergency stop | No UI emergency-stop control found in `src/qorvex_ui` | Owner control that activates the persistent stop. Broker cancel-all stays disabled until its own gate. |
| Reconciliation | Not a live broker reconciliation screen | Last recon outcome, blocking discrepancies, no force-clear. |

Components that still imply production paper trading is available include Start/Stop PAPER controls (`screens.py:1019-1022`), PAPER workspace copy (`screens.py:1038`, `:1150`, `:1347`), and PAPER equity/history labels (`screens.py:467`, `:555`). Those must be relabelled or removed from the operator path. The engine already refuses Kite-fed PAPER start (`live_paper_app.py:371-376`); the UI must not suggest otherwise.

The UI must remain a reader of engine state. It must not gain a broker client or order-placement code.

---

## 8. Proposed implementation architecture

```
Owner manual login (existing CLI)
        |
        v
LocalTokenStore  ---- read-only factory ----> market data collector
        |                                 \-> KiteBrokerReadClient (orders/trades/positions/history)
        |
        +---- gated mutable factory (new, not built) ----> KiteBrokerOrderAdapter
                                                              |
                                                              v
                                                     BrokerOrderPort
                                                              |
                     ExecutionSafetyGate + rate controller + egress verifier
                                                              |
                                                              v
                                                     OrderManagementSystem
                                                              |
                                              hash-chained OMS store + audit trail
                                                              |
                                                              v
                                                     Engine HTTP API (sole writer)
                                                              |
                                                              v
                                                     QORVEX UI (read + owner commands)
```

Rules for the future adapter:

- Implement `BrokerOrderPort` only. Do not expose the raw Kite client to the UI or collector.
- Map Kite errors to `BrokerRejectedError`, `BrokerRateLimitedError`, `BrokerTimeoutError`, and `BrokerTransportError` (`broker.py:38-50`).
- Send validated `market_protection`, product, validity, and the 20-character tag.
- On timeout, return uncertainty; let OMS mark `UNCERTAIN` and reconcile by tag / order history. Never retry place automatically.
- Keep `order_mutation_enabled()` and `REAL_EXECUTION_AVAILABLE` False until a later owner-approved activation milestone.
- Reuse `ExecutionSafetyGate`, `CentralOrderRateController`, egress verification, emergency stop, and reconciliation. Do not create a second order path.

Risk inputs for live admission, without changing the approved profile:

| Risk input | Current source | Live source required |
|---|---|---|
| Available funds / margin | Protocol only; PAPER stand-in | Kite margins, freshness-bounded |
| Required margin | Protocol only | Broker margin for the exact order |
| Position exposure | OMS store + quotes (`execution_safety.py:554-572`) | Broker positions reconciled to OMS |
| Open positions / max open positions | OMS store (`:548-552`) | Same, after reconciliation CLEAN |
| Daily realised P&L | `PnlPort.realised_loss_today` (`:529-533`) | Broker day P&L or reconciled fills; unknown refuses |
| Unrealised P&L | Not part of the daily-loss check | Must be defined explicitly; today only realised loss is gated |
| Per-trade risk | Stop distance × qty vs `per_trade_risk` (`:522-527`) | Same formula; profile unchanged |
| Stop-loss freshness | `stop_freshness_seconds` is in the approved profile but **not referenced** in `execution_safety.py` | Must be enforced before live entry, using the existing approved value 300 |
| Max spread / quote freshness | `:501-506` | Live option quote port |
| Max daily loss / trades per day | `:529-546` | Same limits from the pinned profile |

The approved file and hash must not change.

---

## 9. Five-stage implementation sequence

Gates stay False through all five stages. Stage completion is not permission to trade.

### Stage 1 — Read-only broker account view
Build live read providers for orders, order history, trades, positions, and margins, using the existing read-only client factory. Add holdings only if the account needs them. Surface connection state and masked account id to the engine API.

**Acceptance:** With a owner-authenticated session, the engine can display broker order book, trades, positions, and funds. Mutating SDK calls still raise. No order is placed. Gates remain False. Risk hash unchanged.

### Stage 2 — Production safety providers, still no mutation
Implement live `MarketDataPort`, `MarginPort`, and `PnlPort`. Wire egress-IP verification and reconciliation status into a non-trading safety evaluation. Enforce `stop_freshness_seconds`. Keep the OMS broker as a mock or absent.

**Acceptance:** A synthetic and a read-only live evaluation refuse on stale quote, wide spread, unknown margin, dirty reconciliation, IP mismatch, emergency stop, and profile-hash mismatch. No broker order call exists on this path.

### Stage 3 — Real adapter in a disconnected harness
Implement `KiteBrokerOrderAdapter` behind `BrokerOrderPort`, tested only with a fake Kite SDK. Map place/modify/cancel, errors, tags, and market protection. Do not construct it from the running engine.

**Acceptance:** Harness tests cover reject, partial fill, timeout-before-ack, timeout-after-ack, duplicate client id, session expiry, and rate-limit refusal before the fake SDK is called. Production engine still cannot import a live mutation path. Gates remain False.

### Stage 4 — Engine integration, mutation still disabled
Compose OMS + safety gate + real adapter factory in the engine, but leave construction refused while `order_mutation_enabled()` is False. UI shows broker state, reconciliation, and emergency stop. Remove or quarantine PAPER start as a production action.

**Acceptance:** Engine startup with gates False never calls place/modify/cancel. UI shows REAL EXEC DISABLED. Attempting to start mutation without gates fails closed. Collector remains unable to place orders. Risk hash unchanged.

### Stage 5 — Owner-gated activation rehearsal
Only after Stages 1–4, external compliance actions, and written owner approval: a separately authorised milestone may consider enabling gates. This audit does not authorise that milestone.

**Acceptance for any future activation:** static IP verified, manual session valid, expected account matched, reconciliation CLEAN, emergency stop clear, owner confirmation recorded, first orders LIMIT with explicit confirmation, rate limits enforced, audit chain verified, and an immediate rollback that sets all four switches False.

---

## 10. Acceptance criteria summary

| Stage | Must be true before the next stage |
|---|---|
| 1 | Live reads work or fail closed; mutation impossible |
| 2 | Safety refusals proven on live-shaped inputs; profile hash unchanged |
| 3 | Adapter behaviour proven on fakes; no production wiring |
| 4 | Running engine cannot mutate; UI no longer implies PAPER production |
| 5 | Not in scope of M5; requires new owner approval and external compliance closure |

---

## 11. Testing strategy

- Synthetic tests only for adapter logic, using a fake Kite client. No live order, including “tiny” live orders, in engineering tests.
- Keep `scripts/run_isolated_tests.py`, DSN withheld, protected paths blocked.
- Reuse existing suites as regression: OMS, safety gate, rate control, read-only Kite proxy, emergency stop, audit chain.
- New tests required later: error mapping, timeout uncertainty, tag recovery, margin staleness, egress mismatch, account mismatch on the order path, UI absence of order APIs.
- A live read-only smoke, if the owner later authorises it, may call orders/trades/positions/margins only. It must assert that place/modify/cancel were not called.
- Do not treat green tests as compliance evidence.

---

## 12. Remaining external dependencies

1. Owner eligibility judgement and Kite §13 undertaking.
2. Static IP provisioning and developer-console registration; optional secondary IP.
3. Production host decision.
4. Written Zerodha answers on unattended orders, SL-M for options, and hosting.
5. Daily manual Kite login.
6. NFO segment enabled on the personal account.
7. Owner-provisioned attestation key.
8. Off-host audit backup target and a manual emergency procedure (cancel and flatten on Kite Web/app if the API path is unavailable).
9. Explicit later approval before any gate is changed.

---

## Safety confirmation for this milestone

Verified from source, not by enabling anything:

- `REAL_EXECUTION_AVAILABLE = False` (`src/execution/gates.py:13`)
- `order_mutation_enabled()` is `bool(REAL_EXECUTION_AVAILABLE)` (`src/execution/gates.py:33-35`)
- `LIVE_BROKER_AUTH_ENABLED = False` (`src/broker_auth/gates.py:9`)
- `BROKER_CANCEL_ALL_ENABLED = False` (`src/execution/gates.py:40`)
- Risk file SHA-256 = `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

No orders were placed. No gate was edited. Collector code, risk settings, databases, and `.kite/` were not modified.

**Stop. Implementation has not begun. Owner review is required before any further stage.**
