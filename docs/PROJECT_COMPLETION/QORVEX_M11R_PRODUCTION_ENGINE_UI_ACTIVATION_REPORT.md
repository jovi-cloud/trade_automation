# QORVEX M11R — Production Engine and UI Activation Report

**Date:** 27 Dec 2026  
**Scope:** Owner-authorized graceful restart of the production QORVEX engine and desktop UI to activate the completed M11R build.  
**Verdict:** Production engine and UI were restarted. Live `/api/health` now publishes `m11_execution`. The running desktop shows M11 rows on Dashboard, Trading Workspace, Positions & Orders and System & Monitoring Safety. Supervisor `19096` / `18020` was preserved. Collector remained stopped. Real execution and order mutation remained disabled. M12 was not started.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This is not authorization to execute real trades.

---

## 1. Owner authorization scope

The owner explicitly authorized:

- Graceful stop and restart of the existing production engine
- Graceful stop and restart of the existing production UI
- Use of the documented startup commands and configuration
- Verification of M11 through production API endpoints
- Inspection of the actual running QORVEX desktop UI
- Correction of startup or runtime integration defects if safely possible without expanding restart scope
- Post-restart health and regression checks

The owner prohibited:

- Restarting or terminating the supervisor
- Starting, restarting or terminating the collector
- Restarting PostgreSQL or other services
- Enabling live execution or execution authentication
- Submitting, modifying or cancelling broker orders
- Broker cancel-all
- Changing credentials or `.kite` contents
- Changing risk configuration
- Changing static IP or whitelist settings
- Starting M12 or M13

No source correction was required during this activation. On-disk M11 wiring was activated only by the authorized engine and UI restarts.

---

## 2. Process identity verification

Historical identifiers were treated as references. Live identities were re-inspected before any stop.

| Role | Pre-restart PIDs | Command / evidence |
|---|---|---|
| Supervisor | `19096` parent / `18020` child | `.venv\Scripts\python.exe -m src.monitoring.supervisor_cli --lock-path ...\logs\nifty_collector_supervisor.lock`; started 25 Dec 2026 23:48:54; state `RECOVERY_WAITING_FOR_AUTH`; `supervisor_pid=18020` |
| Collector | absent | last status `exit_code=13`, `reconnect_exhausted`; `collector_running=false`; `collector_pid=null`; port `8766` not listening; `logs/transient_bars.key` absent |
| Engine | `16620` parent / `27476` child | `src.desk_ops.paper_engine_service --paths-file config/operator/launch_paths.json --host 127.0.0.1 --port 8765`; port `8765` owned by `27476`; endpoint PID `27476` |
| UI | `4476` parent / `11220` window | `pythonw -m src.qorvex_ui`; window title `QORVEX — Autonomous Trading System` |

The historical label “supervisor port 18020” is the supervisor child PID, not a listening port. Supervisor identity was unambiguous. Engine and UI identities were unambiguous. Parent/child pairs are the expected venv launcher plus interpreter, not duplicate production instances.

Pre-restart production UI accessibility found M10 rows and zero `M11` labels. Pre-restart `/api/health` PID `27476` lacked `m11_execution`.

---

## 3. Pre-restart baseline

Evidence copies: `docs/PROJECT_COMPLETION/m11r_activation_evidence/`

| Check | Pre-restart result |
|---|---|
| Supervisor | PIDs `19096` / `18020`; `RECOVERY_WAITING_FOR_AUTH`; auth `INVALID` / `KiteSessionExpiredError` |
| Collector | stopped and untouched |
| Engine health | `status=OK`, PID `27476`, `qorvex_paper_engine`, `app_state=IDLE`, real false, mutation false |
| `m11_execution` | absent |
| `m9_execution` / `m10_readiness` | present |
| Account | `UNAVAILABLE`, genuine false, freshness `UNAVAILABLE`, `broker_session_expired` |
| Unified market | `UNAVAILABLE`, `FEED_DISCONNECTED`, transient bars token unavailable |
| Risk | profile `risk-048a296946848830`, fingerprint matched, confirmation false |
| Disk risk SHA-256 | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` |
| Execution switches | `REAL_EXECUTION_AVAILABLE=False`; `order_mutation_enabled()=False`; `LIVE_BROKER_AUTH_ENABLED=False`; `broker_cancel_all_enabled()=False`; `READ_ONLY_ACCOUNT_ACCESS_ENABLED=True` |
| Git HEAD | `31d672f88e27f21b57c8c3362cdbfd997231abe8` |
| Dirty count | 248 |

Approved risk limits remained: capital ₹10,000; per-trade ₹100; daily loss ₹400; max trades/day 3; max open positions 1; max exposure ₹10,000.

---

## 4. Restart commands actually executed

Documented sequence from Gate C was followed. No broad process termination was used.

1. UI close, verified window PID `11220` only:

```text
$uiProc = Get-Process -Id 11220
$uiProc.CloseMainWindow()
```

UI PIDs `4476` / `11220` exited. Supervisor PIDs remained alive. Collector remained absent.

2. Engine stop, after confirming endpoint PID `27476` and port `8765`:

```text
powershell -File scripts\stop_nifty_paper_engine.ps1
```

Response: `{"status":"SHUTTING_DOWN","pid":27476}`. Engine PIDs `16620` / `27476` exited. Port `8765` was no longer listening. Endpoint file was absent. Supervisor PIDs remained `19096` / `18020`.

3. Engine start:

```text
powershell -File scripts\start_nifty_paper_engine.ps1
```

New engine PIDs `25084` / `28032`. Port `8765` owned by `28032`. Endpoint PID `28032`, started `2026-12-27T17:06:36.784104+05:30`. Health `OK` with `m11_execution` present.

4. UI start, after health was OK and no UI process remained:

```text
powershell -File scripts\launch_nifty_desktop.ps1
```

`QT_QPA_PLATFORM` was unset. `QORVEX_ENGINE_URL` was unset. New UI PIDs `27196` / `32492`. Window title `QORVEX — Autonomous Trading System`. Launch script found the healthy production engine and started only the UI.

---

## 5. Before/after process identities

| Process | Before | After |
|---|---|---|
| Supervisor | `19096` / `18020` | `19096` / `18020` unchanged; start time still 25 Dec 2026 23:48:54 |
| Collector | absent | absent |
| Engine | `16620` / `27476` | `25084` / `28032` |
| UI | `4476` / `11220` | `27196` / `32492` |

After restart:

- One engine pair only
- One UI pair only
- Port `8765` listening on PID `28032`
- Port `8766` not listening
- Supervisor state still `RECOVERY_WAITING_FOR_AUTH`, `collector_running=false`
- Engine `app_state=IDLE`

---

## 6. Engine health and M11 API verification

Post-restart endpoints responded: `/api/health`, `/api/account`, `/api/unified`, `/api/risk`, `/api/snapshot`, `/api/intelligence`, `/api/decision`, `/api/bars`.

`GET /api/health`:

- `status=OK`
- PID `28032`
- `m11_execution` present
- `execution_infrastructure_implemented=true`
- `execution_disabled=true`
- `execution_ready=false`
- `real_execution_available=false`
- `order_mutation_enabled=false`
- `live_broker_auth_enabled=false`
- `broker_cancel_all_enabled=false`
- `read_only_account_access_enabled=true`
- `mutation_network_transmitted=false`

M11 states:

| Field | Value |
|---|---|
| execution_auth | `AUTH_DISABLED` |
| static_ip | `NOT_CONFIGURED` |
| whitelist | `NOT_CONFIGURED` |
| adapter | `MUTATION_DISABLED` |
| emergency_stop | `UNVERIFIED` |
| reconciliation | `UNAVAILABLE` |
| execution_readiness | `NOT_READY` |
| risk_gate | `REJECTED` / `allowed=false` |

Auth credentials are booleans only: `api_key_present=true`, `tokens_exposed=false`. No access token, API secret or request token appeared in the captured API responses.

Account observation remained separate from market-data freshness:

- `/api/account`: `UNAVAILABLE`, genuine false, `broker_session_expired`, `realised_pnl=null`, `unrealised_pnl=null`, `figures_display=UNAVAILABLE`
- `/api/unified` market: `UNAVAILABLE`, `FEED_DISCONNECTED`, collector in-memory store not reachable
- M11 monitoring: open orders, positions, completed orders, rejected orders, partial fills, realized/unrealized PnL all `UNAVAILABLE`
- Missing trade/completed-order books remained fail-closed
- DHCP was not treated as static IP: `current_dhcp_treated_as_static=false`

`/api/risk` after restart: profile `risk-048a296946848830`, fingerprint `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`, confirmation `false`. Settings unchanged.

Intelligence and decision remained fail-closed because the collector is stopped: intelligence `available=false`; decision `DATA_UNAVAILABLE`. No market or account values were fabricated.

---

## 7. Desktop UI verification

The actual production window was opened and inspected after restart. Header: `PAPER MODE`, `REAL EXEC: DISABLED`, `COL: STOPPED`, `SUP: WAITING_FOR_AUTH`, `ENG: CONNECTED`. Topology showed UI PID `32492` and engine PID `28032`.

Evidence screenshots:

- `docs/PROJECT_COMPLETION/m11r_activation_evidence/dashboard.webp`
- `docs/PROJECT_COMPLETION/m11r_activation_evidence/trading_workspace.webp`
- `docs/PROJECT_COMPLETION/m11r_activation_evidence/positions_orders.webp`
- `docs/PROJECT_COMPLETION/m11r_activation_evidence/system_monitoring.webp`

### Dashboard

Accessibility confirmed:

- `M11 BROKER` = `UNAVAILABLE`
- `M11 ACCOUNT` = `UNAVAILABLE`
- `M11 EXEC READY` = `NOT_READY`
- `M11 RISK` = `RUNTIME CONFIRMATION FALSE`
- `M11 EMERGENCY` = `UNVERIFIED`

Genuine paper zeros remained visible as zero: trades `0 / 3`, exposure `₹0 / ₹10,000`, daily loss `₹0 / ₹400`, `Empty: 0 open positions`. Missing market evidence remained `NOT AVAILABLE` / `UNAVAILABLE`. Paper equity remained `UNAVAILABLE`.

### Trading Workspace

- Decision `DATA_UNAVAILABLE`
- Compact execution line includes `M11 DISABLED` when `m11_execution.execution_disabled` is true
- PAPER controls only; `Start PAPER` disabled while idle/unconfirmed
- Realised paper P&L `0.00`
- Missing intelligence remained `UNAVAILABLE`
- No live-order buttons

### Positions & Orders

Visible M11 rows:

- `M11 OPEN ORDERS` = `UNAVAILABLE`
- `M11 POSITIONS` = `UNAVAILABLE`
- `M11 RECONCILIATION` = `UNAVAILABLE`
- `M11 EXECUTION` = `DISABLED`

Paper counts remained genuine zeros labelled `PAPER / Simulated` or persisted journal. Missing broker books were not presented as genuine broker zeros on the M11 rows. `ORDER MUTATION: DISABLED`. `REAL EXEC: DISABLED`.

### System & Monitoring / Safety

Accessibility confirmed:

- `M11 AUTH` = `AUTH_DISABLED`
- `M11 AUTH CONNECTION` = `DISCONNECTED`
- `M11 ACCOUNT FRESHNESS` = `UNAVAILABLE`
- `M11 STATIC IP` = `NOT_CONFIGURED`
- `M11 WHITELIST` = `NOT_CONFIGURED`
- `M11 ADAPTER` = `MUTATION_DISABLED`
- `M11 RECONCILIATION` = `UNAVAILABLE`
- `M11 EMERGENCY` = `UNVERIFIED`
- `M11 EXECUTION READINESS` = `NOT_READY`
- `M11 EXECUTION` = `DISABLED`
- `M11 NETWORK MUTATION` = `NONE TRANSMITTED`
- Runtime risk confirmation `NOT CONFIRMED`
- Execution gates `REAL=False | MUT=False`

Navigation among Dashboard, Trading Workspace, Positions & Orders and System & Monitoring worked. No startup error dialog appeared. No live-order or unauthorized mutation control was introduced.

---

## 8. Safety switch verification

Verified from the project virtualenv after restart:

```text
REAL_EXECUTION_AVAILABLE = False
order_mutation_enabled() = False
LIVE_BROKER_AUTH_ENABLED = False
broker_cancel_all_enabled() = False
READ_ONLY_ACCOUNT_ACCESS_ENABLED = True
```

Disabled adapter submit/modify/cancel/cancel-all were refused locally with `DisabledExecutionError`. Mutation network-spy count remained `0`. Health `mutation_network_transmitted=false`. No broker mutation request was transmitted. No credentials were exposed.

Risk verification:

- Approved profile ID unchanged: `risk-048a296946848830`
- `config/operator/desk_config.json` SHA-256 unchanged: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`
- Runtime fingerprint unchanged: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`
- Runtime risk confirmation remains false

---

## 9. Test results

Isolated runner: `scripts\run_isolated_tests.py`. `NIFTY_OPS_DSN` withheld. Protected-path guard ON. `QT_QPA_PLATFORM=offscreen`. `QORVEX_ENGINE_URL` unset.

```text
M11 focused in the post-restart suite                 36 ran, included in 237 OK
Focused M11 + M9/M10/API/UI + process separation      237 OK
Collector-dependent intelligence/decision tests       1 failure, 1 error
```

Passed: the 237-test focused regression, including M11A–E, M10, M9, M7/M8 observation, desk health, desktop integration, system monitoring, dashboard chart/feed status and paper-engine process separation.

Failed / blocked by the stopped collector, tests not weakened:

- `tests.test_trade_decision_engine.test_07_unified_decision_state_across_screens_and_historical_distinction` — `KeyError: Current Decision`
- `tests.test_nifty_intelligence_pipeline.test_04_ipc_and_ui_dashboard_and_market_intelligence_render` — expected `UNAVAILABLE`, got `DEGRADED`

Skipped: none in the focused 237 run. Collector was not started to make tests pass.

The broader 632 / M7 511 suites were not rerun in this activation assignment. Their previously documented collector-dependent failures remain outstanding.

---

## 10. Git and safety status

| Item | Before | After |
|---|---|---|
| HEAD | `31d672f88e27f21b57c8c3362cdbfd997231abe8` | unchanged |
| Dirty count | 248 | increased only by this report and activation evidence files |
| Commit / stash / reset | none | none |
| Source edits during restart | none | none |

Collector import closure was not edited. Production processes were not committed.

---

## 11. Remaining limitations

- Read-only Kite session remains expired: account `UNAVAILABLE` / `broker_session_expired`
- Collector remains stopped after `reconnect_exhausted`; supervisor remains `WAITING_FOR_AUTH`
- Static IP remains `NOT_CONFIGURED`; DHCP was not treated as static
- M7 account observation still does not publish trade or completed-order books; M11 keeps those counts fail-closed
- Emergency-stop sqlite remains absent, so observation remains `UNVERIFIED`
- Runtime risk confirmation remains false
- Execution authentication was not performed
- Dashboard and System Safety matrices remain cramped; M11 Safety rows are present in accessibility even when the Safety pane is densely packed
- Some dashboard/safety freshness strings still say `collector=OK (forming 1m=0, 5m=0)` while the header correctly shows `COL: STOPPED` and live bars remain unavailable
- Two collector-dependent intelligence/decision tests remain failing while the collector is stopped

---

## 12. Stop condition

Production engine and UI are restarted and M11 runtime verification is complete.

Stopped here. M12 was not started. Collector was not started. Execution was not enabled. No broker mutation was transmitted. No further production changes were made.

Waiting for the owner's next instruction.
