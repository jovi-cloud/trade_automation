# QORVEX M3 — Verification Report

Date: 2026-12-20. Engine `m3.0.0`.

## Recommendation

**ACCEPTED WITH DATA LIMITATION.** The lab is implemented and verified end to end
with synthetic fixtures. The genuine NIFTY CSV remains blocked because its
permission is unconfirmed; it was not read, copied or analysed.

## Tests (isolated runner, `NIFTY_OPS_DSN` removed from the process only)

| Suite | Result |
|---|---|
| `tests.test_m3_historical_intelligence` | 33 tests, OK |
| M3 + UI + desktop + M2.1–M2.6 + market data (17 modules) | 268 tests, 2 failures (both pre-existing, below) |
| `test_research_*` (10 modules) + `test_market_data_repository` | 113 tests, OK |

Pre-existing failures (not caused by M3):

* `test_qorvex_pyside6 ... test_11_page04_positions_orders_six_zones_filtering_and_selection`:
  `'0' != 'UNAVAILABLE'`. Reproduced identically with the original, unmodified
  `main_window.py` loaded from backup.
* `test_desktop_live_telemetry ... test_genuine_telemetry_snapshot_mapping`:
  `'DISCONNECTED' != 'CONNECTED'`. This module does not import the main window or M3.

Not run (known PostgreSQL/DSN-dependent): `a2_2`, `nifty_intelligence_pipeline`,
`trade_decision_engine`.

## Test side effect to note

The pre-existing test `test_desktop_stage5_integrated_validation.test_real_composition_risk_validation_and_confirm_risk`
uses the real desktop composition and sends `paper_confirm_risk`. It appended one
`OPERATOR_APPROVAL` row (`confirm_risk_profile`, same profile and fingerprint as the
existing confirmation) to the append-only `data/compliance_audit.sqlite` at 23:00:05 IST.
No configuration, risk setting or trading state changed, and its `paper_start`
attempt was refused. The row cannot and should not be deleted. A later read-only
inspection left zero-byte `compliance_audit.sqlite-wal` and `-shm` sidecar files.
This test should be isolated from real data paths.

## Safety checks

* HEAD `17e380210d425196554ff99841e2c382a010d5a8`; staged 0; stash 0; 15 modified tracked files (unchanged set).
* Risk config hash `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged).
* `REAL_EXECUTION_AVAILABLE = False`; `order_mutation_enabled() = False`.
* CSV metadata unchanged (11,217,782 bytes, 2026-12-20 19:21:20.102).
* `paper_session.sqlite` and lock files unchanged; desktop UI processes untouched.
* `main_window.py`: 14 added lines only, versus backup SHA-256 `2551D077…9415`.
