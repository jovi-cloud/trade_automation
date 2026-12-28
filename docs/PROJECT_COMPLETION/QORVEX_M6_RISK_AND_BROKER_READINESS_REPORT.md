# QORVEX Milestone 6 — Production Risk Engine and Broker Readiness

**Date:** 26 Dec 2026  
**Scope:** Close the M5 safety-engineering gaps. No genuine Zerodha order placement. No execution gate opened. No process restarted. No credential, session, or `.kite/` content read.  
**Verdict:** The deterministic safety gate now enforces stop freshness, market-evidence provenance, and broker-account evidence, and fails closed with machine-readable reasons. Live order execution remains unavailable. Overall execution readiness is **NOT_READY**. Observational market analysis remains available.

Approved risk-profile file hash, independently recomputed after this milestone:

`config/operator/desk_config.json` SHA-256 = `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

Approved thresholds used, unchanged:

| Parameter | Approved value | Source |
|---|---|---|
| `stop_freshness_seconds` | 300 | `config/operator/desk_config.json:3` |
| `max_underlying_age_seconds` | 120 | `config/operator/desk_config.json:4` |
| `max_quote_age_seconds` | 10 | `config/operator/desk_config.json:5` |
| `max_collector_evidence_age_seconds` | 120 | `config/operator/desk_config.json:6` |
| `max_spread_pct` | 2 | `config/operator/desk_config.json:14` |

Clock-skew tolerance reuses the existing engineering constant `QUOTE_FUTURE_TOLERANCE_SECONDS = 5` (`src/execution/execution_safety.py:36`). Account-snapshot age reuses the existing engineering constant `DEFAULT_MARGIN_MAX_AGE_SECONDS = 60` (`src/execution/execution_safety.py:37`). No new risk-profile values were introduced.

---

## 1. Architecture changes

M5 found that `ExecutionSafetyGate` already enforced emergency stop, reconciliation, pinned profile, instrument, quote validity/age/spread/volume, underlying age, stop price, per-trade risk, realised daily loss, trades/day, open positions, exposure, and margin. Those checks were kept. M6 added the missing fail-closed inputs rather than duplicating them.

New modules:

| Module | Role |
|---|---|
| `src/execution/broker_account.py` | Account snapshot, mock/PAPER/read-only Kite providers, disabled future execution provider |
| `src/execution/execution_readiness.py` | Deterministic A–G readiness assessment |
| `src/execution/transient_market_evidence.py` | In-memory `TRANSIENT_KITE_MEMORY` market-data port; no persistence |

Gate wiring:

- `account` is now a mandatory constructor dependency (`src/execution/execution_safety.py:291-316`).
- PAPER OMS route injects `PaperSimulationAccountProvider` (`src/execution/oms/paper_route.py:216-230`).
- Isolated OMS fixtures inject `MockOfflineAccountProvider`.
- Collector import closure was not edited. `src/integrations/kite/collector_cli.py` does not import the new modules.

Existing controls retained: owner attestation, pinned fingerprint, emergency stop, CLEAN reconciliation, instrument/lot/tick/freeze, quote bid/ask/spread/volume, per-trade risk, trades/day, open positions, exposure, margin availability, rate control, audit chain.

---

## 2. Stop-freshness enforcement

The approved threshold is read from the pinned profile (`cfg.stop_freshness_seconds`), not replaced by a hardcoded 300 (`src/execution/execution_safety.py:656-659`).

Entry admission now requires `metadata.stop_loss_observed_at` after a positive `stop_loss_price` (`src/execution/execution_safety.py:555-559`). Risk-increasing modifications also require a fresh stop timestamp (`src/execution/execution_safety.py:450-456`).

Rejection reasons, all written to the compliance audit trail by `admit()`:

| Condition | Reason |
|---|---|
| Missing timestamp | `stop_timestamp_missing` |
| Unparseable timestamp | `stop_timestamp_malformed` |
| Naive timestamp | `stop_timestamp_naive` |
| Future beyond 5s skew | `stop_timestamp_in_future` |
| Age greater than profile threshold | `stop_evidence_stale` |
| Threshold absent | `stop_freshness_threshold_missing` |

Comparisons are timezone-aware (`src/execution/execution_safety.py:629-637`). Age equal to the threshold is accepted; age greater than the threshold is refused. PAPER entries copy `ManualStop.set_at` into the order metadata (`src/execution/oms/paper_route.py:307-325`).

Boundary tests cover fresh, missing, malformed, naive, future, exact 300s, 301s stale, and a pinned profile whose threshold is 30s, proving the gate uses the profile value.

---

## 3. Broker provider interfaces

`BrokerAccountSnapshot` carries funds, available margin, used margin, positions, open orders, realised P&L, unrealised P&L, account identity, connection status, and `observed_at`, plus explicit `source` (`src/execution/broker_account.py:38-58`).

Separated providers:

| Provider | Source | Genuine? |
|---|---|---|
| `MockOfflineAccountProvider` | `MOCK_OFFLINE` | No (`src/execution/broker_account.py:104`) |
| `PaperSimulationAccountProvider` | `PAPER_SIMULATION` | No (`src/execution/broker_account.py:167`) |
| `KiteReadOnlyAccountProvider` | `KITE_READ_ONLY` | Yes (`src/execution/broker_account.py:298`) |

`KiteReadOnlyAccountProvider` wraps the client with `read_only()` and calls only `profile()`, `margins()`, `positions()`, and `orders()`. Mutating methods remain unreachable. It is not constructed from `.kite/` in this milestone and is not wired into the running engine.

Future order execution is a separate protocol. `DisabledOrderExecutionProvider` refuses place/modify/cancel (`src/execution/broker_account.py:65-81`). No live order adapter was added.

When `require_genuine_account=True`, mock or PAPER snapshots are refused with `broker_account_not_genuine`. Mock data cannot satisfy a genuine-account requirement.

---

## 4. Data-provenance controls

Quote snapshots now carry `source` (`src/execution/execution_safety.py:208-215`). Entry admission requires a source in `{MOCK_OFFLINE, PAPER_SIMULATION, TRANSIENT_KITE_MEMORY, KITE_READ_ONLY}` (`src/execution/execution_safety.py:537-541`). Empty source is `quote_provenance_missing`. Unknown source is `quote_provenance_rejected:<source>`.

`TransientMemoryMarketData` accepts only `TRANSIENT_KITE_MEMORY` quotes and reports `persistence=memory_only`, `kite_live_persisted=False` (`src/execution/transient_market_evidence.py:18-70`). No Kite market-data persistence was added.

Account sources outside `{MOCK_OFFLINE, PAPER_SIMULATION, KITE_READ_ONLY}` are refused. Genuine readiness requires `KITE_READ_ONLY`.

---

## 5. Fail-closed behaviour

Entry eligibility is refused, with a specific reason, when:

| Condition | Reason |
|---|---|
| Account provider missing, exception, or empty snapshot | `broker_account_unavailable` |
| Account timestamp missing/naive/future/stale | `broker_account_timestamp_*` / `broker_account_stale` |
| Funds or margin missing | `broker_funds_unavailable` |
| Positions not verified | `broker_positions_unverified` |
| Open orders not reconciled | `broker_orders_unreconciled` |
| P&L missing | `broker_pnl_unavailable` |
| Identity missing | `broker_identity_unverified` |
| Connection not `CONNECTED` | `broker_connection_unavailable` |
| Quote missing/invalid/naive/future/stale | `quote_*` |
| Underlying price missing or non-positive | `underlying_price_invalid` / `underlying_price_unavailable` |
| Collector evidence missing/stale | `collector_evidence_missing` / `collector_evidence_stale` |
| Stop evidence stale or unusable | `stop_*` |
| Emergency stop active | existing emergency-stop reason |
| Risk profile invalid, changed, or incomplete | existing profile reasons / `risk_profile_incomplete` |

Daily-loss now adds verified unrealised loss to realised loss before comparing with the approved ceiling (`src/execution/execution_safety.py:563-571`). The ceiling value itself was not changed.

Quote checks also reject naive timestamps (`src/execution/execution_safety.py:517-520`). Margin timestamps must be aware and not in the future (`src/execution/execution_safety.py:607-616`).

Cancels remain allowed. Exits still require verified positions when an account snapshot is present.

---

## 6. Readiness assessment

`assess_execution_readiness()` returns seven pillars (`src/execution/execution_readiness.py:112-124`):

A. Market-data readiness  
B. Account-data readiness  
C. Risk-profile readiness  
D. Broker authentication readiness  
E. Order-execution readiness  
F. Emergency-stop readiness  
G. Compliance readiness  

Overall status is `READY` only when every critical pillar is `READY`. Order execution is currently `BLOCKED` because `REAL_EXECUTION_AVAILABLE` and `order_mutation_enabled()` are False. Broker authentication is `NOT_READY` because `LIVE_BROKER_AUTH_ENABLED` is False. A mock account cannot make pillar B ready.

`observational_analysis_available` is always True. `to_dict()` reports `execution_ready: false` while this milestone's gates remain closed (`src/execution/execution_readiness.py:49-61`).

`/api/health` now includes `execution_readiness` without changing process `status: OK` (`src/desk_ops/live_paper_app_server.py:771`). The running engine was not restarted, so the live process still serves the previous health payload until an owner-approved engine restart.

---

## 7. UI changes

No order ticket and no execution control were added. Existing dashboard and system-health matrices gained status rows only:

- Dashboard analytics matrix: `src/qorvex_ui/screens.py:893-894`
- System Health safety matrix: `src/qorvex_ui/screens.py:5058`
- Row builder: `src/qorvex_ui/screens.py:149-169`

Displayed statuses: broker connection, account-data freshness, funds/margin, position reconciliation, quote freshness, stop freshness, risk-profile validity, execution readiness, emergency-stop state, and observational availability.

The running UI was not restarted, so the live window still shows the previous matrices until an owner-approved UI restart. The new rows fail closed (`NOT_READY` / `UNAVAILABLE`) and keep observational analysis marked available.

Unrelated layout was not changed. `config/operator/ui_preferences.json` was not modified by this milestone.

---

## 8. Modified files

New:

- `src/execution/broker_account.py`
- `src/execution/execution_readiness.py`
- `src/execution/transient_market_evidence.py`
- `tests/test_m6_risk_and_broker_readiness.py`
- `docs/PROJECT_COMPLETION/QORVEX_M6_RISK_AND_BROKER_READINESS_REPORT.md`

Updated:

- `src/execution/execution_safety.py`
- `src/execution/oms/paper_route.py`
- `src/options_engine/pipeline.py` (passes `underlying_price` into the PAPER route)
- `src/desk_ops/live_paper_app_server.py`
- `src/qorvex_ui/screens.py`
- `tests/test_m4_3_risk_safety.py`
- `tests/oms_fixtures.py`
- `tests/test_m4_5_oms_scenarios.py`
- `tests/test_rw_paper_oms_route.py`

Not modified: approved risk profile, execution gates, broker-auth gates, collector CLI, `.kite/`, historical data.

Git: nothing staged or committed. Pre-existing dirty worktree preserved.

---

## 9. Targeted test results

Runner: `scripts\run_isolated_tests.py` with DSN withheld, protected paths blocked, `QT_QPA_PLATFORM=offscreen`.

`tests.test_m6_risk_and_broker_readiness` — **23 tests, OK** after fixture corrections. Coverage:

- fresh / missing / stale / future / invalid stop evidence
- profile-sourced threshold and 300s boundary
- broker unavailable, stale account, missing identity/funds, unverified positions, unreconciled orders
- invalid underlying price, missing/stale collector evidence
- naive quote, missing/rejected quote provenance, spread boundary
- emergency stop, mock vs genuine account, Kite read-only provider, mutation refusal
- readiness pillars, safety switches, approved hash, UI status labels

---

## 10. Regression results

| Suite | Result |
|---|---|
| `test_m4_3_risk_safety` | OK |
| `test_m4_4_reconciliation` | OK |
| `test_m4_5_oms_scenarios` | OK |
| `test_rw_paper_oms_route` | OK |
| `test_qc_paper_acceptance` | OK |
| `test_rw_compliance_engineering` | OK |
| `test_m4_2_oms` | OK |
| `test_m3_kite_data_compliance` | OK |
| `test_options_pipeline` | OK |
| `test_m4b_security_and_provenance` | OK |
| `test_p5_1_safety_assurance` | OK |
| `test_dashboard_chart_and_feed_status` | OK |

Combined isolated runs: **290 tests, OK**. No new failures. No baseline failure was hidden. Full-repository regression was not re-run.

Fixture updates required by the new contract (stop timestamp, quote source, account provider, collector evidence) are contract updates, not concealed failures.

---

## 11. Remaining integration gaps

1. No live Zerodha order adapter exists. Placement, modification, and cancellation remain unimplemented and gated off.
2. `KiteReadOnlyAccountProvider` is implemented and tested with synthetic clients, but it is not wired to a live session. Live broker auth remains disabled.
3. Production PAPER OMS is not activated. The live engine remains the observational PAPER application.
4. Running engine PID 29632/1412 and UI PID 25224/22848 still execute pre-M6 code until an owner-approved restart.
5. Egress-IP verification remains optional on the gate unless injected; OMS still requires it for non-mock brokers.
6. Genuine account, funds, positions, and P&L have not been observed from Zerodha in this milestone.
7. Static-IP, algo-id, and broker RMS production evidence remain outstanding from the compliance register.
8. Readiness currently uses fail-closed defaults on the live health/UI path; it does not yet consume a live account snapshot.

Safety verification after implementation:

- `REAL_EXECUTION_AVAILABLE = False` (`src/execution/gates.py:13`)
- `order_mutation_enabled() = False` (`src/execution/gates.py:33-35`)
- `LIVE_BROKER_AUTH_ENABLED = False` (`src/broker_auth/gates.py:9`)
- `broker_cancel_all_enabled() = False` (`src/execution/gates.py:40-44`)
- Risk hash unchanged
- Processes unchanged: supervisor 19096/18020, collector launcher 26224/29908, engine 29632/1412, UI 25224/22848
- Collector and supervisor were not restarted
- `.kite/` was not modified

---

## 12. Exact acceptance criteria for M7

M7 may be accepted only if all of the following are true:

1. Owner has reviewed and accepted this M6 report.
2. A genuine Zerodha **read-only** account snapshot can be obtained through `KiteReadOnlyAccountProvider` without enabling `LIVE_BROKER_AUTH_ENABLED` unless the owner separately approves live auth.
3. Live account evidence carries `source=KITE_READ_ONLY`, account identity, funds, margin, positions, open orders, realised/unrealised P&L, and a timezone-aware freshness timestamp.
4. Unavailable, stale, mock, or PAPER account evidence continues to fail closed for any live-eligibility path.
5. Market-data evidence used for eligibility comes from `TRANSIENT_KITE_MEMORY` with quote age ≤ 10s, underlying age ≤ 120s, collector evidence age ≤ 120s, spread ≤ 2%, and explicit provenance. Kite live data remains unpersisted.
6. Stop evidence older than the approved `stop_freshness_seconds=300` continues to be refused and audited.
7. Readiness assessment remains `NOT_READY` while any of the four safety switches is False, and observational analysis remains available.
8. No real order is placed, modified, or cancelled.
9. `REAL_EXECUTION_AVAILABLE`, `order_mutation_enabled()`, `LIVE_BROKER_AUTH_ENABLED`, and `broker_cancel_all_enabled()` remain False unless a later owner-approved execution milestone explicitly changes them.
10. Approved risk-profile SHA-256 remains `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`.
11. Any engine, UI, collector, or supervisor restart required to load M6 code occurs only after explicit owner approval.
12. M7 does not activate production PAPER OMS or real execution unless that activation is separately authorised.

M6 is complete. Waiting for owner review.
