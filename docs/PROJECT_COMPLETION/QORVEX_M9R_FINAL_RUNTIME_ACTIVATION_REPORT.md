# QORVEX M9R — Final Runtime Activation

**Date:** 26 Dec 2026  
**Scope:** Owner-authorized graceful engine restart, engine verification, subsequent graceful desktop UI restart, and runtime API plus actual desktop verification of M9/M10 readiness.  
**Verdict:** Engine and UI restarted successfully. Live `/api/health` now publishes `m9_execution` and `m10_readiness`. The running desktop UI shows `ENG: CONNECTED` and visible M9/M10 readiness rows. Genuine read-only account observation remains functional. Weekend market evidence remains **STALE**. Execution remains disabled. Supervisor and collector were not restarted.

Approved risk-profile SHA-256:

`config/operator/desk_config.json` = `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

Runtime fingerprint:

`4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This is **not** authorization to execute real trades. M11 was not started.

---

## 1. Owner authorization

The owner explicitly authorized:

1. Graceful QORVEX engine restart.
2. Verification of the restarted engine.
3. Subsequent graceful QORVEX desktop UI restart.
4. Runtime API and actual desktop verification of M9/M10 readiness.

The owner prohibited supervisor restart, collector restart, live execution, order placement/modification/cancellation, broker cancel-all, production PAPER OMS activation, risk-profile changes, static IP changes, broker registration or submissions, and M11 implementation.

No source changes were required or made during this restart assignment. On-disk M9/M10 readiness was activated only by the authorized engine and UI restarts.

---

## 2. Before/after process identities

Historical identities were treated as references. Actual identities were verified before acting.

| Process | Before | After |
|---|---|---|
| Supervisor | 19096 / 18020 | 19096 / 18020 unchanged |
| Collector | 32412 / 32008 | 32412 / 32008 unchanged |
| Engine | 7204 / 14800 | 16620 / 27476 |
| UI | 22704 / 11916 | 4476 / 11220 |

Collector command remained `src.operations.collector_launcher --reconcile` with no `--persist`.

---

## 3. Engine restart evidence

Pre-restart `/api/health`: `status=OK`, PID 14800, `m9_execution` absent, `m10_readiness` absent, `real_execution_available=false`, `order_mutation_enabled=false`.

Graceful stop:

```text
POST http://127.0.0.1:8765/api/shutdown
HTTP 200
{"status": "SHUTTING_DOWN", "pid": 14800}
```

After termination, PIDs 7204 and 14800 were gone. Port 8765 was not listening. Engine lock and endpoint files were absent. Supervisor 19096/18020, collector 32412/32008, and UI 22704/11916 remained running.

Approved start command:

```text
.venv\Scripts\python.exe -m src.desk_ops.paper_engine_service --paths-file config/operator/launch_paths.json --host 127.0.0.1 --port 8765
```

Startup stdout:

```text
status=ENGINE_READY pid=27476 url=http://127.0.0.1:8765/ real_execution_available=False
```

New engine:

- Parent PID 16620
- Health / endpoint PID 27476
- Process start `2026-12-26T11:34:43+05:30`
- Endpoint `started_at` `2026-12-26T11:34:46.785307+05:30`
- Port 8765 listening on PID 27476
- Warmed `/api/health` latency 177 ms, then 52 ms and 62 ms

---

## 4. UI restart evidence

After engine health, account, unified, risk, M9 and M10 verification, the existing UI window PID 11916 was closed with `CloseMainWindow`. PIDs 22704 and 11916 exited. Engine 16620/27476, supervisor 19096/18020, and collector 32412/32008 were preserved.

`/api/health` was warmed before launch. The desktop UI was relaunched through:

```text
powershell -File scripts\launch_nifty_desktop.ps1
```

Inherited `QT_QPA_PLATFORM` was unset. The launch script did not start a second engine.

New UI:

- Parent PID 4476
- Window PID 11220
- Start `2026-12-26T11:35:42+05:30`
- Visible title `QORVEX — Autonomous Trading System`

Process existence alone was not treated as connectivity evidence. Desktop inspection confirmed header `ENG: CONNECTED`.

---

## 5. API results

Post-restart live APIs:

| Endpoint | Result |
|---|---|
| `/api/health` | `status=OK`, PID 27476, `app_state=IDLE`, `real_execution_available=false`, `order_mutation_enabled=false`, `m9_execution` present, `m10_readiness` present |
| `/api/account` | `CONNECTED`, `KITE_READ_ONLY`, genuine, `FRESH`, funds `0`, reconciliation `CLEAN`, masked identity `**Y274` |
| `/api/unified` | account `CONNECTED/FRESH/KITE_READ_ONLY`; market `STALE/WEEKEND/STALE`; persistence `TRANSIENT_KITE_MEMORY_UNPERSISTED`; `execution_ready=false` |
| `/api/risk` | profile `risk-048a296946848830`, fingerprint matched, owner approved, runtime confirmation false |

---

## 6. M9 readiness fields

Live `m9_execution` after restart:

- `adapter=DISABLED_ZERODHA`
- `execution_disabled=true`
- `execution_ready=false`
- `network_mutation_transmitted=false`
- `live_broker_auth_enabled=false`
- `broker_cancel_all_enabled=false`
- `read_only_account_access_enabled=true`
- `overall_readiness=NOT_READY`

Blockers included closed execution gates, disabled adapter, static IP not configured, runtime risk unconfirmed, compliance not ready, and quote freshness not ready.

---

## 7. M10 readiness fields

Live `m10_readiness` after restart:

- analysis available
- account available
- execution infrastructure implemented
- execution readiness incomplete
- execution disabled
- adapter `DISABLED_ZERODHA`
- static IP `NOT_CONFIGURED`
- session `READ_ONLY_SESSION_OBSERVED`
- execution auth disabled
- tokens not exposed
- compliance not ready
- live pilot not recommended

States: broker `CONNECTED`, account `FRESH`, market `NOT_READY`, runtime risk `NOT_CONFIRMED`, OPS `CLIENT_LIMIT_5_OPS`, reconciliation `CLEAN`, overall `NOT_READY`.

---

## 8. Genuine account verification

`/api/account` remained genuine `KITE_READ_ONLY`, `CONNECTED`, `FRESH`, `CLEAN`, masked `**Y274`. Desktop Safety matrix showed `GENUINE **Y274`. Broker Connection, after local Refresh status, showed `SESSION STORED` and `Genuine account: **Y274 | Funds 0 | Margin 0 / used 0 | P&L R 0 U 0 | FRESH`. Expected session expiry remained `2026-12-27T06:00:00+05:30`. Connect, Verify session, and Disconnect were not used. No tokens or unmasked account identifiers are recorded here.

---

## 9. Market-data freshness

Weekend evidence remained accurately stale:

- Header: `MKT: CLOSED`, `FEED: MARKET_CLOSED`
- Trading Workspace: `WEEKEND (CLOSED)`, `Fresh: STALE`, chart `HIST/STALE`, decision rejected because 5m candles are STALE
- Unified API: `STALE` / `WEEKEND` / `freshness_1m=STALE` / `freshness_5m=STALE`
- Persistence: `TRANSIENT_KITE_MEMORY_UNPERSISTED`
- System & Monitoring infrastructure: candles persisted `0`
- Collector command: `--reconcile` with no `--persist`; latest collector status `persisted_candles=0`

Stale weekend data was not presented as live.

---

## 10. Visual UI evidence

Actual desktop inspection after UI restart, not API-only:

Post-restart desktop inspection, repeated after regression at 11:52–11:55 IST:

- Header: `PAPER MODE`, `REAL EXEC: DISABLED`, `MKT: CLOSED`, `FEED: MARKET_CLOSED`, `COL: RUNNING`, `DB: AVAILABLE`, `SUP: ACTIVE`, `ENG: CONNECTED`
- Positions & Orders: `REAL EXEC: DISABLED`, `ORDER MUTATION: DISABLED`, `0 order lifecycle records persisted (Broker orders: NONE / REAL_EXECUTION_AVAILABLE=False)`
- Trading Workspace: `WEEKEND (CLOSED)`, `Fresh: STALE`, `Conn: CONNECTED · Fresh: STALE`, chart `kite_historical` / `DEGRADED`, decision `REJECTED: 5m candle data is STALE`
- Broker Connection: `SESSION STORED`; accessibility text `Genuine account: **Y274 | Funds 0 | Margin 0 / used 0 | P&L R 0 U 0 | FRESH`
- System & Monitoring topology: Desktop PID 11220, Engine API PID 27476, Paper Engine PID 27476 IDLE, collector RUNNING, supervisor ACTIVE
- Safety matrix labels visible: `M9 ADAPTER`, `M9 NETWORK MUTATION`, `M9 EMERGENCY`, `M9 SIGNAL PATH`, `M10 ACCOUNT`, `M10 BROKER`, `M10 MARKET FRESHNESS`, `M10 RUNTIME RISK`, `M10 OPS`, `M10 RECONCILIATION`, `M10 EXECUTION READINESS`, `M10 BLOCKERS`
- Accessibility values from the running window: `DISABLED_ZERODHA`, `DISABLED`, `GENUINE **Y274`, `NOT_CONFIGURED`, `READ_ONLY_SESSION_OBSERVED`, `NOT_CONFIRMED`, `INCOMPLETE`, `NOT AUTHORIZED — live execution remains disabled`
- Visible M10 blockers text included `REAL_EXECUTION_AVAILABLE=False`, `order_mutation_enabled=False`, `LIVE_BROKER_AUTH_ENABLED=False`, `broker_cancel_all_enabled=False`, `disabled_zerodha_adapter`, `static_ip_not_configured`
- Risk screen: profile `risk-048a296946848830`, owner approved, `REAL EXEC: DISABLED`, `SILENT MUTATION: DISABLED`, runtime profile `UNCONFIRMED`, `RUNTIME CONFIRMED False`

Some Safety-matrix and Broker-session value cells have low visual contrast; the running window accessibility tree, the visible M10 blockers line, and screenshots were used together. Live place/modify/cancel controls were absent. Connect, Verify session, and Disconnect were unused.

---

## 11. Safety switch values

| Switch | Value |
|---|---|
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` |
| `LIVE_BROKER_AUTH_ENABLED` | `False` |
| `broker_cancel_all_enabled()` | `False` |
| `READ_ONLY_ACCOUNT_ACCESS_ENABLED` | `True` |

Disabled Zerodha adapter refused submit, modify, cancel and cancel-all locally. Mutation network spy count remained `0`. Health `network_mutation_transmitted=false`. Engine `app_state=IDLE` with no session id. Production PAPER OMS was not activated.

---

## 12. Risk hash and runtime fingerprint

- File hash unchanged: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`
- Runtime fingerprint unchanged: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`
- Runtime confirmation remains false

---

## 13. Supervisor and collector preservation

Supervisor PIDs 19096 / 18020 and collector PIDs 32412 / 32008 were unchanged across engine shutdown, engine start, UI close and UI launch. Collector import closure count 26; M9/M10/engine observation/UI/desk_ops modules were absent. No collector persistence flag was added.

---

## 14. Tests

Focused M9R/M10/M9 plus API/UI suite:

```text
Ran 172 tests in 60.561s
OK
```

Broader integrated suite:

```text
Ran 574 tests in 229.786s
OK (skipped=5)
```

Known limitation: candle-quality `test_20_no_database_writes_during_validation` ERROR because isolated tests block PostgreSQL. Tests 01–19 passed.

M7 baseline isolated regression, rerun after the broader suite:

```text
Ran 511 tests in 241.734s
OK (skipped=5)
```

Skips preserved from the accepted baseline:

- 4 `tests.test_m2_admission_safety.LivePaperAppTests` cases skipped because M3 data compliance refuses Kite live data in PAPER
- `tests.test_nifty_intelligence_pipeline.NiftyIntelligencePipelineTests.test_05_live_postgres_end_to_end_intelligence` skipped because live `NIFTY_OPS_DSN` is not configured

Isolated runs withheld `NIFTY_OPS_DSN` and blocked PostgreSQL plus protected paths. The same 5 skips appeared in the 574-test suite.

No in-scope runtime-activation defect required a source fix. Tests introduced no new failures relative to the preserved baseline. The candle `test_20` ERROR remains the known isolated PostgreSQL limitation.

---

## 15. Remaining readiness blockers

- Static IP not configured
- Compliance not ready
- Runtime risk unconfirmed
- Weekend / stale market evidence
- Broker RMS unverified
- Algo ID unconfirmed
- Execution authentication disabled
- Live-pilot authorization absent
- All execution switches remain false

These blockers are expected. Runtime activation of readiness display does not authorize execution.

Observation: live `m10_readiness.live_pilot.production_readiness_scorecard.runtime_activation` still publishes the hardcoded source label `PENDING_OWNER_RESTART_APPROVAL`. Overall readiness remains `NOT_READY`, live-pilot recommendation remains false, and execution remains disabled. That label is a remaining source-display leftover from M10B; it was left unchanged because this assignment authorized runtime restart and verification, and a further source edit plus engine restart was outside the stop condition.

---

## 16. M9R acceptance recommendation

**M9R runtime acceptance: PASSED** for operator-visible activation of accepted M9/M10 readiness.

Acceptance evidence:

- M9 readiness fields appear in live engine responses
- M10 readiness fields appear in live engine responses
- Desktop UI displays the new readiness information
- Genuine account integration remains functional
- Stale market data remains visibly stale
- Disabled execution adapter remains disabled
- All execution switches remain false
- Risk profile remains unchanged
- Tests pass, with the known PostgreSQL-only candle `test_20` limitation disclosed

Do not enable live execution. Do not start M11. Do not restart supervisor or collector. Do not change static IP or submit broker registrations.

Git HEAD unchanged: `31d672f88e27f21b57c8c3362cdbfd997231abe8`. Dirty working-tree count before this assignment: 207. After this report: 208. No source files were modified. No commit, push, reset, stash or clean.

Final live confirmation after reporting: engine 16620 / 27476 listening on 127.0.0.1:8765; UI 4476 / 11220; supervisor 19096 / 18020 unchanged; collector 32412 / 32008 unchanged; risk SHA-256 and runtime fingerprint unchanged; all execution switches remain closed. Collector latest status `persisted_candles=0`. Engine market persistence remains `TRANSIENT_KITE_MEMORY_UNPERSISTED`.

STOP. Supervisor and collector were not restarted. Static IP was not changed. Broker registrations were not submitted. Execution was not enabled. M11 was not started.
