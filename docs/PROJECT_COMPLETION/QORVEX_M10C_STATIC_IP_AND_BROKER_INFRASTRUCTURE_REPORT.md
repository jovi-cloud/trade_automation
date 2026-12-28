# QORVEX M10C — Static IP and Broker Infrastructure Readiness

**Date:** 26 Dec 2026  
**Scope:** Current network assessment, static-IP provider comparison, fail-closed egress tooling, and Zerodha whitelist preparation.  
**Verdict:** M10C assessment and tooling passed. The current connection is not a verified static allocation. No IP was purchased, no network setting was changed, and nothing was submitted to Zerodha.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

Live execution remains disabled. This report is not a broker approval.

---

## 1. Current network status

Inspected without changing host or broker configuration. Public addresses are masked.

| Finding | Evidence |
|---|---|
| Current ISP / ASN | AS24560 Bharti Airtel Ltd., Telemedia Services |
| Service area observed | Kochi, Kerala, IN |
| Host link | Wi-Fi, DHCP enabled, Connected |
| Host IPv6 global address | None observed |
| Current public egress | `223.181.x.x` (HTTPS echo, masked) |
| CGNAT | No. Observed address is a global public IPv4, not in `100.64.0.0/10` |
| `config/operator/static_ip.json` | Absent |
| `config/operator/egress_ip.json` | Absent |
| Static or dynamic | Not proven static. DHCP is enabled. A short unchanged observation is not static-allocation evidence |
| Suitable for Kite order APIs | No. Dedicated static allocation and broker whitelist confirmation are both missing |
| Change after router restart / ISP reconnect | Possible. DHCP public addressing can change. No evidence currently prevents that |
| Primary / secondary | Zerodha requires a primary static IP. Secondary is optional. Neither is configured |

Classification: `NOT_CONFIGURED`.  
`verified=false`. `suitable_for_kite_order_apis=false`.

The currently observed address is **not** proposed as a whitelist IP.

---

## 2. Existing verifier trustworthiness

`src/compliance/egress_ip.py` fails closed on missing configuration, missing observation, mismatch and stale evidence. It masks observed addresses. A matching observer is still not broker-whitelist confirmation.

M10C wraps that verifier in `src/execution/m10/egress_monitor.py`:

- current public IP observation
- configured approved IP comparison
- static-IP readiness
- unexpected IP-change detection
- whitelist match
- primary/secondary readiness
- missing-configuration fail-closed behaviour

`VERIFIED` requires all of: configured static IP, ISP static-allocation evidence, matching observation, suitable public egress, no unexpected change, and broker whitelist confirmation. Missing evidence fails closed. Public dashboard payloads receive masked addresses only.

---

## 3. Provider assessment

No purchase or subscription was made. Prices below are quoted only where an official page was independently fetched or a reachable official source was confirmed. Residential Airtel static-IP add-on pricing was **not** confirmed on the official Kochi or Xstream plan pages and is therefore not stated as a procurement figure.

Zerodha official sources:

- Static IP required for API order placement. Dedicated article: effective 1 April 2026. [support.zerodha.com static-IP article](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/static-ip)
- Kite Connect FAQ also states a static IP is required, including below 10 OPS. The FAQ date text says 1 April 2025. Both official pages were read; QORVEX treats the dedicated static-IP article as the current dedicated source and does not treat the date discrepancy as a waiver. [Kite Connect API FAQs](https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs)
- At least one primary IP is required. Up to two IPs. Secondary is optional.
- Order APIs from an unregistered IP are rejected. Market data, order book and positions remain accessible from any IP.
- Whitelist change is limited to once per calendar week.
- Family sharing requires an owner declaration. QORVEX did not make that declaration.

Zerodha FAQ lists ISP, cloud, or VPN/VPC as possible acquisition sources. QORVEX does **not** treat a VPN or cloud-hosted IP as satisfying this desk's requirement. The running engine currently egresses from the local Airtel connection. Any cloud or VPN path would be a network and architecture change requiring separate owner authorization, matching origin-IP evidence, and broker whitelist confirmation.

| Provider | Availability in observed area | Dedicated public IPv4 / static | Business vs residential | Primary / secondary | Charges independently confirmed this session | Suitability for broker whitelist |
|---|---|---|---|---|---|---|
| Airtel Xstream residential, current connection | Current connection is Airtel in Kochi | Current address is public IPv4, not proven static | Current service appears residential/DHCP | Not allocated | Official Kochi plan page lists broadband plans from ₹499/month + GST and does **not** list a static-IP add-on. [Kochi plans](https://www.airtel.in/plans/broadband/kochi/) | Current connection is not whitelist-ready |
| Airtel Campus Wi-Fi / business | Official page states PAN India | Official page documents static IP. Business FAQ states static IP ₹150 plus GST monthly; AOI 1499 includes one free static IP. Documents required: GSTIN, Company PAN, or MSME certificate. [Campus Wi-Fi](https://www.airtel.in/b2b/campus-wifi/) | Business terms; not the current residential connection | One static IP documented; secondary not confirmed on the fetched page | Yes, from the official Campus Wi-Fi page | Possible later owner path if eligibility and local feasibility are confirmed. Not purchased |
| Jio | Current ISP is Airtel, not Jio | Official HSI material states public static IPv4 on select business plans. [Jio HSI](https://www.jio.com/business/services/connectivity/high-speed-internet/) Official Business Broadband Max page, fetched by HTTP, contains Public Static IP. Residential JioHome FAQ page fetched this session did not offer a static-IP product | Business product; residential static IP not evidenced | Not confirmed for this desk | Current tariff table not independently extracted | Would require a new Jio business connection and feasibility check. Not pursued |
| ACT Fibernet | Official new-connection city list does not include Kochi or any Kerala city. [ACT new connection](https://www.actcorp.in/new-connection) | Official business plans include 1 free static IP. [ACT EB plans](https://www.actcorp.in/enterprise-business/eb-plans) | Business | One static IP on listed CBB plans | CBB5999 ₹5,999/month + GST with 1 free static IP, from the official EB plans page | Not evidenced as available at the owner's current location |
| BSNL Bharat Fiber | Kerala circle exists; current connection is not BSNL | Search results cite official circle pages listing FMC-based annual static-IP charges, including a second-IP tier on higher FMC plans | Typically available on request | Circle pages mention additional IP on some FMC bands | Independent live fetch and browser load of `kolkata.bsnl.co.in`, `calcutta.bsnl.co.in`, `chennai.bsnl.co.in` and `kerala.bsnl.co.in` timed out. Prices are therefore **not** treated as independently confirmed for procurement | Possible later comparison only after official Kerala-circle confirmation |

CGNAT: the current Airtel observation is a public IPv4, so the present path is not CGNAT. A future ISP or plan change could still introduce CGNAT and must be re-checked.

Reliability / SLA: Airtel Campus Wi-Fi marketing text mentions industry-standard uptime language. That is not an account-specific SLA for this desk. No provider SLA was purchased or accepted.

Support: Airtel business page lists 1800-103-8325. No support ticket was opened.

---

## 4. Whitelist preparation

`src/execution/m10/whitelist.py` prepares a checklist only.

| Item | Status |
|---|---|
| Proposed primary IP | Unavailable. Current DHCP observation `223.181.x.x` is not proposed |
| Optional secondary IP | None |
| Static-allocation evidence | Absent |
| Broker account / API requirements | Static IP required for place/modify/cancel; primary required; secondary optional; one change per calendar week |
| Change-control procedure | Documented in the whitelist package |
| Post-submission validation | Documented; not executed |
| Submitted to Zerodha | No |
| Ready to submit | No |

Blockers include missing static allocation, missing owner purchase authorization, missing whitelist-submission authorization, and the undeclared family-use confirmation.

---

## 5. Tests

```text
tests.test_m10c_static_ip_infrastructure
7 OK
```

Covered: missing configuration fails closed and masks observation; observed address is not treated as static; matching observer without allocation/whitelist is not VERIFIED; VERIFIED requires allocation and broker confirmation; unexpected IP change is detected; CGNAT and missing observation fail closed; whitelist package is prepared and not submitted.

Focused combined M10C/D/E plus prior M9R/M10/M9/API/UI suite: 194 OK.  
Broader integrated suite: 596 OK, skipped 5.  
M7 baseline: 511 OK, skipped 5.

---

## 6. External actions left unexecuted

- Static IP purchase
- Network configuration change
- Public egress IP change
- Zerodha whitelist submission
- Broker or exchange registration
- Owner declaration

---

## 7. M10C acceptance

**PASSED** for accurate network assessment, evidence-based provider comparison, fail-closed static-IP validation, unexpected-change detection, whitelist preparation, and non-execution of purchase/configuration/submission.

Outstanding owner actions: authorize any static-IP procurement, later whitelist submission, and any required declaration.

Running engine PID 27476 and UI PID 11220 were not restarted. Live `/api/health` still serves the M9R M10 view and does not yet publish the new M10C fields. On-disk readiness remains fail-closed: static IP `NOT_CONFIGURED`.
