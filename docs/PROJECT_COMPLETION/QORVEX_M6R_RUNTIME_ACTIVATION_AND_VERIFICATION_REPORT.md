# QORVEX Milestone M6R+ — Runtime Recovery, Application Stabilisation and Integration Validation

**Date:** 26 Dec 2026  
**Owner approval:** force-stop verified windowless UI processes, relaunch the desktop UI, fix M6/M6R integration defects, run non-destructive validation, and prepare a read-only M7 assessment.  
**Verdict:** **M6R+ acceptance criteria are met**, with the remaining limitations recorded below. A genuine visible QORVEX window is connected to the existing engine. All seven readiness pillars are visible and match `/api/health`. Observational analysis remains available. Execution readiness remains `NOT_READY`. The four safety switches remain False. The approved risk hash is unchanged. Supervisor, collector and engine were not restarted.

Approved risk-profile SHA-256 after verification:

`config/operator/desk_config.json` = `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

This report supersedes the earlier M6R result, which failed because the desktop UI inherited `QT_QPA_PLATFORM=offscreen` and produced windowless processes.

---

## 1. Process recovery

Previously identified windowless UI PIDs were re-inspected before any stop:

| PID | Role | Command | Owner | Window |
|---|---|---|---|---|
| 3712 | UI parent | `.venv\Scripts\pythonw.exe -m src.qorvex_ui` | `LAPTOP-F9539BIB\jovin` | none |
| 28096 | UI child | same | same | none |
| 20140 | UI parent | same | same | none |
| 6080 | UI child | same | same | none |

Each PID still belonged to the failed QORVEX UI launch. Graceful shutdown was not possible: `CloseMainWindow()` returned false because the processes had no window handle, and non-force termination left them running.

Recorded process actions:

1. Reconfirmed identity and ownership of 3712, 28096, 20140 and 6080.
2. Confirmed protected processes were still running: supervisor 19096/18020, collector 26224/29908, engine 14512/5248.
3. Force-stopped only the four verified UI PIDs, child first: 28096, 6080, then parents 3712, 20140.
4. Confirmed all four UI PIDs exited and the protected PIDs were unchanged.

No reused PID or unrelated process was terminated. Supervisor, collector and engine were not restarted.

Later UI relaunches in this milestone used graceful `CloseMainWindow()` on the visible window. Those UI PIDs were 26760/19056, 32144/28388, 18896/14504 and 22464/22608. The current intended UI instance is **13564 / 24284**.

---

## 2. Desktop environment recovery

Root cause of the failed M6R launch: isolated Qt tests left `QT_QPA_PLATFORM=offscreen` in the agent shell. User and Machine environment values were empty. The desktop launcher inherited the leaked value, so PySide6 started without a Windows desktop window.

Root-cause corrections, without changing unrelated global Windows settings:

- `scripts/launch_nifty_desktop.ps1` clears inherited `offscreen` / `minimal` / `vnc` before launch and refuses a second UI instance.
- `src/qorvex_ui/__main__.py` clears the same leaked values unless `QORVEX_ISOLATED_TEST_RUN=1`.
- `scripts/run_isolated_tests.py` sets `QT_QPA_PLATFORM=offscreen` only in the isolated child environment. The parent/agent environment is left unchanged.

Post-recovery verification:

- Process, User and Machine `QT_QPA_PLATFORM` are empty.
- UI launched through `scripts/launch_nifty_desktop.ps1`.
- Visible window title: `QORVEX — Autonomous Trading System`.
- One intended UI instance: parent pythonw 13564, child pythonw 24284 with the desktop HWND.
- Header: `PAPER MODE`, `REAL EXEC DISABLED`, `MKT: CLOSED`, `ENG: CONNECTED`.
- Footer: `Engine: IDLE (REMOTE PID 5248)`.
- Topology: QORVEX Desktop 24284, Engine API 5248.

The live desktop used the normal Windows Qt platform. Isolated tests continued to use offscreen mode only inside the test child.

---

## 3. Seven readiness pillars

Live `/api/health` on engine PID 5248:

- `status`: `OK`
- `app_state`: `IDLE`
- `real_execution_available`: false
- `order_mutation_enabled`: false
- `execution_readiness.overall`: `NOT_READY`
- `execution_readiness.execution_ready`: false
- `execution_readiness.observational_analysis_available`: true

| Pillar | Engine status | Engine reason | UI System Health |
|---|---|---|---|
| A Market Data | NOT_READY | market_data_unverified | NOT_READY — market_data_unverified |
| B Account Data | NOT_READY | broker_account_unavailable | NOT_READY — broker_account_unavailable |
| C Risk Profile | NOT_READY | risk_profile_unverified | NOT_READY — risk_profile_unverified |
| D Broker Auth | NOT_READY | live_broker_auth_disabled | NOT_READY — live_broker_auth_disabled |
| E Order Exec | BLOCKED | order_execution_disabled | BLOCKED — order_execution_disabled |
| F Emergency Stop | NOT_READY | emergency_stop_unverified | NOT_READY — emergency_stop_unverified |
| G Compliance | NOT_READY | compliance_unverified | NOT_READY — compliance_unverified |

UI status from the same payload:

- broker_connection: UNAVAILABLE
- account_data_freshness: broker_account_unavailable
- funds_and_margin: UNAVAILABLE
- position_reconciliation: UNVERIFIED
- quote_freshness: NOT_READY
- stop_freshness: NOT_READY
- risk_profile_validity: NOT_READY
- execution_readiness: NOT_READY
- emergency_stop: ACTIVE_OR_UNVERIFIED
- observational_analysis: AVAILABLE

The health payload is the fail-closed assessment from `default_offline_readiness()`. It does not attach a genuine Zerodha account snapshot. Missing genuine account evidence remains `UNAVAILABLE`. No mock or PAPER account was labelled genuine.

Dashboard compact rows, observed on screen:

- Readiness Source: `ENGINE /api/health`
- A Market Data: `NOT_READY — market_data_unverified`
- B Account Data: `NOT_READY — broker_account_unavailable`
- Exec Ready: `NOT_READY`
- Observe: `AVAILABLE`

Trading Workspace KPI: `NOT CONFIRMED • Exec NOT_READY • Obs AVAILABLE`.

---

## 4. Runtime API and data-flow validation

Validated against the already-running engine. No service restart. No synthetic bars were manufactured.

| Endpoint | Result |
|---|---|
| `/api/health` | OK, pid 5248, overall NOT_READY, observation available |
| `/api/risk` | profile `risk-048a296946848830`, confirmation **false**, fingerprint `4c8a49d0…caa46` |
| `/api/bars?timeframe=1m` | `source=TRANSIENT_KITE_MEMORY`, `bar_source=kite_historical`, last bar `2026-12-24T15:29:00+05:30`, freshness **STALE** |
| `/api/intelligence` | available true, source `TRANSIENT_KITE_MEMORY (kite_historical)`, candidate REJECTED because 5m data is STALE |
| `/api/snapshot` | PAPER, broker_execution disabled, orders_placed **0**, app IDLE, PAPER admission BLOCKED |

Data-flow observations:

1. Collector status remains weekend / market closed. Last tick `2026-12-25T23:49:02+05:30`. Sweeps skip with `market_closed`.
2. Collector `persisted_candles=0`. Status field `persistence_enabled=true` remains the previously documented legacy in-memory-write label.
3. Engine bars come from transient in-memory market data, labelled `TRANSIENT_KITE_MEMORY`, with candle source `kite_historical`. They are not labelled as a fresh live session.
4. Desktop charts and intelligence consume the engine bars. Dashboard freshness is `STALE`. Observational analysis remains available and refuses admission because the evidence is stale.
5. Market Data tab now distinguishes collector telemetry from engine bars:
   - collector latest 1m/5m: `NOT AVAILABLE`
   - freshness: `STALE | market closed | collector=OK (forming 1m=0, 5m=0)`
   - engine last 1m: `2026-12-24T15:29:00+05:30`
   - engine bars: `TRANSIENT_KITE_MEMORY (kite_historical)`
   - engine freshness: `STALE`
   - Kite persist: `DISABLED — TRANSIENT_KITE_MEMORY`
   - execution eligibility: `REJECTED — STALE or unverified market evidence`
6. Header `DB: AVAILABLE` and PostgreSQL `HEALTHY` refer to the existing operational database health path. They are not evidence that Kite live candles were written to PostgreSQL.
7. Missing genuine account evidence is shown as `UNAVAILABLE`. PAPER P&L and equity remain unavailable / not genuine broker funds.
8. Disconnected-engine handling is fail-closed in the UI helpers: missing health payload cannot render READY.

This weekend run did not claim fresh live-tick validation. Market-closed behaviour is STALE evidence, observational analysis available, execution eligibility rejected.

---

## 5. UI improvements and defects fixed

Presentation changes preserved the existing workstation layout. No order ticket or execution control was added.

1. Dashboard and System Health now render the engine `/api/health` readiness payload rather than a local default.
2. Pillar labels A–G include status and refusal reason. READY, NOT_READY, BLOCKED and UNAVAILABLE are distinguished.
3. Missing or disconnected evidence renders UNAVAILABLE / NOT_READY, never healthy.
4. Mock/PAPER account freshness is rewritten as “simulated account is not genuine”.
5. Dashboard uses a compact five-row readiness summary. System Health Safety shows the full pillar set and is scrollable.
6. Diagnostic scroll areas now use the dark workstation background so Safety and Market Data values are readable.
7. Market Data no longer treats collector candle-builder `OK (forming …)` as execution-ready. Stale weekend evidence is identified and rejected for eligibility.
8. Trading Workspace shows readiness on the RISK AUTHORITY KPI (`Exec NOT_READY • Obs AVAILABLE`) and keeps a scrollable risk panel. Confirm Risk was not clicked.
9. Desktop launch no longer inherits isolated-test offscreen mode. A second UI instance is refused by the launcher.

Defects and root causes:

| Defect | Root cause | Correction |
|---|---|---|
| Windowless UI | Agent shell inherited `QT_QPA_PLATFORM=offscreen` from tests | Launcher, UI entrypoint and isolated runner isolate the Qt platform |
| UI readiness not engine-backed | Dashboard snapshot omitted `/api/health.execution_readiness` | Remote boundary copies the engine payload; disconnected state clears it |
| Safety/Market Data clipped or unreadable | Diagnostic tabs too short; scroll areas kept the default light viewport | Taller scrollable tabs with dark styling |
| Market Data implied collector OK | Freshness/eligibility used collector candle-builder status | Tick-age STALE, market closed, and engine-bar STALE drive the display |
| Workspace readiness clipped | Risk panel height crushed the extra readiness text | Compact KPI plus scrollable risk panel |

---

## 6. Tests

Isolated runner: `scripts\run_isolated_tests.py`. DSN withheld. Protected paths and PostgreSQL blocked. Offscreen Qt only in the test child.

Focused suites after the final UI fixes:

- `tests.test_m6r_runtime_integration`
- `tests.test_m6_risk_and_broker_readiness`
- `tests.test_system_monitoring_telemetry`

Result: **59 tests, OK**.

Broader relevant regression after all fixes:

- M6 readiness
- M6R runtime integration
- M4.3 risk safety
- M3 Kite data compliance
- M4B security and provenance
- dashboard chart/feed status
- M4.2 OMS
- M4.5 OMS scenarios
- PAPER OMS route
- system monitoring telemetry
- M4.0 desktop integration
- desk health
- M2 admission safety
- NIFTY intelligence pipeline
- M2.6 institutional intelligence

Result: **399 tests, OK (skipped=5)**.

Skipped cases are existing isolated-run skips:

- four M2 admission `LivePaperApp.start()` cases skipped because M3 refuses Kite live data in PAPER
- one live PostgreSQL intelligence case skipped because `NIFTY_OPS_DSN` is withheld

Classification:

- New regression: none remaining
- Existing baseline failure: none in this suite
- Environment-related: the five skipped cases above
- Test infrastructure: none

An earlier broader run failed `test_engine_and_safety_tabs_unchanged` after Safety keys/scroll behaviour changed. The test was updated to the new intended Safety surface and then passed. That failure was not hidden.

No destructive tests were run against production services.

---

## 7. Before/after process IDs

| Role | M6R+ start | M6R+ end | Changed? |
|---|---|---|---|
| Supervisor | 19096 / 18020 | 19096 / 18020 | No |
| Collector | 26224 / 29908 | 26224 / 29908 | No |
| Engine | 14512 / 5248 | 14512 / 5248 | No |
| Windowless UI | 3712 / 28096 and 20140 / 6080 | stopped | Yes, authorised |
| Desktop UI | none visible | 13564 / 24284 | Yes, authorised relaunch |

Engine endpoint remains `http://127.0.0.1:8765`, pid 5248, started `2026-12-26T01:21:07.333124+05:30`.

---

## 8. Safety revalidation

Independent checks after UI recovery:

- `REAL_EXECUTION_AVAILABLE = False`
- `order_mutation_enabled() = False`
- `LIVE_BROKER_AUTH_ENABLED = False`
- `broker_cancel_all_enabled() = False`
- Risk file SHA-256 unchanged
- Runtime risk confirmation remains **false**
- Confirm Risk was not clicked
- PAPER session remains IDLE; `orders_placed=0`
- No broker order was placed, modified or cancelled
- Credentials and `.kite/` contents were not read or changed
- `.kite/session.json` timestamp remains `25-12-2026 23:47:50`
- `.kite/instruments_nse.json` timestamp `26-12-2026 02:48:25` is a collector-side instrument cache write observed before this recovery close-out; this milestone did not modify Kite credentials or session files
- No historical dataset was deleted or rewritten by this milestone
- No Kite persistence path was introduced
- No execution gate was changed
- Dirty Git working tree was preserved. Nothing was staged, committed, pushed, reset, cleaned, stashed or discarded

---

## 9. Remaining limitations

1. Live `/api/health` still serves the fail-closed offline readiness assessment. It does not yet consume a genuine account snapshot.
2. Genuine funds, margin, positions, open orders and broker P&L remain UNAVAILABLE. M7 was not started.
3. Weekend / market-closed evidence is STALE. Fresh live-tick eligibility was not claimed.
4. Collector completed-bar timestamps remain `NOT AVAILABLE` while the engine serves historical transient bars from 24 Dec 2026. The UI now labels both paths.
5. Supervisor ribbon remains `WAITING_FOR_AUTH`. Monitoring events still record an expired Kite session. Session renewal was not performed.
6. Header/database health can read HEALTHY while bars are STALE. The Market Data tab states that database health is not fresh-bar evidence.
7. Engine restart would be required before `/api/health` can serve a future live account-backed assessment. That restart is outside this authorisation.

---

## 10. Acceptance criteria

| Criterion | Result |
|---|---|
| Genuine visible desktop UI window | Pass |
| UI connects to the existing engine PID 5248 | Pass |
| Seven M6 readiness pillars visible and accurate | Pass |
| Observational analysis works | Pass |
| Market-data provenance correct | Pass |
| Missing genuine account evidence remains UNAVAILABLE | Pass |
| Execution readiness remains NOT_READY | Pass |
| Four safety switches remain FALSE | Pass |
| Approved risk hash unchanged | Pass |
| Supervisor, collector and engine untouched | Pass |
| No new unresolved regression | Pass |
| Both reports complete | Pass |

M6R+ is complete for owner review. M7 was not implemented. Broker authentication, real execution and production PAPER OMS remain disabled.
