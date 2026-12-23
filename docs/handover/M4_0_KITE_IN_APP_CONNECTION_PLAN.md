# M4.0 handover plan: in-app Zerodha Kite authentication and market-data connection

Status: **PLAN ONLY — not started.** Implementation waits for the owner's explicit approval after the M3.5 review.
Real execution and order mutation stay disabled throughout M4.0; nothing in this milestone places, modifies or
cancels orders, enables options access, or changes risk configuration.

## 1. Milestone

- ID: **M4.0 — In-app broker session and market-data connection management**
- Goal: the operator can see the Kite session state in the QORVEX desktop UI, start the official Kite Connect login
  from the UI (completing Zerodha login and 2FA personally in the system browser), and see the collector pick up the
  new session — without a terminal, without QORVEX ever seeing the password or 2FA, and without the UI running
  trading logic or writing engine state.

## 2. What exists today (reusable)

| Component | Location | Reuse |
|---|---|---|
| Official login URL, token exchange (`generate_session`, SHA-256 checksum computed by the library), profile verification, session status | `src/integrations/kite/auth.py` `KiteAuthService` | Call as is (do not edit) |
| Localhost-only callback server (exclusive bind, expected path, success / cancelled pages) | `src/integrations/kite/callback.py` `KiteCallbackServer` | Call as is |
| Config: API key / secret from `.env`, callback `127.0.0.1:8000/callback`, token store `.kite/session.json` | `src/integrations/kite/config.py` `load_kite_config`, `KiteAuthConfig` | Call as is |
| Atomic token store (temp file + `os.replace`, chmod 600 where supported, never stores secret or request token) | `src/integrations/kite/storage.py` `LocalTokenStore`, `KiteSession` | Call as is |
| Redaction of tokens / secrets in errors | `src/integrations/kite/redact.py` | Use for every message shown in the UI or logs |
| CLI login and verify-only | `python -m src.integrations.kite [--verify-only]`; runbook `docs/operations/P8_KITE_AUTHENTICATION_RUNBOOK.md` | Behaviour reference; keep working |
| Collector (reads `.kite/session.json` on start), supervisor (restarts the collector from on-disk code) | `src/integrations/kite/collector_cli.py`, `src/monitoring/supervisor_cli.py` | Unchanged; M4.0 only signals / observes |
| UI status pills (`COL`, `FEED`, `SUP`), System & Monitoring screen, boundary command channel | `src/qorvex_ui/main_window.py`, `screens.py`, `src/desktop_app/boundary.py` | Extend with a read-only session panel and two commands |

**Collector import closure (hard constraint).** `collector_cli` imports `auth`, `config`, `errors`, `storage`,
`redact`, `historical`, `live_feed`, `live_quality`, `persistence`, `reconciler` and (through `auth`) `callback`.
Editing any of them changes what the supervisor loads on its next collector restart, so M4.0 must **not modify
them** unless the owner approves a coordinated collector restart. New code lives in a new package that only
imports them.

## 3. Architecture

```
QORVEX UI (PySide6)                     New: src/broker_session/                 Existing (unchanged)
┌───────────────────────────┐  read   ┌────────────────────────────────┐  calls  ┌──────────────────────┐
│ Broker Session panel       │◄───────│ BrokerSessionStatus (read-only)│────────►│ KiteAuthService       │
│  state, user id (masked),  │        │  - token file present / age     │         │ LocalTokenStore       │
│  expires 06:00 IST, feed   │        │  - verify via profile() (rate-  │         │ KiteCallbackServer    │
│ [Connect to Kite] button   │ command│    limited, background thread)  │         └──────────────────────┘
│ [Verify session] button    │───────►│ LoginCoordinator                │  opens  ┌──────────────────────┐
└───────────────────────────┘        │  - single-flight lock           │────────►│ System browser:       │
        ▲                              │  - runs authenticate() in a     │         │ kite.zerodha.com login │
        │ status only                  │    worker, timeout 300 s        │         └──────────────────────┘
        │                              │  - writes nothing but the token │
┌───────┴───────────────────┐        │    store (via LocalTokenStore)  │
│ Supervisor / collector     │◄─file──└────────────────────────────────┘
│ (observes new token, own   │  .kite/session.json (atomic replace)
│  restart policy)           │
└───────────────────────────┘
```

- **Separation:** the UI shows state and sends two supervisory commands (`BROKER_LOGIN_START`,
  `BROKER_SESSION_VERIFY`) through the existing boundary; it never handles the token, the secret or the request
  token. The engine remains the sole writer of decisions and execution state.
- **Process placement:** the login runs in the desktop process's background worker (it needs the local browser
  and the localhost callback). Alternative for review: run it in a small separate helper process launched by the
  UI, which isolates the API secret from the UI process; recommended if the owner prefers stricter isolation.
- **Recommended: the helper process.** Running the exchange in the UI process puts `KITE_API_SECRET` in UI memory,
  and the `src.integrations.kite` package `__init__` eagerly imports the whole data stack (including `live_feed`,
  KiteTicker and Twisted), so any import of `auth` from the UI loads all of it. A short-lived helper process
  (launched by the UI, talking back over stdout JSON with redacted fields only) avoids both. If the in-process option
  is chosen, the import must be lazy and confined to the login worker.
- The existing callback success page says "return to the terminal"; `callback.py` is in the closure, so the helper
  should either accept that wording for M4.0 or serve its own page via a new server class outside the closure.
- `session_status()` / the CLI return the unmasked `user_id`; handoff docs forbid displaying or recording account
  identifiers, so the new status layer must mask it before anything reaches the UI or logs.
- **Not in the engine HTTP API.** `live_paper_app_server.py` serves unauthenticated localhost POSTs (including
  `/api/shutdown`); adding login / token endpoints there would let any local process trigger a broker login or a
  token write. Keep the flow in the desktop process (or the helper), with the command allow-list in the boundary.
- New package location: `src/desk_ops/` is outside the collector / supervisor closure (verified statically: the
  closure has ~100 modules covering `src.integrations.kite`, `src.monitoring`, `src.desk_control`); `src/broker_session/`
  is equally safe. Either works; keep it out of `src.monitoring` and `src.desk_control`.

## 4. Secure authentication flow (official Kite Connect v3)

1. Operator clicks **Connect to Kite**. `LoginCoordinator` takes a single-flight lock (file lock under `.kite/`,
   `O_EXCL`) so only one login can run across UI instances; a second click shows "login already in progress".
2. The callback server binds exclusively to `127.0.0.1:8000` on `/callback` (the redirect URL registered on the
   Kite developer console must match exactly). If the port is busy, fail closed with a clear message; never fall
   back to another port silently (the registered redirect would not match).
3. The system browser opens `https://kite.zerodha.com/connect/login?v=3&api_key=…` (from `kite.login_url()`).
   The operator enters credentials and 2FA **on Zerodha's site**. QORVEX never asks for or sees the password,
   PIN, TOTP or API secret in the UI.
4. Kite redirects to the callback with a single-use `request_token` (lifetime: minutes). The callback server
   validates the path and `status=success`, returns a neutral success page, and hands the token to the worker.
5. The worker calls `exchange_request_token` once (never retried: the token is single-use). The library computes
   `checksum = SHA-256(api_key + request_token + api_secret)` and POSTs `/session/token`.
6. The access token is saved atomically by `LocalTokenStore` to `.kite/session.json` (git-ignored); then
   `verify_profile` confirms the session and NSE entitlement. Only the masked user id, broker, exchanges and
   creation time reach the UI.
7. Optional (owner decision): verify the `state`/CSRF using `redirect_params` with a random nonce generated per
   login and checked on callback.

## 5. Token storage and expiry

- Expiry today is detected only reactively (`profile()` raising `TokenException`); `created_at` is stored but never
  compared with the 06:00 IST expiry. The proactive hint is a new helper in the new package.
- Storage: unchanged `.kite/session.json` (plaintext JSON; current ACL: SYSTEM, Administrators and the operator
  account), atomic replace, never logged. On Windows, `chmod 600` is a no-op;
  M4.0 should additionally restrict the file ACL to the current user (`icacls`-equivalent via `win32security`
  or documented manual step) — flagged for owner review, implemented in the new package, not in `storage.py`.
- Expiry: Kite access tokens expire at **06:00 IST the next day** (regulatory) or on master logout. The panel
  shows "valid until 06:00 IST <date>" computed from `created_at`, and flips to EXPIRED after that time without
  calling the API. Verification calls `profile()` at most once per 5 minutes and on demand.
- Logout: "Disconnect" (optional, owner decision) calls `DELETE /session/token` and clears the local file. Not
  required for M4.0.

## 6. Collector connection management

- **Writing a new token is itself an activation.** The running supervisor (`CollectorRecoverySupervisor`, parked in
  `RECOVERY_WAITING_FOR_AUTH` while the session is invalid) probes `verify_stored_session()` about every 5 s and,
  as soon as it passes, calls `_execute_restart` — i.e. a successful in-app login restarts the collector within
  seconds and resumes production PostgreSQL writes. The collector's `SessionRenewalWatcher` only resumes the
  reconciler; the live WebSocket needs that process restart to use the new token.
- Therefore the first real in-app login is an owner-approved activation (broker auth change + collector restart),
  and the UI must say so before the operator confirms: "Storing a new session will let the supervisor restart the
  collector and resume live data persistence."
- If the supervisor is not running or has escalated to `RECOVERY_FAILED`, nothing restarts the collector after a
  login; the panel must show "session valid — collector not running / recovery failed; supervisor start needs
  approval" rather than implying live data.
- M4.0 adds no new restart path; the existing supervisor policy (5 s → 120 s back-off, max 5 attempts, then
  `RECOVERY_FAILED`) stays authoritative.
- Known gaps to fix in the UI layer (outside the closure): `LocalDeskEngineBoundary._summarize_supervisor` reports
  `collector_process_state = "RUNNING"` whenever the supervisor lock is held, even when the supervisor is parked or
  the child collector is dead; `broker_connection_status` is hard-coded. M4.0 should derive collector state from
  fresh status lines in `logs/nifty_collector_status.jsonl` and the latest supervisor alerts, and show
  WAITING_FOR_AUTH explicitly. (Publishing `RecoveryStatus` from the supervisor itself would be a supervisor change
  and needs restart approval.)
- The panel shows collector process state, feed state and freshness, and data quality from the existing
  dashboard snapshot (no new polling of PostgreSQL from the UI).

## 7. Diagnostics (operator-visible, redacted)

Session: MISSING / EXPIRED / VALID (verified at hh:mm) / INVALID (token rejected) / NETWORK_ERROR.
Login: IDLE / WAITING_FOR_BROWSER (countdown) / EXCHANGING / STORED / FAILED (reason: cancelled, timeout,
port busy, redirect mismatch, token rejected, network). Each with the next action in plain words. Every message
passes through `redact_text` / `safe_error_text`; tests assert no token-like strings appear.

## 7a. Recovery after interrupted authentication

- Browser closed / timeout / UI closed mid-login: the worker's timeout (300 s) closes the callback server and
  releases the lock; a stale lock (dead PID or older than 10 minutes) is cleared on the next attempt. The
  previous `.kite/session.json` is never deleted or overwritten unless a new token was exchanged and verified.
- Request token received but exchange failed: no retry with the same token (single-use); the operator starts a
  fresh login. Exchange succeeded but storage failed: the error is shown redacted; nothing partial is written
  (atomic replace).
- Session expired (06:00 IST) or revoked (master logout): the panel shows EXPIRED with a "Connect to Kite" action;
  the collector's existing expiry handling stays authoritative for the feed.

## 7b. Three separate capabilities (mandatory)

| Capability | M4.0 scope | Gate |
|---|---|---|
| A. Broker authentication | Login, token storage, verification, expiry display | Session state only; grants nothing else |
| B. Market-data connectivity | Status of the existing collector / feed; optional supervisor-mediated restart (approval) | Read-only market data; NFO / options stay disabled unless separately authorised |
| C. Real-order execution | **Out of scope.** No code path from A or B to order endpoints | `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False` unchanged |

A successful login or a live feed must not change any execution, risk or options gate; tests assert the gates
are unchanged after a simulated login.

## 7c. Broker requirements to verify before implementation

Kite Connect terms of use and the developer-console app configuration (redirect URL, app type and subscription),
daily manual login with 2FA (no automation of credentials or TOTP), the 06:00 IST token expiry, WebSocket limits,
and any exchange / SEBI requirements for API access. Authentication does not imply permission for unattended
automation or real order execution; that remains a separate, explicitly authorised decision.

## 8. Duplicate-process prevention

- Single-flight login lock (`.kite/login.lock`, `O_EXCL`, stale after 10 minutes with PID check).
- Exclusive callback port bind (already in `_ExclusiveHTTPServer`, `SO_EXCLUSIVEADDRUSE`); a concurrent CLI login
  fails to bind safely and the UI must surface "another login is in progress (port 8000 busy)". Note the existing
  handler accepts both `/callback` and `/`; the new coordinator should only treat the registered path as valid.
- Known weaknesses (report, fix only with approval since they are in the closure): `SingleInstanceCollectorLock`
  is check-then-write (two simultaneous starts could both acquire); the PowerShell start script's PID liveness
  check ignores the recorded start time (PID reuse gives a false "running").
- The UI never starts a collector; existing collector / supervisor locks remain authoritative. The panel reads
  their PIDs and states only.
- At most 3 WebSocket connections per API key (official limit): M4.0 opens none from the UI.

## 9. Security checklist

- No password, PIN, TOTP, API secret, request token or access token is ever displayed, logged, sent to the
  engine, written to reports or included in exceptions (redaction + tests).
- API secret remains in `.env`; never embedded in the UI bundle or settings files.
- Callback bound to `127.0.0.1` only; path checked; success page has no token in it; server closed after one
  callback or timeout.
- Token file git-ignored; ACL restricted (see §5); atomic writes.
- No order, GTT, margin-changing or options endpoints are called. Code review + test that the new package imports
  no order / execution modules.

## 10. Test plan (synthetic only; no network)

- Unit: `LoginCoordinator` single-flight lock, timeout, cancel, port busy, exchange failure, store failure — with
  fake `KiteAuthService` (existing injection points: `kite_factory`, `browser_opener`, `callback_server_factory`).
- Expiry computation around 06:00 IST, weekends, clock skew.
- Redaction: fake tokens never appear in UI strings, logs or exceptions.
- UI: panel renders every state offscreen; buttons disabled while a login is in progress; navigation performance
  test still passes; no boundary calls during navigation.
- Integration (isolated): run the real `KiteCallbackServer` on an ephemeral port with a fake browser hitting the
  callback; token store under a temp directory (`.kite` stays protected by `tests/isolation.py`).
- Separation: the new package imports no PySide6 (core), no order / execution modules, and is not imported by
  `collector_cli`'s closure (AST closure test like `tests/test_m3_5_live_intelligence.py`).
- Regression: full isolated suite vs the M3.5 baseline (2,743 tests; 29 failures / 45 errors pre-existing).

## 11. Acceptance criteria

1. The UI shows the Kite session state, masked user id, creation time and expiry (06:00 IST) without exposing
   any token or secret.
2. "Connect to Kite" opens the official login in the system browser; after the operator's own login and 2FA, the
   session is stored and verified, and the panel shows VALID within 5 seconds of the callback.
3. Cancel, timeout, port busy, invalid token and network errors each produce a clear, redacted message and leave
   the previous session file untouched.
4. Only one login can run at a time across UI instances.
5. No file in the collector import closure is modified; collector / supervisor / engine are not restarted by
   M4.0 code; the supervisor-mediated restart (if approved) is a separate activation step.
6. Real execution and order mutation remain disabled; risk configuration hash unchanged.
7. All new tests pass; full regression shows no new failures.

## 12. Files (proposed)

New: `src/broker_session/__init__.py`, `status.py` (read-only state, expiry), `login.py` (`LoginCoordinator`,
lock), `acl.py` (Windows token-file ACL, optional), `src/qorvex_ui/broker_session_panel.py`,
`tests/test_m4_0_broker_session.py`, `docs/operations/M4_0_IN_APP_KITE_LOGIN_RUNBOOK.md`.
Modified (UI only): `src/qorvex_ui/screens.py` (System & Monitoring / Settings panel), `src/qorvex_ui/main_window.py`
(status in the refresh bundle), `src/desktop_app/models.py` + `boundary.py` (two new supervisory commands,
validated allow-list).
Not modified: everything in the collector import closure, supervisor, engine, risk configuration.

## 13. Dependencies

- `kiteconnect` (already used by `auth.py`), PySide6 (existing), optional `pywin32` for ACLs (owner decision).
- A Kite developer-console app whose redirect URL is exactly `http://127.0.0.1:8000/callback`.
- Open item: broker static-IP whitelist readiness (`docs/compliance/P7_STATIC_IP_READINESS.md`, still pending) and the
  daily-token-lifetime blocker E5 (`docs/handoff/ROADMAP_AND_OPEN_BLOCKERS.md`).
- Logout today is local only (`logout_local_session` deletes the file, no Kite revocation); a real "Disconnect" would
  call `DELETE /session/token` — owner decision, not required for M4.0.

## 14. Activation boundaries (require explicit approval)

Running the first real in-app login (it lets the running supervisor restart the collector and resume production
writes); any supervisor change or collector restart; any agent write under `.kite/` (forbidden by
`docs/handoff/CURSOR_START_HERE.md`); changing the redirect URL or
port; adding the ACL hardening to the live token file.

## 15. Official references

- Kite Connect v3 — User / login flow, token exchange, expiry and logout: https://kite.trade/docs/connect/v3/user/
- Kite Connect v3 — WebSocket streaming (connection limits, modes, index packets): https://kite.trade/docs/connect/v3/websocket/
- Kite Connect v3 — API documentation index: https://kite.trade/docs/connect/v3/
- pykiteconnect (official Python client): https://github.com/zerodha/pykiteconnect
