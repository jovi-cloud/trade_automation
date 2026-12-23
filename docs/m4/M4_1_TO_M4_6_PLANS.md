# QORVEX Programme — Real-order readiness plans (M4.1 to M4.6)

Detailed, dependency-ordered plans prepared alongside M4.0. **None of M4.1–M4.6 is implemented or authorised here.**
Each milestone requires separate owner authorisation before coding, and any change to the collector import closure
requires a scope review and an approved restart window. Real execution stays disabled throughout M4.1–M4.6.

## Dependency order

```
 M4.0 In-app Kite auth (implemented, mock-tested, not activated)
   │
   ▼
 M4.1 Operational reliability (collector/supervisor state, alert dedup, log I/O, sleep, Windows shutdown)
   │   ↳ prerequisite for trustworthy market-data health & safe restarts
   ▼
 M4.2 Order Management System (transition table, 20-char tag, modify/cancel, exit lifecycle, wall-clock timeout)
   │   ↳ prerequisite for pre-trade & safety controls to govern every order
   ▼
 M4.3 Risk & execution safety (mandatory gateway route, fail-closed approval, emergency-stop persistence,
   │   broker margin/quote/instrument checks, KiteConnect mutation barrier)
   ▼
 M4.4 Reconciliation & recovery (order/position reconciliation on all paths, stranded-order resolution,
   │   crash recovery, atomic audit, unexpected-order handling)
   ▼
 M4.5 End-to-end verification (synthetic fixtures, mock broker, failure injection, full lifecycle & risk bounds)
   │
   ▼
 M4.6 Compliance & broker readiness (SEBI/NSE/Zerodha static IP, 10 OPS, market_protection, tagging,
       broker controls, eligibility, owner sign-off — external & legal/operational checks)
```

M4.6 external research and Zerodha account/static-IP preparation can start in parallel with M4.2–M4.5, but real
execution cannot be considered until M4.1–M4.6 are all complete and separately authorised.

---

## M4.1 — Operational reliability

**Goal:** make collector/supervisor state truthful, bounded in I/O, resilient to laptop sleep, and clean to shut
down on Windows. *Note:* edits `src/monitoring/*` (in the collector import closure) ⇒ requires scope review +
approved supervisor/collector restart to activate.

1. **Collector state reporting & stale-evidence recovery:**
   - Supervisor writes an atomic `logs/nifty_collector_supervisor_state.json` every state change / heartbeat:
     `supervisor_state`, `collector_pid`, `collector_running`, `last_fresh_status_at`, `auth_state`, `db_state`,
     `restart_attempts`, `updated_at`.
   - UI `COL` / `SUP` / `DB` badges read this state file plus status-log age (not the supervisor lock alone):
     `WAITING_FOR_DB` / `BACKOFF_WAIT` / crashed child ⇒ `COL: STOPPED`, never `RUNNING`.
   - Separate `AUTH` badge from M4.0 offline status; `DB` badge from readiness probe, not collector persistence.
   - Replace `boundary.py`'s full-history `RECOVERY_FAILED` scan with the supervisor state file; add a bounded
     recovery/cooldown or explicit operator reset so `RECOVERY_FAILED` is not silently stale.
   - Cache supervisor `_auth_probe` (e.g. 60–300 s TTL, 10 s timeout, distinguishing `KiteNetworkError` from
     `KiteSessionExpiredError` so a transient network blip does not park in `WAITING_FOR_AUTH` and force-restart).
2. **Alert deduplication:**
   - Transition-based emission in `OperationalFeedMonitor` (emit on state entry/exit, plus a low-rate reminder e.g.
     every 15 min while active) instead of every 5-second poll.
3. **Efficient status-log and alert-log reading:**
   - Supervisor `fresh_status_summary` tracks the last-read byte offset incrementally instead of re-reading from
     launch offset every poll; `latest_status_summary` and `boundary.py` alert reader use bounded tail reads; add
     daily/size log rotation.
4. **Market-data freshness and persistence:**
   - Enforce status-log age across all consumers (UI telemetry, `collector_liveness`, paper feed admission).
   - Graceful Windows shutdown: replace `Stop-Process` / `Popen.terminate()` with a stop-signal file or
     `CTRL_BREAK_EVENT` (with bounded fallback) so `collector_cli` flushes candles and writes `final_status` and
     the supervisor never orphans the collector. Atomic exclusive-create lock file.
5. **Laptop sleep / resume recovery:**
   - Detect monotonic vs wall-clock jump (> 30 s) in both supervisor and collector: reset stale-tick / startup
     grace windows on resume, avoid burning `max_restarts` during sleep, re-check token expiry before restarting.
6. **UI/engine hygiene (optional split):** remove UI-side `evaluate_live_nifty_intelligence(record_history=True)`
   fallback writes so the engine is strictly the sole writer; pass `--confirm-live-market-data-paper` consistently
   or surface the confirmation cleanly.

**Verification:** synthetic supervisor/collector/UI tests for `WAITING_FOR_DB` badge accuracy, transition-only
alerts, incremental offset reading, simulated clock jump (sleep), graceful stop without orphan, cached auth probe.

---

## M4.2 — Order Management System (OMS)

**Goal:** complete the order state machine and lifecycle in `src/execution/` (mock/paper only; `REAL_EXECUTION_AVAILABLE`
remains `False`).

1. **Enforced state machine (`ledger.py`):**
   - Full states: `AUTHORISED, SUBMITTED, ACKED, PARTIAL, FILLED, PENDING_MODIFY, PENDING_CANCEL, CANCELLED,
     REJECTED, EXPIRED, UNCERTAIN`.
   - Explicit transition table enforced inside `apply_broker_update` (and every mutation): terminal states
     (`FILLED, CANCELLED, REJECTED, EXPIRED`) cannot be overwritten; monotonic `filled_qty` never decreases;
     `exchange_order_id` and `exchange_timestamp` persisted.
2. **Broker-compatible correlation ID:**
   - Replace the 30-char `ENTRY:OPT-<20hex>` tag with an alphanumeric ≤ 20-char `broker_tag` (Kite Connect v3
     `tag` limit: alphanumeric, max 20 chars) mapped 1:1 to `client_order_id` in `broker_orders`.
3. **Request / ack / fill / reject / timeout / ambiguous-ack lifecycle:**
   - Wall-clock timeout around `adapter.submit` (not relying on the adapter to raise `TimeoutError`); timeout or
     transport error ⇒ `UNCERTAIN`, never auto-retried, admissions blocked until reconciled.
   - Partial fills accumulate trades with idempotent `trade_id` deduplication; rejections record broker reason.
4. **Modify, cancel and exit lifecycle:**
   - `ExecutionPort` + `ExecutionGateway` support `modify`, `cancel` and `EXIT` orders (position-closing orders
     must be permitted even when new entries are blocked, e.g. under emergency stop).
   - Enforce Zerodha's 25-modifications-per-order ceiling before submitting a modify.
   - `MARKET` / `SL-M` orders carry mandatory non-zero `market_protection` (per 2026 SEBI/Zerodha rules).
5. **Position updates:**
   - Position model updated strictly from verified fills (partial and full), never from ACKs; supports entry,
     partial exit, full exit and flat state.

**Verification:** unit + property tests over every legal/illegal state transition, duplicate submission, partial-fill
sequence, timeout→`UNCERTAIN`, modify/cancel, exit under entry-block, 20-char tag round-trip.

---

## M4.3 — Risk & execution safety

**Goal:** make deterministic risk and safety controls mandatory, fail-closed, and impossible to bypass.

1. **Mandatory gateway route:** wire `ExecutionGateway` into the default PAPER execution path (`pipeline.py`,
   `runtime.py`, `live_paper_app.py`) so no live or paper admission bypasses OMS, rate control, emergency stop,
   governance and audit.
2. **Fix fail-open & integrity bugs:**
   - `trade_decision_engine.py:96`: default `owner_approved` to `False` when absent.
   - Verify `risk_profile_id` matches the recomputed SHA-256 of the config on load; require explicit owner
     approval metadata (actor, timestamp, hash) instead of auto-setting `owner_approved=True` on save.
3. **Pre-trade validation suite (fail-closed):**
   - Capital, per-trade risk, total exposure, daily loss limit, open-position limit, lot-size rounding.
   - Quote freshness (reject stale ticks/candles), instrument validation (active NFO contract, expiry, freeze
     quantity, tick size, circuit/LPP sanity), broker available margin check (`GET /user/margins/equity` in mock
     broker; fail closed if unavailable).
4. **Emergency stop hardening:**
   - Fix `EmergencyStopController` silent reset on deleted/recreated DB (e.g. sentinel/manifest check or
     fail-closed on freshly initialised DB when an active session expects an existing stop file; tie into audit).
   - Unify or explicitly link the desk `PAUSE` control and the compliance `EmergencyStopController`; expose
     operator activate/recover commands with human-actor audit.
5. **Technical mutation barrier:**
   - Wrap `KiteConnect` in a read-only proxy for all non-OMS callers (collector, historical, instruments,
     settlement, broker_read) so `place_order`/`modify_order`/`cancel_order` do not exist on their client objects.

**Verification:** negative tests proving every risk/margin/freshness/instrument/stop check fails closed; test
that deleting the emergency-stop DB cannot silently resume admissions; test that non-OMS clients cannot call
order methods.

---

## M4.4 — Reconciliation & recovery

**Goal:** guarantee local state and broker state converge after any crash, timeout or external intervention.

1. **Order & position reconciliation on all active paths:**
   - Run `OrderReconciliationEngine` on schedule and on startup/recovery; remove or deprecate the unused
     duplicate `ExecutionGateway.report_reconciliation` API.
   - Match by `broker_order_id` and ≤ 20-char `broker_tag`.
2. **Crash recovery & uncertain-state resolution:**
   - Startup scan for `SUBMITTED` / `UNCERTAIN` / `PENDING_CANCEL` / `PENDING_MODIFY` orders; reconcile against
     broker orders + trades + positions before admitting any new order.
   - Explicit operator-approved resolution workflow for `LOCAL_ORDER_MISSING_FROM_BROKER` (order never reached
     the broker, e.g. dropped before TCP send): requires fresh broker snapshot confirming absence + human actor
     + audit event before clearing the admission block.
3. **Unexpected orders & positions:**
   - Broker order or position not in local ledger ⇒ flag `UNEXPECTED_BROKER_STATE`, block new entries, surface
     in UI and audit trail; never silently adopt or auto-close.
4. **Audit trail atomicity & integrity:**
   - Persist ledger update and audit event together (or via an outbox in the same SQLite transaction) with error
     handling; document tamper-evidence limits of unkeyed hash chains and optional keyed MAC / off-host export.

**Verification:** crash-injection tests (kill after submit before ACK, kill after ACK before ledger write,
network drop during submit), unexpected broker order/position tests, stranded-order operator resolution test.

---

## M4.5 — End-to-end verification

**Goal:** prove the entire 9-layer stack under synthetic fixtures and fault injection before any compliance
sign-off.

1. **Deterministic mock broker:** simulates Zerodha order book, trades, positions, margins, partial fills,
   rejections, 429 rate limits, latency/timeouts, `market_protection` rejection, static-IP rejection, and
   06:00 IST session expiry.
2. **Full lifecycle scenarios:** auth → pre-trade risk → submit → ACK → partial fill → fill → position update →
   exit → reconciliation → audit chain verification.
3. **Failure injection:** helper crash, callback timeout, token expiry mid-session, collector stale ticks,
   DB outage, submit timeout→`UNCERTAIN`→reconcile, duplicate signal, emergency stop during open position,
   restart mid-flight.
4. **Risk-boundary verification:** exact boundary tests at max daily loss, max exposure, max positions, stale
   quote, insufficient margin, rate-limit ceiling.

**Verification:** full isolated test suite green, zero protected-path violations, reproducible evidence report.

---

## M4.6 — Compliance & broker readiness (Indian retail algo & Zerodha)

This plan separates **verified official requirements** (checked against SEBI circulars, NSE operational
modalities, and Zerodha Kite Connect v3 documentation) from **unresolved questions** that must be confirmed
directly with Zerodha / the exchange / legal-compliance review before any real order is ever permitted.

*Self-developed strategies below 10 orders/second are NOT exempt from compliance.* Even below the registration
threshold, static IP, OAuth + 2FA, daily logout, algo tagging, market protection, broker RMS and rate limits
still apply.

### Verified requirements (from official sources)

1. **Regulatory basis & effective date:** SEBI circular `SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/0000013` (4 Feb 2025,
   *Safer participation of retail investors in Algorithmic trading*), extended via SEBI circular (Sep 2025) to
   mandatory applicability across all brokers from **1 April 2026**, with NSE operational modalities
   (`INVG67858`).
2. **Mandatory static IP whitelisting for order placement:**
   - Required for **all** API-based order placement regardless of order rate (even < 10 OPS). Orders from an
     unregistered egress IP are rejected.
   - Up to two static IPs (primary mandatory, secondary optional) registered in the Kite Connect developer
     console; applies at developer-account level; IPv4 and IPv6 supported (must match actual egress IP).
   - At most **one** static-IP change per calendar week. Family-only sharing (spouse, dependent children,
     dependent parents) with written/2FA broker consent; sharing outside family risks account/API suspension.
   - Non-order endpoints (WebSocket market data, order book, positions) remain accessible from any IP.
3. **Order frequency & registration threshold (TOPS):**
   - Threshold Order Per Second (TOPS) = **10 orders/second** per trading account / exchange (broker server
     clock second). Below 10 OPS, self-developed retail algos do not require exchange strategy registration and
     receive a generic exchange algo ID (e.g. NSE generic ID `99999`, BSE `9999999999999999`); above 10 OPS,
     exchange registration and a unique algo ID are mandatory.
   - Zerodha API limits: **10 req/s** order placement (429 on breach), **400 orders/minute**, **5,000 orders/day**
     (invalid/rejected requests count toward the cap), **25 modifications/order**, **1 req/s** quote, **3 req/s**
     historical.
4. **Order tagging & market protection:**
   - All API algo orders are tagged as `Algo` by the broker/exchange; Kite `tag` is alphanumeric, max **20
     characters**.
   - Unprotected `MARKET` and `SL-M` orders (`market_protection=0`) are rejected; a non-zero
     `market_protection` (1–100% or `-1` auto) is mandatory. Subject to exchange LPP / circuit limits.
   - Order slicing capped at ≤ 10 slices to respect the 10 OPS ceiling.
5. **Authentication & session rules:**
   - OAuth with 2FA only; all API sessions must be logged out daily before the next trading day (Kite access
     tokens expire at **06:00 IST** next day unless invalidated earlier via `DELETE /session/token` or master
     logout).
   - `api_secret` must never be embedded in a client-side app; `access_token` must never be exposed.
6. **Broker controls & permissions:**
   - Broker acts as principal, enforces RMS checks, restricted order types/contracts, and kill/reject controls.
   - Account must have the target segments (`NFO`, `NSE`), products (`NRML`/`MIS`), and order types enabled
     (visible in `GET /user/profile`).

### Unresolved questions (must be verified before any live activation)

1. **Zerodha API terms & personal-use eligibility:** confirm current Kite Connect paid-plan terms, commercial
   redistribution restrictions, and whether the owner's account + app type (Connect vs Personal) has order
   placement enabled for `NFO` options.
2. **Exact exchange algo-ID / tag obligations for self-developed < 10 OPS algos on Zerodha:** confirm whether
   Zerodha automatically attaches the generic exchange algo ID on the broker side or requires any client-side
   header/field or console declaration.
3. **Egress static IP architecture:** confirm whether the trading engine will run on a static-IP VPS/ISP/VPN
   (a residential laptop IP changes and cannot be updated more than once per calendar week), and confirm IPv4 vs
   IPv6 egress consistency.
4. **Restricted contracts / order types / segments:** confirm current NSE/SEBI restrictions on retail algo orders
   for NIFTY weekly/monthly options (e.g. IOC/SL-M/market-order rules, freeze quantities, expiry-day rules).
5. **Broker-side kill switch & audit retention:** confirm Zerodha's current kill-switch / API-revocation workflow
   and whether any additional client-side record retention beyond the 5-year audit trail is required.
6. **Token revocation on disconnect & Windows token-file ACL/DPAPI:** decide whether M4.6 requires calling
   `DELETE /session/token` on disconnect and migrating `.kite/session.json` to DPAPI/Windows ACLs (requires
   collector closure review).
