# QORVEX M4 Consolidated Engineering Programme — Status Report

**Date:** 23 Dec 2026
**Scope:** M4.1–M4.3 implementation; M4.4–M4.6 architecture and compliance preparation.
**Result:**
- All six workstreams are delivered to their authorised scope.
- The full regression has **no new implementation-related failures** compared with the M4.0 baseline.
- Safety gates, the risk hash and all live processes are unchanged.
- **Nothing has been activated.** QORVEX is **not** cleared for live operation; see section 7 and the M4.6 register.

## 1. Workstreams

| Phase | Workstream | Status | Deliverable |
|---|---|---|---|
| 0 | Baseline, inventory, p5_1 root cause, repository hygiene review | Complete | Baselines in `%TEMP%` (`m4p_git_before.txt`, `m4p_baseline_failures.txt`) |
| 1 | M4.1 Operational reliability | Implemented and tested; **activation pending** (supervisor and UI restart) | `M4_1_OPERATIONAL_RELIABILITY_REPORT.md` |
| 2 | M4.2 Order management system (OMS) | Implemented and tested against a deterministic mock broker; **no real broker adapter** (gated) | `M4_2_OMS_IMPLEMENTATION_REPORT.md` |
| 3 | M4.3 Risk and safety | Implemented and tested; **activation pending** (engine and UI restart, attestation key, production providers) | `M4_3_RISK_SAFETY_VERIFICATION_REPORT.md` |
| 4 | M4.4 Reconciliation | Audit and plan only; **not operational** | `M4_4_RECONCILIATION_IMPLEMENTATION_PLAN.md` |
| 5 | M4.5 End-to-end verification strategy | Plan with measurable criteria A1–A17 and exact commands; L3 harness not built; L4/L5 owner-gated | `M4_5_END_TO_END_VERIFICATION_PLAN.md` |
| 6 | M4.6 Compliance register | 12 topics from official SEBI, NSE and Zerodha sources (retrieved 23 Dec 2026); **not a legal opinion** | `M4_6_REGULATORY_COMPLIANCE_REGISTER.md` |

Incomplete by design (outside the authorised scope):
- the M4.4 reconciliation service (R1–R8);
- the M4.5 L3 scenario harness;
- the real broker adapter;
- production market-data, margin and P&L providers;
- the egress-IP preflight;
- broker-side bulk cancel on emergency stop.

## 2. Acceptance results

| Suite | Result |
|---|---|
| `tests.test_m4_1_operational_reliability` | 34/34 OK |
| `tests.test_m4_2_oms` | 44/44 OK (re-run after the M4.6 SL-M change) |
| `tests.test_m4_3_risk_safety` | 38/38 OK |
| M4.2 + M4.3 combined, after the M4.6 change | 82/82 OK |
| M4.2 related regression | 443 tests; only baseline failures |
| M4.3 related regression (including the polluting-order rerun) | 657 tests, then a 138-test rerun; only baseline failures |
| `tests.test_m4_0_desktop_integration` (rerun alone) | 9/9 OK |

## 3. Full regression compared with the M4.0 baseline

Command (180 modules, isolated runner, DSN withheld, protected-path guard on):

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; $env:QT_QPA_PLATFORM='offscreen'
$mods = Get-ChildItem tests -Filter "test_*.py" | % { "tests." + $_.BaseName }
.\.venv\Scripts\python.exe scripts\run_isolated_tests.py @mods *> "$env:TEMP\m4_full_regression.log"
```

| Run | Tests | Failures | Errors | Skipped |
|---|---|---|---|---|
| M4.0 baseline | 2846 | 30 | 45 | 123 |
| M4 programme close | 2962 (+116 new M4 tests) | 30 | 45 | 123 |

The failing sets were compared by test name (normalised script `%TEMP%\m4_fail_diff.py`): 75 failures in the baseline and 75 now.

- **Resolved:** `test_p5_1_safety_assurance…test_03_emergency_stop_shared_across_processes_and_concurrent_activation`. Fixed in M4.1 by raising the child-spawn timeout to 120 s; the Phase 0 root cause was spawn latency, not emergency-stop logic.
- **New:** `test_m4_0_desktop_integration.MockedWorkflowTests.test_auth_market_data_and_collector_are_independent`.
  - **Classification:** environment- and timing-dependent; not caused by implementation.
  - **Evidence:**
    1. It passes alone (9/9) and passed in the M4.1 related run.
    2. The observed values (`UNKNOWN`, `UNKNOWN`) come from the window's periodic refresh (`_apply_cycle_bundle` calls `_update_broker_panel_context` with the live snapshot). That refresh overwrites the test's injected context when the refresh timer fires during the test's `wait_idle()`.
    3. The programme's only change to `main_window.py` adds header-pill tooltips and DB-state display. It does not touch the refresh timer or the broker-panel context path.
    4. This run took 19,098 s, against about 35 minutes for M4.0. The host was very likely suspended or heavily loaded during the run, which widens the race window. This could not be confirmed from the log, which has no timestamps.
  - **Follow-up:** stop the refresh timer in that test fixture (a test-only change, not made here).
- The remaining 74 failures are identical to the baseline. They fall into four groups:
  - PostgreSQL connections blocked by the isolated runner;
  - protected-path blocks (`data/paper_session.sqlite`, `.kite/options_smoke`);
  - known UI and IPC tests (`test_11_page04…`, `test_04_ipc…`);
  - known CLI and evidence tests.

## 4. Anomalies

1. **The full regression initially failed to start.** The M4.5 L2 command omitted the module list, and the runner requires one. The command was corrected in `M4_5_END_TO_END_VERIFICATION_PLAN.md` and the run restarted.
2. **The regression run took 5.3 hours.** It is likely the machine slept during the run; this is not a test-suite problem.
3. **Kite terms conflict with Zerodha staff guidance on automation.** Kite Connect Terms §2(e) state that the APIs "are not meant for placing fully automated trades (without manual intervention)". Zerodha forum staff replies (Oct–Dec 2026) say automation below 10 orders per second is fine. This is recorded in M4.6 entry C12 as blocking until Zerodha confirms in writing.
4. **SL-M on options.** Zerodha staff state that SL-M is not supported for options. The OMS previously accepted it; M4.6 added a fail-safe refusal.

## 5. Files changed (relative to programme baseline; HEAD `31d672f`, branch `main`, nothing staged or committed)

**Modified (18):**
- `src/compliance/emergency_stop.py`
- `src/desk_ops/config.py`
- `src/desk_ops/kite_options_smoke.py`
- `src/desk_ops/owner_inputs.py`
- `src/desk_ops/trade_decision_engine.py`
- `src/desktop_app/boundary.py`
- `src/desktop_app/models.py`
- `src/execution/kite_read_provider.py`
- `src/execution/ledger.py`
- `src/execution/real_runtime.py`
- `src/monitoring/supervisor_cli.py`
- `src/qorvex_ui/main_window.py`
- `src/settlement/kite_fetcher.py`
- `tests/test_dashboard_chart_and_feed_status.py`
- `tests/test_m16_5_nifty_ops_integration.py`
- `tests/test_p03_supervisor_readiness.py`
- `tests/test_p5_1_safety_assurance.py`
- `tests/test_r1_4_real_runtime_foundation.py`

**New (29 programme files: 19 source, 3 test, 7 docs):**
- `src/execution/execution_safety.py`
- `src/execution/oms/{__init__,broker,mock_broker,model,service,states,store}.py`
- `src/operations/{__init__,alert_dedup,auth_probe,clock,collector_launcher,component_status,log_tail,process_control,read_only_kite,supervisor_runtime,supervisor_state}.py`
- `tests/test_m4_1_operational_reliability.py`
- `tests/test_m4_2_oms.py`
- `tests/test_m4_3_risk_safety.py`
- `docs/m4/M4_1…`, `M4_2…`, `M4_3…`, `M4_4…`, `M4_5…`, `M4_6…`, and this report.

**Pre-existing untracked files, preserved:**
- `docs/m4/M4_0_CLOSURE_REPORT.md`
- `research/candidate_datasets/NIFTY 50_5minute.csv`

The full list is in `%TEMP%\m4_git_after.txt`.

## 6. Safety verification (programme close)

| Check | Result |
|---|---|
| Risk hash | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| `REAL_EXECUTION_AVAILABLE` | False |
| `order_mutation_enabled()` | False |
| `LIVE_BROKER_AUTH_ENABLED` | False |
| Engine PIDs 24140/29916 | Running, started 21-12 10:21:38 (unchanged) |
| Supervisor PIDs 28120/30912 | Running, started 21-12 10:36:02 (unchanged) |
| UI PIDs 5820/22580 | Running, started 23-12 00:38:36 (unchanged) |
| `.kite_instruments_*.tmp` count | 8 (names counted only; nothing opened) |
| Collector import closure (`src.integrations.kite.collector_cli`) | 98 modules, **none modified** |
| Git | No staging, commits, pushes, stashes, resets or restores |

**Not performed during the programme:**
- broker login or 2FA;
- order placement, modification or cancellation;
- session creation or revocation;
- production DB migrations or writes;
- risk-configuration changes;
- process starts, stops or restarts;
- deletion of locks, temporary files or SQLite sidecars;
- secrets in reports.

## 7. External dependencies and owner decisions

1. **Restarts, each needing approval:**
   - supervisor (M4.1 supervisor runtime);
   - UI (status badges, strict `owner_approved` display);
   - engine (the fail-closed `owner_approved is True` fix in the decision path).
2. **Attestation key provisioning** for `PinnedRiskProfile` (M4.3). This is an owner secret; keep it outside the repo and the UI process.
3. **Production providers:** market data, margin and P&L for `ExecutionSafetyGate` (M4.3).
4. **Compliance (M4.6), all owner or Zerodha actions:**
   - C1 tech-savvy eligibility judgement;
   - C2 the Kite §13 undertaking;
   - C3 static IP provisioning and registration;
   - C11 production host choice;
   - **C12 written clarification from Zerodha on fully automated execution** (blocking);
   - C7 SL-M confirmation;
   - C9 backup target;
   - C10 manual emergency-stop fallback.
5. **Repository hygiene (from Phase 0, no action taken):**
   - the GitHub repository is public and has no licence;
   - 18 SQLite side files are tracked;
   - 4 `live_evidence` JSON files contain derived statistics from the licensed dataset.

   Each needs an explicit owner decision.
6. **Collector-closure Kite clients are not yet wrapped by the read-only proxy.** Wrapping them needs a separate scope review and a collector restart.

## 8. Recommended next actions

1. Owner review of this report and the M4.1–M4.6 documents.
2. With approval: restart the supervisor, UI and engine (in that order), then verify the M4.1 status badges and the M4.3 fail-closed behaviour on the live desktop.
3. Next engineering milestone, still with execution disabled:
   - the M4.4 reconciliation service (R1–R8);
   - the M4.5 L3 scenario harness (500 seeds, crash points P1–P5);
   - the egress-IP preflight (C3);
   - production market-data, margin and P&L providers for the gate;
   - the test-fixture fix for the M4.0 desktop-integration timing race.
4. Owner sends the M4.6 §5 questions to kiteconnect@zerodha.com. **No live activation until written answers are received.** No reply does not count as permission.

**Stop point:** the authorised engineering and reporting work is complete. No live operation, broker authentication, execution or process restart will take place without explicit owner approval.
