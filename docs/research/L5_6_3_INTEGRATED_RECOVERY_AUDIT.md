# Stage L5.6.3: Integrated Recovery Lifecycle Audit

**Date:** 2026-12-08  
**Scope:** Read-only end-to-end audit of L5.6 Restart and Recovery Reliability (`L5.6`, `L5.6.1`, `L5.6.2`)  
**Baseline:** `bf89b0b` | Full regression: 429/429 passed

---

## 1. Executive Verdict

**VERDICT: PASS WITH LIMITATIONS**

All L5.6.1 runtime integration gaps have been resolved in L5.6.2, and all 429 tests pass. Two explicit operational limitations remain by design (neither is a hidden defect):
1. `config/nse_calendar.json` is currently an empty template (`verified_date_ranges: []`, `entries: []`), so calendar-backed recovery treats all dates as `UNKNOWN`/`UNVERIFIED` and generates zero recovery windows until populated with verified NSE session data.
2. In-process Kite session renewal (`SessionRenewalWatcher` -> `notify_session_renewed()`) resumes **historical reconciliation** automatically, whereas **live WebSocket (`KiteTicker`)** still requires a collector process restart to authenticate with a renewed token due to Twisted's single-use reactor lifecycle.

**Readiness for Formal Sign-Off:** **YES** — L5.6 is ready for formal sign-off with the two documented operational limitations above.

---

## 2. Calendar Lifecycle Findings

Trace: `collector_cli.main()` -> `load_runtime_calendar()` -> `NseMarketCalendar` -> `NiftyHistoricalReconciler`

- **Configured path used**: `collector_cli.main()` (`src/integrations/kite/collector_cli.py`) defines `--calendar-path` (defaulting to `DEFAULT_CALENDAR_PATH = config/nse_calendar.json`) and calls `load_runtime_calendar(args.calendar_path)`.
- **Exact instance injected**: `NiftyHistoricalReconciler(..., calendar=calendar)` receives the loaded `NseMarketCalendar` instance (`test_01_and_02_runtime_loads_calendar_and_passes_to_reconciler`).
- **Fail-fast on invalid/missing calendar**: `load_runtime_calendar()` calls `NseMarketCalendar.from_json_file(Path(calendar_path))` (`src/market_data/calendar.py`), and `collector_cli.main()` catches `(KiteAuthError, MarketDataError, OSError, ValueError)` and returns exit code `1` (`test_07_malformed_or_missing_calendar_fails_safely`). There is no silent fallback to `calendar=None`.
- **Unknown dates & verified holidays**: `NiftyHistoricalReconciler._expected_bar_times_for_range()` (`src/integrations/kite/reconciler.py`) skips any date where `not session.is_verified` or `not session.is_trading_day` (`test_03_and_04`, `test_05_and_06`, `test_14`, `test_15`).
- **Special/Muhurat sessions**: Uses `session.expected_bar_times(timeframe)` with the calendar's configured `open_time` and `close_time` (`test_05_and_06`).
- **Diagnostics**: `ReconciliationStatus` exposes `calendar_configured`, `calendar_source`, and `calendar_verified_ranges`; `collector_cli.main()` appends `calendar_configured`, `calendar_path`, `calendar_session_type`, and `calendar_verification_status` to `status` and `final_status`.

---

## 3. Session Renewal Lifecycle Findings

Trace: `KiteAuthService` -> `.kite/session.json` (`LocalTokenStore`) -> `SessionRenewalWatcher` -> `NiftyHistoricalReconciler`

- **Safe parking on expiry**: When `KiteSessionExpiredError` is raised in `process_next_window()` (`src/integrations/kite/reconciler.py`), the active window is moved to `_failed_windows`, `session_expired=True` and `reconcile_healthy=False` are set, and `_run_loop()` parks on `self._condition.wait(...)` without polling (`test_09_and_10`, `test_session_expiry_parks_worker_without_busy_spin_and_wakes_on_stop`).
- **Secret-safe fingerprint detection**: `SessionRenewalWatcher` (`src/integrations/kite/collector_cli.py`) computes a SHA-256 digest (`_token_fingerprint()`) of `session.access_token` in memory, never storing or logging raw tokens.
- **Failed auth never resumes**: `SessionRenewalWatcher.poll_once()` checks `self._auth_service.verify_stored_session()` once per new token fingerprint; if verification raises, `session_expired` stays `True` and `notify_session_renewed()` is not called (`test_08_to_15`).
- **Single wake & duplicate-safe requeue**: On successful verification, `notify_session_renewed(trigger_scan=True)` clears `session_expired`, moves `_failed_windows` back to `_pending_windows` with `attempts=0` using `_known_window_keys_locked()` and `_is_covered_by_existing_locked()`, and calls `_condition.notify_all()`. Duplicate calls when not expired/no failed windows return `False` (`test_08_to_15`).

---

## 4. Historical Provider Token-Refresh Evidence

- `KiteMarketDataProvider._authenticated_client()` (`src/integrations/kite/historical.py`) does **not** cache `KiteConnect` or `access_token` across calls.
- On every historical request, it calls `self.token_store.load()` (`LocalTokenStore.load()` in `src/integrations/kite/storage.py`), constructs a fresh `KiteConnect` via `self._kite_factory(self.config.api_key)`, and calls `kite.set_access_token(session.access_token)`.
- Verified by `test_08_to_15_session_renewal_lifecycle_and_provider_token_reload`, which observed `used_tokens == [expired_token, renewed_token]` with zero calls using `expired_token` after renewal.

---

## 5. WebSocket Restart Requirements

- `NiftyLiveCollector.start()` (`src/integrations/kite/live_feed.py`) loads `access_token` once at startup and passes it to `self._ticker_factory(self.config.api_key, access_token)`.
- Because Twisted's reactor is single-use per process (`start()` raises `KiteAuthError("Collector cannot be restarted after shutdown in the same process")` if `_stopped` is `True`), an expired `KiteTicker` WebSocket connection is **not** hot-reconnected in-process with a renewed token.
- `NiftyLiveCollector.stop()` sequentially closes `ticker`, stops the reactor via `_invoke_ticker_action()`, joins `websocket_thread` and `nifty-live-worker`, flushes `persistence_worker.stop()`, and stops `reconciler.stop()`, reporting `alive_threads_after_shutdown` and `shutdown_clean`.
- Operational workflow: renewing `.kite/session.json` resumes historical gap recovery in-process; restoring live WebSocket tick streaming after session expiry requires restarting the collector process.

---

## 6. Recovery Worker & Shutdown Findings

- **Duplicate prevention**: `NiftyHistoricalReconciler.submit_window()` checks `_known_window_keys_locked()` and `_is_covered_by_existing_locked()`; PostgreSQL `PRIMARY KEY (symbol, timeframe, bar_time)` + `_UPSERT_BAR` prevent duplicate DB rows.
- **Retry & failed windows**: Transient errors increment `attempts` up to `max_retries` into `_retry_windows` with exponential backoff; exhausted retries or `KiteSessionExpiredError` move to `_failed_windows`.
- **Transaction rollback**: `NiftyHistoricalReconciler._persist_confirmed_bars()` calls `self._connection.rollback()` on any exception and closes the connection; `PostgresMarketDataRepository.save_bars_with_outcomes()` never commits internally.
- **Bounded shutdown**: `LiveCandlePersistenceWorker.stop()` and `NiftyHistoricalReconciler.stop()` both respect `timeout_seconds` and report `persistence_shutdown_clean` / `reconcile_shutdown_clean` truthfully (`False` if threads remain alive or buffered work remains).
- **Crash limitation**: Uncommitted in-memory buffers (`LiveCandleBuilder`, `persistence_worker`, `reconciler`) are lost on `SIGKILL`/crash and recovered on restart via `NiftyHistoricalReconciler.scan_gaps(reason="startup")`, subject to Kite historical data availability.

---

## 7. Test Coverage Evidence

| Suite | Coverage Observed |
| --- | --- |
| `tests/test_restart_and_recovery.py` | 16 methods (20 scenarios): restart missing `1m`/`5m`/both/complete DB, WS reconnect, PG outage & tx retry, duplicate window dedup, session expiry parking & renewal resume, graceful shutdown flush, capacity exhaustion, bounded reconciler shutdown, holiday/unknown calendar zero-window, repeated startup idempotency, post-upgrade recovery, zero data loss / duplicate keys. |
| `tests/test_recovery_runtime_integration.py` | 5 methods (15 scenarios): `collector_cli.main()` calendar loading & injection, empty calendar `UNKNOWN` / zero windows, verified holiday & special session schedules, missing/malformed calendar fail-fast, `SessionRenewalWatcher` failed-auth rejection, successful renewal wake, `KiteMarketDataProvider` token reload (`used_tokens`), duplicate renewal no-op, bounded shutdown. |
| `tests/test_kite_reconciler.py` | 29 methods: L4 gap detection, window grouping, forming-candle exclusion, rollback, bounded queues, session expiry parking, periodic sweeps, sweep history, caught-up zero-API verification, per-reason API attribution, CLI JSONL status logging & secret redaction. |
| `tests/test_nse_calendar.py` & `tests/test_feed_health_monitoring.py` | Calendar parsing/validation/timezones (`test_nse_calendar.py`) and 20 operational health scenarios including `UNKNOWN`, `MARKET_HOLIDAY`, `MARKET_CLOSED`, `SPECIAL_SESSION`, `RECONCILIATION_DEGRADED` on session expiry (`test_feed_health_monitoring.py`). |

**Minor untested integration gap noted**: `collector_cli.main()`'s `while` loop calling `renewal_watcher.poll_once()` end-to-end is verified via direct unit tests on `SessionRenewalWatcher.poll_once()` + `collector_cli.main()` calendar wiring rather than a multi-iteration `collector_cli.main()` subprocess loop; this is low-risk given the 3-line conditional call in `main()`.

---

## 8. Remaining Limitations & Operational Risks

1. **Empty calendar template**: `config/nse_calendar.json` must be populated with verified NSE `verified_date_ranges` and holiday/special `entries` before production recovery will generate windows for those dates.
2. **WebSocket restart on token expiry**: Live tick streaming requires a collector restart after Kite session renewal.
3. **Abrupt crash recovery**: Relies on Kite historical API availability for any completed candles that were still buffered in memory at crash time.

---

## 9. Exact Files Inspected

- `src/integrations/kite/collector_cli.py`
- `src/integrations/kite/reconciler.py`
- `src/integrations/kite/historical.py`
- `src/integrations/kite/live_feed.py`
- `src/integrations/kite/persistence.py`
- `src/integrations/kite/auth.py`
- `src/integrations/kite/storage.py`
- `src/integrations/kite/config.py`
- `src/integrations/kite/feed_health.py`
- `src/market_data/calendar.py`
- `config/nse_calendar.json`
- `tests/test_restart_and_recovery.py`
- `tests/test_recovery_runtime_integration.py`
- `tests/test_kite_reconciler.py`
- `tests/test_nse_calendar.py`
- `tests/test_feed_health_monitoring.py`
