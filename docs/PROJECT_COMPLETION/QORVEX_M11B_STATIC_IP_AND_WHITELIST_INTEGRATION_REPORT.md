# QORVEX M11B — Static IP and Whitelist Integration Report

**Date:** 26 Dec 2026  
**Scope:** Primary/secondary static-IP configuration, egress comparison, unexpected-IP detection, whitelist readiness and fail-closed UI states.  
**Verdict:** M11B framework and synthetic tests passed. Production static IP remains `NOT_CONFIGURED`. The current Airtel DHCP address is not treated as static.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

---

## 1. Implemented

`src/execution/m11/static_ip.py` extends M10C egress and whitelist tooling and publishes the required UI states:

- `NOT_CONFIGURED`
- `CONFIGURED_UNVERIFIED`
- `VERIFIED`
- `IP_MISMATCH`
- `WHITELIST_PENDING`

Also implemented:

- Primary required, secondary optional
- Masked observations and change history
- Unexpected-IP detection
- Fail-closed validation
- Whitelist package preparation without submission
- Explicit refusal to treat DHCP observation as static allocation

`VERIFIED` requires configured address, matching observation, ISP static-allocation evidence and broker whitelist confirmation. Synthetic tests can produce `VERIFIED`. Production readiness stays blocked without genuine evidence.

No production `config/operator/static_ip.json` was written. No network setting was changed. No whitelist was submitted.

---

## 2. Tested

`tests.test_m11b_static_ip_whitelist`: **6 tests, OK**

Covered missing configuration, configured-unverified, mismatch, whitelist pending, genuine-evidence `VERIFIED` on a temporary synthetic file, and masked change history.

---

## 3. Runtime / production status

M10C evidence remains authoritative for the live network:

- ISP: Airtel
- Link: Wi-Fi DHCP
- Public egress previously observed as `223.181.x.x`
- Static allocation: not proven
- Production UI state: `NOT_CONFIGURED`

---

## 4. Owner actions

- Obtain a dedicated static public IP from Airtel or another provider
- Provide allocation evidence
- Later authorize whitelist submission
- Do not treat the current DHCP address as the whitelist IP

Gate B: **PASSED** for integration and synthetic verification. Production remains externally blocked.
