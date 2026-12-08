# Stage L5.6.1: Recovery Integration Wiring Audit (Read-Only)

**Date:** 2026-12-08  
**Scope:** Read-only runtime integration audit of Stage L5.6 (`NseMarketCalendar` injection and `notify_session_renewed()` wiring)  
**Baseline:** `bf89b0b` | Full regression: 424/424 passed

---

## Executive Summary

While the unit-level recovery primitives inside `NiftyHistoricalReconciler` (`calendar` parameter, `_expected_bar_times_for_range()`, `notify_session_renewed()`) are implemented and verified in isolation, **two runtime integration wires are missing in `collector_cli.py` / `auth.py`**:

1. **Calendar injection in runtime (`collector_cli.py`)**: **MISSING** (`IMPLEMENTED` in `reconciler.py`, **not wired** in `collector_cli.py`).
2. **Session renewal trigger (`auth.py` / `storage.py` / `collector_cli.py` -> `reconciler.notify_session_renewed()`)**: **PARTIAL** (`IMPLEMENTED` in `reconciler.py`, **no runtime caller** in `collector_cli.py` or `auth.py`).

---

## 1. Calendar Injection Audit

| Requirement | Classification | Evidence |
| --- | --- | --- |
| `NiftyHistoricalReconciler` supports `NseMarketCalendar` | **IMPLEMENTED** | `src/integrations/kite/reconciler.py` — `NiftyHistoricalReconciler.__init__(..., calendar=None)` and `_expected_bar_times_for_range()` |
| Collector runtime passes `NseMarketCalendar` | **MISSING** | `src/integrations/kite/collector_cli.py` — `main()` constructs `NiftyHistoricalReconciler(KiteMarketDataProvider(config), sweep_interval_seconds=..., secrets=..., on_status=...)` with `calendar=None` (default) |
| Unknown dates protected from fabricated windows at CLI runtime | **MISSING** | Because `calendar=None` in `collector_cli.py:main()`, `reconciler._expected_bar_times_for_range()` falls back to `iter_expected_bar_times(..., holidays=self.holidays)` (`src/market_data/session.py`), which treats every weekday not in `self.holidays` (`()`) as a 09:15–15:30 regular trading day |
| Verified holidays skipped at CLI runtime | **MISSING** | `collector_cli.py:main()` passes neither `calendar` nor `holidays` to `NiftyHistoricalReconciler` |
| Special and Muhurat session hours respected at CLI runtime | **MISSING** | `NseMarketCalendar` is never instantiated in `collector_cli.py`; only unit tests inject `NseMarketCalendar` |
| Empty calendar template causes explicit `UNKNOWN` state | **PARTIAL** | `NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)` + `OperationalFeedHealthMonitor.assess()` (`src/integrations/kite/feed_health.py`) returns `HEALTH_UNKNOWN` for unverified dates, and `MarketSessionIntegrityChecker.check_session()` (`src/market_data/session_integrity.py`) returns `INTEGRITY_UNVERIFIED`; however, `collector_cli.py` does not load `DEFAULT_CALENDAR_PATH` or invoke `OperationalFeedHealthMonitor` |

---

## 2. Session Renewal Integration Audit

| Requirement | Classification | Evidence |
| --- | --- | --- |
| Expired session parks reconciler worker without busy spin | **IMPLEMENTED** | `src/integrations/kite/reconciler.py` — `process_next_window()` catches `KiteSessionExpiredError`, sets `self.session_expired = True`, appends window to `self._failed_windows`, and `_run_loop()` waits on `self._condition.wait(...)` |
| Successful renewal resumes reconciler cleanly | **PARTIAL** | `NiftyHistoricalReconciler.notify_session_renewed()` (`src/integrations/kite/reconciler.py`) is implemented and tested, **but has zero callers in `src/`** (`collector_cli.py`, `auth.py`, `storage.py`) |
| Failed authentication does not resume reconciler | **IMPLEMENTED** | `KiteAuthService.authenticate()` / `exchange_request_token()` (`src/integrations/kite/auth.py`) raises `KiteCallbackError` / `KiteTokenExchangeError` before `token_store.save()` and never touches the reconciler |
| Failed windows re-queued safely without duplicates | **IMPLEMENTED** | `notify_session_renewed()` uses `_known_window_keys_locked()` and `_is_covered_by_existing_locked()` before re-enqueueing `_failed_windows` |
| No credentials or tokens logged | **IMPLEMENTED** | `reconciler.py`, `auth.py`, `collector_cli.py`, and `storage.py` use `safe_error_text(..., secrets=...)` / `redact_text(..., secrets=...)` |
| Runtime auto-resume after out-of-band or in-process auth renewal | **MISSING** | `KiteAuthService.authenticate()` (`src/integrations/kite/auth.py`) writes `.kite/session.json` via `LocalTokenStore.save()` (`src/integrations/kite/storage.py`); `collector_cli.py:main()` never polls `LocalTokenStore` or `KiteAuthService` for a renewed token to call `reconciler.notify_session_renewed()` |

---

## 3. Operational Lifecycle Trace

1. **Startup (`collector_cli.py:main()`)**:
   - Loads `KiteAuthConfig`, creates `LiveFeedHealthMonitor`, optional `LiveCandlePersistenceWorker`, optional `NiftyHistoricalReconciler`, and `NiftyLiveCollector`.
   - **Gap:** `NseMarketCalendar` is not loaded from `config/nse_calendar.json` (or `--calendar-path`) and is not passed to `NiftyHistoricalReconciler(..., calendar=...)`.
2. **Authentication & Collector Start (`NiftyLiveCollector.start()`)**:
   - Loads stored token from `LocalTokenStore.load()`, verifies NIFTY instrument, starts `LiveCandlePersistenceWorker`, starts `NiftyHistoricalReconciler` (`request_startup_scan()`), and starts `KiteTicker`.
3. **Session Expiry (`reconciler.process_next_window()`)**:
   - On `KiteSessionExpiredError`, `reconciler` sets `session_expired=True`, `reconcile_healthy=False`, moves the active window to `_failed_windows`, and parks `_run_loop()` on `_condition.wait()`.
4. **Session Renewal (`auth.py:KiteAuthService.authenticate()` -> `storage.py:LocalTokenStore.save()`)**:
   - Operator re-authenticates (e.g., via `auth_cli`), updating `.kite/session.json`.
   - **Gap:** Nothing notifies the running `NiftyHistoricalReconciler` in `collector_cli.py` (`notify_session_renewed()` is never invoked at runtime).
5. **Resumed Reconciliation & Shutdown (`collector.stop()`)**:
   - If `notify_session_renewed()` were triggered, `_failed_windows` would re-queue and `_startup_scan_requested=True` would resume recovery.
   - On `SIGINT`/`SIGTERM`/timeout, `collector.stop()` cleanly stops `KiteTicker`, `persistence_worker.stop()`, and `reconciler.stop()`.

---

## 4. Proposed Smallest Safe Corrections (Not Implemented — Awaiting Approval)

1. **Wire `NseMarketCalendar` into `collector_cli.py` (with explicit opt-in/CLI flag)**:
   - Add `--calendar-path` (defaulting to `DEFAULT_CALENDAR_PATH` when `--reconcile` is used, or explicit flag) in `src/integrations/kite/collector_cli.py:main()`, load `NseMarketCalendar.from_json_file(...)`, and pass `calendar=calendar` to `NiftyHistoricalReconciler(...)`.
   - Note: Because `config/nse_calendar.json` currently has `verified_date_ranges: []`, switching `collector_cli.py` to `NseMarketCalendar` means unverified dates will produce 0 recovery windows until `nse_calendar.json` is populated for active trading dates.
2. **Wire session-renewal detection into `collector_cli.py` (and optional callback on `KiteAuthService`)**:
   - In `collector_cli.py:main()` loop: when `reconciler is not None and reconciler.status().session_expired`, watch `config.token_store_path` `st_mtime_ns` (or token content hash) for a newer valid token; when changed, verify via `KiteAuthService(config).verify_stored_session()` (only once per file change) and on success call `reconciler.notify_session_renewed(trigger_scan=True)`. On verification failure, do **not** resume.
   - Optionally add an `on_authenticated` callback to `KiteAuthService.__init__` for in-process callers.
3. **Proposed Tests**:
   - `collector_cli` test verifying `NseMarketCalendar` is passed to `NiftyHistoricalReconciler` when `--calendar-path` / `--reconcile` is used.
   - `collector_cli` / integration test verifying `.kite/session.json` update + successful `verify_stored_session()` calls `reconciler.notify_session_renewed()`, while failed verification leaves `session_expired=True`.
