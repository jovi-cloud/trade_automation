# Stage L6.1: Research Dataset Builder and Manifest Report

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`)

---

## 1. Architecture Implemented

Implemented an isolated, read-only `src/research/` package on top of frozen L4/L5 public interfaces with zero modifications to L4/L5 source code or database schema:

- `src/research/exceptions.py`: `ResearchError`, `UnsupportedResearchScopeError`, `InvalidResearchRangeError`.
- `src/research/models.py`: Frozen `ResearchDataset` and `ResearchDatasetManifest` dataclasses, `SUPPORTED_RESEARCH_SYMBOLS = ("NIFTY",)`, `SUPPORTED_RESEARCH_TIMEFRAMES = ("1m", "5m")`.
- `src/research/manifest.py`: Canonical serialization (`canonical_decimal_str()`, `canonical_bar_tuple()`), `compute_dataset_fingerprint()`, and `build_dataset_id()`.
- `src/research/dataset_builder.py`: `ResearchDatasetBuilder` orchestrating retrieval, deterministic sorting, L5.2 session integrity diagnostics, L5.3 candle quality validation, and SHA-256 fingerprinting.
- `src/research/__init__.py`: Public package exports.

## 2. New Files Created

- `src/research/__init__.py`
- `src/research/exceptions.py`
- `src/research/models.py`
- `src/research/manifest.py`
- `src/research/dataset_builder.py`
- `tests/test_research_dataset_builder.py` (17 tests)
- `docs/research/L6_1_DATASET_BUILDER_REPORT.md`

## 3. Existing Interfaces Reused

- `MarketDataProvider` / `PostgresMarketDataRepository.get_historical_bars(symbol, timeframe, start, end)` (`src/database/bars.py`)
- `NseMarketCalendar` (`src/market_data/calendar.py`)
- `MarketSessionIntegrityChecker.check_date_range()` (`src/market_data/session_integrity.py`)
- `CandleQualityValidator.validate_batch()` (`src/market_data/quality_validation.py`)
- `MarketBar`, `VOLUME_UNAVAILABLE` (`src/market_data/models.py`)
- `IST`, `require_aware()` (`src/market_data/session.py`)

## 4. Dataset Model and Manifest Structure

- **`ResearchDataset`**: `dataset_id`, `symbol`, `timeframe`, `start`, `end`, `bars: tuple[MarketBar, ...]`, `record_count`, `sha256_fingerprint`, `manifest`.
- **`ResearchDatasetManifest`**: `dataset_id`, `symbol`, `timeframe`, `requested_start`, `requested_end`, `actual_start`, `actual_end`, `generated_at` (separate from fingerprint), `record_count`, `source_provider`, `timezone` (`"Asia/Kolkata"`), `calendar_source`, `calendar_verified_dates`, `calendar_unverified_dates`, `session_integrity_status`, `session_integrity_reports`, `missing_intervals_count`, `missing_ranges`, `quality_is_valid`, `quality_error_count`, `quality_warning_count`, `duplicate_count`, `fingerprint_algorithm` (`"sha256"`), `sha256_fingerprint`, plus `.to_dict()`.

## 5. Canonical Serialization & Fingerprinting Specification

1. **Decimal normalization**: `canonical_decimal_str(d)` normalizes trailing zeros (`Decimal.normalize()`) and formats with `"f"` (no scientific notation, zero formatted as `"0"`), avoiding floating-point conversions.
2. **Canonical bar tuple**: `(symbol, exchange, timeframe, timestamp_ist.isoformat(), open, high, low, close, volume, volume_status, source, is_complete)`.
3. **Canonical payload**: `{"algorithm": "sha256", "version": 1, "symbol": ..., "timeframe": ..., "start": start_ist.isoformat(), "end": end_ist.isoformat(), "bars": [...]}` encoded via `json.dumps(..., sort_keys=True, separators=(",", ":"), ensure_ascii=True)`.
4. **Fingerprint & Dataset ID**: `sha256(encoded).hexdigest()` and `dataset_id = f"{symbol.lower()}-{timeframe}-{sha256_fingerprint[:16]}"`. Completely independent of `generated_at`, Python object IDs, dict insertion order, file paths, or UUIDs.

## 6. Quality and Integrity Behaviour

- Preserves all retrieved records (including duplicates and invalid OHLC rows) without silent repair or discarding.
- Surfaces `quality_is_valid`, `quality_error_count`, `quality_warning_count`, and `duplicate_count` via `CandleQualityValidator`.
- Aggregates L5.2 `SessionIntegrityReport` statuses (`UNEXPECTED_DATA` > `INCOMPLETE_DATA` > `MISSING_DATA` > `PARTIAL_SESSION` > `UNVERIFIED` > `IN_PROGRESS` > `COMPLETE` > `NOT_A_TRADING_DAY`); unverified calendar dates return `UNVERIFIED` and never silently report `COMPLETE`.

## 7. Test Results & Database Read-Only Verification

- **Targeted Stage L6.1 suite** (`tests.test_research_dataset_builder`): **17/17 passed** (`0.221s`).
- **Full regression suite** (`unittest discover -s tests -v`): **446/446 passed** (`29.825s`, 0 failures, 0 errors, 0 skipped). *(Note: during an earlier run, pre-existing L5.6.2 `test_08_to_15` in `test_recovery_runtime_integration.py` hit a transient worker-thread wait race before passing on re-run.)*
- **Database read-only verification**: `test_17_database_unchanged_after_dataset_generation` executed `ResearchDatasetBuilder` against `PostgresMarketDataRepository` on PostgreSQL and verified identical `market_bars` row counts before and after with `conn.rollback()`.

## 8. Limitations and Unresolved Issues

- Only `NIFTY` and `1m`/`5m` timeframes are supported in L6.1.
- With the empty template `config/nse_calendar.json`, `session_integrity_status` reports `UNVERIFIED` unless a populated `NseMarketCalendar` is injected.
- Multi-timeframe dataset bundling (`1m` + `5m` together) and file export (`CSV`/`JSONL` + `manifest.json`) are deferred to L6.2.
