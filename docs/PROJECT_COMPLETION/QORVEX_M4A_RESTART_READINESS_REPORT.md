# QORVEX Milestone 4A — Controlled Restart Readiness

Date: 25 Dec 2026 (NSE holiday). Status: **READY FOR RESTART — awaiting explicit owner approval.**
No process was started, stopped or restarted. No Zerodha authentication was attempted. `.kite/` was
not read or modified. No Git staging/commit. Real execution and production PAPER OMS remain inactive.

## 1. Supervisor DSN dependency — findings

`src.monitoring.supervisor_cli` refused to start without `NIFTY_OPS_DSN` and ran a PostgreSQL
`DatabaseReadiness` probe (plus an `operational_target` gate). Both existed only because the collector
used to persist Kite bars to `nifty_ops`. After M3 the collector holds bars in process memory only,
the child environment already strips `NIFTY_OPS_DSN` / `DATABASE_URL` (`collector_child_env()`), and
`collector_cli` refuses `--persist`. **The dependency was obsolete and has been removed from the
supervisor only.**

Preserved PostgreSQL requirements for unrelated services: `settlement/worker_cli.py`,
`execution/read_only_readiness.py`, `monitoring/nifty_ops_connection.py`,
`monitoring/supervisor_readiness.py` (module retained), owner-input display paths.

No configuration can re-enable persistence: the supervisor's child command is fixed
(`-m src.operations.collector_launcher --reconcile ...`, no `--persist`), the launcher forwards argv
unchanged, `collector_cli` rejects `--persist`, `bars.py` refuses Kite sources, and the DSN is never
passed to the child. The CLI no longer has any database option (`--db-probe-timeout-seconds` removed).

## 2. Changes made

| File | Change |
|---|---|
| `src/monitoring/supervisor_cli.py` | Removed DSN gate, operational-target gate, DB readiness probe and option; `db_probe=None`, `readiness=None`. |
| `src/market_data/transient_bars_server.py` | Client now validates bars (`validate_bars`), rejects malformed rows and timezone-naive timestamps, 1 s timeout with 5 s unreachable backoff. **Bug fix:** `/health` collector status was always `status_unavailable` (provider bound as a method); now wrapped in `staticmethod`. |
| `src/desktop_app/boundary.py` | Dashboard no longer surfaces `latest_price` from the persisted status log (`nifty_spot = "NOT AVAILABLE"`; live spot comes from engine in-memory intelligence). |
| `src/desktop_app/remote_boundary.py` | Default bars source label `POSTGRES_NIFTY_OPS` → `DATA_SOURCE_UNAVAILABLE`. |
| `tests/test_p03_supervisor_readiness.py` | Fail-closed DSN tests replaced with "starts without DSN / DSN never used / no DB options". |
| `tests/test_m16_5_nifty_ops_integration.py` | DSN-refusal test replaced with no-DSN-gate check. |
| `tests/test_desktop_live_telemetry.py` | Asserts status-log price is not surfaced. |
| `tests/test_m4a_restart_readiness.py` (new) | 16 tests covering Tasks 2–5. |

`supervisor_cli` and `transient_bars_server` are in the collector/supervisor runtime: **these changes take
effect only after the (already required) collector/supervisor restart.** Collector import closure is
unchanged at 36 modules.

## 3. Test results (synthetic, `scripts\run_isolated_tests.py`, DSN withheld, offscreen Qt)

- `tests.test_m4a_restart_readiness`: **16/16 pass.**
- M4A + M3 compliance + telemetry: 54 tests, 1 failure — `test_genuine_telemetry_snapshot_mapping`,
  **pre-existing** (present in the 24 Dec and M3 baselines).
- Affected-module regression (26 modules, 496 tests): 4 failures, 1 error, 8 skipped — **0 new**;
  all five are in the M3 baseline: `test_trade_decision_engine.test_07…` (E),
  `test_f1_qualification` ×2, `test_qorvex_pyside6.test_11…`, `test_nifty_intelligence_pipeline.test_04…`.

What the new tests prove:
- Collector: store caps 2000 × 1m / 500 × 5m with eviction; server defaults to 127.0.0.1:8766 and refuses
  non-loopback; a running collector serves `/health` (no-store, price-free, collector status present),
  POST → 405, stops serving on exit; status log and stdout contain no prices; worker writes only to
  `TransientBarStore`; expired session at runtime → exit 1, port closed, `auth_session_error` logged;
  missing credentials → exit 1, port never opened; `--persist` refused.
- Engine: default URL is port 8766; FRESH/STALE thresholds (1m 120 s, 5m 420 s); stale 5m data blocks the
  decision; invalid/malformed bars (high<low, missing close, non-numeric, naive time, duplicates) rejected;
  collector down with DSN set → no PostgreSQL connection attempted, decision `DATA_UNAVAILABLE`; real
  engine server + transient server end-to-end reports `TRANSIENT_KITE_MEMORY` and writes no files.
- UI: remote boundary reports unavailable when the engine is down; old status-log prices never shown.
- Safety gates unchanged.

## 4. Safety verification

| Check | Result |
|---|---|
| Risk config hash | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| `REAL_EXECUTION_AVAILABLE` / `order_mutation_enabled()` | False / False |
| `LIVE_BROKER_AUTH_ENABLED` / `broker_cancel_all_enabled()` | False / False |
| Engine | PIDs 3092 (parent) / 21832, started 24 Dec 15:56:15 — untouched |
| UI | PIDs 28992 / 29660, started 25 Dec 12:45:32 — untouched |
| Collector / supervisor | not running |
| `data/paper_session.sqlite` | analysis_history 120, trade_decisions 3 (unchanged) |
| Git | 0 staged; baseline 131 entries → 134 (new: `remote_boundary.py`, `test_desktop_live_telemetry.py`, `test_m4a_restart_readiness.py`; other edited files were already modified) |

## 5. Readiness

- **Collector/supervisor: code-ready, operationally blocked on Kite authentication.** Without a valid
  session the start script exits at `--verify-only`; if a session expires at runtime the collector exits 1
  and stops serving 8766.
- **Engine: code-ready.** The running engine (since 24 Dec) predates M3 and must be restarted to use the
  transient read path. With the collector down it reports `DATA_UNAVAILABLE` and no decisions are admitted.
- **UI: code-ready.** Must be restarted to load the boundary changes; shows "NOT AVAILABLE"/disconnected when
  live data is absent. Risk and safety controls unchanged.

## 6. Authentication prerequisites (owner only)

1. The stored Kite session is expired. The owner must re-authenticate interactively, in their own terminal:
   `.venv\Scripts\python.exe -m src.integrations.kite` (opens the browser login; local callback, 180 s).
2. Confirm: `.venv\Scripts\python.exe -m src.integrations.kite --verify-only` → "session is valid".
3. The agent must not perform either step. Sessions expire daily (~06:00 IST); repeat each trading day.

## 7. Restart plan (run only after approval; one PowerShell window per long-running step)

Dependency order: **Kite auth → supervisor+collector (8766) → engine (8765) → UI.** The engine and UI
tolerate a missing collector (they show unavailable), so 2 is not a hard prerequisite for 3–4, but this order
gives a clean first read. Today is an NSE holiday; `/bars` will be empty until the next session
(Mon 28 Dec 09:15 IST).

### 7.1 Collector and supervisor (window A, foreground)
```powershell
cd C:\Users\jovin\Projects\ai_trading_desk
.\scripts\start_nifty_collector_supervisor.ps1
```
Expect: lock `logs\nifty_collector_supervisor.lock` (supervisor PID), child
`python -m src.operations.collector_launcher --reconcile ...` (new PID), loopback endpoint
`http://127.0.0.1:8766`. Stop later with `.\scripts\stop_nifty_collector_supervisor.ps1`.

### 7.2 Engine restart (window B)
```powershell
cd C:\Users\jovin\Projects\ai_trading_desk
.\scripts\stop_nifty_paper_engine.ps1          # POST /api/shutdown to the URL in logs\nifty_paper_engine_endpoint.json
Start-Sleep -Seconds 5
Get-Process -Id 3092,21832 -ErrorAction SilentlyContinue   # expect nothing
Start-Process -FilePath .venv\Scripts\python.exe -WorkingDirectory (Get-Location) -WindowStyle Hidden -ArgumentList @(
  "-m","src.desk_ops.paper_engine_service","--paths-file","config/operator/launch_paths.json",
  "--project-root",(Get-Location).Path,"--bind","127.0.0.1","--port","8765")
```
(Do not pass `--confirm-live-market-data-paper`.) Expect a new PID recorded in
`logs\nifty_paper_engine_endpoint.json`, URL `http://127.0.0.1:8765`.

### 7.3 Desktop UI restart
Close the QORVEX window normally (PIDs 28992/29660 should exit). Then:
```powershell
.\scripts\launch_nifty_desktop.ps1
```
It detects the healthy engine (does not start a second one) and launches `pythonw -m src.qorvex_ui`.

### 7.4 Post-restart verification (read-only)
```powershell
Invoke-RestMethod http://127.0.0.1:8766/health                  # status ok, source TRANSIENT_KITE_MEMORY, no prices
Invoke-RestMethod "http://127.0.0.1:8766/bars?symbol=NIFTY&timeframe=1m&limit=5"
$ep = Get-Content logs\nifty_paper_engine_endpoint.json -Raw | ConvertFrom-Json
Invoke-RestMethod "$($ep.url)/api/health"                       # status OK, pid = $ep.pid
Invoke-RestMethod "$($ep.url)/api/bars?timeframe=1m&limit=5"     # source TRANSIENT_KITE_MEMORY (or unavailable off-session)
Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Select ProcessId,ParentProcessId,CommandLine
Get-Content logs\nifty_collector_status.jsonl -Tail 3            # new lines must not contain latest_price
.venv\Scripts\python.exe -c "from src.execution.gates import broker_cancel_all_enabled as c; from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED as a; print(a, c())"
```
Also confirm: no new rows/bytes in `data/live_intelligence/live_intelligence.sqlite`, no new
`nifty_ops` writes, risk hash unchanged.

## 8. Remaining blockers / notes

1. Owner restart approval (this milestone stops here).
2. Kite re-authentication by the owner.
3. `--confirm-live-market-data-paper` flag on the engine is inert; leave unset.
4. Disposition of previously stored Kite data (M3 disposition report) still pending owner decision.
5. Port 8766 is loopback-only but readable by any local process (no auth token).
6. `recorded_quotes` provenance review outstanding.

**Next recommended milestone:** M4B — owner-approved restart and post-restart verification at the next
NSE session, then PAPER session validation on live transient data.
