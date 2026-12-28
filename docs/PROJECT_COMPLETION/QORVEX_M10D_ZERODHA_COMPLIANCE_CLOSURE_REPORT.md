# QORVEX M10D — Zerodha Compliance Closure

**Date:** 26 Dec 2026  
**Scope:** Fifteen-control compliance matrix, OPS monitoring, order tagging and restrictions, session policy, broker RMS separation, and owner decision register.  
**Verdict:** M10D software closure passed. Compliance remains **NOT_READY**. No control is classified `VERIFIED`. No declaration, undertaking or registration was made.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

Software representation is not a legal opinion. A broker statement is not an exchange approval.

---

## 1. Compliance source of truth

The assignment identified the owner's Zerodha Compliance response, ticket **#638132**, as current project guidance.

Independent search of the repository, `docs/`, handover material, and a filename search of the user's Documents folder did **not** find a ticket #638132 artifact. QORVEX therefore:

- did not invent ticket contents
- preserved existing conservative classifications
- used current official Zerodha support pages as independently fetched public guidance
- did not seek additional written clarification

Official public sources used:

- [Static IP article](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/static-ip)
- [Kite Connect API FAQs](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs)

---

## 2. Fifteen-control matrix

`compliance_ready()` remains false. No item is `VERIFIED`.

| ID | Requirement | Classification | Status | Owner auth |
|---|---|---|---|---|
| C_PERSONAL_ACCOUNT | Personal-account-only operation | REQUIRES_OWNER_DECISION | UNVERIFIED_OWNER_ELIGIBILITY | Yes |
| C_STATIC_IP | Dedicated static IP | NOT_CONFIGURED | NOT_CONFIGURED | Yes |
| C_STATIC_IP_SECONDARY | Optional secondary static IP | NOT_CONFIGURED | NOT_CONFIGURED | Yes |
| C_OPS_10 | Up to 10 OPS algo-ID / registration treatment | REQUIRES_BROKER_ACTION | BROKER_CLARIFICATION_PENDING | Yes |
| C_OPS_ABOVE_10 | Above 10 OPS exchange registration | REQUIRES_OWNER_DECISION | NOT_REQUESTED | Yes |
| C_ORDER_TAG | Applicable exchange order tagging | IMPLEMENTED | SOFTWARE_IMPLEMENTED_NOT_BROKER_CONFIRMED | Yes |
| C_FREQUENCY | Broker-compatible order-frequency limits | IMPLEMENTED | SOFTWARE_IMPLEMENTED | No |
| C_MARKET_IOC | Market and IOC restrictions | REQUIRES_OWNER_DECISION | RESTRICTED_IN_SOFTWARE | Yes |
| C_UNDERTAKINGS | Required broker undertakings | REQUIRES_BROKER_ACTION | NOT_SUBMITTED | Yes |
| C_RECORDKEEPING | Operational recordkeeping | IMPLEMENTED | SOFTWARE_IMPLEMENTED | No |
| C_DAILY_LOGOUT | Daily logout and fresh authentication | REQUIRES_OWNER_DECISION | OPERATOR_PROCEDURE | Yes |
| C_SESSION | Documented Kite session handling | IMPLEMENTED | READ_ONLY_PATH_IMPLEMENTED | No |
| C_BROKER_RMS | Broker-side risk controls | REQUIRES_EXTERNAL_VERIFICATION | UNVERIFIED | Yes |
| C_INTERNAL_RISK | Internal deterministic risk controls | IMPLEMENTED | SOFTWARE_IMPLEMENTED | No |
| C_ESTOP | Emergency live-stop | IMPLEMENTED | LOCAL_BLOCK_IMPLEMENTED | Yes |

`IMPLEMENTED` means software exists. It does not mean the control is operationally or legally verified.

Zerodha FAQ states that client-developed algos do not require exchange registration while operating within 10 OPS, and that registration is required above 10 OPS. That public FAQ is not treated as ticket #638132, and it is not treated as an exemption from static IP, tagging, RMS, session or undertaking requirements. Static IP remains required regardless of OPS.

---

## 3. OPS monitoring

`src/execution/m10/ops_monitor.py` records and reports:

- order requests
- local refusals
- actual submissions
- modifications
- cancellations
- rejected requests
- retries
- duplicate requests
- broker-confirmed operations

Locally refused requests and locally rejected requests are **not** counted as exchange OPS. Rolling window is 1.0 second. Daily totals use the IST date. Warnings fire at the 5 OPS client limiter. Breach events fire at the 10 OPS exchange threshold. Audit records and configuration provenance are included.

Production snapshot currently reports zero broker-confirmed operations because live mutation remains disabled.

The 10 OPS framework is represented without treating the threshold as permission to bypass other requirements.

---

## 4. Order tagging and restrictions

`src/execution/m10/tagging.py` confirms:

- architecture can represent Kite `tag` and `algo_id` as distinct fields
- OMS 20-character tag is not an exchange algo ID
- unverified algo ID fails closed
- algo ID is not fabricated

M9/M10 path:

- permitted: `LIMIT`, `SL` with `DAY`
- refused: `MARKET`, `SL-M`, `IOC`
- other unverified types fail closed

API support is not treated as algo permission. Zerodha FAQ states market orders require market protection and that unprotected market orders are rejected. No test order was sent.

---

## 5. Daily authentication and session policy

`src/execution/m10/session_policy.py` reports session creation date, age, expiry, validity, fresh-login requirement and authentication provenance.

Read-only and execution authentication remain separate:

- `READ_ONLY_ACCOUNT_ACCESS_ENABLED=True`
- `LIVE_BROKER_AUTH_ENABLED=False`
- execution authentication `DISABLED`

Live account observation at verification: `CONNECTED` / `FRESH` / genuine. Session observation: `READ_ONLY_SESSION_OBSERVED`. Tokens were not exposed. `.kite/` was not modified. The existing session was not manipulated. Daily logout remains an owner-accepted operator procedure, not an executed change.

Zerodha FAQ: access tokens are valid for the trading day and expire the following morning; a fresh login is then required.

---

## 6. Broker RMS verification matrix

Internal QORVEX controls are recorded separately from broker-side controls. `configured_on_account=false` for every broker-side item. `broker_rms_verified=false`.

| Control | Internal QORVEX | Broker-side evidence |
|---|---|---|
| Order quantity limits | lot-multiple validation; max open positions 1 | unverified |
| Order value limits | exposure 10000 and fat-finger checks | unverified |
| Exposure | internal max exposure 10000 | unverified |
| Position limits | max open positions 1 | unverified |
| Loss controls | daily loss ceiling 400 | unverified |
| Rate limits | 5 OPS / 10 ceiling / 400 per min / 5000 per day | documented public 10 OPS / 429; account confirmation pending |
| Rejection behaviour | local refusal before network while disabled | live broker rejection unverified |
| Emergency controls | local admission block; live cancel-all disabled | broker kill-switch unverified |
| Allowed instruments | NFO identity required on M9 path | NFO enablement unconfirmed |
| Allowed order types | LIMIT and SL DAY only | broker algo order-type confirmation pending |

Documented broker rules are not treated as configured account limits. Internal software is not treated as Zerodha RMS.

---

## 7. Owner decision register

No legal declaration or personal commitment was made for the owner.

| ID | Decision | Recommendation | If unresolved |
|---|---|---|---|
| personal_account_only | Confirm personal-account-only / immediate-family operation | Owner records any declaration only after reviewing broker whitelist text | API order access remains unauthorized |
| daily_logout_policy | Accept daily logout and fresh login | Keep daily renewal as a manual operator procedure | Session policy remains open |
| market_ioc_policy | Confirm MARKET, SL-M and IOC remain prohibited | Keep LIMIT and SL DAY only | Unverified types stay refused |
| ops_operating_target | Confirm operating target at or below 5 client OPS and never above 10 without registration | Keep the 5 OPS client limiter | OPS policy remains conservative and owner-unconfirmed |
| future_ops_above_10 | Decide whether any future strategy may exceed 10 OPS | Do not seek above-10 OPS without a later registered-algo programme | Above-10 operation stays refused |
| static_ip_purchase | Authorize any static-IP purchase or network change | Obtain a dedicated public static IP; do not treat the current DHCP address as static | Kite order APIs remain unavailable |
| whitelist_submission | Authorize Zerodha IP whitelist submission and family-use confirmation | Submit only after static-allocation evidence exists | No IP is sent to Zerodha |
| broker_registration_and_undertakings | Authorize any registration, undertaking or declaration | Make no filing until static IP, tagging and RMS evidence are complete | Nothing is submitted |

---

## 8. Tests

```text
tests.test_m10d_compliance_closure
7 OK
```

Focused combined suite: 194 OK. Broader integrated suite: 596 OK, skipped 5. M7 baseline: 511 OK, skipped 5.

---

## 9. M10D acceptance

**PASSED** for accurate classifications, tested OPS monitoring, tagging readiness, represented order restrictions, session-policy representation, RMS separation, and an explicit owner-decision register.

Compliance remains not ready. Ticket #638132 was not independently located. No external declaration or registration was made.
