# Stage L5.0: Data Quality and Operational Reliability Discovery Audit

- **Audit Date**: 2026-12-08 (`Asia/Kolkata`)
- **Frozen L4 Baseline**: Git commit `bf89b0b` (`baseline: freeze L4 live market data and reconciliation`)
- **Verified Baseline Tests**: `322 passed`, `0 failures`, `0 errors`, `0 skipped`
- **Scope Audited**: `NSE:NIFTY 50` (`1m` and `5m` candles, WebSocket ingestion, PostgreSQL persistence, historical reconciliation)

---

## 1. Executive Summary & Overall L4 Readiness for L5
L4 provides a **strong, transactionally safe, and well-tested foundation** for L5:
- All `322` baseline tests pass, PostgreSQL `market_bars` enforces OHLC/volume/volume-status invariants, and `kite_historical` precedence over `kite_websocket` is proven in both unit tests and live market-hours runs.
- **Key gaps to address in L5**:
  1. NSE session hours (`09:15–15:30 IST`) are hardcoded across 6 modules with no built-in NSE holiday calendar or special-session (e.g., Muhurat trading) support.
  2. When `kite_historical` upgrades a `kite_websocket` candle, the old WebSocket OHLC values are overwritten without recording any OHLC discrepancy metrics.
  3. `LiveFeedHealthMonitor.check_staleness()` and `LiveFeedHealthSnapshot.is_healthy` do not distinguish a healthy market closure/holiday from an unhealthy live feed.
  4. `LiveCandlePersistenceWorker` is bounded in-memory (`2000` candles) with no disk WAL across process termination, and startup reconciliation defaults to a 5-calendar-day lookback.

---

## 2. Detailed Findings Across All Seven Investigation Areas

### Area 1: Market Session Integrity
| Capability | Status | Location & Evidence | Missing Behaviour / Notes | DB Migration? |
| --- | --- | --- | --- | --- |
| IST timezone normalization | **IMPLEMENTED** | `src/market_data/session.py` (`IST`, `require_aware`), `src/integrations/kite/ticks.py`, `historical.py` (`_to_ist_datetime`) | None. Naive timestamps rejected. | No |
| Regular trading session boundaries & expected `1m`/`5m` counts | **IMPLEMENTED** | `src/market_data/session.py` (`SESSION_OPEN=09:15`, `SESSION_CLOSE=15:30`, `BARS_PER_SESSION=75`, `BARS_PER_SESSION_1M=375`, `session_bar_times()`) | Hardcoded to regular `09:15–15:30`; no special-session support. | No |
| Missing & unconfirmed candle detection | **IMPLEMENTED** | `src/market_data/session.py` (`find_session_coverage()`), `src/integrations/kite/reconciler.py` (`detect_missing_intervals()`) | No scheduled end-of-day session completeness report persisted or exposed as a dedicated audit artifact. | No (unless persisting audit reports) |
| Partial / incomplete candle marking | **IMPLEMENTED** | `src/integrations/kite/candle_builder.py` (`is_partial`, `is_complete`), `historical.py` (`is_complete = bar_time + delta <= ref`) | No cross-check between `1m` sum/OHLC and `5m` OHLC integrity. | No |
| Weekends & non-trading days | **PARTIAL** | `session.py` (`is_weekend()`, `holidays=()`) | Weekends skipped cleanly; weekday holidays rely on caller-supplied `holidays` (empty weekdays treated as `empty_sessions` in `session.py`, or queried in `reconciler.py`). | No |

**Suggested Verification Tests**: Special-session bar counts, `1m`-to-`5m` session completeness consistency, and end-of-day session integrity summary tests.

---

### Area 2: Candle Quality Validation
| Capability | Status | Location & Evidence | Missing Behaviour / Notes | DB Migration? |
| --- | --- | --- | --- | --- |
| OHLC, high/low consistency, positive prices | **IMPLEMENTED** | `src/market_data/validation.py` (`_structural_issues()`), `src/database/schema.sql` (`CHECK (high >= low)`) | DB `CHECK` enforces `high >= low`, while `validation.py` enforces `high >= open/close`, `low <= open/close`, `price > 0` before `save_bars()`. No abnormal price-spike / zero-range circuit check. | No |
| Duplicate & out-of-order rejection | **IMPLEMENTED** | `validation.py` (`duplicate_bar`, `unordered_bars`), `live_quality.py` (`ISSUE_DUPLICATE_TICK`, `ISSUE_OUT_OF_ORDER`), `bars.py` PK `(symbol, timeframe, bar_time)` | None for structural duplicates. | No |
| `1m` & `5m` timestamp alignment | **IMPLEMENTED** | `validation.py` (`not_regular_1m_bar`, `not_regular_5m_bar`), `candle_builder.py` (`candle_open_for()`) | Hardcoded to `09:15–15:30`. | No |
| Volume & `volume_status` integrity | **IMPLEMENTED** | `models.py` (`MarketBar.__post_init__`), `004_market_bars_volume_status.sql` (`volume_status IN ('AVAILABLE','UNAVAILABLE')`, `UNAVAILABLE -> volume = 0`), `historical.py` (`_is_index_instrument`) | None for NIFTY index (`UNAVAILABLE`). | No |
| Cross-timeframe (`1m` vs `5m`) OHLC consistency | **MISSING** | Not present in `validation.py` or `candle_builder.py` | No validator verifying that `5m` `O/H/L/C` agrees with its constituent `1m` candles when both exist in PostgreSQL. | No |

**Suggested Verification Tests**: Price-spike anomaly flag tests, cross-timeframe `1m`/`5m` OHLC consistency tests, and DB constraint rejection tests.

---

### Area 3: Historical vs WebSocket Consistency
| Capability | Status | Location & Evidence | Missing Behaviour / Notes | DB Migration? |
| --- | --- | --- | --- | --- |
| Historical-over-WebSocket precedence | **IMPLEMENTED** | `src/database/bars.py` (`_UPSERT_BAR` `WHERE market_bars.source IS DISTINCT FROM 'kite_historical' OR EXCLUDED.source = 'kite_historical'`) | Verified in `test_market_data_repository.py` and live runs. | No |
| Historical upgrades of WebSocket candles & outcome counts | **IMPLEMENTED** | `bars.py` (`save_bars_with_outcomes()`), `reconciler.py` (`bars_upgraded_1m/5m`, `bars_inserted_1m/5m`, `bars_skipped_1m/5m`) | Counts upgrades accurately, but **overwrites prior WebSocket OHLC without recording discrepancy metrics**. | No |
| OHLC discrepancy measurement & logging | **MISSING** | Not implemented in `reconciler.py` or `bars.py` | When `kite_historical` replaces `kite_websocket`, price differences (`open/high/low/close` bps or ticks) are not computed, bounded-logged, or surfaced in status. | Optional (no if in-memory telemetry; yes only if persisted to a dedicated audit table) |
| Repeated reconciliation idempotency | **IMPLEMENTED** | `reconciler.py` (`submit_window` deduplication + `save_bars_with_outcomes`) | Verified in `test_kite_reconciler.py`. | No |

**Suggested Verification Tests**: Discrepancy calculation (`abs(hist - ws)`), threshold alerting when drift exceeds tolerance, and non-destructive logging on upgrade.

---

### Area 4: Feed Health and Freshness
| Capability | Status | Location & Evidence | Missing Behaviour / Notes | DB Migration? |
| --- | --- | --- | --- | --- |
| Tick freshness & stale-feed detection | **PARTIAL** | `src/integrations/kite/live_quality.py` (`check_staleness()`, `DEFAULT_STALE_AFTER=15s`, `is_regular_market_hours()`) | `is_regular_market_hours()` ignores NSE holidays (`09:15–15:30` on a holiday still triggers `stale_feed`!), and `stale_feed` count increments repeatedly on every `process_pending()` poll while stale. | No |
| Disconnect / reconnect & late-tick accounting | **IMPLEMENTED** | `live_feed.py`, `live_quality.py`, `candle_builder.py` (`late_ticks`, `late_ticks_by_timeframe`) | None. | No |
| Queue pressure, persistence & reconciliation health | **IMPLEMENTED** | `live_feed.py` (`dropped_ticks`, `_has_persistence_headroom()`), `persistence.py`, `reconciler.py` | None. | No |
| Distinguishing healthy market closure from unhealthy live feed | **MISSING** | `live_quality.py` (`LiveFeedHealthSnapshot.is_healthy`) | `is_healthy` requires `connected and not interrupted_during_session and stale_feed == 0`; it has no explicit `market_status` (`OPEN` / `CLOSED` / `HOLIDAY`) state to distinguish intentional off-hours closure from a broken live feed. | No |

**Suggested Verification Tests**: Holiday stale-feed suppression, single-episode vs repeated stale counter behaviour, and `market_status` vs `feed_healthy` state machine tests.

---

### Area 5: NSE Holidays and Special Sessions
| Capability | Status | Location & Evidence | Missing Behaviour / Notes | DB Migration? |
| --- | --- | --- | --- | --- |
| Explicit holiday configuration | **PARTIAL** | `session.py` (`holidays=()`), `reconciler.py` (`holidays=()`) | Supported via constructor arg, but **not wired in `collector_cli.py` or `live_quality.py`**, and no built-in/configurable NSE holiday file loader exists. | No |
| Special trading sessions (e.g., Muhurat trading, Saturday special sessions) | **MISSING** | `session.py`, `candle_builder.py`, `historical.py`, `live_quality.py`, `reconciler.py` | `SESSION_OPEN=09:15`, `SESSION_CLOSE=15:30`, and `weekday() >= 5` are hardcoded in 6 modules; special sessions or shortened hours would be silently dropped by `is_in_nse_session()` and `_is_regular_nse_open()`. | No |
| Holiday vs missing-data classification | **PARTIAL** | `session.py` (`empty_sessions`), `reconciler.py` (`scan_gaps()`) | Unconfigured holiday weekdays are queried as gaps on every startup scan (up to 5 days) and return `0` bars without fabrication. | No |

**Suggested Verification Tests**: Configurable NSE holiday loader tests, Muhurat/special-session window acceptance in builder/validator/historical/reconciler, and zero-API skip on configured holidays.

---

### Area 6: Restart and Recovery Reliability
| Capability | Status | Location & Evidence | Missing Behaviour / Notes | DB Migration? |
| --- | --- | --- | --- | --- |
| Startup reconciliation lookback | **IMPLEMENTED** | `reconciler.py` (`DEFAULT_LOOKBACK_DAYS=5`, `request_startup_scan()`) | Gaps older than 5 calendar days are not scanned automatically on startup unless `lookback_days` is increased. | No |
| Persistence queue bounded shutdown & retry | **IMPLEMENTED** | `persistence.py` (`stop(timeout_seconds=5.0)`, `_retry_buffer`, `_overflow_buffer`, `LiveCandleBuilder._completed` recovery) | No disk WAL across hard process kills (`SIGKILL` / power loss), by design (`max_pending_candles=2000` in memory); relies on startup historical reconciliation on restart. | No |
| Session expiry handling | **IMPLEMENTED** | `reconciler.py` (`session_expired` parking in `_run_loop()`), `historical.py` (`KiteSessionExpiredError`) | Requires process restart after re-authentication (no hot token reload). | No |
| Recovery after PostgreSQL / WebSocket interruption | **IMPLEMENTED** | `persistence.py` (`_retry_buffer` + backoff), `live_feed.py` (`on_close`/`on_connect` reconnect windows), `reconciler.py` (periodic sweeps) | Verified in unit and live tests. | No |

**Suggested Verification Tests**: Multi-day outage restart recovery test, DB-outage-across-restart reconciliation test, and hot/clean restart status verification.

---

### Area 7: Database Integrity
| Capability | Status | Location & Evidence | Missing Behaviour / Notes | DB Migration? |
| --- | --- | --- | --- | --- |
| `market_bars` constraints & indexes | **IMPLEMENTED** | `src/database/schema.sql` (`PRIMARY KEY (symbol, timeframe, bar_time)`, `idx_market_bars_time`, `CHECK (high >= low)`, `CHECK (volume >= 0)`), `004_market_bars_volume_status.sql` | No `CHECK` constraint enforcing `high >= open/close` or `low <= open/close` at SQL level (currently enforced in Python `validate_bars()` before insert). | Optional (read-only quality checks need **no** migration) |
| Source precedence & duplicate protection | **IMPLEMENTED** | `bars.py` (`_UPSERT_BAR`, `_UPSERT_BAR_RETURNING`) | Verified in PostgreSQL. | No |
| Incomplete candle storage & historical coverage | **IMPLEMENTED** | `bars.py` (`is_complete`), `schema.sql` | `market_bars` stores `source` and `is_complete`, but stores no quality-audit / discrepancy metadata. | No for read-only checks |

---

## 3. Existing Capabilities to Reuse in L5
- `src/market_data/session.py` (`IST`, `require_aware`, `find_session_coverage`, `iter_expected_bar_times`)
- `src/market_data/validation.py` (`validate_bars`, `confirmed_bars`, `BarValidation`)
- `src/database/bars.py` (`PostgresMarketDataRepository`, `get_historical_bars`, `save_bars_with_outcomes`, `_UPSERT_BAR` precedence)
- `src/integrations/kite/live_quality.py` (`LiveFeedHealthMonitor`, `LiveFeedHealthSnapshot`, `LiveQualityIssue`)
- `src/integrations/kite/reconciler.py` (`NiftyHistoricalReconciler`, `SweepRecord`, `ReconciliationStatus`, `api_calls_by_reason`)

---

## 4. Revised L5 Stage Sequence & Dependencies
Evaluating the proposed L5.1–L5.7 order: **reordering Holiday & Special Session Handling earlier (to L5.1)** avoids building Market Session Integrity and Feed Health against hardcoded `09:15–15:30` assumptions that would otherwise require immediate rework.

| Stage | Title | Depends On | Core Deliverable & Acceptance Criteria | Migration? |
| --- | --- | --- | --- | --- |
| **L5.1** | NSE Holiday & Special Session Calendar | L4 baseline | Central `SessionSchedule` / holiday calendar config (with explicit holiday list + special-session overrides such as Muhurat trading), wired into `session.py`, `candle_builder.py`, `historical.py`, `live_quality.py`, `reconciler.py`, and `collector_cli.py`. **Accept**: Holidays skipped with 0 API calls & 0 `stale_feed`; special sessions accepted cleanly. | No |
| **L5.2** | Market Session Integrity & Completeness Diagnostics | L5.1 | Read-only PostgreSQL session-integrity checker over `1m`/`5m` NIFTY bars (expected vs actual counts per session, `empty_sessions`, `unconfirmed_intervals`, and `1m`-vs-`5m` session alignment). **Accept**: Deterministic pass/fail integrity report for any date range. | No |
| **L5.3** | Candle Quality Validation & Anomaly Guardrails | L5.1, L5.2 | Cross-timeframe `1m`-to-`5m` OHLC consistency validator + abnormal price-jump/stale-candle quality checks without silently altering data. **Accept**: Corrupted or mismatched `1m`/`5m` series flagged deterministically. | No |
| **L5.4** | Historical vs WebSocket Discrepancy Auditing | L5.3 | Bounded in-memory (and optional JSONL) OHLC drift telemetry whenever `kite_historical` upgrades `kite_websocket`, without altering `_UPSERT_BAR` precedence. **Accept**: Upgrades record `max_price_diff`, `drift_bps`, and affected timestamps without blocking persistence or reconciliation. | No |
| **L5.5** | Feed Health, Freshness & Operational Status | L5.1 | Explicit `market_status` (`OPEN` / `CLOSED` / `HOLIDAY`) in `LiveFeedHealthSnapshot` / `status_summary()`, episode-bounded `stale_feed` tracking, and delayed-completion metrics. **Accept**: Off-hours/holiday closure clearly reports healthy closed state rather than `stale_feed` error. | No |
| **L5.6** | Restart, Recovery & Durability Hardening | L5.1–L5.5 | Multi-day restart gap-recovery verification, configurable startup lookback validation, and clean re-auth/restart runbook & tests. **Accept**: Simulated multi-day downtime + restart recovers all missing `1m`/`5m` bars idempotently. | No |
| **L5.7** | Integrated Reliability Audit | L5.1–L5.6 | Comprehensive read-only + mocked/isolated-DB + controlled live verification across all L5 stages. **Accept**: 0 failures, 0 DB integrity issues, clean freeze. | No |

---

## 5. Risks & Unresolved Questions
1. **Authoritative NSE Holiday Source**: Should NSE holidays be maintained in a versioned local config file (e.g., `config/nse_holidays.json`) for deterministic offline operation, or fetched from an external source? *(Recommended: versioned local config file with CLI override.)*
2. **OHLC Discrepancy Persistence**: Should Historical-vs-WebSocket OHLC discrepancy records stay in bounded in-memory / JSONL telemetry (zero schema change), or be persisted to a new PostgreSQL audit table?
3. **Price-Spike Thresholds**: What NIFTY 1m/5m price-move threshold should flag a suspicious tick/candle without false positives during volatile market events?
4. **Database Schema**: No migrations are required for L5.1–L5.7 if quality diagnostics and discrepancy records remain read-only queries + in-memory/JSONL telemetry.

---

## 6. Baseline Preservation Confirmation
- Confirmed: Git repository remains on commit `bf89b0b` (`baseline: freeze L4 live market data and reconciliation`).
- No source code, test files, migrations, PostgreSQL records, `.env`, or `.kite/` files were modified. No live Kite API calls or WebSocket connections were started.
