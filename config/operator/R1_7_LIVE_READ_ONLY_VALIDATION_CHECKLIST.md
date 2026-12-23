# R1.7 Live Read-Only Validation Checklist

**Status:** Approval-gated. Do **not** auto-connect.

**Order mutation:** Forbidden. `REAL_EXECUTION_AVAILABLE` must remain `False`.

## Exact approval required before proceeding

1. Owner approval to open a **LIVE_BROKER_READ** session using the **existing** stored Kite session (`LocalTokenStore` — no second token store).
2. Owner approval to observe **LIVE_MARKET_DATA** feeds (and optional deferred ticker connect).
3. Confirmation that the **collector supervisor is already running** under its own lock.
4. Confirmation that the session evidence path is local and non-secret.
5. Confirmation that order mutation remains disabled.

Until those approvals exist, keep harness `allow_live_validation=False`.

## What connection will be initiated

| Connection | Purpose | Must not call |
|---|---|---|
| Kite REST read-only | `orders`, `trades`, `positions`, `order_history` via `KiteBrokerReadClient` | `place_order`, `modify_order`, `cancel_order` |
| Optional options WebSocket | Existing `OptionsLiveFeed` / ticker **only if** `allow_explicit_feed_connect=True` | Order APIs |
| Collector | Desk host **observes** JSONL + supervisor lock only | Start/stop/kill collector |

## Authentication

- Reuse existing `load_kite_config` + `LocalTokenStore` / `AuthenticatedKiteClientProvider`.
- Do **not** create a second token store.
- Do **not** print, log, or paste access tokens, API secrets, `.env`, or DSN values.
- Offline prechecks may verify **session file path existence only**.

## Data retrieved

- Normalised broker orders / trades / positions (read-only).
- Underlying completed-bar freshness.
- Options assessment / quote freshness.
- Collector JSONL status + supervisor process identity/liveness.

## Databases / writes

- **PostgreSQL:** no schema changes; no production writes from this validation.
- **SQLite ledger:** local reconciliation recoveries only (verified UNCERTAIN paths).
- **Evidence JSONL:** local append-only non-secret session evidence.

## How to stop

1. `RealReadOnlyDeskHost.stop()` and/or `ReadOnlyValidationHarness.end()`.
2. Optional stop-file / KeyboardInterrupt on process hosts.
3. **Do not** terminate the independent collector supervisor.

## Must remain hidden

Access tokens, API secrets/keys, request tokens, passwords, account identifiers, `.env` contents, DSN strings.

## Source labels

Evidence and readiness reports for a live session must use exactly one of:

- `LIVE_MARKET_DATA`
- `LIVE_BROKER_READ`

Never label mock/synthetic evidence as live.
