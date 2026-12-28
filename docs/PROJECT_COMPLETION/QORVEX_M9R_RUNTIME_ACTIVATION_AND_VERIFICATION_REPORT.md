# QORVEX M9R — Runtime Activation and Verification

**Date:** 26 Dec 2026  
**Scope:** Pre-activation inspection, source verification, focused tests, and engine/UI restart preparation.  
**Verdict:** On-disk M9 readiness is implemented and tested. Engine and UI restarts were **not** performed. Live `/api/health` still lacks `m9_execution`. M9R runtime acceptance remains pending explicit owner restart approval.

Approved risk-profile SHA-256:

`7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

Runtime fingerprint:

`4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

---

## 1. Pre-restart snapshot

Historical identities were treated as references. Actual identities at inspection:

| Process | PID pair | Status |
|---|---|---|
| Supervisor | 19096 / 18020 | Running, unchanged |
| Collector | 32412 / 32008 | Running, `--reconcile`, no `--persist` |
| Engine | 7204 / 14800 | Running, health PID 14800 |
| UI | 22704 / 11916 | Running, title `QORVEX — Autonomous Trading System` |

Re-verified at 11:04 IST without restarting any process. Live runtime evidence from the current engine:

- `/api/health`: `status=OK`, PID 14800, `real_execution_available=false`, `order_mutation_enabled=false`
- `m9_execution`: **absent** on the running engine
- `m10_readiness`: **absent** on the running engine
- `/api/account`: `CONNECTED`, genuine, `FRESH`, funds `0`, reconciliation `CLEAN`, masked identity `**Y274`
- `/api/unified`: account `CONNECTED/FRESH`; market `STALE/WEEKEND/STALE`; persistence `TRANSIENT_KITE_MEMORY_UNPERSISTED`; `execution_ready=false`
- `/api/risk`: profile `risk-048a296946848830`, fingerprint matched, runtime confirmation empty / unconfirmed

Desktop inspection of the running UI, without restart:

- Header: `PAPER MODE`, `REAL EXEC: DISABLED`, `ENG: CONNECTED`, `MKT: CLOSED`, `FEED: MARKET_CLOSED`, `COL: RUNNING`, `DB: AVAILABLE`, `SUP: ACTIVE`
- Trading Workspace: `WEEKEND (CLOSED)`, market freshness `STALE`, `PAPER session controls ready (real execution disabled)`
- Risk & Configuration: profile `risk-048a296946848830`, owner approved, runtime confirm `UNCONFIRMED`, `REAL EXEC: DISABLED`, `SILENT MUTATION: DISABLED`
- System & Monitoring / Safety: `REAL=False | MUT=False`, quote freshness `STALE`, Exec Ready `NOT_READY`, genuine account `**Y274`
- Broker Connection: `SESSION STORED`, read-only local, genuine `**Y274` FRESH, expected expiry `2026-12-27T06:00:00+05:30`; Connect/Verify/Disconnect remained unused
- Positions & Orders: `ORDER MUTATION: DISABLED`, `REAL_EXECUTION_AVAILABLE=False`, 0 broker lifecycle records
- Accessibility search of the running UI found **zero** `M9` or `M10` labels. Those rows are on disk and unit-tested, and remain invisible until the running UI is restarted.

On-disk source already contains M9 readiness:

- `src/desk_ops/engine_observation.py` builds `m9_execution`
- `src/desk_ops/live_paper_app_server.py` `/api/health` includes `m9_execution`
- desktop mapping and `_m9_execution_rows` exist

Disabled adapter and mutation boundary remain intact. Collector import closure does not include M9/M10/UI/engine observation modules.

---

## 2. Tested source changes

M9R itself did not require additional production-code changes beyond confirming the accepted M9 source. This assignment later added M10 readiness fields on disk; those also require the same engine/UI restart to become operator-visible.

Focused tests:

```text
tests.test_m9r_runtime_activation
Ran 4 tests
OK
```

Focused M9R + M10 + M9 suite re-run after inspection:

```text
Ran 63 tests in 2.014s
OK
```

Combined focused suite with M9/M10/M4.3/M7 observation: 128 OK.

M7 baseline isolated regression:

```text
Ran 511 tests in 278.035s
OK (skipped=5)
```

Broader integrated suite including M9/M9R/M10: 574 OK, skipped 5.

Known limitation: candle-quality `test_20_no_database_writes_during_validation` ERROR because isolated tests block PostgreSQL. Tests 01–19 passed.

---

## 3. Restart preparation

### Current process identities

- Supervisor 19096 / 18020 — do not restart
- Collector 32412 / 32008 — do not restart
- Engine 7204 / 14800 — restart only after explicit owner approval
- UI 22704 / 11916 — restart only after engine verification and explicit owner approval

### Intended termination method

Engine:

```text
POST http://127.0.0.1:8765/api/shutdown
```

Confirm engine PIDs 7204 and 14800 exit and port 8765 is not listening. Supervisor, collector and UI must remain running.

UI, after engine verification:

```text
CloseMainWindow on UI window PID 11916
```

Confirm UI PIDs 22704 and 11916 exit. Do not start a second UI instance while the old one is alive.

### Startup commands

Engine:

```text
.venv\Scripts\python.exe -m src.desk_ops.paper_engine_service --paths-file config/operator/launch_paths.json --host 127.0.0.1 --port 8765
```

UI, after warming `/api/health`:

```text
powershell -File scripts\launch_nifty_desktop.ps1
```

Clear inherited `QT_QPA_PLATFORM=offscreen` before desktop launch. The launch script still uses a 2-second local health check, so health must be warmed first.

### Health endpoints

- `GET /api/health`
- `GET /api/account`
- `GET /api/unified`
- `GET /api/risk`

### Verification steps after authorized restart

1. New engine health PID differs from 14800, `status=OK`.
2. `/api/health` contains `m9_execution` with `execution_disabled=true`, `adapter=DISABLED_ZERODHA`, `network_mutation_transmitted=false`.
3. After M10 source is loaded, `/api/health` also contains `m10_readiness` with execution disabled.
4. `/api/account` remains genuine, FRESH, CLEAN.
5. `/api/unified` keeps stale/weekend market evidence visibly stale.
6. `/api/risk` hash/fingerprint unchanged.
7. UI shows `ENG: CONNECTED`, `REAL EXEC: DISABLED`, and M9/M10 readiness rows.
8. Mutation spy / adapter still refuse locally; no broker mutation request is sent.
9. Supervisor and collector PIDs unchanged.

### Recovery if startup fails

- If engine shutdown succeeds but start fails, leave supervisor/collector running, keep UI on the old process if still alive, and report the failure. Do not enable execution.
- If engine starts but account observation fails, do not restart collector or re-authenticate unless separately authorized.
- If UI fails to reconnect, warm health and relaunch UI only. Do not restart supervisor or collector.

Collector and supervisor do not import the M9/M10 observation modules, so they do not require restart for this activation.

---

## 4. Owner approval status

**Not approved.** This assignment explicitly withheld engine/UI restart authorization. No restart was attempted.

Required owner statement before activation:

> Authorize QORVEX engine restart and subsequent desktop UI restart for M9R runtime verification. Do not restart supervisor or collector. Do not enable execution.

---

## 5. Engine/UI runtime evidence

Not collected after restart, because restart was not authorized.

Current live evidence remains the pre-restart snapshot in section 1.

---

## 6. API verification

Pre-restart live APIs verified as listed above. On-disk health handler includes M9/M10 fields; the running process does not.

---

## 7. Desktop evidence

Running UI verified connected and execution-disabled. New readiness rows are source-complete and unit-tested, not yet operator-visible.

---

## 8. Safety verification

| Switch | Value |
|---|---|
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` |
| `LIVE_BROKER_AUTH_ENABLED` | `False` |
| `broker_cancel_all_enabled()` | `False` |
| `READ_ONLY_ACCOUNT_ACCESS_ENABLED` | `True` |

Risk file `config/operator/desk_config.json` SHA-256 remains `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`. Runtime fingerprint remains `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`. Runtime confirmation remains false.

`src/execution/gates.py` and `src/broker_auth/gates.py` remain dirty relative to the initial commit from earlier accepted M7/M9 work. Their live values remain closed/read-only as listed above. This assignment did not modify those files.

No broker mutation occurred. Supervisor and collector were not restarted. Engine PID 14800 and UI PID 11916 remain the pre-restart processes.

---

## 9. Acceptance result

**M9R source verification and restart preparation: COMPLETE.**  
**M9R runtime acceptance: NOT CLAIMED.**

Acceptance criteria requiring live `m9_execution` and visible desktop rows cannot pass until the owner separately authorizes engine and UI restarts.
