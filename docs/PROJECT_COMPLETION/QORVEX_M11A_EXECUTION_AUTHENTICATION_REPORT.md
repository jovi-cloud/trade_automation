# QORVEX M11A — Execution Authentication Report

**Date:** 26 Dec 2026  
**Scope:** Independent Zerodha execution-authentication architecture, documented Kite login, request-token exchange contract, session expiry, and fail-closed security.  
**Verdict:** M11A architecture and tests passed. Live broker authentication remains disabled. Authentication never enables execution.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

---

## 1. Implemented

`src/execution/m11/auth.py` implements:

- Documented login URL `https://kite.zerodha.com/connect/login?v=3` without embedding the API key in public payloads
- Documented checksum SHA-256 of `api_key + request_token + api_secret`
- Documented token exchange `POST /session/token` and logout `DELETE /session/token`
- Session expiry at 06:00 IST the next morning
- Independent execution-auth state, separate from read-only account observation
- Connection / disconnection state
- Authentication provenance
- Credential presence flags only; secrets, request tokens, access tokens and OTPs are never returned or logged
- Daily fresh-login requirement
- Operator pause at the login / 2FA boundary

`LIVE_BROKER_AUTH_ENABLED` remains `False`. Token exchange is refused before any transport call.

Read-only account access remains independently enabled. A genuine `CONNECTED` / `FRESH` read-only observation is not treated as execution authentication.

---

## 2. Tested

`tests.test_m11a_execution_authentication`: **8 tests, OK**

Covered:

- Safety gates remain closed
- Login URL does not embed secrets
- Checksum and redaction
- Next-morning 06:00 IST expiry
- Token exchange refused while the live-auth gate is false; injected transport is never called
- Login workflow pauses at the owner boundary
- Read-only observation is not execution auth
- Disconnect does not enable mutation

---

## 3. Runtime verified

Live engine PID 27476 `/api/health` remains OK. Genuine read-only account observation remains `CONNECTED` / `FRESH`. The running process was not restarted, so it does not yet publish `m11_execution`.

No owner login was automated. No OTP was retained. No credentials were read from `.kite`.

---

## 4. Externally blocked / awaiting owner

- Owner must later complete documented Kite login and 2FA after a separately authorized auth-gate change
- Daily session renewal remains an owner action
- Execution authentication cannot proceed while `LIVE_BROKER_AUTH_ENABLED=False`

---

## 5. Safety

`REAL_EXECUTION_AVAILABLE=False`  
`order_mutation_enabled()=False`  
`LIVE_BROKER_AUTH_ENABLED=False`  
`READ_ONLY_ACCOUNT_ACCESS_ENABLED=True`

Gate A: **PASSED** for architecture, security and fail-closed tests. Live login is paused at the owner boundary.
