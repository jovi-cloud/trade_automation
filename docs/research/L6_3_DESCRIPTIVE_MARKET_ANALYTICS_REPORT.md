# Stage L6.3: Descriptive NIFTY Market-Structure Analytics Report

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`)

---

## 1. Analytics Architecture

Implemented a strategy-independent, read-only `src/research/analytics/` package operating strictly on supplied `ResearchDataset` objects (never querying PostgreSQL directly):

- `src/research/analytics/models.py`: Immutable dataclasses (`AnalyticsMetadata`, `DescriptiveStats`, `SessionReturnsReport`, `RangeProfilesReport`, `OvernightGapsReport`, `TimeOfDayReport`, `VolatilityProfilesReport`).
- `src/research/analytics/_common.py`: `verify_dataset_preconditions()` (recomputes SHA-256 fingerprint before every calculation), `compute_descriptive_stats()`, `group_verified_sessions()`, and `build_metadata()`.
- `src/research/analytics/session_returns.py`: `analyze_session_returns()`.
- `src/research/analytics/range_profiles.py`: `analyze_range_profiles()`.
- `src/research/analytics/overnight_gaps.py`: `analyze_overnight_gaps()`.
- `src/research/analytics/time_of_day.py`: `analyze_time_of_day()`.
- `src/research/analytics/volatility_profiles.py`: `analyze_volatility_profiles()`.
- `src/research/analytics/__init__.py`: Public analytics exports.

## 2. Calculations & Formulas

- **Session Returns**: `abs_change = session_close - session_open`, `pct_return = abs_change / session_open`. Counts positive (`> 0`), negative (`< 0`), unchanged (`== 0`), plus `mean`, `median`, `min`, `max`, `std_dev`.
- **Range Profiles**: `daily_range = max(high) - min(low)`, `range_pct_of_open = daily_range / session_open`, distributed into caller-supplied `bucket_thresholds` (`<= t_0`, `(t_i, t_{i+1}]`, `> t_last`).
- **Overnight Gaps**: Between verified consecutive trading days, `abs_gap = curr_open - prev_close`, `pct_gap = abs_gap / prev_close`.
- **Time-of-Day Distribution**: Groups bars by `offset_minutes = (bar_ts - expected_open) // interval_minutes` (default `15`), computing `abs_move = abs(close - open)`, `pct_move = abs_move / open`, and `bar_range = high - low`.
- **Volatility Profiles**: Across adjacent in-session bars (`delta == 1m` or `5m`), `cc_return = (close_i - close_{i-1}) / close_{i-1}`, reporting `mean_abs_cc_return`, `cc_return_std_dev`, and `mean_bar_range_pct = mean((high - low) / open)`.

## 3. Session-Boundary & Missing-Data Treatment

- **Verified sessions only**: `group_verified_sessions()` checks `dataset.manifest.session_integrity_reports`. Unverified dates (`verification_status != "VERIFIED"`) and, when `require_complete_sessions=True`, incomplete sessions (`status != "COMPLETE"`) are excluded and recorded in `metadata.excluded_sessions` and `metadata.records_excluded`.
- **Overnight gap transitions**: `analyze_overnight_gaps()` checks `NseMarketCalendar` for every date between `prev_date` and `curr_date`; weekends and verified holidays are valid non-trading bridges, whereas missing trading days or unverified intervening dates are excluded in `excluded_transitions`.
- **Special sessions**: `analyze_time_of_day()` anchors offsets to each session's `expected_open`, supporting special and Muhurat hours.
- **No silent gap filling**: Missing candles are never filled; `analyze_volatility_profiles()` excludes cross-gap bar pairs and increments `transitions_excluded_for_gaps`.

## 4. Statistical Assumptions & Decimal Arithmetic

- `mean`, `median`, `minimum`, and `maximum` are computed in exact `Decimal` arithmetic (`compute_descriptive_stats()`).
- Standard deviation uses `statistics.stdev` (sample `N - 1` denominator) over `float(v)` for `sqrt` when `N >= 2`, returning `None` when `N < 2`.
- Empty samples return `None` for summary statistics rather than `0`.

## 5. Dataset Traceability

Every report carries `AnalyticsMetadata` with `dataset_id`, `dataset_fingerprint`, `symbol`, `timeframe`, `calculation_name`, `parameters`, `records_used`, `records_excluded`, `excluded_sessions`, and `calculated_at` (which does not affect computed values).

## 6. Test Results

- **Targeted Stage L6.1–L6.3 suite** (`tests.test_research_analytics`, `tests.test_research_export_verification`, `tests.test_research_dataset_builder`): **41/41 passed** (`0.534s`).
- **Full regression suite** (`unittest discover -s tests -v`): **470/470 passed** (`30.143s`, 0 failures, 0 errors, 0 skipped).

## 7. Known Limitations

- Session-level analytics require verified calendar sessions (`INTEGRITY_COMPLETE` by default); dates in an unpopulated `config/nse_calendar.json` are excluded as `unverified_calendar:UNVERIFIED` until a populated calendar is supplied.
- Sample standard deviation converts `Decimal` values to IEEE-754 `float` via `statistics.stdev()`.

## 8. Exact Files Created

- `src/research/analytics/__init__.py`
- `src/research/analytics/models.py`
- `src/research/analytics/_common.py`
- `src/research/analytics/session_returns.py`
- `src/research/analytics/range_profiles.py`
- `src/research/analytics/overnight_gaps.py`
- `src/research/analytics/time_of_day.py`
- `src/research/analytics/volatility_profiles.py`
- `tests/test_research_analytics.py` (8 test methods covering all required scenarios)
- `docs/research/L6_3_DESCRIPTIVE_MARKET_ANALYTICS_REPORT.md`
