# Stage L6.2: Deterministic Dataset Export and Verification Report

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`)

---

## 1. Export Architecture

Extended `src/research/` with deterministic export, reload, and independent fingerprint verification without modifying L4, L5, or the L6.1 fingerprint specification:

- **Package layout**: `<export_root>/<dataset_id>/` containing `manifest.json` plus `candles.csv` and/or `candles.jsonl`.
- **Overwrite protection**: `export_dataset()` rejects existing destination directories by default (`overwrite=False`) and raises `ResearchExportError`. Filesystem errors (`OSError`) raise `ResearchExportError` explicitly.
- **Independent format export**: `formats=("csv",)`, `formats=("jsonl",)`, or `formats=("csv", "jsonl")`.

## 2. CSV and JSONL Formats

- **CSV (`candles.csv`)**: UTF-8 encoding, `\n` line terminators, fixed header `symbol,exchange,timeframe,timestamp,open,high,low,close,volume,volume_status,source,is_complete`, canonical IST ISO-8601 timestamps, `canonical_decimal_str()` OHLC values, integer `volume`, explicit `volume_status`, and lowercase `"true"`/`"false"` for `is_complete`.
- **JSONL (`candles.jsonl`)**: UTF-8 encoding, `\n` line terminators, one JSON object per line with `sort_keys=True, separators=(",", ":"), ensure_ascii=True` and identical canonical fields.

## 3. Manifest Format (`manifest.json`)

Exports `ResearchDatasetManifest.to_dict()` with `indent=2, sort_keys=True, ensure_ascii=True`, preserving `dataset_id`, `symbol`, `timeframe`, `requested_start`, `requested_end`, `actual_start`, `actual_end`, `generated_at`, `record_count`, `source_provider`, `timezone`, `calendar_source`, `calendar_verified_dates`, `calendar_unverified_dates`, `session_integrity_status`, `session_integrity_statuses`, `missing_intervals_count`, `missing_ranges`, `quality_is_valid`, `quality_error_count`, `quality_warning_count`, `duplicate_count`, `fingerprint_algorithm`, and `sha256_fingerprint`.

## 4. Reload and Verification Workflow

1. `load_exported_manifest(package_dir)` validates `manifest.json` presence, JSON object structure, and required keys.
2. `load_candles_csv()` / `load_candles_jsonl()` / `load_exported_dataset()` reconstruct `MarketBar` records with exact `Decimal` precision and timezone-aware IST timestamps, rejecting malformed headers, missing columns, invalid Decimals, non-bool `is_complete`, or malformed JSONL.
3. `verify_exported_dataset(package_dir, *, formats=None)` never trusts the manifest fingerprint alone: it checks `fingerprint_algorithm == "sha256"`, validates `dataset_id == build_dataset_id(symbol, timeframe, expected_fp)`, verifies `len(bars) == manifest["record_count"]`, recomputes `compute_dataset_fingerprint(...)` from the reloaded `MarketBar` records, and returns an immutable `DatasetVerificationReport`.

## 5. Determinism & Tampering Detection Evidence

- **Determinism (`test_05_byte_for_byte_deterministic_exports`)**: Exporting datasets built at different `generated_at` timestamps produces byte-for-byte identical `candles.csv` and `candles.jsonl` files and identical `sha256_fingerprint`s.
- **Included in fingerprint**: `algorithm`, `version`, `symbol`, `timeframe`, `requested_start`, `requested_end`, and canonical `(symbol, exchange, timeframe, timestamp_ist, open, high, low, close, volume, volume_status, source, is_complete)` tuples.
- **Excluded from fingerprint**: `generated_at`, file paths, Python object IDs, and dictionary key order.
- **Tampering detection (`test_07`–`test_13`)**: Verified detection of modified candle prices, deleted lines, added/duplicated lines, malformed CSV/JSONL, missing `manifest.json`, and tampered `sha256_fingerprint` in `manifest.json`.

## 6. Test Results

- **Targeted Stage L6.1 + L6.2 suite** (`tests.test_research_export_verification`, `tests.test_research_dataset_builder`): **33/33 passed** (`0.619s`).
- **Full regression suite** (`unittest discover -s tests -v`): **462/462 passed** (`29.892s`, 0 failures, 0 errors, 0 skipped).

## 7. Limitations

- `load_exported_dataset()` / `verify_exported_dataset()` validates `candles.csv` and `candles.jsonl` against `manifest.json`; it does not re-run L5.2/L5.3 validators over reloaded bars beyond `MarketBar` construction and SHA-256 fingerprint verification.
- File exports are intended for single-timeframe `ResearchDataset` packages (`1m` or `5m`).

## 8. Exact Files Changed

- `src/research/exceptions.py` (modified — added `ResearchExportError`, `ResearchImportError`)
- `src/research/export.py` (created)
- `src/research/import_dataset.py` (created)
- `src/research/verification.py` (created)
- `src/research/__init__.py` (modified — exported L6.2 symbols)
- `tests/test_research_export_verification.py` (created — 16 test methods covering all 18 scenarios)
- `docs/research/L6_2_DATASET_EXPORT_VERIFICATION_REPORT.md` (created)
