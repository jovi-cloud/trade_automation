# M2 live data health and PAPER admission safety: activation and rollback runbook

Status: implemented and tested offline. Not activated. No service has been restarted.

## What changed

PAPER entries are admitted only when the live feed is explicitly HEALTHY, using one shared contract
(`src/monitoring/feed_admission.py`) in the supervisor's paper feed gate, the engine's live PAPER
runtime and the desktop dashboard.

| State | Admits | Meaning |
|---|---|---|
| HEALTHY | yes, after recovery confirmation | M2 overall HEALTHY/SPECIAL_SESSION, reconciliation HEALTHY and caught up, collector alive, evidence fresh |
| RECONCILING | no | reconciliation in progress (pending/in-flight windows) or not caught up |
| DEGRADED | no | stale feed, persistence, data quality, failed/overdue/disabled reconciliation, auth expired, DB down |
| DISCONNECTED | no | websocket disconnected/connecting, collector process not running or exited |
| UNKNOWN | no | evidence missing, malformed, stale, undated; liveness unknown; calendar unverified |
| MARKET_CLOSED | no | no NSE session in progress |

Recovery: after engine start and after any non-HEALTHY observation, two distinct fresh HEALTHY collector
status records are required before entries resume (`DEFAULT_RECOVERY_OBSERVATIONS = 2`). Re-reading
the same record never counts. Open positions keep PAPER mark and exit management throughout; nothing
is liquidated, simulated or sent to a broker.

Root causes fixed:

1. `live_paper_app._compose()` and `live_paper_operator.run_operator()` bound reconciliation to a fixed
   `build_reconciliation_from_status(caught_up=True, session_expired=False)` stub. Reconciliation is now
   read from the collector's own status records (`CollectorRecordReconciliation`); nothing is assumed.
2. `DeskRuntime._health_gates` admitted reconciliation DEGRADED. It now requires HEALTHY, and adds the
   M2 feed gate when configured.
3. The harness preflight let DEGRADED reconciliation start with admissions ready. DEGRADED now starts
   in MONITOR_ONLY (soft check `reconciliation_complete`); CRITICAL/UNKNOWN still refuse.
4. MONITOR_ONLY was sticky in the live runtime. With the feed gate configured, every pass re-checks all
   gates, so verified recovery resumes entries and any failure keeps them blocked with an explicit reason.
5. The supervisor gate passed RECONCILING when the reconciler reported `caught_up=True`. It now applies
   the shared contract last.
6. The desktop showed `FEED: HEALTHY` (grey/green) while reconciliation was RECONCILING. It now shows
   RECONCILING in amber, plus `PAPER Admission` and `Feed Health (M2)` rows in System & Monitoring.

The live engine composition also now passes collector process liveness from the supervisor lock
(`CollectorLivenessProbe`, read-only) instead of leaving it unknown.

## Thresholds (existing; unchanged)

- Engine evidence bound: owner `max_collector_evidence_age_seconds` in `config/operator/desk_config.json`.
- Supervisor/desktop status-file bound: `COLLECTOR_STATUS_MAX_AGE_SECONDS = 90`.
- M2 tick staleness 15 s, candle grace 20 s, reconciling overdue after 5 min (`OperationalHealthThresholds`,
  `FeedHealthConfig.max_reconciling_duration`).
- Recovery observations: 2 (new, conservative; owner may change in code review).

## Process impact

| Process | Affected modules | Picks up change on |
|---|---|---|
| Collector (`collector_cli`) | none (import closure verified untouched) | n/a |
| Supervisor (`supervisor_cli`) | `monitoring/paper_feed_gate.py`, new `monitoring/feed_admission.py` (only if the L10 paper runner is used) | restart |
| Engine (`paper_engine_service`) | `desk_ops/runtime.py`, `health.py`, `live_paper_*`, new `desk_ops/feed_health_gate.py` | restart |
| UI (`qorvex_ui`) | `desktop_app/boundary.py`, `remote_boundary.py`, `models.py`, `qorvex_ui/screens.py`, `widgets.py`, `main_window.py` | restart |

## Activation (operator approval required for each step)

1. Pre-checks (read-only):
   - `git status --short` shows the M2 files listed in the milestone report and no unexpected changes.
   - Risk config SHA-256 is `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`.
   - `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`.
   - No PAPER session running (engine `/api/snapshot` `app_state` is IDLE or STOPPED).
2. Run the isolated suites:
   `scripts\run_isolated_tests.py tests.test_m2_admission_safety tests.test_health_defect_correction tests.test_desk_health`
   with `QT_QPA_PLATFORM=offscreen`.
3. Restart the engine service (approval required). Do not start a PAPER session.
4. Restart the UI (approval required). Confirm System & Monitoring → Market Data shows `PAPER Admission`
   and `Feed Health (M2)`; during reconciliation the feed pill reads RECONCILING (amber).
5. Supervisor: restart only if the L10 paper runner will be used (approval required). Do not restart the
   collector; it is unaffected.
6. Runtime verification during market hours, before any PAPER session:
   - `/api/snapshot` → `feed_health.state`, `paper_admission` present after START (no session yet: the
     desktop shows its own read-only contract).
   - While the collector reconciles, admission reads BLOCKED with `RECONCILIATION_IN_PROGRESS`.
7. PAPER session START remains a separate owner approval. Expect START to enter MONITOR_ONLY and resume
   entries only after two fresh HEALTHY collector records.

## Known boundary (pre-existing, not changed)

The harness preflight's `collector_health` check is HARD and requires collector evidence observed after the
engine began watching. A START issued immediately after composition sees the existing status record as
UNDATED and is refused. Operators should retry START once the collector has written a new status record
(about one status interval). Changing this to a soft check or adding a warm-up wait is a design decision
for the owner.

## Rollback

All changes are source-only; no migration, database write or configuration change was made.

1. Stop any PAPER session (STOP keeps positions; no broker orders exist).
2. Restore the previous versions of the modified files from version control (owner-performed; this
   milestone did not stage or commit anything) and delete the new files:
   `src/monitoring/feed_admission.py`, `src/desk_ops/feed_health_gate.py`,
   `tests/test_m2_admission_safety.py`, this runbook.
3. Restart the engine and UI (and supervisor if it was restarted for activation).

Rolling back re-opens the fixed-healthy reconciliation stub; do not run PAPER sessions on the rolled-back code.
