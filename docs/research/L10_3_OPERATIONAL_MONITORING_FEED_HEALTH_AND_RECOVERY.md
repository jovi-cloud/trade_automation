# L10.3: Operational Monitoring, Feed Health & Automatic Recovery

**Programme:** L10 — Operational AI Trading Desk Readiness  
**Stage:** L10.3 — Operational Monitoring, Feed Health & Automatic Recovery  
**Project Path:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Date:** 2026-12-10  
**Frozen Baselines Preserved:** L4 (`bf89b0b`), L5 (`d679a4b`), L6 (`4502356`), L7 (`17e3802`)

---

## 1. Existing Architecture Audit

Read-only inspection of the existing infrastructure confirmed:
- **`src/integrations/kite/feed_health.py`** (`OperationalFeedHealthMonitor`, `FeedHealthConfig`, `UnifiedFeedHealthReport`): Already implements an 11-state read-only health classifier (`HEALTHY`, `MARKET_CLOSED`, `MARKET_HOLIDAY`, `SPECIAL_SESSION`, `FEED_CONNECTING`, `FEED_DISCONNECTED`, `FEED_STALE`, `PERSISTENCE_DEGRADED`, `RECONCILIATION_DEGRADED`, `DATA_QUALITY_DEGRADED`, `UNKNOWN`) using `NseMarketCalendar` and `Asia/Kolkata` timestamps, with zero Kite API calls or DB I/O.
- **`src/integrations/kite/collector_cli.py`**: Runs `NiftyLiveCollector`, `LiveCandlePersistenceWorker`, `NiftyHistoricalReconciler`, and `SessionRenewalWatcher`, writing periodic/final JSONL status records via `--status-log-path`. When `collector.noreconnect_triggered` or `_stop_event` triggers, `collector_cli.py` exits cleanly (`return 0`).
- **`src/desk_control/process.py`** (`WindowsProcessInspector`): Already provides Windows process identity (`host`, `pid`, `started_at` via `GetProcessTimes`) to defeat PID reuse.
- **Twisted Reactor Limitation:** Once Twisted's WebSocket reactor stops or `noreconnect_triggered` fires (e.g., on token expiry), `collector_cli.py` cannot restart the WebSocket reactor in-process; only historical reconciliation resumes via `SessionRenewalWatcher`.

---

## 2. Selected Recovery Architecture and Rationale

**Selected Architecture:** Out-of-process supervision (`CollectorRecoverySupervisor` + `SubprocessCollectorRunner` + Windows PowerShell scripts) rather than attempting an unsafe in-process Twisted reactor restart.

**Rationale:**
1. Preserves frozen L4–L7 `collector_cli.py` and `live_feed.py` untouched.
2. Clean process boundary guarantees Twisted reactor, WebSocket, persistence queue, and reconciler all initialize cleanly on restart.
3. `SingleInstanceCollectorLock` (backed by `WindowsProcessInspector`) prevents duplicate collectors and duplicate subscriptions.
4. Supports parking during `RECOVERY_WAITING_FOR_AUTH` and `RECOVERY_WAITING_FOR_DB` without spin-restarting, then cleanly restarting once the dependency is restored.

---

## 3. Feed-Health State Model

`OperationalFeedMonitor` (`src/monitoring/health.py`) wraps `OperationalFeedHealthMonitor` (`feed_health.py`), DB probe (`SELECT 1`), Kite auth probe (`verify_stored_session`), and collector process liveness into `SubsystemHealthSnapshot`:
- `is_market_open`, `session_type` (`Asia/Kolkata` via `NseMarketCalendar`)
- `collector_alive`, `websocket_connected`, `last_tick_at`, `tick_age_seconds`
- `auth_valid`, `db_available`, `reconciliation_caught_up`, `reconciliation_session_expired`
- `feed_overall_state`, `is_operational_healthy`, `reasons`
- **Off-hours & Holidays:** Absence of ticks outside market hours (`MARKET_CLOSED`, `MARKET_HOLIDAY`) is **never** treated as a feed failure (`is_operational_healthy = db_available and auth_valid`).

---

## 4. Freshness Thresholds

Configured in `OperationalHealthThresholds` (`src/monitoring/health.py`):

| Threshold | Default | Purpose |
|---|---|---|
| `tick_stale_after_seconds` | `15` | Flags `FEED_STALE` during active NSE session when no tick arrives within 15s |
| `candle_completion_grace_seconds` | `5` | Grace period past 1m / 5m bar boundary before flagging candle staleness |
| `heartbeat_stale_after_seconds` | `60` | Collector status heartbeat staleness reference |
| `max_rejected_ticks` | `0` | Any rejected tick degrades data quality |
| `max_dropped_ticks` | `0` | Any queue-dropped tick degrades data quality |

---

## 5. Recovery State Machine

`CollectorRecoverySupervisor` (`src/monitoring/recovery.py`) implements:
- States: `RECOVERY_IDLE`, `RECOVERY_MONITORING`, `RECOVERY_BACKOFF_WAIT`, `RECOVERY_RESTARTING`, `RECOVERY_WAITING_FOR_AUTH`, `RECOVERY_WAITING_FOR_DB`, `RECOVERY_SUCCEEDED`, `RECOVERY_FAILED`.
- **Bounded Exponential Backoff (`RecoveryPolicy`):**
  - Default `max_restart_attempts = 5`, `base_backoff_seconds = 5.0`, `backoff_multiplier = 2.0`, `max_backoff_seconds = 120.0` (`5s → 10s → 20s → 40s → 80s`).
  - Exhausting `max_restart_attempts` transitions to `RECOVERY_FAILED` (`escalated=True`), emits `RECOVERY_FAILED` alert, and halts restarts (no infinite rapid restart loops).
  - Healthy recovery transitions `RECOVERY_SUCCEEDED → RECOVERY_MONITORING`, resets `attempt_count` and `consecutive_failures`, and emits `COLLECTOR_RECOVERY_SUCCEEDED`.
- **Auth / DB Parking:** Auth expiry parks in `RECOVERY_WAITING_FOR_AUTH` without spin-restarting; DB outage parks in `RECOVERY_WAITING_FOR_DB`. When restored, supervisor restarts collector cleanly so both WebSocket and historical reconciliation resume.

---

## 6. Windows Process Supervision Design

Added Windows 11 supervision entrypoints:
- **`src/monitoring/supervisor_cli.py`**: Long-running supervisor CLI (`--lock-path`, `--status-log-path`, `--alert-log-path`, `--max-restarts`, `--stale-seconds`, `--poll-seconds`).
- **`scripts/start_nifty_collector_supervisor.ps1`**: Checks single-instance lock PID, verifies Kite session via `--verify-only` (never bypasses interactive login or stores credentials), and launches `supervisor_cli`.
- **`scripts/stop_nifty_collector_supervisor.ps1`**: Reads lock PID and sends clean termination, removing stale lock if already exited.

---

## 7. Alert Interface and Event Catalogue

Implemented in `src/monitoring/alerts.py`:
- **Sinks:** `StructuredLogAlertSink` (Python `logging` JSON), `JsonlAlertSink` (redacted local JSONL file), and `NullExternalAlertAdapter` (explicitly returns `delivered=False, reason="NO_EXTERNAL_PROVIDER_CONFIGURED"` rather than faking external delivery).
- **Event Catalogue:** `FEED_DISCONNECTED`, `FEED_STALE`, `SESSION_EXPIRED`, `COLLECTOR_RESTART_INITIATED`, `COLLECTOR_RECOVERY_SUCCEEDED`, `RECOVERY_FAILED`, `DATABASE_UNAVAILABLE`, `DATABASE_RECOVERED`, `DATA_RECONCILIATION_INCOMPLETE`, `MARKET_SESSION_OPENED`, `MARKET_SESSION_CLOSED`.

---

## 8. Risk-Guard Integration

`RiskMonitoringGate` (`src/monitoring/risk_gate.py`) wraps `PersistentOperationalRiskGuard` (L10.2) and denies new paper-trade entry authorization fail-closed when monitoring reports:
- Unhealthy feed (`MONITORING_FEED_UNHEALTHY`)
- Stale market data (`MONITORING_DATA_STALE`)
- Invalid/expired auth (`MONITORING_AUTH_INVALID`)
- Database unavailable (`MONITORING_DB_UNAVAILABLE`)
- Incomplete reconciliation (`MONITORING_RECONCILIATION_INCOMPLETE`)

Existing `daily_risk_state` and open-position records in PostgreSQL are never reset or modified during monitoring outages.

---

## 9. Test Coverage and Results

Executed command (`BypassSandbox: true`):
`.\.venv\Scripts\python.exe -m unittest tests.test_operational_monitoring_and_recovery tests.test_trade_journal tests.test_operational_risk_guard tests.test_feed_health_monitoring tests.test_restart_and_recovery tests.test_backtest_engine -v`

- **Result:** **61/61 passed** (`12.188s`), zero failures, zero errors, zero skipped:
  - `tests.test_operational_monitoring_and_recovery`: **6/6 passed** (fresh tick, stale tick, off-hours `MARKET_CLOSED`, holiday `MARKET_HOLIDAY`, session boundary alerts, JSONL secret redaction + `NullExternalAlertAdapter`, duplicate collector lock + stale lock reclamation, disconnect/crash exponential backoff + retry limit escalation + recovery success, session expiry + DB outage parking & restoration recovery, and `RiskMonitoringGate` blocking entries while preserving persisted risk state).
  - `tests.test_trade_journal`: **4/4 passed**
  - `tests.test_operational_risk_guard`: **7/7 passed**
  - `tests.test_feed_health_monitoring`: **20/20 passed**
  - `tests.test_restart_and_recovery`: **16/16 passed**
  - `tests.test_backtest_engine`: **8/8 passed**
- **Frozen Isolation (`git diff --stat 17e3802 -- ...`):** Zero modifications to frozen L4–L7 source or test files.

---

## 10. Operational Commands and Startup / Shutdown Procedure

1. **Authenticate Kite interactively (if session expired):**
   `.\.venv\Scripts\python.exe -m src.integrations.kite --login`
2. **Verify Kite session:**
   `.\.venv\Scripts\python.exe -m src.integrations.kite --verify-only`
3. **Start supervised NIFTY collector (Windows 11):**
   `powershell -ExecutionPolicy Bypass -File .\scripts\start_nifty_collector_supervisor.ps1`
4. **Stop supervised NIFTY collector cleanly:**
   `powershell -ExecutionPolicy Bypass -File .\scripts\stop_nifty_collector_supervisor.ps1`

---

## 11. Known Limitations

1. **Interactive Kite Login Required on Token Expiry:** Zerodha Kite daily session expiry requires manual interactive login; the supervisor safely parks in `RECOVERY_WAITING_FOR_AUTH` until the user re-authenticates and then restarts the collector automatically.
2. **No External Notification Provider Configured:** `NullExternalAlertAdapter` reports `NO_EXTERNAL_PROVIDER_CONFIGURED`; alerts are delivered via structured logging and local JSONL until an external sink (e.g., Telegram/email/webhook) is configured.

---

## 12. Recommended L10.4 Scope

**Stage L10.4: Paper-Trading Execution Engine & Daily Performance Reporter**
1. Build `src/paper_trading/` wired to `RiskMonitoringGate`, `PersistentOperationalRiskGuard`, and `PostgresTradeJournalRepository`.
2. Support paper trade entry/exit against verified `market_bars` with explicit `TradeCosts` and stop/target/EOD square-off lifecycle.
3. Implement daily and multi-day historical journal performance reporting from PostgreSQL `trades`.
