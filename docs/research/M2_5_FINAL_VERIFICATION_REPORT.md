# M2.5 Reproducible Dataset Builder & Quality Certification — Final Verification Report

Date: 2026-12-20. Status: **PASS WITH LIMITATIONS**, awaiting owner review. M2.6 and M3 have not been started.

The builder, quality checks, certification, reproducibility and read-only service are implemented and fully tested, so the work itself passes. The limitations are:

- No genuine dataset could be built. Every genuine source is unconfirmed, paid or absent on disk.
- Three pre-existing regression failures remain outside M2.5's scope.
- One diagnostic regression run accidentally had PostgreSQL access. It was read-only (section 4).

## 1. Files Created

All 14 files are new and untracked. No existing file was modified.

| File | Purpose |
| :--- | :--- |
| `src/research_datasets/__init__.py` | Package exports |
| `src/research_datasets/models.py` | Constants, errors, dataclasses |
| `src/research_datasets/permissions.py` | Source register, per-use gate |
| `src/research_datasets/manifest.py` | Canonical serialisation, hashes, identity |
| `src/research_datasets/adapters.py` | In-memory, CSV, M2.1–M2.4 read adapters |
| `src/research_datasets/quality.py` | Quality checks |
| `src/research_datasets/certification.py` | Purpose-specific suitability |
| `src/research_datasets/store.py` | Independent SQLite WAL store |
| `src/research_datasets/builder.py` | Builder, certify, rebuild verification |
| `src/research_datasets/service.py` | Read-only service |
| `tests/test_m2_5_research_datasets.py` | 37 focused tests |
| `docs/research/M2_5_DATASET_BUILDER_IMPLEMENTATION.md` | Architecture and builder |
| `docs/research/M2_5_DATA_QUALITY_AND_CERTIFICATION.md` | Checks, permissions, certification, CSV findings |
| `docs/research/M2_5_FINAL_VERIFICATION_REPORT.md` | This report |

## 2. Capabilities Summary

The builder documents give the full detail. In brief:

- **Permission gate before extraction.** The gate is fail-closed and per-use, and covers six distinct uses. Genuine historical rows also need `HISTORICAL_REPLAY`.
- **Provenance.** Synthetic and genuine partitions are never mixed, and synthetic data is never substituted for genuine data.
- **Point-in-time correctness.** Filtering on observation time and on `available_at` prevents look-ahead.
- **Duplicates.** Exact duplicates are collapsed and conflicting keys are excluded.
- **Quality checks.** 25 checks across six categories: structural, temporal, OHLC, volume, provenance and coverage. They include NSE-session coverage with missing, short and gap session detection and unverified calendar dates.
- **Certification.** Eight research purposes, each with explicit thresholds. Results are split into a technical status and a permission- and partition-adjusted final status.
- **Reproducibility.**
  - Hashing: canonical JSON, a SHA-256 content hash, a config hash and a source-revision fingerprint.
  - Builds: sequential, immutable versions with previous-build and reproduction links.
  - Rebuild verification can report `REPRODUCED`, `SOURCE_CHANGED`, `CONTENT_DIFFERS` or `ADAPTER_MISMATCH`, and lists differing keys.
- **Store.** Independent SQLite WAL store with `foreign_keys=ON` and `BEGIN IMMEDIATE`, bounded lock retries, atomic builds, uniqueness constraints and triggers that abort any `UPDATE` or `DELETE` on build, observation, quality, lineage, revision, certification and permission records.

## 3. Focused Tests

Command: `.venv\Scripts\python.exe -W ignore -m unittest -v tests.test_m2_5_research_datasets`, with `PYTHONDONTWRITEBYTECODE=1` and `NIFTY_OPS_DSN` removed from the process.

Result: **Ran 37 tests, OK.**

| Requirement | Test(s) |
| :--- | :--- |
| Manifest creation | `test_manifest_creation`, `test_invalid_specs_rejected` |
| Permission gates | `test_csv_source_blocked_before_extract`, `test_non_authorised_states_block`, `test_each_use_is_granted_separately`, `test_genuine_historical_requires_replay_grant`, `test_default_sources_seeded_fail_closed`, `test_permission_history_is_append_only` |
| Provenance separation | `test_synthetic_source_rejects_genuine_rows`, `test_genuine_source_rejects_synthetic_rows`, `test_partitions_are_separate`, `test_unavailable_source_is_not_filled` |
| Structural, temporal, OHLC and volume validation | `test_structural_validation`, `test_temporal_validation`, `test_ohlc_validation`, `test_volume_validation` |
| Coverage, partial sessions, missing intervals | `test_coverage_partial_sessions_and_missing_intervals`, `test_unverified_calendar_dates_flagged`, `test_no_schedule_reports_none_not_zero` |
| Revision tracking | `test_revision_tracking_and_immutable_versions`, `test_csv_adapter_file_revision_detects_changes` |
| Deterministic serialisation, stable hashes | `test_deterministic_serialisation`, `test_stable_hashes_and_config_identity` |
| Rebuild reproducibility, changed-source detection | `test_rebuild_reproducibility_and_changed_sources`, `test_csv_adapter_file_revision_detects_changes` |
| Purpose-specific suitability | `test_csv_like_findings_are_preserved`, `test_clean_synthetic_is_synthetic_only`, `test_hard_failures_reject`, `test_macro_purpose`, `test_breadth_purpose_via_breadth_adapter`, `test_sector_and_volatility_adapters_respect_upstream_permission` |
| SQLite rollback and lock retries | `test_wal_and_rollback`, `test_lock_retries_are_bounded` |
| Synthetic/genuine separation | `test_partitions_are_separate`, `test_clean_synthetic_is_synthetic_only` |
| As-of filtering, no look-ahead | `test_as_of_filtering_prevents_look_ahead`, `test_unknown_availability_excluded` |
| Read-only service, isolation | `test_service_is_read_only`, `test_module_is_isolated_from_trading_and_network` |

The first run had one failure, and it exposed a genuine module bug. When a range ended exactly at midnight, the day after the range was reported as an unverified calendar date. `quality.py` now counts a date only when it contributes expected observations. All 37 tests pass after the fix. `ReadLints` reports no issues, and one unused import was removed.

## 4. Regression Tests

Run with `NIFTY_OPS_DSN` removed from the test process:

| Suite | Result |
| :--- | :--- |
| `test_m2_4_breadth_intelligence` | 45 OK |
| `test_m2_1_macro_data` | 7 OK |
| `test_m2_1_1_macro_audit` | 5 OK |
| `test_m2_2_sector_intelligence` | 5 OK |
| `test_m2_3_volatility_research` | 5 OK |
| `test_m1_knowledge_library` | 3 OK |
| `test_market_sentiment` | 14 OK |
| `test_momentum_scanner` | 18 OK |
| `test_a2_1_market_regime` | 6 OK |
| `test_historical_decision_validation` | 5 OK (1 skipped) |
| `test_a2_2_historical_regime_validation` | 3 OK, **1 error** (`test_04_real_postgres…`: `NIFTY_OPS_DSN is not set; refusing to connect`) |
| `test_nifty_intelligence_pipeline` | 3 OK, 1 skipped, **1 failure** (`test_04_ipc_and_ui…`) |
| `test_trade_decision_engine` | 8 OK, **1 error** (`test_07_unified_decision_state…`) |

These are the same three cases recorded before M2.4. None was fixed. None is attributable to M2.5: no file outside the new package and its test imports `research_datasets`, and M2.5 changed no existing file.

**Disclosure: an accidental PostgreSQL connection.** `NIFTY_OPS_DSN` is set in this shell environment and reappeared between commands. One diagnostic re-run of the three suites above did not remove it, so `test_a2_2 …test_04` and `test_nifty_intelligence_pipeline …test_05` connected to PostgreSQL.

- **What ran.** Both tests run only read-only `SELECT`s: `load_pg_nifty_5m_bars` against `market_bars`, and `read_ops_completed_bars` / `get_historical_bars`. The pipeline test writes its journal only to a temporary directory.
- **What was not affected.** Nothing was written to PostgreSQL, and no DSN value was printed.
- **What it revealed.** In that run all 18 tests passed, including the two UI-labelled cases.

So the M2.4 report's root cause for `test_nifty_intelligence_pipeline …test_04` and `test_trade_decision_engine …test_07` was wrong. Those failures depend on whether `NIFTY_OPS_DSN` is present; they are not drift in the UI labels. They are environment-dependent, not regressions. This is recorded only; nothing was changed.

## 5. Preservation and Safety

| Check | Result |
| :--- | :--- |
| Git baseline | 625 entries before M2.5 |
| Git after M2.5 | 639 entries: the 625 originals, unchanged, plus 14 new untracked M2.5 files. 0 staged, 0 stashes, HEAD `17e3802` unchanged. No destructive git commands were used |
| Risk config SHA-256 (`config/operator/desk_config.json`) | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` (returns `bool(REAL_EXECUTION_AVAILABLE)`) |
| SQLite files | `data/compliance_audit.sqlite` (16:13:16) and `data/paper_session.sqlite` (20:30:21), unchanged. No other SQLite file exists in the repository, and M2.5 created none outside temporary test directories |
| Historical CSV | 11,217,782 bytes, mtime 19:21:20, unchanged. Never opened |
| PostgreSQL | Not modified. Read-only access in one accidental test run (section 4) |
| Processes | No collector, supervisor or paper engine running. A desktop UI (`pythonw -m src.qorvex_ui`, two processes) has been running since 15:56:18, before M2.5 began; M2.5 did not start, stop or interact with it. Nothing was restarted |
| Lock files | `nifty_collector_supervisor.lock` (2026-12-18 14:00:24) and `nifty_paper_engine.lock` (2026-12-19 23:47:30) are present and untouched |
| External access | No network, Kite, NSE or vendor access. No packages installed |
| Trading integration | None. No link to `TradeDecisionEngine`, execution, risk or the UI; enforced by `test_module_is_isolated_from_trading_and_network` |

## 6. Genuine Data Availability and Permission Limitations

**No genuine dataset was built.** Each candidate source is blocked or absent:

- **Historical NIFTY CSV.** `AVAILABLE_PERMISSION_UNCONFIRMED` with no grants, because licensing is UNKNOWN. Blocked before extraction. Its recorded findings are unchanged:
  - Technically it suits isolated price research only after the documented exclusions.
  - It is unsuitable for volume/VWAP.
  - Any certification is `PERMISSION_BLOCKED` until an owner decision grants the specific uses.
- **M2.1 macro.** Authorised, but no macro database exists on disk.
- **M2.2 sector feeds, M2.3 India VIX and Kite PostgreSQL bars.** All unconfirmed.
- **M2.4 constituent prices.** Paid subscription required.
- **Other research databases.** None of the M1 to M2.4 research databases exist on disk.

Every certification result in this milestone comes from synthetic fixtures, or from temporary test-only sources in temporary databases. None is market evidence.

## 7. Known Limitations

- No genuine data (section 6). Thresholds and checks are unvalidated against real datasets.
- `TEMP_SESSION_ALIGNMENT` and coverage depend on `NseMarketCalendar`. Dates outside verified ranges, or missing holiday entries, produce warnings or unexpected expectations rather than corrections.
- NSE schedules cover only 1m, 5m and 1d. Other intraday timeframes under the NSE policy report coverage as undetermined.
- The M2.2 sector store has no revision IDs, so rebuilds cannot prove an upstream change there (`UNREVISIONED` warning).
- The CSV adapter revisions the whole file, so any edit marks every row as changed.
- Rebuild verification needs the original adapter configuration and an authorised source at verification time.
- Volume spike and zero-ratio thresholds (50x the median, 5%) are heuristics.
- Certification statuses are research-data statements only and grant no trading authority.
- Carried forward from earlier work and untouched here: the stale lock files, the untested collector supervision changes, and the three regression cases in section 4.
