# M4.6 — Regulatory and Broker Compliance Register

**Programme:** QORVEX M4 Consolidated Engineering Programme, Phase 6
**Prepared:** 23 Dec 2026 (sources retrieved the same day)
**Scope:** SEBI, NSE and Zerodha/Kite Connect requirements applicable to a retail
individual running a self-developed, API-based options algorithm (NFO) through Zerodha.

> **This register is not a legal opinion and does not declare QORVEX legally compliant.**
> Passing software tests demonstrates only that the engineering controls behave as
> designed in synthetic conditions. Several obligations sit with the owner (as client)
> or with Zerodha (as broker) and cannot be satisfied by code. No response from
> Zerodha is treated as permission. Real execution, live broker authentication and
> order mutation remain disabled (`REAL_EXECUTION_AVAILABLE = False`,
> `order_mutation_enabled() = False`, `LIVE_BROKER_AUTH_ENABLED = False`).

## 1. Status vocabulary

| Status | Meaning |
|---|---|
| IMPLEMENTED | Engineering control exists in QORVEX code, but no dedicated automated test proves it |
| TESTED | Control exists and has passing synthetic tests (named below) |
| PENDING | Engineering work still to be done |
| EXTERNAL CONFIRMATION REQUIRED | Cannot be closed by engineering; it needs an owner action, a broker confirmation or legal judgement |

An entry may carry two statuses, for example "TESTED (engineering) + EXTERNAL CONFIRMATION REQUIRED (operational)".

Each entry separates three kinds of statement:
- **Published requirement:** the source's wording, quoted or closely paraphrased.
- **Engineering interpretation:** how QORVEX translates it into a control. This is our reading, not the regulator's.
- **Unresolved question:** what is still open and who must answer it.

## 2. Sources

| ID | Source | Reference / date | URL |
|---|---|---|---|
| S1 | SEBI circular, "Safer participation of retail investors in Algorithmic trading" | SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/0000013, 4 Feb 2025 (subsumed into the Master Circular for Stock Brokers, 17 Jun 2025) | https://www.sebi.gov.in/legal/circulars/feb-2025/safer-participation-of-retail-investors-in-algorithmic-trading_91614.html (PDF: https://www.sebi.gov.in/sebi_data/attachdocs/feb-2025/1738665456458.pdf) |
| S2 | SEBI circular (timeline), referenced in S5 | SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/132, 30 Sep 2025. Per S5, the framework took effect on 1 Apr 2026. Not fetched directly. | sebi.gov.in (not retrieved) |
| S3 | NSE implementation standards | NSE/INVG/67858 (Circular 471/2025), 5 May 2025 | https://nsearchives.nseindia.com/content/circulars/INVG67858.pdf |
| S4 | NSE detailed operational modalities | NSE/INVG/69255, 22 Jul 2025 | Retrieved via a mirror of the NSE PDF: https://avantiscdnprodstorage.blob.core.windows.net/legalupdatedocs/44820/NSE-issued-a-circular-regarding-safer-participation-of-Retail-investors-in-Algorithmic-trading-Detailed-Operational-Modalities-July232025.pdf. **The owner should re-download it from nseindia.com.** |
| S5 | NSE circular on tech-savvy retail investors | NSE/INSP/77559 (Circular 58/2026), 20 Nov 2026 (BSE equivalent: Notice 20261123-13, 23 Nov 2026) | https://nsearchives.nseindia.com/content/circulars/INSP77559.pdf |
| S6 | Kite Connect Terms and Conditions (§2 API usage, §2(e) automated trades, §13 tech-savvy declaration, record-keeping clause) | Live page, retrieved 23 Dec 2026 | https://www.kite.trade/terms/ |
| S7 | Kite Connect v3 docs: User / login flow | Live page, retrieved 23 Dec 2026 | https://kite.trade/docs/connect/v3/user/ |
| S8 | Kite Connect v3 docs: Orders, market protection | Live page, retrieved 23 Dec 2026 | https://kite.trade/docs/connect/v3/orders/ |
| S9 | Kite Connect v3 docs: Exceptions and rate limits | Live page, retrieved 23 Dec 2026 | https://kite.trade/docs/connect/v3/exceptions/ |
| S10 | Zerodha Support, "Kite Connect API FAQs" | Published 28 Apr 2026 | https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs |
| S11 | Zerodha Support, "What is a static IP and how to add one" | Published 12 May 2026 | https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/static-ip |
| S12 | Zerodha Support, "Maximum allowed order modifications exceeded" | Live page | https://support.zerodha.com/category/trading-and-markets/alerts-and-nudges/kite-error-messages/articles/order-modification-failed |
| S13 | Kite developer forum, Zerodha staff announcement "Preparing to comply with SEBI's retail algo rules" | 25 Mar 2026 | https://kite.trade/forum/discussion/15912/preparing-to-comply-with-sebis-retail-algo-rules-static-ip-ratelimits-order-types |
| S14 | Kite developer forum, Zerodha staff replies on automation, Algo ID and SL-M for options | 9 Oct 2026, 6 Oct 2026, 10 Dec 2026 | https://kite.trade/forum/discussion/16304/written-clarification-for-self-built-kite-connect-trading-system ; https://kite.trade/forum/discussion/16290/per-order-modification-cap-25-for-trailing-sl-l-orders-on-nifty-options-plus-order-to-trade ; https://kite.trade/forum/discussion/16453/kite-connect-is-fully-automatic-order-placement-allowed-for-my-own-account |
| S15 | Kite developer forum, Zerodha staff on daily manual login | 13 Apr 2026, 2 Sep 2026 | https://forum.kite.trade/t/python-and-kite-connect-api-tokenexception-error/15120 ; https://kite.trade/forum/discussion/16226/how-to-keep-the-api-running |

**Source weight:** S1–S5 are regulatory instruments. S6–S12 are the broker's published terms and documentation. S13–S15 are statements by broker staff on a public forum. They show how Zerodha operates, but they are **not** contractual and do not override S6.

## 3. Register

### C1 — Eligibility (who may use client static-IP API algo access)

- **Published requirement:**
  - Static IP access is "intended only for 'Tech-savvy Retail Investors' who develop their own algos using programming knowledge" (S5 §1).
  - Algos developed by tech-savvy retail investors themselves need exchange registration only above the orders-per-second threshold. They may be used by the investor's family (self, spouse, dependent children, dependent parents), but not by other investors (S1 §I(c)).
  - The Kite client must hold an exchange-approved Unique Client Code (UCC) account with Zerodha (S6 definitions).
  - For tech-savvy client algos, "the entire responsibility of the logic of the strategy and RMS requirement… will be ensured by the Tech Savvy client" (S4 §13.1.3).
- **Engineering interpretation:**
  - QORVEX is a single-owner system with no multi-user or third-party order path.
  - The strategy and the risk-management system (RMS) are under the owner's control. Engineering evidence that client-side RMS exists is provided under C8.
- **QORVEX location:** single-owner design; the broker secret is kept out of the UI process (governance rule); `src/execution/execution_safety.py` provides client-side RMS.
- **Test evidence:** not testable in software.
- **Unresolved questions:**
  1. Does the owner meet the "develops own algos using programming knowledge" definition, given that QORVEX is built with substantial AI-assisted coding? This is the owner's legal judgement and is not answered by this register.
  2. Is NFO (F&O) trading enabled on the owner's Zerodha account? (Owner to verify.)
- **Status:** EXTERNAL CONFIRMATION REQUIRED.

### C2 — Undertakings and declarations

- **Published requirement:**
  - Brokers must obtain an undertaking that the client meets the tech-savvy definition. It must include: "we shall have no recourse to the Investor Grievance mechanism of the Exchange in the event of losses incurred on account of the logic of Algo used" (S5 §§3–4). The penalty for the broker if the undertaking is missing is ₹5,000 per client (S5).
  - Kite terms §13: registering a static IP, **or placing orders from one**, constitutes the undertaking (S6). Its contents:
    - (a) meets the tech-savvy definition;
    - (b) no grievance recourse for algo-logic losses;
    - (c) algo logic resides on the static-IP system, and no third party may use the IP or credentials;
    - (d) remove the static IP if the client stops qualifying.
  - The static IP registration screen carries a declaration that the IP is used exclusively by the client and/or immediate family (S11).
- **Engineering interpretation:** these are personal legal undertakings by the owner. QORVEX can support clause (c) by never transmitting API credentials to third parties and by keeping the strategy local.
- **QORVEX location:** no third-party order path; credentials stay out of reports and the UI (governance rules).
- **Test evidence:** none possible. The undertaking is a legal act.
- **Unresolved question:** none for engineering. The owner must read and personally accept S6 §13 before registering a static IP.
- **Status:** EXTERNAL CONFIRMATION REQUIRED (owner action).

### C3 — Static IP

- **Published requirement:**
  - The client must give the broker a static IP mapped to the API key. A secondary IP is optional (S3 §A.1–2).
  - The mapped IP may be changed at most once per calendar week (S3 §A.6).
  - An IP may be shared only within the family (S3 §A.7).
  - Zerodha: from 1 Apr 2026, a static IP is required for API order placement. Only order endpoints (place, modify, cancel) are validated; market data, order book and positions are not (S11, S13).
  - Orders from an unregistered IP are rejected. The whitelisted IP must exactly match the egress IP; for example, IPv6 egress with only IPv4 whitelisted is rejected (S10).
- **Engineering interpretation:**
  - Order mutation must not be enabled unless the host's current public egress IP equals a whitelisted IP.
  - A preflight check (egress IPv4/IPv6 versus owner-declared whitelist) should block the order-mutation gate on mismatch.
  - Read-only data paths are unaffected.
- **QORVEX location:** none yet. No egress-IP preflight exists.
- **Test evidence:** none.
- **Unresolved questions:**
  1. Does the owner's machine (a Windows desktop) have an ISP static IP?
  2. Has a static IP been registered in the Kite developer console? (Owner to verify; QORVEX must not access the console.)
- **Status:** PENDING (egress-IP preflight) + EXTERNAL CONFIRMATION REQUIRED (IP provisioning and registration).

### C4 — Authentication and session expiry

- **Published requirement:**
  - Brokers must use OAuth-only authentication with two-factor authentication (S1 §I(d)).
  - All API sessions are compulsorily logged out every day before the next trading day (S3 §A.8).
  - The access token expires at 06:00 the next day (a regulatory requirement), or earlier on logout or master logout (S7).
  - The API secret must never be embedded in client-side applications (S7).
  - Zerodha staff: the exchange mandates a manual login at least once a day. Automated login is "not recommended or supported". Tokens are flushed around 07:30 and should be generated after 07:35 (S15).
- **Engineering interpretation:**
  - QORVEX must not automate the login or two-factor step.
  - QORVEX must treat a session-expired error as a hard stop for order paths, and must keep the API secret out of the desktop UI.
- **QORVEX location:**
  - `src/broker_auth/gates.py`: `LIVE_BROKER_AUTH_ENABLED = False`.
  - `src/operations/auth_probe.py`: cached authentication probe; session-expired and config errors are classified by exception class name.
  - `src/operations/read_only_kite.py`: refuses `generate_session`, `renew_access_token` and `invalidate_*`.
  - No TOTP or two-factor automation code exists in `src/` (searched for `pyotp`, `totp` and `two_factor`: no matches).
- **Test evidence:**
  - `tests/test_m4_1_operational_reliability.py`: authentication probe classification and caching.
  - `tests/test_m4_3_risk_safety.py`: the read-only proxy refuses session-mutating methods.
- **Unresolved question:** QORVEX does not proactively invalidate the session at end of day; it relies on the broker's 06:00 expiry. S3 §A.8 is addressed to brokers, so this is believed sufficient. Confirm with Zerodha whether client-side logout is expected.
- **Status:** TESTED (no-automation and read-only guards) + EXTERNAL CONFIRMATION REQUIRED (the daily manual login is an owner procedure).

### C5 — Algo tagging and registration

- **Published requirement:**
  - All algo orders through broker APIs are tagged with an exchange-provided unique identifier (S1 §I(b), §II(b)).
  - Orders below 10 orders per second are tagged "Algo" with a generic exchange algo ID. Registration is not required (S3 §B.3).
  - For non-registered client algos, the **member (broker)** sends the generic value in the Algo ID field of the order message and routes these algos through one predefined API key (S4 §8.2.4, S3 §A.4).
  - Above 10 orders per second, the broker must register the algo with the exchange to obtain a unique algo ID (S4 §8.2.3; S10 FAQ 8).
  - Zerodha staff: below 10 orders per second, "No separate Algo ID is required" (S14, 10 Dec 2026).
  - Kite's `tag` field is a client reference (alphanumeric, maximum 20 characters, per S8). It is **not** the exchange algo ID.
- **Engineering interpretation:**
  - QORVEX stays below the threshold (see C6), so it needs no registration and sends no `algo_id`.
  - QORVEX tags every order with a deterministic 20-character alphanumeric client tag for its own audit trail and reconciliation.
- **QORVEX location:**
  - `src/execution/oms/model.py`: `broker_tag_for()` and `validate_broker_tag()`.
  - `src/execution/oms/store.py`: UNIQUE `broker_tag`.
  - `src/execution/oms/mock_broker.py`: validates the tag.
- **Test evidence:** `tests/test_m4_2_oms.py::TestModel::test_broker_tag_is_20_char_alphanumeric_and_deterministic` plus the lifecycle tests.
- **Unresolved question:** none for engineering, unless the strategy ever needs more than 10 orders per second. That would require exchange registration first and is out of scope.
- **Status:** TESTED.

### C6 — Order-frequency limits

- **Published requirement:**
  - Threshold Orders Per Second (TOPS): at most 10 orders per second per exchange, measured on the broker server's calendar-clock second. The broker rejects excess orders (S3 §B.2, §B.5).
  - Zerodha: 10 orders per second per client account, with HTTP 429 beyond that (S10). Also 400 orders per minute and 5,000 orders per day per user (S9).
  - Rejected or invalid requests count towards limits (S10).
  - At most 25 modifications per order; after that the order must be cancelled and re-placed (S9, S12).
  - Order slicing is capped at 10 slices (S13).
- **Engineering interpretation:**
  - QORVEX enforces client-side limits that are stricter than the broker's: 5 orders per second, 400 per minute, 5,000 per day, plus a 10 orders-per-second ceiling for NFO.
  - Every submit, modify and cancel passes the central rate controller.
  - QORVEX refuses a 26th modification locally and never auto-slices.
- **QORVEX location:**
  - `src/compliance/rate_control.py`: `RateLimitConfig` (`broker_limit_ops=5`, `broker_limit_opm=400`, `broker_limit_daily=5000`, NFO 10) and `CentralOrderRateController`.
  - `src/execution/oms/service.py`: rate checks at submit, modify and cancel; `max_modifications=25`.
- **Test evidence:** `tests/test_m4_2_oms.py::test_rate_limit_refuses_before_broker`, `::test_modification_cap_and_guards`, plus `tests/test_p3_p4_rate_control_and_algo_id.py`.
- **Unresolved question:** none.
- **Status:** TESTED.

### C7 — Market protection and restricted order types

- **Published requirement:**
  - Market and SL-M orders must carry market protection. A value of 0 is rejected. Allowed values are -1 (automatic) or a percentage greater than 0 and up to 100. The parameter does not apply to LIMIT or SL orders (S8, S10, S13).
  - Exchanges may restrict order types or contracts for client algos, and brokers block them (S3 §B.4).
  - Zerodha staff: "SL-M is not supported for options" (S14, 6 Oct 2026).
- **Engineering interpretation:**
  - QORVEX rejects locally:
    - a missing, zero or out-of-range market protection on MARKET and SL-M orders;
    - market protection supplied on LIMIT or SL orders;
    - **(new in M4.6)** SL-M on option contracts (symbols ending `CE` or `PE`).
  - The NFO exchange allowlist limits the contract universe.
- **QORVEX location:** `src/execution/oms/model.py`: `validate_order_request()` and `is_option_symbol()`; `src/execution/oms/mock_broker.py` mirrors the rules.
- **Test evidence:** `tests/test_m4_2_oms.py::TestModel::test_market_protection_rules`. It now also asserts `sl_m_not_supported_for_options` and that SL-M remains accepted on a futures symbol. The M4.2 and M4.3 suites pass 82/82 after this change.
- **Unresolved questions:**
  1. The SL-M restriction comes from a forum reply, not the API docs. QORVEX applies it conservatively; Zerodha should confirm in writing.
  2. Is the current exchange list of restricted order types for client algos published anywhere? None was found.
- **Status:** TESTED (engineering) + EXTERNAL CONFIRMATION REQUIRED (written confirmation of the SL-M restriction and the restricted-type list).

### C8 — Broker and client risk controls

- **Published requirement:**
  - API connectivity "should be equipped with the necessary RMS checks by the brokers" (S3 §B.1).
  - For tech-savvy client algos, the client is responsible for strategy logic and the risk-management (RMS) requirement (S4 §13.1.3).
  - Exchanges can kill rogue algos (S3 §J.3).
  - Zerodha may monitor all API traffic (S6 §2(d)) and runs order-to-trade-ratio surveillance (S14).
- **Engineering interpretation:**
  - QORVEX carries its own mandatory pre-trade gate and does not rely on broker RMS. The gate checks:
    - the emergency stop;
    - integrity of the pinned, owner-attested risk profile;
    - instrument validity;
    - quote staleness and spread;
    - a 10% fat-finger price band;
    - underlying data age;
    - decision de-duplication;
    - stop-loss and per-trade risk;
    - daily loss;
    - trades per day;
    - open positions;
    - exposure;
    - margin freshness.
  - Every decision is audited. The gate fails closed: if auditing fails, everything except cancellations is refused.
- **QORVEX location:**
  - `src/execution/execution_safety.py` (`ExecutionSafetyGate`, `PinnedRiskProfile`, `sign_owner_approval`).
  - `src/execution/oms/service.py`: admission is mandatory, and a non-mock broker requires `ExecutionSafetyGate` plus `order_mutation_enabled()`.
  - Strict `owner_approved is True` checks in the decision and runtime paths.
- **Test evidence:** `tests/test_m4_3_risk_safety.py` (38 tests) and `tests/test_m4_2_oms.py` (44 tests).
- **Unresolved questions:**
  1. Production market-data, margin and P&L providers for the gate are not yet built (M4.3 blocker).
  2. The attestation key has not been provisioned.
  3. Zerodha's own RMS parameters for the account are unknown to QORVEX.
- **Status:** TESTED (synthetic) + PENDING (production providers and key provisioning).

### C9 — Audit trail and retention

- **Published requirement:**
  - All algo orders carry the exchange identifier "to establish audit trail" (S1 §II(b)).
  - The broker must keep a sound audit trail for API orders and trades for at least 5 years (S4 §10.3).
  - **The client** must "maintain complete and accurate trails, books, records, and logs… for at least 5 years (or as per applicable law)" and allow Zerodha to inspect them on 14 days' notice (S6).
- **Engineering interpretation:**
  - QORVEX keeps append-only, hash-chained records: OMS events, compliance decisions, and emergency-stop audit records with an anchor file.
  - The retention policy defaults to 1,825 days, and the health report fails if it is set lower.
  - Off-host backup metadata exists. It does not claim storage-side write-once (WORM) guarantees.
- **QORVEX location:**
  - `src/execution/oms/store.py`: `oms_events` with `prev_hash`/`event_hash` and `verify_event_chain()`.
  - `src/compliance/audit_trail.py`: `_DEFAULT_RETENTION_DAYS = 1825`.
  - `src/compliance/health_report.py`: retention of at least 1,825 days required.
  - `src/compliance/offhost_backup.py`.
  - `src/compliance/emergency_stop.py`: audit plus anchor.
- **Test evidence:**
  - `tests/test_m4_3_risk_safety.py`: OMS event-chain verification and tamper detection (`verify_event_chain`), compliance-decision audit, and emergency-stop audit failures.
  - `tests/test_compliance_audit_and_governance.py`: audit-trail hash chaining.
- **Unresolved questions:**
  1. No operational off-host backup target has been configured or verified.
  2. Five-year physical retention depends on owner infrastructure.
- **Status:** TESTED (record integrity and retention configuration) + EXTERNAL CONFIRMATION REQUIRED (owner backup target and retention practice).

### C10 — Emergency stop (kill switch)

- **Published requirement:**
  - Exchanges have authority to kill rogue algos (S3 §J.3).
  - Exchanges must identify dysfunctional algos (loops or runaway behaviour), have them shut down, remove their outstanding orders, and in an emergency shut down the broker terminal (SEBI exchange-level provisions; see S1 context).
  - No published rule found requires a retail client to have a specific client-side kill switch. However, S4 §13.1.3 places RMS responsibility on the tech-savvy client.
- **Engineering interpretation:**
  - QORVEX's emergency stop is persistent and survives restarts. It is tamper-evident (anchor digest, generation counter, rollback detection) and blocks all new risk-increasing admissions. Risk-reducing actions such as cancellations remain allowed.
  - Recovery needs an audited owner approval. If the audit write fails, the system re-stops.
  - Cancelling working orders at the broker on activation requires the real broker adapter, which is gated.
- **QORVEX location:** `src/compliance/emergency_stop.py` (`activate_stop`, `authorize_recovery`, `assert_admissions_allowed`, `verify_integrity`); `ExecutionSafetyGate.admit`.
- **Test evidence:** `tests/test_m4_3_risk_safety.py` (anchor missing, corrupt or rolled back; audit-failure re-stop; persistence) and `tests/test_p5_1_safety_assurance.py`.
- **Unresolved questions:**
  1. Bulk cancel and flatten at the broker on emergency stop is not implemented. It depends on the OMS real-broker adapter, which is owner-gated.
  2. The owner should record a manual fallback: cancel orders and exit positions via Kite Web or app, or call Zerodha's dealing desk.
- **Status:** TESTED (admission blocking and integrity) + PENDING (broker-side bulk cancel) + EXTERNAL CONFIRMATION REQUIRED (manual fallback procedure).

### C11 — Hosting

- **Published requirement:**
  - The tech-savvy client "is required to host the Algo using a static IP at their end where Algo logic resides instead of hosting the Algo on Trading Member's cloud server" (S5, quoting S4 Annexure I §14).
  - Kite terms §13(c): "The algo logic resides at my end, on the system using the registered static IP" (S6).
  - A static IP may come from an ISP, a cloud provider or a VPN/VPC service (S10).
  - The API licence is "for use within India" (S6 §2(a)).
- **Engineering interpretation:**
  - Strategy logic, the OMS and the broker adapter must run on the same owner-controlled host whose egress IP is whitelisted.
  - Using a third-party algo platform or a shared or rotating proxy is not acceptable.
  - A personal cloud VM in India with a fixed IP appears permissible under S10, but it must still be the owner's own system under S6 §13(c).
- **QORVEX location:** all components run on the owner's Windows host (engine, supervisor, UI, collector). No remote order relay exists.
- **Test evidence:** none possible.
- **Unresolved questions:**
  1. The production host has not been chosen: the current desktop or an owner-controlled VPS in India.
  2. If a VPN or VPS is used, confirm with Zerodha that it counts as "at their end".
- **Status:** EXTERNAL CONFIRMATION REQUIRED.

### C12 — API terms and unattended execution

- **Published requirement:**
  - **Kite Connect Terms §2(e):** "The APIs are not meant for placing fully automated trades (without manual intervention). If you wish to use the APIs for full automation, you should seek necessary approvals from the exchange." (S6, live text on 23 Dec 2026)
  - Access only by documented means (S6 §2(a)).
  - Use beyond the rate limits needs written consent (S6 §2(b)).
  - Live market data must not be redistributed (S6 §2(a)).
  - **Conflicting broker-staff statements:**
    - Zerodha staff on the forum (S14, 10 Dec 2026): "Yes, you can automate order placement. Since your order rate is below 10 OPS, exchange algo registration is not required."
    - S14 (9 Oct 2026): strategies up to 10 orders per second "do not require exchange registration or an algo ID".
    - S15: the service may run around the clock after the daily manual login.
- **Engineering interpretation:**
  - The published terms (S6 §2(e)) and the staff forum replies (S14) **conflict**.
  - Under S6's conflict clause, published terms and agreements prevail over informal statements.
  - QORVEX therefore treats fully unattended order placement as **not permitted** until Zerodha confirms in writing to the owner.
  - Until then, any live operation must keep a human in the loop: the owner logs in manually each day and supervises during market hours, with the emergency stop available.
- **QORVEX location:** real execution is disabled by three independent gates (`REAL_EXECUTION_AVAILABLE`, `order_mutation_enabled()`, `LIVE_BROKER_AUTH_ENABLED`). The OMS refuses non-mock brokers unless the gates are open and `ExecutionSafetyGate` is present.
- **Test evidence:** `tests/test_m4_2_oms.py::test_non_mock_broker_refused_while_execution_disabled`; `tests/test_p5_1_safety_assurance.py`.
- **Unresolved question:** obtain a **written** clarification from kiteconnect@zerodha.com on whether S6 §2(e) restricts a self-developed algo below 10 orders per second that places orders without per-order confirmation. This is the owner's action. **Silence or no reply is not permission.**
- **Status:** EXTERNAL CONFIRMATION REQUIRED (blocking for any unattended live operation).

## 4. Summary

| # | Topic | Status |
|---|---|---|
| C1 | Eligibility | EXTERNAL CONFIRMATION REQUIRED |
| C2 | Undertakings | EXTERNAL CONFIRMATION REQUIRED (owner action) |
| C3 | Static IP | PENDING (egress-IP preflight) + EXTERNAL CONFIRMATION REQUIRED |
| C4 | Auth and session expiry | TESTED + EXTERNAL CONFIRMATION REQUIRED (manual daily login procedure) |
| C5 | Algo tagging and registration | TESTED |
| C6 | Order-frequency limits | TESTED |
| C7 | Market protection and restricted types | TESTED + EXTERNAL CONFIRMATION REQUIRED (SL-M confirmation) |
| C8 | Risk controls | TESTED (synthetic) + PENDING (production providers, attestation key) |
| C9 | Audit retention | TESTED + EXTERNAL CONFIRMATION REQUIRED (backup target) |
| C10 | Emergency stop | TESTED + PENDING (broker bulk cancel) + EXTERNAL CONFIRMATION REQUIRED (manual fallback) |
| C11 | Hosting | EXTERNAL CONFIRMATION REQUIRED |
| C12 | API terms and unattended execution | EXTERNAL CONFIRMATION REQUIRED (blocking) |

**Overall:** the engineering controls for C4–C10 behave as designed in synthetic tests. **QORVEX is not cleared for live operation.** The blocking items are:
- C1 eligibility judgement;
- C2 undertakings;
- C3 static-IP provisioning and the preflight check;
- C11 host decision;
- C12 written confirmation from Zerodha on automated execution.

## 5. Actions

| Owner | Action |
|---|---|
| Owner | Decide C1 (tech-savvy eligibility). Read and accept the S6 §13 undertaking only if it applies (C2). |
| Owner | Choose the production host and provision a static IP; register it in the Kite developer console (C3, C11). |
| Owner | Email kiteconnect@zerodha.com asking for written answers on: (a) S6 §2(e) versus fully automated orders below 10 orders per second; (b) SL-M on options; (c) whether VPS/VPN hosting satisfies "at their end"; (d) client-side daily logout expectations (C4, C7, C11, C12). |
| Owner | Configure and verify the off-host backup target for 5-year retention (C9). Write the manual emergency-stop fallback procedure (C10). |
| Engineering (next milestone) | Egress-IP preflight that blocks the order-mutation gate on mismatch (C3). |
| Engineering (next milestone) | Production market-data, margin and P&L providers (C8). |
| Engineering (next milestone) | Broker bulk cancel on emergency stop, behind the existing gates (C10). |
| Engineering (next milestone) | M4.4 reconciliation service (R1–R8). |

## 6. Change made during M4.6

`src/execution/oms/model.py`: added `is_option_symbol()`, and `validate_order_request()` now rejects SL-M on option symbols with `sl_m_not_supported_for_options`. This is a fail-safe tightening: it refuses more and permits nothing new. `tests/test_m4_2_oms.py::test_market_protection_rules` was updated to match (SL-M stays valid on a futures symbol). Focused result: M4.2 + M4.3, 82 tests, OK.
