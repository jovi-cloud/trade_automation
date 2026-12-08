# Stage L5.7: Full L5 Data Quality and Operational Reliability Acceptance Audit

**Date:** 2026-12-08  
**Scope:** Complete read-only acceptance audit of Stages L5.0 through L5.6.3 against frozen L4 baseline `bf89b0b`  
**Verified Regression Suite:** 429/429 passed (0 failures, 0 errors, 0 skipped)

---

## 1. Executive Verdict

**VERDICT: PASS WITH LIMITATIONS**

All L5 components are internally consistent, preserve the frozen L4 contracts (`bf89b0b`), maintain strict data and transaction integrity, and pass all 429 automated tests.  
**Recommendation:** **YES — L5 is ready for formal release freeze**, subject to the documented operational limitations in Section 8 (empty `config/nse_calendar.json` template, WebSocket restart on token expiry, and optional CLI wiring for discrepancy/health reporting).

---

## 2. Stage-by-Stage Acceptance Table

| Stage | Component / Deliverable | Status | Primary Evidence |
| --- | --- | --- | --- |
| L5.0 | Discovery Audit | **PASS** | `docs/research/L5_DISCOVERY_AUDIT.md` |
| L5.1 | NSE Holiday & Special Session Calendar | **PASS WITH LIMITATIONS** | `src/market_data/calendar.py`, `config/nse_calendar.json` (empty template), `tests/test_nse_calendar.py` (6 tests) |
| L5.2 | Market Session Integrity | **PASS** | `src/market_data/session_integrity.py`, `tests/test_session_integrity.py` (18 tests) |
| L5.3 | Candle Quality Validation | **PASS** | `src/market_data/quality_validation.py`, `tests/test_candle_quality_validation.py` (20 tests) |
| L5.4 & L5.4.1 | Historical vs WS Discrepancy Auditing & Volume Edge Cases | **PASS** | `src/market_data/discrepancy.py`, `src/database/bars.py`, `src/integrations/kite/reconciler.py`, `tests/test_discrepancy_auditing.py` (22 tests) |
| L5.5 | Feed Health & Freshness Monitoring | **PASS** | `src/integrations/kite/feed_health.py`, `src/integrations/kite/live_quality.py`, `tests/test_feed_health_monitoring.py` (20 tests) |
| L5.6 & L5.6.1–L5.6.3 | Restart/Recovery Hardening, Runtime Integration & Audits | **PASS WITH LIMITATIONS** | `src/integrations/kite/collector_cli.py`, `src/integrations/kite/reconciler.py`, `tests/test_restart_and_recovery.py` (16 methods / 20 scenarios), `tests/test_recovery_runtime_integration.py` (5 methods / 15 scenarios), `docs/research/L5_6_1_RECOVERY_WIRING_AUDIT.md`, `docs/research/L5_6_3_INTEGRATED_RECOVERY_AUDIT.md` |

---

## 3. Cross-Component Integration Findings

1. **NSE Calendar -> Session Integrity (`MarketSessionIntegrityChecker`)**: **Connected & Verified.** `calendar` is a required `NseMarketCalendar` dependency; unverified dates return `INTEGRITY_UNVERIFIED` without inventing missing candles.
2. **NSE Calendar -> Candle Quality Validator (`CandleQualityValidator`)**: **Connected & Verified.** Optional `calendar` validates session membership; unverified dates emit `UNVERIFIED_CALENDAR_DATE` (`WARNING`) rather than false errors.
3. **NSE Calendar -> Historical Reconciler (`NiftyHistoricalReconciler` via `collector_cli.py`)**: **Connected & Verified (L5.6.2).** `collector_cli.main()` loads `config/nse_calendar.json` via `load_runtime_calendar()` (failing startup on missing/malformed files) and injects it into `NiftyHistoricalReconciler(..., calendar=calendar)`.
4. **Historical Reconciliation -> Discrepancy Auditor (`DiscrepancyTelemetryAuditor`)**: **Implemented & Tested via hook; Opt-in in CLI.** `PostgresMarketDataRepository.save_bars_with_outcomes(..., on_upgrade_comparison=...)` reads the locked `kite_websocket` row before `_UPSERT_BAR_RETURNING` overwrites it, and `NiftyHistoricalReconciler._persist_confirmed_bars()` commits before recording to `discrepancy_auditor`. *Gap noted:* `collector_cli.py` does not yet instantiate and pass `DiscrepancyTelemetryAuditor` unless configured by a caller.
5. **Live Feed Quality & Persistence -> Operational Feed Health (`OperationalFeedHealthMonitor`)**: **Implemented & Tested; Standalone in CLI.** Reuses `LiveFeedHealthMonitor.snapshot()`, `LiveFeedHealthMonitor.last_received_at()`, `LiveCandleBuilder`, `LiveCandlePersistenceWorker.status()`, and `NiftyHistoricalReconciler.status()` without duplicating counters. *Gap noted:* `collector_cli.py` continues emitting `collector.status_summary()` and does not yet invoke `OperationalFeedHealthMonitor.assess()` in its status loop.
6. **Session Renewal Watcher -> Reconciler -> Historical Provider**: **Connected & Verified (L5.6.2).** `SessionRenewalWatcher.poll_once()` detects `.kite/session.json` SHA-256 fingerprint changes, verifies via `KiteAuthService.verify_stored_session()`, and calls `reconciler.notify_session_renewed(trigger_scan=True)`. `KiteMarketDataProvider._authenticated_client()` reloads `LocalTokenStore` on every call.
7. **Runtime Collector Diagnostics**: `collector_cli.main()` appends `calendar_configured`, `calendar_path`, `calendar_session_type`, and `calendar_verification_status` to `status` and `final_status` JSONL/console logs.

*Duplicate logic check:* `src/market_data/validation.py` (`validate_bars()`, used by L4 `save_bars()`) retains its L4 weekday `09:15–15:30` check while `quality_validation.py` provides calendar-aware validation. This is intentional to keep frozen L4 persistence behavior unchanged.

---

## 4. Data Integrity Findings

- **Historical precedence**: Preserved (`kite_historical` overwrites `kite_websocket`, never vice versa).
- **Duplicate DB bar prevention**: `PRIMARY KEY (symbol, timeframe, bar_time)` + `_UPSERT_BAR` in PostgreSQL and window deduplication (`_known_window_keys_locked()`, `_is_covered_by_existing_locked()`) prevent duplicate rows.
- **Invalid candles**: Detected across OHLC, IST timestamp alignment, volume, and overdue-incomplete checks using exact `Decimal` arithmetic (`quality_validation.py`).
- **Unavailable NIFTY volume**: Preserved (`VOLUME_UNAVAILABLE` with `volume=0` or `LiveCandle.volume=None`). Never compared as genuine zero volume in `quality_validation.py` or `discrepancy.py`; `websocket_bar.volume == 0` with `AVAILABLE` volume yields `volume_pct_diff=None` (Stage L5.4.1).
- **Rollback safety**: Discrepancy records are staged during `save_bars_with_outcomes()` and discarded on `rollback()` before `commit()`.
- **Calendar uncertainty**: Empty/unverified calendar dates never fabricate expected bars or recovery windows.

---

## 5. Operational Reliability Findings

- **Feed disconnection & staleness**: `OperationalFeedHealthMonitor` distinguishes `FEED_DISCONNECTED`, `FEED_CONNECTING`, `FEED_STALE` (tick or `1m`/`5m` candle overdue past `candle_completion_grace`), `MARKET_CLOSED`, `MARKET_HOLIDAY`, `SPECIAL_SESSION`, and `UNKNOWN`.
- **Database & reconciliation failures**: `LiveCandlePersistenceWorker` retains failed batches in `_retry_buffer` / `_overflow_buffer` with exponential backoff; `NiftyHistoricalReconciler` retries up to `max_retries` into `_retry_windows` and then `_failed_windows`.
- **Session expiry & renewal**: `KiteSessionExpiredError` parks the reconciler without busy-spin; valid renewal resumes historical reconciliation in-process; failed auth does not resume it. Live `KiteTicker` WebSocket still requires collector restart.
- **Shutdown & cleanup**: `NiftyLiveCollector.stop()`, `LiveCandlePersistenceWorker.stop()`, and `NiftyHistoricalReconciler.stop()` perform bounded joins and report `shutdown_clean` / `alive_threads_after_shutdown` truthfully.

---

## 6. L4 Compatibility Findings

Verified via `git diff --stat bf89b0b`:
- Zero database schema or migration changes.
- Zero changes to `auth.py`, `storage.py`, `historical.py`, `candle_builder.py`, `live_feed.py`, `persistence.py`, `validation.py`, or `session.py`.
- Only 6 existing files modified (`bars.py`, `reconciler.py`, `collector_cli.py`, `live_quality.py`, `market_data/__init__.py`, `integrations/kite/__init__.py`), all backward-compatible with optional parameters/fields.
- All L4 tests (322 baseline tests) continue passing unchanged inside the 429-test suite.

---

## 7. Test Evidence

- **Full regression suite**: `429/429 passed` (`24–32s`, 0 failures, 0 errors, 0 skipped).
- **Targeted L5 suites**:
  - `tests/test_nse_calendar.py`: 6 tests
  - `tests/test_session_integrity.py`: 18 tests
  - `tests/test_candle_quality_validation.py`: 20 tests
  - `tests/test_discrepancy_auditing.py`: 22 tests
  - `tests/test_feed_health_monitoring.py`: 20 tests
  - `tests/test_restart_and_recovery.py`: 16 methods (20 scenarios)
  - `tests/test_recovery_runtime_integration.py`: 5 methods (15 scenarios)
- **Uncovered path noted**: `collector_cli.main()`'s multi-iteration `while` loop invoking `renewal_watcher.poll_once()` is tested via unit tests on `SessionRenewalWatcher.poll_once()` and `collector_cli.main()` calendar wiring rather than a multi-tick subprocess integration test.
- **Contradictory expectations / unverified claims**: None found.

---

## 8. Remaining Limitations

1. **`config/nse_calendar.json` is unpopulated**: Currently `verified_date_ranges: []` and `entries: []`. While empty, `MarketSessionIntegrityChecker` reports `UNVERIFIED`, `OperationalFeedHealthMonitor` reports `UNKNOWN` (unless a subsystem is degraded), and `NiftyHistoricalReconciler` (with calendar injected by `collector_cli.py`) generates **zero** recovery windows for unverified dates.
2. **WebSocket token rotation**: Renewing `.kite/session.json` resumes historical reconciliation in-process, but `KiteTicker` requires a collector process restart.
3. **Optional CLI wiring deferred**: `DiscrepancyTelemetryAuditor` and `OperationalFeedHealthMonitor` are not yet instantiated inside `collector_cli.main()`.
4. **Abrupt crash recovery**: In-memory buffers lost on `SIGKILL`/crash depend on Kite historical API recovery after restart.

---

## 9. Exact Files Inspected

- `src/market_data/__init__.py`, `calendar.py`, `session_integrity.py`, `quality_validation.py`, `discrepancy.py`, `models.py`, `validation.py`, `errors.py`
- `src/database/bars.py`, `schema.sql`, `migrations/004_market_bars_volume_status.sql`
- `src/integrations/kite/__init__.py`, `auth.py`, `storage.py`, `config.py`, `historical.py`, `candle_builder.py`, `live_quality.py`, `live_feed.py`, `persistence.py`, `reconciler.py`, `feed_health.py`, `collector_cli.py`
- `config/nse_calendar.json`
- `docs/research/L5_DISCOVERY_AUDIT.md`, `L5_6_1_RECOVERY_WIRING_AUDIT.md`, `L5_6_3_INTEGRATED_RECOVERY_AUDIT.md`
- `tests/test_nse_calendar.py`, `test_session_integrity.py`, `test_candle_quality_validation.py`, `test_discrepancy_auditing.py`, `test_feed_health_monitoring.py`, `test_restart_and_recovery.py`, `test_recovery_runtime_integration.py`, `test_kite_reconciler.py`

---

## 10. Recommended Remediation (Optional Post-Freeze / Pre-Live)

1. Populate `config/nse_calendar.json` from official NSE trading/holiday circulars before enabling `--reconcile` in live production.
2. Optionally wire `DiscrepancyTelemetryAuditor` (with `--discrepancy-log-path`) and `OperationalFeedHealthMonitor.assess()` into `collector_cli.py` in a future operational stage.

---

## 11. Release Freeze Recommendation

**READY FOR L5 RELEASE FREEZE.** L5 adds comprehensive data quality, calendar, discrepancy auditing, operational health, and recovery hardening without breaking any frozen L4 behavior.
