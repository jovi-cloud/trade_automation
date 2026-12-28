# QORVEX M10A — Production Infrastructure and Compliance Readiness

**Date:** 26 Dec 2026  
**Scope:** Static IP assessment, broker session lifecycle, OPS/exchange controls, broker-side risk distinction, operational infrastructure checks, and compliance matrix.  
**Verdict:** Readiness assessment and fail-closed reporting are implemented. Static IP is not configured. Broker registration was not submitted. Live execution remains disabled.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

---

## 1. Static IP assessment

Inspected without changing network configuration or exposing private addresses:

| Finding | Evidence |
|---|---|
| Dedicated static public IP configured | No. `config/operator/static_ip.json`, `config/operator/egress_ip.json` and `config/static_ip.json` are absent |
| Current connection addressing | Wi-Fi adapter reports DHCP enabled and Connected |
| Suitable for documented Kite order APIs | Not yet. A dedicated static public IP and broker whitelist remain outstanding |
| Primary / secondary | Primary required; secondary supported by existing verifier; neither configured |
| IP change impact | Any later address change would require broker whitelist update and re-verification |
| Network failure handling | Missing, stale, mismatched or unavailable IP evidence fails closed |

Implemented: `src/execution/m10/static_ip.py` reuses `src/compliance/egress_ip.py`. Observed addresses are masked. A matching observer still does not count as broker-whitelist confirmation.

No static IP was purchased. No IP was submitted to Zerodha.

Classification: `NOT_CONFIGURED`.

---

## 2. Broker session architecture

Read-only account access remains independently enabled. Desktop live authentication remains disabled.

`src/execution/m10/session.py` separates:

- read-only observation
- future execution authentication
- daily logout / fresh login
- session expiry fail-closed behaviour

Successful read-only login or a fresh account snapshot does not authorize execution. Tokens and unmasked account identifiers are not returned.

Current live account observation: `CONNECTED` / `FRESH`. Last recorded session expected expiry from M7C remains `2026-12-27T06:00:00+05:30`. Daily renewal will still be an operator procedure. `.kite/` was not modified.

---

## 3. OPS and exchange requirements

Represented, not claimed as registered:

- Up to 10 OPS: broker-stated registration/algo-ID treatment — `REQUIRES_BROKER_ACTION`
- Above 10 OPS: exchange registration — `REQUIRES_OWNER_DECISION`
- Order tagging: software implemented; algo ID not fabricated
- Client limiter 5 OPS; exchange ceiling 10 OPS; 400/min; 5000/day
- The 10 OPS threshold is not treated as permission to bypass other rules
- P6 Zerodha tracker remains `AWAITING_REPLY`

No broker or exchange registration was submitted.

---

## 4. Order restrictions

M9/M10 intent path permits `LIMIT` and `SL` with `DAY` only. `MARKET`, `SL-M` and `IOC` remain refused. Owner confirmation of this restriction remains outstanding.

---

## 5. Broker-side risk assessment

`src/execution/m10/broker_risk.py` distinguishes internal controls from broker RMS.

Internal software currently covers approved exposure, daily loss, trade count, open positions, spread/volume, quote age, rate limits and local emergency-stop admission blocking.

Broker-side exposure, daily loss, quantity, value, instrument, order-type, position and kill-switch controls remain `REQUIRES_EXTERNAL_VERIFICATION`. Internal checks do not replace Zerodha RMS.

---

## 6. Infrastructure readiness

`src/execution/m10/infrastructure.py` requires:

network availability, static IP identity, broker session health, account freshness, market-feed freshness, engine health, collector health, clock synchronization, process supervision, audit persistence, database availability, disk health, memory health, emergency-stop availability, recovery after interruption.

Missing observations fail closed. Running services were not restarted or modified.

Current operational snapshot without restart:

- Engine health OK
- Collector running
- Supervisor active
- Database reported available by the running UI
- Market feed stale / weekend
- Static IP not configured
- Runtime risk unconfirmed

---

## 7. Compliance matrix

Software checks are not a legal opinion. `compliance_ready()` is false. No item is classified `VERIFIED`.

| ID | Requirement | Classification | Status | Owner auth |
|---|---|---|---|---|
| C_PERSONAL_ACCOUNT | Personal-account-only operation | REQUIRES_OWNER_DECISION | UNVERIFIED_OWNER_ELIGIBILITY | Yes |
| C_STATIC_IP | Dedicated static IP | NOT_CONFIGURED | NOT_CONFIGURED | Yes |
| C_STATIC_IP_SECONDARY | Optional secondary static IP | NOT_CONFIGURED | NOT_CONFIGURED | Yes |
| C_OPS_10 | Up to 10 OPS algo-ID treatment | REQUIRES_BROKER_ACTION | BROKER_CLARIFICATION_PENDING | Yes |
| C_OPS_ABOVE_10 | Above 10 OPS registration | REQUIRES_OWNER_DECISION | NOT_REQUESTED | Yes |
| C_ORDER_TAG | Exchange order tagging | IMPLEMENTED | SOFTWARE_IMPLEMENTED_NOT_BROKER_CONFIRMED | Yes |
| C_FREQUENCY | Order-frequency limits | IMPLEMENTED | SOFTWARE_IMPLEMENTED | No |
| C_MARKET_IOC | Market and IOC restrictions | REQUIRES_OWNER_DECISION | RESTRICTED_IN_SOFTWARE | Yes |
| C_UNDERTAKINGS | Broker undertakings/declarations | REQUIRES_BROKER_ACTION | NOT_SUBMITTED | Yes |
| C_RECORDKEEPING | Operational recordkeeping | IMPLEMENTED | SOFTWARE_IMPLEMENTED | No |
| C_DAILY_LOGOUT | Daily logout and fresh authentication | REQUIRES_OWNER_DECISION | OPERATOR_PROCEDURE | Yes |
| C_SESSION | Documented Kite session handling | IMPLEMENTED | READ_ONLY_PATH_IMPLEMENTED | No |
| C_BROKER_RMS | Broker-side risk controls | REQUIRES_EXTERNAL_VERIFICATION | UNVERIFIED | Yes |
| C_INTERNAL_RISK | Internal deterministic risk controls | IMPLEMENTED | SOFTWARE_IMPLEMENTED | No |
| C_ESTOP | Emergency live-stop | IMPLEMENTED | LOCAL_BLOCK_IMPLEMENTED | Yes |

Each matrix row also carries evidence, required action, responsible party and dependency in `src/execution/m10/compliance.py`.

---

## 8. External dependencies

1. Dedicated static IP provisioning and broker whitelist confirmation
2. Written Zerodha clarification on algo ID, tagging, rates and eligibility
3. Broker RMS confirmation
4. Owner decisions on personal-account operation, daily logout, MARKET/IOC policy, and any rate above 10 OPS
5. Owner authorization before any broker declaration or IP submission
6. Fresh market-session evidence
7. Runtime risk confirmation
8. Separate M9R engine/UI restart approval for operator-visible readiness

---

## 9. Test results

```text
tests.test_m10a_infrastructure_compliance
OK
```

Focused M9R/M10/M9 suite re-run: 63 OK. Combined focused suite: 128 OK. Broader integrated suite: 574 OK, skipped 5. M7 baseline: 511 OK, skipped 5. Candle `test_20` remains an isolated PostgreSQL ERROR.

**M10A acceptance: PASSED** for assessment, fail-closed reporting and matrix implementation. External configuration and broker confirmation remain outstanding. Live execution remains disabled.
