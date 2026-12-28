# QORVEX M4.1 — Operational Reliability: Implementation and Acceptance Report

Status: **IMPLEMENTED AND TESTED; NOT ACTIVATED.** The running supervisor, collector, engine and
UI were not restarted. The changes take effect only after an owner-approved restart of the
supervisor (supervisor-side items) and the desktop UI (badge items).

## 1. Evidence gathered before the change (read-only)

| Finding | Evidence |
|---|---|
| No collector process is running; only the supervisor (PIDs 28120/30912) | `Win32_Process` command lines; collector status log last written 22-12-2026 12:00 (107 MB file) |
| UI shows `COL: RUNNING` whenever the supervisor lock is held | `src/desktop_app/boundary.py` `_summarize_supervisor`: `if lock_active: collector_state = "RUNNING"` |
| Supervisor re-verifies the Kite session every 5 s, uncached, and treats network errors as expiry | `supervisor_cli._auth_probe` caught every exception as `False` |
| Repeated alerts every poll | 23-12-2026 alert log: **3,004 `SESSION_EXPIRED`** and **1,341 `FEED_DISCONNECTED`** records; `OperationalFeedMonitor._emit_transition_alerts` emits condition alerts on every poll |
| Dashboard re-read the whole alert log on every refresh | `_read_all_alerts` used `read_text()` on a 2.5 MB, growing file |
| Windows collector stop was a hard kill | `SubprocessCollectorRunner.stop` → `Popen.terminate()` = `TerminateProcess`; the collector's SIGINT/SIGTERM handler (flush candles, `final_status`) never ran |
| No orphan protection | A supervisor crash left the collector running with no owner |
| Lock acquisition was check-then-write (race) | `SingleInstanceCollectorLock.acquire` |
| No sleep/resume handling | No clock-jump logic in supervisor or recovery |
| DB badge showed collector persistence from a day-old status record | `pill_db` ← `persistence_health_state` |

## 2. Collector dependency review

- The collector import closure (`src.integrations.kite.collector_cli`) was computed statically with
  an AST walk that includes function-level imports. It has 98 first-party modules, including
  `src.monitoring` (package), `recovery`, `health`, `alerts`, `lock` and `db_target`.
- The supervisor closure adds only `supervisor_cli` and `supervisor_readiness`.
- **No module in the collector closure was modified.** This was verified with
  `git status --porcelain` over all 98 files.
- All new code lives in a new package, `src/operations/`. A test proves it is outside the
  collector closure, and its `__init__` is import-free.
- Supervisor-side features are attached by **subclassing** `CollectorRecoverySupervisor`,
  `SubprocessCollectorRunner` and `SingleInstanceCollectorLock`, and are wired only in
  `supervisor_cli.py` (supervisor-only).
- The collector itself runs unchanged. It is launched through
  `python -m src.operations.collector_launcher`, which imports and calls `collector_cli.main()`.

**Processes that load the affected modules:**

| Module | Loaded by |
|---|---|
| `supervisor_cli.py` | the supervisor process |
| `src/desktop_app/boundary.py`, `models.py` | the desktop UI process |
| `main_window.py` | the desktop UI process |
| `src/operations/collector_launcher.py` | the collector process, after the next supervisor restart (the collector code itself is unchanged) |

## 3. Deliverables

| Requirement | Implementation | Status |
|---|---|---|
| Truthful, independent status indicators | `src/operations/component_status.py` and `boundary.read_dashboard` (details below) | TESTED |
| Incorrect `COL: RUNNING` from the supervisor lock | Removed; the lock now proves only that the supervisor is alive | TESTED |
| Supervisor health | Supervisor state file `logs/nifty_collector_supervisor_state.json` (`src/operations/supervisor_state.py`, atomic temp + `os.replace`); fallback inference from the alert tail (`WAITING_FOR_AUTH` / `WAITING_FOR_DB` / `RECOVERY_FAILED`) | TESTED |
| Database health | Badge comes from the supervisor readiness verdict (state file); otherwise fresh collector persistence; otherwise `UNKNOWN`. Never a stale record | TESTED |
| Broker auth state | M4.0 panel (independent row) plus supervisor `auth_state`/`auth_detail` in the state file | TESTED |
| Market-data connectivity | `DISCONNECTED` unless the collector is `RUNNING` on fresh evidence | TESTED |
| Repeated uncached auth checks | `CachedAuthProbe`: VALID cached 300 s (capped at the next 06:00 IST expiry), INVALID cached 60 s, 10 s timeout, network errors = UNKNOWN with 15-min last-good grace; first-ever probe fails closed | TESTED |
| Collector recovery after auth renewal | Existing restart-on-renewal kept; a network blip no longer parks the supervisor in `WAITING_FOR_AUTH`, so there is no spurious forced restart | TESTED |
| Repeated supervisor alerts | `DedupAlertManager`: condition alerts are delivered once per episode plus a reminder every 15 min carrying the suppressed count; an episode ends after a gap or a matching recovery event; event alerts are never suppressed | TESTED |
| Windows sleep/resume | `ClockJumpDetector` (poll gap > interval + 30 s, or wall/monotonic skew > 30 s) → invalidates auth cache, resets confirmation, grants a 60 s reconnect grace (feed staleness only; auth/DB failures still act), resets first-candle grace | TESTED |
| Graceful Windows shutdown | Collector launched in its own process group via `collector_launcher` (SIGBREAK → collector's SIGINT handler). Stop sequence: `CTRL_BREAK_EVENT` → 20 s → `terminate` → `kill` | TESTED with a real child process |
| Orphan prevention | `KillOnCloseJob`: Windows Job Object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` | TESTED with a real child process |
| Candle-loss protection on shutdown | Graceful stop lets `collector_cli`'s existing `finally` flush candles and write `final_status`; the hard-kill fallback is bounded and reconciliation (`--reconcile`) backfills on restart | TESTED (signal path); flush path is existing collector code |
| Atomic lock | `AtomicSingleInstanceLock`: exclusive-create claim file (stale-claim reclaim after 30 s) plus atomic lock write | TESTED |
| Efficient log reading | `read_tail_records` (bounded window) for the dashboard alert log; `JsonlFollower` (incremental offset, truncation-safe) available | TESTED |

## 4. Files changed

**New files:**
- `src/operations/__init__.py`
- `src/operations/auth_probe.py`
- `src/operations/alert_dedup.py`
- `src/operations/clock.py`
- `src/operations/log_tail.py`
- `src/operations/component_status.py`
- `src/operations/supervisor_state.py`
- `src/operations/collector_launcher.py`
- `src/operations/process_control.py`
- `src/operations/supervisor_runtime.py`
- `tests/test_m4_1_operational_reliability.py` (34 tests)

**Modified files:**
- `src/monitoring/supervisor_cli.py` (supervisor-only): wires the M4.1 components and adds options `--state-path`, `--auth-valid-cache-seconds`, `--auth-invalid-cache-seconds`, `--alert-reminder-seconds` and `--collector-stop-timeout-seconds`.
- `src/desktop_app/boundary.py`: evidence-based supervisor, collector and database status; bounded alert tail; `market_data_connection` / telemetry gated on a running collector; `supervisor_state_path`.
- `src/desktop_app/models.py`: new defaulted `DashboardSnapshot` fields `database_state`, `database_detail`, `collector_detail` and `supervisor_detail`.
- `src/qorvex_ui/main_window.py`: the DB badge uses `database_state`; evidence tooltips on the COL, DB and SUP badges.
- Test adjustments for the renamed runner and the new freshness rule:
  - `tests/test_p03_supervisor_readiness.py` and `tests/test_m16_5_nifty_ops_integration.py`: patch target renamed to `GracefulSubprocessCollectorRunner`.
  - `tests/test_dashboard_chart_and_feed_status.py`: the fixture's status-log write time is aligned with its fake clock, because `RUNNING` now requires fresh evidence. Its assertions are unchanged.
- `tests/test_p5_1_safety_assurance.py`: emergency-stop spawn timeout; see §6.

The M2 feed-admission contract (`_assess_feed_contract`) intentionally still uses supervisor-lock
liveness plus status-log freshness, so it stays identical to the engine's admission gate. A dead
collector is already refused there by the freshness bound.

## 5. Tests

| Suite | Result |
|---|---|
| `tests.test_m4_1_operational_reliability` (34) | **OK**, 0 skipped. Includes a real `CTRL_BREAK` graceful stop, an unresponsive child terminated within bounds, and a real Job Object reaping its child |
| Related regression: 34 modules (desktop, monitoring, supervisor, paper, p5_1), 547 tests | 5 failures, 3 errors, 23 skipped. **7 of the 8 are in the M4.0 baseline.** The 8th (`test_m16_5…refuses_missing_dsn`) was the renamed patch target; fixed, rerun 43/43 OK |
| Protected-path guard | One `postgres connect` block, also present in the M4.0 baseline (`test_operational_monitoring_and_recovery` setUpClass) |

## 6. Emergency-stop multi-process test (Phase 0 investigation)

`test_p5_1…test_03_emergency_stop_shared_across_processes_and_concurrent_activation` failed once
in the M4.0 full run with `AssertionError: None != 0`: the spawned child had not exited within
`join(10)`.

- **Not a race in the emergency-stop logic.** `EmergencyStopController` opens and closes a
  connection per operation, and the parent holds no SQLite lock while the child reads.
- **Not test isolation.** The isolated runner runs modules sequentially in one process, and the
  spawn child reads only its temp database.
- **Root cause: a fixed 10 s budget that includes interpreter start-up plus re-importing the test
  module.**
  - Idle measurement: each spawn took 2.55–3.71 s (5 runs). The import alone took 2.4 s, of which
    `kiteconnect` was 1.07 s.
  - Under synthetic CPU saturation (16 busy-loop processes on 8 cores): **39.74 s**, and the child
    still returned the correct `BLOCKED` with exit code 0.
- **Fix (test only):** spawn join and ready-queue timeouts raised to 120 s
  (`_SPAWN_JOIN_TIMEOUT_S`). No assertion or production code changed.

## 7. Safety verification (end of M4.1)

- Risk hash `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged).
- `REAL_EXECUTION_AVAILABLE=False`, `order_mutation_enabled()=False`, `LIVE_BROKER_AUTH_ENABLED=False`.
- PIDs unchanged:
  - engine 24140/29916;
  - supervisor 28120/30912;
  - UI 5820/22580.
- `.kite` tmp count is 8. The collector closure is unmodified.

## 8. Activation requirements and remaining items

1. **Owner-approved supervisor restart** to activate:
   - cached auth;
   - alert deduplication;
   - graceful stop and the Job Object;
   - the state file;
   - sleep/resume handling;
   - the atomic lock.

   The running supervisor is still issuing an uncached session check and a `SESSION_EXPIRED`
   alert every 5 s until it is restarted.
2. **Owner-approved UI restart** to activate the truthful COL, SUP and DB badges.
3. Not done, because each requires collector-closure edits (separate scope review + restart approval):
   - status-log rotation inside the collector;
   - collector-side clock-jump handling;
   - incremental offset in `recovery.fresh_status_summary`;
   - replacing the full-history `RECOVERY_FAILED` scan.

   The UI side is now bounded.
4. Not done (optional M4.1 item 6): removing the UI-side `record_history=True` intelligence
   fallback writes. This is a separate engine-sole-writer change.
5. The Job Object's kill-on-close is a hard kill. If the *supervisor* crashes, in-progress candles
   are recovered by reconciliation on the next start rather than flushed.
