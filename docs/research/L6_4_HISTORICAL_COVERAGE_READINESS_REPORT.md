# Stage L6.4: Historical Coverage and Research Readiness Report

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`)

---

## 1. Architecture

Implemented a read-only diagnostic package under `src/research/coverage/`:

- `src/research/coverage/__init__.py`: Public exports.
- `src/research/coverage/models.py`: Immutable dataclasses (`DailyCoverageEntry`, `TimeframeCoverageSummary`, `MultiTimeframeComparison`, `ReadinessAssessment`, `HistoricalCoverageReport`) and `READINESS_*` constants.
- `src/research/coverage/coverage_analyzer.py`: `HistoricalCoverageAnalyzer` orchestrating bounded repository reads, L5.1 `NseMarketCalendar`, L5.2 `MarketSessionIntegrityChecker`, and L5.3 `CandleQualityValidator`.
- `src/research/coverage/readiness.py`: `assess_coverage_readiness()` and `assess_dataset_readiness()`.

## 2. Coverage Calculation Methodology

For each requested timeframe (`"1m"`, `"5m"`):
1. Issues one bounded query `repository.get_historical_bars("NIFTY", tf, range_start, range_end)` over `[start_date 00:00 IST, (end_date + 1d) 00:00 IST)`.
2. Calls `MarketSessionIntegrityChecker.check_date_range(...)` to classify every calendar date in `[start_date, end_date]`.
3. Validates each date's bars with `CandleQualityValidator.validate_batch(...)`.
4. Records per-date `expected_count`, `actual_count`, `missing_count`, `duplicate_count`, `unexpected_count`, `first_bar_at`, `last_bar_at`, `session_integrity_status`, and quality counts.

## 3. Calendar Classification

- **Verified trading sessions (`REGULAR`, `SPECIAL`, `MUHURAT`)**: `expected_count` and `missing_count` are computed from `NseMarketCalendar` session boundaries.
- **Verified non-trading days (`HOLIDAY`, `WEEKEND`)**: `expected_count = 0`, `missing_count = 0`, counted in `verified_non_trading_dates`.
- **Unverified / unknown dates (`UNVERIFIED`)**: `expected_count = None` and `missing_count = None` (never fabricated).

## 4. Readiness Status Rules

Deterministic precedence in `assess_coverage_readiness()` and `assess_dataset_readiness()`:
1. **`NOT_READY`**: Any blocking quality error (`quality_error_count > 0`), `unexpected_count > 0`, `duplicate_count > 0`, OR verified trading sessions exist with `complete_sessions == 0 and partial_sessions == 0`.
2. **`UNVERIFIED`**: `unverified_dates > 0` and `verified_trading_sessions == 0` (no verified session data).
3. **`READY_WITH_LIMITATIONS`**: Mix of complete/partial sessions with `unverified_dates > 0`, `missing_data_sessions > 0`, `incomplete_data_sessions > 0`, `partial_sessions > 0`, non-blocking quality warnings, or 0 verified trading sessions in range (e.g., holiday/weekend-only range).
4. **`READY`**: `verified_trading_sessions > 0` and `complete_sessions == verified_trading_sessions` with zero quality errors, zero duplicates, and zero unexpected candles.

Every `ReadinessAssessment` includes explicit `reasons` explaining the assigned status.

## 5. Multi-Timeframe Comparison

When both `"1m"` and `"5m"` are requested, `_compare_timeframes()` produces `MultiTimeframeComparison` with `matching_dates` (both > 0 candles), `only_1m_dates`, `only_5m_dates`, and `per_date_comparison` (`date, count_1m, count_5m, status_1m, status_5m`) without fabricating `5m` bars from `1m` or vice versa.

## 6. Dataset Integration

`assess_dataset_readiness(dataset)` verifies `ResearchDataset` integrity via `verify_dataset_preconditions()`, inspects `dataset.manifest` without mutating the dataset, and returns a deterministic `ReadinessAssessment` linked to `dataset_id` and `sha256_fingerprint`.

## 7. Database Query & Performance Behaviour

- Uses one bounded `get_historical_bars()` query per requested timeframe plus `MarketSessionIntegrityChecker.check_date_range()` (no full-table scans, no schema changes, no writes).
- `test_19_database_read_only_verification` verified zero `market_bars` mutations on PostgreSQL with `conn.rollback()`.
- *Query limitation:* `MarketSessionIntegrityChecker.check_date_range()` queries `get_historical_bars()` per date inside the range; for multi-year ranges, a single-query batch integrity adapter could be added later if needed without changing SQL schema.

## 8. Test Results

- **Targeted Stage L6.4 suite** (`tests.test_research_coverage_readiness`): **11/11 passed** (`0.222s`, covering all 19 scenarios).
- **Full regression suite** (`unittest discover -s tests -v`): **481/481 passed** (`31.835s`, 0 failures, 0 errors, 0 skipped).

## 9. Known Limitations

- With the empty template `config/nse_calendar.json`, unpopulated dates evaluate as `UNVERIFIED` with `expected_count=None` and `missing_count=None`.
- Only `NIFTY` and `1m`/`5m` timeframes are supported.

## 10. Exact Files Created

- `src/research/coverage/__init__.py`
- `src/research/coverage/models.py`
- `src/research/coverage/coverage_analyzer.py`
- `src/research/coverage/readiness.py`
- `tests/test_research_coverage_readiness.py` (11 test methods covering all 19 scenarios)
- `docs/research/L6_4_HISTORICAL_COVERAGE_READINESS_REPORT.md`
