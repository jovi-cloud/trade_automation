# M4.0 — In-app Zerodha authentication: architecture and activation boundary

Status: **implemented and mock-tested; NOT activated.** `src.broker_auth.gates.LIVE_BROKER_AUTH_ENABLED = False`.
No real Kite login, token exchange, profile verification or token renewal was performed. Execution gates are
unchanged (`REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`); broker authentication is an
independent capability and never enables order placement.

## 1. Components

| Component | File | Process | Holds secret / token? |
|---|---|---|---|
| Models: states, masking, expiry, guidance | `src/broker_auth/models.py` | any | No |
| Wire protocol (JSON lines, whitelist + secret scan) | `src/broker_auth/protocol.py` | both | No |
| Owner activation boundary | `src/broker_auth/gates.py` | both | No |
| Desktop controller (state machine, helper launcher) | `src/broker_auth/controller.py` | desktop UI | No |
| Qt panel + page host (presentation only) | `src/qorvex_ui/broker_connection_panel.py` | desktop UI | No |
| Main-window registration ("⇄ Broker Connection" page) | `src/qorvex_ui/main_window.py` | desktop UI | No |
| Authentication helper | `src/broker_auth/helper.py` (`python -m src.broker_auth.helper`) | separate short-lived process | Yes (API secret loaded here only; token in memory during login/verify) |
| Synthetic fixtures (fake KiteConnect + fake browser) | `src/broker_auth/fixtures.py` | helper (fixture mode) | Fixture values only |

Reused unchanged by import (no edits): `KiteAuthService`, `KiteCallbackServer`, `KiteAuthConfig`/`load_kite_config`,
`LocalTokenStore`/`build_session`, `kite.errors`. The user's uncommitted `auth.py` changes (`session_status`,
`logout_local_session`) are preserved and not used (they expose the unmasked `user_id` and do a network check).

## 2. Process and trust boundary

```
 Desktop UI process (no secret)                         Helper process (secret only here)
 ┌──────────────────────────────────┐   argv only     ┌──────────────────────────────────────────┐
 │ BrokerConnectionPanel (Qt)       │ ─────────────▶  │ helper.main(command, flags)               │
 │   └─ AuthController              │                 │   gate check  → refuse live if disabled   │
 │        state machine, timeouts,  │  stdout JSONL   │   ack check   → refuse login/disconnect   │
 │        cancel (terminate helper) │ ◀─────────────  │   load_kite_config (.env / env)           │
 │        validate every line       │  masked fields  │   KiteCallbackServer 127.0.0.1 (exclusive)│
 │ MarketDataStatus (separate row)  │                 │   browser → Zerodha login + 2FA           │
 └──────────────────────────────────┘                 │   exchange (single use, no retry)         │
                                                      │   verify profile → identity checks        │
                                                      │   LocalTokenStore.save (atomic)  ─────────┼──▶ .kite/session.json
                                                      └──────────────────────────────────────────┘        │
                                                                                                         ▼
                                                              Collector supervisor probe (every poll): verify_stored_session()
                                                              valid after WAITING_FOR_AUTH ⇒ forced collector restart
```

* The UI passes only argv flags; the helper never receives secrets from the UI and never returns them.
* Protocol: `v`, `event` ∈ {STATE, STATUS, RESULT} and a fixed key whitelist; values must be scalars; any string
  with a ≥24-character alphanumeric run, a `access_token=`/`request_token=`/`api_secret=`/`checksum=`/`enctoken=`
  marker, or a known secret value is rejected. The helper re-encodes through the same filter (a failing message is
  replaced by a PROTOCOL_VIOLATION result); the controller terminates the helper on any invalid line.
* Exception text from Kite never crosses the boundary: results carry a code, a fixed message and fixed recovery
  guidance. Helper stderr carries exception type names only and is drained, never displayed.

## 3. Login sequence (helper)

1. Gate: live (non-fixture) `login`/`verify`/`disconnect` refused with `LIVE_AUTH_NOT_AUTHORISED` (exit 4) while
   `LIVE_BROKER_AUTH_ENABLED` is False — before any credential or token-store access.
2. `login`/`disconnect` require `--acknowledge-collector-restart` (exit 5 otherwise); the controller only passes it
   after the operator confirms the supervisor notice dialog.
3. Callback server on 127.0.0.1 → `STATE AWAITING_BROWSER` → browser opens Kite login.
4. Callback: non-success ⇒ `CANCELLED`; timeout ⇒ `CALLBACK_TIMEOUT`; bind failure ⇒ `CALLBACK_PORT_IN_USE`.
5. `STATE EXCHANGING` → `exchange_request_token` (single-use, never retried).
6. `STATE VERIFYING` → `verify_profile` **before persisting** (the existing CLI saves first, then verifies).
7. Identity checks — any failure ⇒ `ACCOUNT_MISMATCH`, nothing stored:
   profile `user_id` must equal the session `user_id`; must equal `KITE_EXPECTED_USER_ID` if configured (helper-side
   env/.env only); a different account than the currently stored one requires `--allow-account-change`.
8. `STATE STORING` → `LocalTokenStore.save` (atomic replace) → `RESULT OK` with masked session.

`status` is offline (token-store metadata only, no network). `verify` calls `profile()` (live: gated).
`disconnect` removes the local file only; it does **not** revoke the token at Zerodha (`DELETE /session/token` is a
network call reserved for a later, approved milestone) — the UI message says so.

## 4. Session model

* Validity (offline): `MISSING`, `PRESENT`, `EXPIRED`, `CORRUPT`.
* Expected expiry = next 06:00 IST after `created_at` (Kite Connect v3 docs: access token expires at 6 AM the next
  day, regulatory requirement, unless invalidated earlier via API or master logout). Shown as "expected expiry";
  `PRESENT` therefore means "within window", not "accepted by Zerodha" (`CONNECTED_UNVERIFIED`).
* `verified`/`verified_at` only after a profile call in this helper run (`CONNECTED_VERIFIED`).
* Masking: `AB1234 → AB**34`; user name, e-mail and the raw id never leave the helper. API key hint `***last4`.

Controller states: `UNKNOWN, NOT_CONFIGURED, DISCONNECTED, CONNECTED_UNVERIFIED, CONNECTED_VERIFIED, EXPIRED,
CONNECTING, AWAITING_BROWSER, EXCHANGING, VERIFYING, STORING, DISCONNECTING, FAILED, LIVE_AUTH_NOT_AUTHORISED`.
Failures that leave the session untouched (cancel, timeout, exchange/network/profile failure, account mismatch)
return to the session-derived state with recovery guidance; helper crash/timeout/protocol violation ⇒ `FAILED`
("refresh status"). Every code has fixed guidance in `models.RECOVERY_GUIDANCE`.

## 5. Independence of authentication and market data

Broker session, market data and collector are three separate rows (`AuthSnapshot`, `MarketDataStatus`,
`CollectorStatus`, `compose_overview`). In the main window the market-data row is fed from the engine snapshot's
`feed_overall_state` and the collector row from `collector_process_state` / `supervisor_state`, pushed on each
existing refresh cycle (no new I/O); nothing derives one row from another. The UI text states: "a connected session
does not start or confirm the collector".

## 5a. Desktop integration (M4.0 closure)

The panel is registered in `QorvexMainWindow` as an extra page outside `NAV_SECTIONS` (same pattern as the
Historical Intelligence Lab), reached from a "BROKER → ⇄ Broker Connection" nav button. Construction and startup
never launch the helper (state stays `UNKNOWN` until the operator presses "Refresh status"); the page is never
restored as the startup section because preferences only persist `NAV_SECTIONS`. The window injects
`AuthController(SubprocessHelperLauncher())` (live, gated) by default; tests inject fixture launchers. Closing the
window terminates any in-flight helper. With `LIVE_BROKER_AUTH_ENABLED = False`, Connect / Verify / Disconnect are
disabled with the "not yet authorised" guidance; "Refresh status" remains available (offline metadata read only).

## 6. Supervisor dependency (why live login is a production event)

`src/monitoring/supervisor_cli.py` probes `verify_stored_session()` on the shared `.kite/session.json` every poll
(uncached, network). `recovery.py:510-532`: invalid auth parks the supervisor in `RECOVERY_WAITING_FOR_AUTH` (the
collector is not stopped); when auth becomes valid again it executes a **forced collector restart**. Therefore a
successful real login can start/restart the production collector, and a disconnect returns the supervisor to
`WAITING_FOR_AUTH`. The panel's confirmation dialog shows `models.SUPERVISOR_NOTICE` before either action.

## 7. Activation procedure (requires separate owner approval — NOT performed)

1. Owner approval for real broker authentication, explicitly acknowledging possible collector start/restart.
2. Optional: set `KITE_EXPECTED_USER_ID` in `.env` (helper-only) to pin the desk account.
3. Set `LIVE_BROKER_AUTH_ENABLED = True` in `src/broker_auth/gates.py` (not in the collector import closure).
4. (Done in M4.0 closure) `BrokerConnectionPanel` is registered in the main window. Recommended before relying on
   the collector row: M4.1 collector-state reporting fixes (today `COL` is derived from the supervisor lock alone).
5. Restart the desktop UI (owner-approved restart) so the running UI loads the new page. The engine, supervisor
   and collector need no code change.
6. First live login during a window where a collector restart is acceptable; observe supervisor alerts.

## 8. Known limits (documented, not fixed in M4.0)

* Token file is plaintext JSON; `chmod 0600` is ineffective on Windows (relies on the user-profile ACL). Hardening
  (Windows ACL / DPAPI) changes `storage.py`, which is in the collector import closure ⇒ separate scope review.
* No server-side revoke on disconnect (see §3).
* The pre-existing `src.qorvex_ui.widgets` import chain already imports `kiteconnect` and
  `src.integrations.kite.config` into the UI process (via `desktop_app.boundary` → execution stack). M4.0 adds no
  credential loading: tests prove the panel/controller never call `load_kite_config`.
* `tests/isolation.py` blocks writes but not reads of `.env`/`.kite`; M4.0 tests never read them (fixture mode, temp
  stores, `_build_context` patched for live-gate tests).
