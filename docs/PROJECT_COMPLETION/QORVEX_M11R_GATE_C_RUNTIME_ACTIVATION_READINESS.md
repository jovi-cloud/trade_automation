# QORVEX M11R Gate C — Runtime Activation Readiness

**Date:** 27 Dec 2026  
**Scope:** Final source verification, isolated startup verification, and an exact production engine/UI restart package.  
**Verdict:** The on-disk M11 build started in isolation, published M11 readiness fields, and shut down cleanly. Production processes were not restarted. Owner authorization is required before any production engine/UI restart.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This is not authorization to restart production processes or enable live execution.

---

## 1. Final source verification

On-disk M11 wiring is present:

- `src/desk_ops/engine_observation.py` publishes `m11_execution`
- `src/desk_ops/live_paper_app_server.py` `/api/health` includes `m11_execution`
- `src/desktop_app/models.py` and `remote_boundary.py` carry `m11_execution`
- `src/qorvex_ui/screens.py` renders dashboard, workspace, positions and system M11 rows

Protected settings unchanged:

| Item | Value |
|---|---|
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` |
| `LIVE_BROKER_AUTH_ENABLED` | `False` |
| `broker_cancel_all_enabled()` | `False` |
| `READ_ONLY_ACCOUNT_ACCESS_ENABLED` | `True` |
| Risk profile | `risk-048a296946848830` |
| Risk SHA-256 | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` |
| Runtime fingerprint | `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46` |
| Runtime confirmation | `false` |
| Capital | ₹10,000 |
| Per-trade risk | ₹100 |
| Daily loss ceiling | ₹400 |
| Max trades/day | 3 |
| Max open positions | 1 |
| Max exposure | ₹10,000 |

Production startup defaults remain:

- paths file `config/operator/launch_paths.json`
- engine `127.0.0.1:8765`
- lock `logs/nifty_paper_engine.lock`
- endpoint `logs/nifty_paper_engine_endpoint.json`

Collector import closure does not import M11 or `engine_observation`.

---

## 2. Isolated startup verification

Isolated engine command used:

```text
.venv\Scripts\python.exe -m src.desk_ops.paper_engine_service --project-root C:\Users\jovin\Projects\ai_trading_desk --paths-file C:\Users\jovin\AppData\Local\Temp\qorvex_m11r_iso\config\operator\launch_paths.json --host 127.0.0.1 --port 8875 --lock-path C:\Users\jovin\AppData\Local\Temp\qorvex_m11r_iso\logs\nifty_paper_engine.lock --endpoint-path C:\Users\jovin\AppData\Local\Temp\qorvex_m11r_iso\logs\nifty_paper_engine_endpoint.json
```

Isolated UI command used:

```text
$env:QORVEX_ENGINE_URL='http://127.0.0.1:8875'
.venv\Scripts\python.exe -m src.qorvex_ui
```

`QT_QPA_PLATFORM` was cleared for the desktop launch. Production `scripts\launch_nifty_desktop.ps1` was not used because it refuses a second UI and targets port 8765.

Isolated results:

| Check | Result |
|---|---|
| Engine start | `status=ENGINE_READY`, PID `15528`, port `8875` |
| `/api/health` | OK, `m11_execution` present |
| Execution | disabled, not ready |
| Auth | `AUTH_DISABLED` |
| Static IP | `NOT_CONFIGURED` |
| Adapter | `MUTATION_DISABLED` |
| Emergency | `UNVERIFIED` |
| Reconciliation | `UNAVAILABLE` |
| Risk gate | not allowed |
| Mutation transmitted | `false` |
| Open orders / positions / completed orders | `UNAVAILABLE` |
| Secrets in health | none; credential fields were booleans only |
| Endpoints | `/api/health`, `/api/account`, `/api/snapshot`, `/api/unified`, `/api/risk`, `/api/intelligence`, `/api/decision`, `/api/bars` responded |
| UI | window PID `19716`, `ENG: CONNECTED`, isolated engine PID `15528` |
| M11 UI rows | visible on Dashboard, Workspace, Positions and System Safety |
| Port conflict | none; production `8765` remained owned by PID `27476` |
| Isolated shutdown | `POST http://127.0.0.1:8875/api/shutdown` returned `SHUTTING_DOWN` PID `15528` |

A health-probe client abort produced one `ConnectionAbortedError` traceback in isolated engine stderr. The engine remained healthy afterwards. This was not a startup failure.

Production after isolated shutdown:

- Engine PID `27476` still listening on `8765`
- Production health still lacks `m11_execution`
- Supervisor `19096` / `18020` unchanged
- UI `4476` / `11220` unchanged
- Collector still absent

---

## 3. Exact restart requirements

| Process | Restart required? | Evidence |
|---|---|---|
| Engine | Yes | Running PID `27476` started `2026-12-26T11:34:46+05:30`; live health has no `m11_execution` |
| UI | Yes | Running UI PIDs `4476` / `11220` started `2026-12-26T11:35:42+05:30`; on-disk screens contain M11 rows that the isolated UI displayed |
| Supervisor | No | Still running; does not import M11 |
| Collector | No for M11 activation | Not running; last status `final_status`, `exit_code=13`, `reconnect_exhausted`. Collector restart is outside this assignment |

Only an explicitly authorized engine/UI restart can load the M11 build into the operator-visible production runtime.

---

## 4. Exact restart procedure

Do not execute this procedure until the owner authorizes the engine/UI restart scope.

### 4.1 Current process identities

Inspected live on 27 Dec 2026:

| Role | PIDs | Notes |
|---|---|---|
| Supervisor | `19096` / `18020` | `src.monitoring.supervisor_cli` |
| Collector | absent | last exit `reconnect_exhausted` |
| Engine | `16620` / `27476` | port `8765` owned by `27476` |
| UI | `4476` / `11220` | `pythonw -m src.qorvex_ui` |

Re-identify these PIDs immediately before any authorized restart. Do not reuse this table blindly.

### 4.2 Pre-restart preservation checks

```text
GET http://127.0.0.1:8765/api/health
GET http://127.0.0.1:8765/api/account
GET http://127.0.0.1:8765/api/risk
```

Confirm:

- health PID is the current engine PID
- `real_execution_available=false`
- `order_mutation_enabled=false`
- risk fingerprint `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`
- runtime confirmation `false`
- supervisor PIDs unchanged
- collector remains untouched

Clear inherited `QT_QPA_PLATFORM=offscreen` before any desktop launch.  
Do not set `QORVEX_ENGINE_URL` for the production UI.

### 4.3 Shutdown sequence

1. Close the production UI window. There is no dedicated UI stop script. The previously used method is:

```text
$ui = Get-Process -Id <UI_WINDOW_PID>
$ui.CloseMainWindow()
```

Confirm UI PIDs exit. Do not start a second UI while the old one is alive. Do not stop supervisor or collector.

2. Stop the production engine with the existing script:

```text
powershell -File scripts\stop_nifty_paper_engine.ps1
```

That script posts to the endpoint file URL `/api/shutdown`. Confirm engine PIDs exit and port `8765` is not listening.

Do not call shutdown against any process other than the authorized engine.  
Do not use this shutdown against production until the owner authorizes it.

### 4.4 Startup sequence

Engine, using the existing start script:

```text
powershell -File scripts\start_nifty_paper_engine.ps1
```

Equivalent module command already used by the project:

```text
.venv\Scripts\python.exe -m src.desk_ops.paper_engine_service --paths-file config/operator/launch_paths.json --host 127.0.0.1 --port 8765
```

Warm health:

```text
GET http://127.0.0.1:8765/api/health
```

UI, after health is OK and no UI process remains:

```text
powershell -File scripts\launch_nifty_desktop.ps1
```

The launch script starts the engine only if the endpoint health check fails, then starts `pythonw -m src.qorvex_ui`. If the new engine is already healthy, it starts only the UI.

### 4.5 Health-check sequence

- `GET /api/health`
- `GET /api/account`
- `GET /api/unified`
- `GET /api/risk`

Confirm the new engine PID differs from the pre-restart engine PID.

### 4.6 Rollback plan

If post-restart acceptance fails:

1. Close the new UI with `CloseMainWindow` on the new UI window PID.
2. Stop the new engine with `powershell -File scripts\stop_nifty_paper_engine.ps1`.
3. Confirm supervisor and collector were not affected.
4. Restore the M11R-modified files listed in Gate B from the owner-held pre-restart copy if a code rollback is required.
5. Restart engine and UI with the same start commands above.
6. Re-verify safety switches, risk hash/fingerprint and mutation disabled.

There is no separate production binary snapshot in this repository. Code rollback is a file restore, not a Git reset. Do not stash, reset or discard unrelated user work.

### 4.7 Failure recovery

- If the new engine does not become healthy within the launch-script window, do not start a second engine. Inspect `logs/nifty_paper_engine_endpoint.json` and the engine process list.
- If the UI starts disconnected, confirm `/api/health` PID matches the endpoint file and that `QORVEX_ENGINE_URL` is unset.
- If M11 rows are absent after restart, the UI process is still the old image; close and relaunch only the UI.
- If any mutation switch is true, stop the engine immediately and do not continue acceptance.

---

## 5. Post-restart acceptance checklist

### Engine

- New PID, `status=OK`
- `/api/health` contains `m11_execution`
- `execution_disabled=true`, `execution_ready=false`
- `real_execution_available=false`, `order_mutation_enabled=false`
- auth `AUTH_DISABLED` while live broker auth remains false
- static IP `NOT_CONFIGURED` unless genuine allocation evidence is later supplied
- risk gate not allowed
- mutation transmitted false

### UI

- `ENG: CONNECTED` to the new engine PID
- Dashboard M11 rows visible
- Trading Workspace shows `M11 DISABLED`
- Positions & Orders shows M11 order/position/reconciliation/execution rows
- System & Monitoring Safety shows M11 auth, static IP, whitelist, adapter, reconciliation, emergency, execution and network-mutation rows
- Navigation works
- No live-order buttons
- Missing broker evidence remains `UNAVAILABLE`

### Broker

- Read-only account path preserved
- No execution authentication performed
- No mutation transmitted
- Expired session remains fail-closed until the owner later renews read-only access

### Safety

- All execution switches false
- Read-only account access remains true
- Risk profile, SHA-256 and fingerprint unchanged
- Runtime confirmation remains false
- Mutation network spy remains 0

### Process control

- Supervisor PIDs unchanged
- Collector remains untouched
- Only the authorized engine/UI processes change

---

## 6. Gate C acceptance

The isolated M11 build is ready for a controlled production engine/UI restart.  
Production restart was not executed.  
Execution was not activated.  
M12 was not started.

Required owner authorization: explicit approval to restart only the production engine and desktop UI, using the procedure in this report.
