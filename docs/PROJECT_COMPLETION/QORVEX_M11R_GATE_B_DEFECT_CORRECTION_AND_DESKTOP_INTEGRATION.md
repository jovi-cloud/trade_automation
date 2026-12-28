# QORVEX M11R Gate B — Defect Correction and Desktop Integration

**Date:** 27 Dec 2026  
**Scope:** Correct verified Gate A integration defects, keep live execution disabled, and verify the on-disk M11 desktop view in an isolated environment.  
**Verdict:** Verified engine-view and desktop integration defects were corrected on disk and covered by isolated tests. The isolated UI rendered M11 rows against an isolated engine. Production engine/UI were not restarted and still serve the older M9R/M10 view.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This is not authorization to restart production processes or enable live execution.

---

## 1. Files modified

| File | Change |
|---|---|
| `src/execution/m11/monitoring.py` | PnL/margin aliases; missing genuine books stay `UNAVAILABLE`; open-only books do not fabricate completed/rejected/partial counts |
| `src/execution/m11/auth.py` | Boolean credential-presence probe; isolated tests skip production credential files |
| `src/execution/m11/emergency.py` | Read-only observation of an existing P5 sqlite store; missing stays unverified; corrupt fails closed |
| `src/execution/m11/readiness.py` | Forwards account books, reconciliation, risk-gate evaluation, emergency observation and static-IP assessment; missing trade book fails closed |
| `src/qorvex_ui/screens.py` | Genuine zero counts no longer render as `UNAVAILABLE` |
| `src/desk_ops/paper_engine_service.py` | Optional isolated `--lock-path` / `--endpoint-path`; production defaults unchanged |
| `tests/test_m11e_monitoring_emergency_ui.py` | Regression coverage for the corrected view, zero counts, emergency observation, CLI flags and trade-book fail-closed behaviour |

M4 OMS remains the order authority. M9 remains the disabled mutation boundary. Collector import closure was not edited.

---

## 2. Defects corrected

1. **Genuine account books were ignored.**  
   Root cause: `build_m11_execution_view()` passed only the account mapping.  
   Correction: `open_orders`, `positions` and `trades` are forwarded when present. Missing lists stay `UNAVAILABLE`. Genuine empty lists render as `0`.

2. **PnL field-name mismatch.**  
   Root cause: account payload uses `realised_pnl` / `unrealised_pnl`.  
   Correction: monitoring accepts both spellings, plus `available_margin` / `available_margins`.

3. **Positions UI treated genuine zero as missing.**  
   Root cause: `str(value or "UNAVAILABLE")`.  
   Correction: `_count_text()` preserves `0`.

4. **Reconciliation stayed unverified, then later treated a missing trade book as empty fills.**  
   Root cause: readiness did not forward account reconciliation or trades, and `broker_trades=None` became an empty fill list.  
   Correction: account reconciliation is forwarded. Genuine reconciliation with no trade book stays `UNVERIFIED` with `trade_book_unavailable`. A supplied trade book is reconciled.

5. **Open-only order books fabricated completed/rejected zeros.**  
   Root cause: M7 account observation publishes `open_orders` only.  
   Correction: open-only scope keeps completed, rejected and partial-fill counts `UNAVAILABLE`.

6. **Risk gate was not evaluated in the engine view.**  
   Root cause: readiness published only the required-evidence list.  
   Correction: `evaluate_m11_risk_gate()` runs fail-closed with provenance `UNAVAILABLE`. Execution remains not ready.

7. **Emergency-stop observation was disconnected.**  
   Root cause: constructing the P5 controller can create files.  
   Correction: existing `data/emergency_stop.sqlite` is read-only. Missing evidence stays `UNVERIFIED`. Corrupt state fails closed as active. No cancel request is sent.

8. **Execution-auth credential presence was always false in the engine view.**  
   Root cause: the controller had no credential probe.  
   Correction: boolean presence only. Secrets, tokens and OTPs are not returned.

9. **Static IP remained fail-closed without treating DHCP as static.**  
   Root cause: production config is absent.  
   Correction: default config path is used through the existing assessor. Current state remains `NOT_CONFIGURED`. DHCP is not treated as static. No whitelist request was submitted.

10. **Isolated engine could not start beside production.**  
    Root cause: CLI did not expose lock/endpoint overrides.  
    Correction: optional `--lock-path` and `--endpoint-path`. Production defaults remain `logs/nifty_paper_engine.lock` and `logs/nifty_paper_engine_endpoint.json`.

---

## 3. Desktop verification

Isolated environment:

- Engine: `127.0.0.1:8875`, isolated lock/endpoint/paths under `%TEMP%\qorvex_m11r_iso`
- UI: `python.exe -m src.qorvex_ui` with `QORVEX_ENGINE_URL=http://127.0.0.1:8875`
- Production launch script was not used
- Production ports 8765 and production UI were left running

Actual isolated window operations:

- System & Monitoring: engine PID matched the isolated engine; Safety tab exposed M11 Auth, Static IP, Whitelist, Adapter, Reconciliation, Emergency, Execution, Network Mutation, Blockers and Options
- Dashboard: `M11 BROKER UNAVAILABLE`, `M11 ACCOUNT UNAVAILABLE`, `M11 EXEC READY NOT_READY`, `M11 RISK RUNTIME CONFIRMATION FALSE`, `M11 EMERGENCY UNVERIFIED`
- Trading Workspace: risk summary included `M11 DISABLED`; PAPER controls only; `Start PAPER` disabled
- Positions & Orders: `M11 OPEN ORDERS UNAVAILABLE`, `M11 POSITIONS UNAVAILABLE`, `M11 RECONCILIATION UNAVAILABLE`, `M11 EXECUTION DISABLED`; engine PID matched the isolated engine
- No live-order buttons were present
- Missing account evidence was shown as `UNAVAILABLE`, not as genuine broker figures

Production window was not used as the M11 acceptance surface. Live production `/api/health` still lacked `m11_execution`.

Remaining desktop limitation: Dashboard health and System Safety matrices are cramped. M11 labels and values are present and accessible, but the Safety matrix viewport is only a few rows tall because the topology panel occupies the page.

---

## 4. Test results

Isolated runner: `scripts\run_isolated_tests.py`. Protected-path guard ON. `NIFTY_OPS_DSN` withheld. `QT_QPA_PLATFORM=offscreen`.

```text
M11 focused                                      36 OK
Focused M11 + M9/M10/API/UI + process separation 237 OK
Broader integrated suite                         632 ran, 1 failure, 1 error, 5 skipped
M7 accepted baseline                             511 ran, 1 failure, 1 error, 5 skipped
```

The two broader/M7 failures are environment-dependent, not M11R regressions:

- `tests.test_trade_decision_engine.test_07_unified_decision_state_across_screens_and_historical_distinction` — `KeyError: Current Decision`
- `tests.test_nifty_intelligence_pipeline.test_04_ipc_and_ui_dashboard_and_market_intelligence_render` — expected `UNAVAILABLE`, got `DEGRADED`

Evidence: collector processes are absent; `logs/transient_bars.key` is absent; isolated intelligence probe returned `available=False` with `collector in-memory store not reachable: transient bars authentication token unavailable`. When intelligence is unavailable, the dashboard uses the PAPER fallback matrix without `Current Decision`, and Market Intelligence shows `DEGRADED`. Tests were not weakened. Collector was not restarted.

A first focused-regression rerun failed two process-separation tests because the parent shell still had `QORVEX_ENGINE_URL=http://127.0.0.1:8875` after isolated UI launch. After clearing that variable, the same suite passed 237 OK.

Historical M11 baselines remain 34 / 228 / 630 skipped=5 / 511 skipped=5. Current M11 focused count is 36 because Gate B added two tests.

---

## 5. Remaining integration limitations

- Production engine/UI still run the pre-restart M9R/M10 image
- Read-only Kite session is expired: account `UNAVAILABLE` / `broker_session_expired`
- Collector is stopped after `reconnect_exhausted`; supervisor remains `WAITING_FOR_AUTH`
- Static IP config is absent; state remains `NOT_CONFIGURED`
- M7 account observation does not publish a trade book or completed-order book; M11 therefore keeps trade reconciliation and completed-order counts fail-closed
- Emergency-stop sqlite is absent, so observation remains `UNVERIFIED`
- Runtime risk confirmation remains false
- Execution authentication was not performed
- Dashboard/Safety matrix density remains cramped

---

## 6. Restart dependencies

| Process | Restart required for operator-visible M11? | Evidence |
|---|---|---|
| Engine | Yes | Production `/api/health` lacks `m11_execution`; isolated on-disk engine publishes it |
| UI | Yes | Production UI process predates on-disk M11 screens; isolated UI rendered M11 rows |
| Supervisor | No | Supervisor does not import M11 |
| Collector | No for M11 fields | Collector closure does not import M11; collector is stopped for an independent operational reason |

Engine/UI restart remains unauthorized.

Continue immediately to Gate C.
