# QORVEX M11C — Zerodha Order Adapter Report

**Date:** 26 Dec 2026  
**Scope:** Production adapter contract over documented Kite Connect v3 routes, dependency injection, read/mutation separation, and local mutation refusal.  
**Verdict:** Adapter contract and network-spy tests passed. Real mutation transport remains disabled. OMS still refuses the production adapter while mutation is disabled.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

---

## 1. Implemented

`src/execution/m11/adapter.py` extends the M9 disabled adapter. It does not replace M4 OMS.

Documented routes:

- `POST /orders/{variety}`
- `PUT /orders/{variety}/{order_id}`
- `DELETE /orders/{variety}/{order_id}`
- `GET /orders`
- `GET /orders/{order_id}`
- `GET /trades`
- `GET /orders/{order_id}/trades`
- `GET /portfolio/positions`
- `GET /user/margins`

Reads use an injected read-only client. Mutations are refused locally before network transmission. Injected mutation transport is never called. Error mapping covers session expiry, rate limit, timeout and transport failure.

M4 OMS construction still refuses any non-mock broker while `order_mutation_enabled()` is false.

---

## 2. Tested

`tests.test_m11c_order_adapter`: **6 tests, OK**

Mutation spy result: **0 outbound mutation requests**. Local refusals recorded for place, modify, cancel and cancel-all. Injected transport call list remained empty.

---

## 3. Safety

No real order was submitted, modified or cancelled. Cancel-all remains disabled.

Gate C: **PASSED** for contract, dependency injection and local mutation boundary.
