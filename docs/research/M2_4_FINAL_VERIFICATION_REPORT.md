# QORVEX M2.4: Final Verification Report

**Date:** 2026-12-20
**Status:** PASS WITH LIMITATIONS: a functional synthetic-only research foundation. Genuine constituent data is unavailable.

## 1. Delivered

| Path | Type |
| :--- | :--- |
| `src/breadth_intelligence/__init__.py` | New |
| `src/breadth_intelligence/models.py` | New |
| `src/breadth_intelligence/registry.py` | New |
| `src/breadth_intelligence/store.py` | New |
| `src/breadth_intelligence/analytics.py` | New |
| `src/breadth_intelligence/service.py` | New |
| `tests/test_m2_4_breadth_intelligence.py` | New |
| `docs/research/M2_4_BREADTH_INTELLIGENCE_IMPLEMENTATION.md` | New |
| `docs/research/M2_4_CONSTITUENT_SOURCES_AND_PERMISSIONS.md` | New |
| `docs/research/M2_4_FINAL_VERIFICATION_REPORT.md` | New |
| `docs/handover/QORVEX_ARCHITECTURE_AND_MODULE_MAP.md` | Path corrections only (collector → `src/integrations/kite/`; `TradeDecisionEngine` → `src/desk_ops/trade_decision_engine.py`) |
| `docs/handover/QORVEX_MASTER_PROJECT_CONTEXT.md` | Path correction only (collector → `src/integrations/kite/`) |

No existing implementation file was modified.

## 2. Focused Tests

Command: `.venv\Scripts\python.exe -m unittest -v tests.test_m2_4_breadth_intelligence` (pytest is not installed in the project venv; the suite is `unittest`-based like M2.3).

Result: **Ran 45 tests, OK** (0 failures, 0 errors, 0 skipped).

One initial failure was a fixture arithmetic error in the test itself: the fixture produced momentum 200, not the 160 the test expected. The fixture was corrected; no module code changed. The required temporal-integrity proofs map to these tests:

| Requirement | Test |
| :--- | :--- |
| Later addition absent from earlier membership | `test_constituent_added_later_absent_from_earlier_queries` |
| Removed constituent disappears at effective end | `test_removed_constituent_disappears_at_effective_end` |
| Revisions do not leak into earlier as-of | `test_later_revision_does_not_leak_into_earlier_as_of`, `test_price_duplicates_revisions_and_visibility` |
| Future prices excluded | `test_future_prices_do_not_affect_moving_averages`, `test_future_prices_excluded_from_service_calculations` |
| Missing prices never zero returns | `test_missing_and_stale_prices_never_become_zero_returns`, `test_no_valid_data_is_unavailable_not_zero` |
| Insufficient history → unavailable MA | `test_participation_and_insufficient_history` |
| Weighted contribution unavailable without authorised weights | `test_equal_weight_concentration_without_weights`, `test_weighted_contribution_requires_complete_weights`, `test_index_direction_drives_narrow_regime` |
| Synthetic excluded from genuine queries | `test_synthetic_fixtures_never_enter_genuine_queries` |
| Survivorship protection | `test_no_survivorship_bias_in_point_in_time_breadth` |

## 3. Regression Tests

Run with `NIFTY_OPS_DSN` removed from the test process only, so no test could connect to PostgreSQL.

| Suite | Result |
| :--- | :--- |
| `test_m2_1_macro_data` | 7 OK |
| `test_m2_1_1_macro_audit` | 5 OK |
| `test_m2_2_sector_intelligence` | 5 OK |
| `test_m2_3_volatility_research` | 5 OK |
| `test_m1_knowledge_library` | 3 OK |
| `test_market_sentiment` | 14 OK |
| `test_momentum_scanner` | 18 OK |
| `test_a2_1_market_regime` | 6 OK |
| `test_historical_decision_validation` | 5 OK (1 skipped: live DSN) |
| `test_a2_2_historical_regime_validation` | 3 OK, **1 error** |
| `test_nifty_intelligence_pipeline` | 3 OK, 1 skipped, **1 failure** |
| `test_trade_decision_engine` | 8 OK, **1 error** |

Root cause of the three non-passing cases:

- `test_a2_2 …test_04_real_postgres_nifty_ops_reproducible_validation` needs a live PostgreSQL connection and has no skip guard. It errors with `NIFTY_OPS_DSN is not set; refusing to connect` because PostgreSQL access was deliberately withheld. This is environmental and was not run.
- `test_nifty_intelligence_pipeline …test_04_ipc_and_ui_dashboard_and_market_intelligence_render` expects the badge text `UNAVAILABLE` but gets `DEGRADED`. This is desktop UI behaviour.
- `test_trade_decision_engine …test_07_unified_decision_state_across_screens_and_historical_distinction` fails with `KeyError: 'Current Decision'`. That label no longer exists anywhere in `src/qorvex_ui` or `src/desktop_app`.

None of these was introduced by M2.4. No file outside the new module and test imports `breadth_intelligence`, M2.4 changed no existing source file, and the UI files involved were last modified on 2026-12-19, before M2.4. They are recorded as pre-existing and were not "fixed", per the milestone rules.

## 4. Preservation and Safety Verification

| Check | Result |
| :--- | :--- |
| Git baseline | 615 entries before M2.4 |
| Git after M2.4 | 625 entries = 615 original (all unchanged) + 10 new untracked M2.4 files; 0 staged, 0 stashes, HEAD `17e3802` unchanged |
| Risk configuration SHA-256 | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` (returns `bool(REAL_EXECUTION_AVAILABLE)`) |
| Existing SQLite files | `data/compliance_audit.sqlite` (16:13:16) and `data/paper_session.sqlite` (20:30:21) have the same timestamps as the pre-M2.4 baseline. No other SQLite research database files exist on disk |
| PostgreSQL | Not accessed |
| Historical CSV | Not touched |
| Processes | No collector, supervisor, paper engine or desktop process running; nothing started or restarted |
| Lock files | Both stale locks (`nifty_collector_supervisor.lock`, `nifty_paper_engine.lock`) still present, unmodified |
| External data | No network, Kite, NSE or vendor access; no subscriptions |
| Breadth database | None created outside test temporary directories |

## 5. Genuine Data Availability

None. No authorised source exists for point-in-time NIFTY 50 membership, constituent prices or weights (see `M2_4_CONSTITUENT_SOURCES_AND_PERMISSIONS.md`). Every genuine-mode query returns `UNAVAILABLE` membership and an `UNKNOWN_STALE_OR_UNAVAILABLE` regime. No result in this milestone is market evidence.

## 6. Known Limitations

- Synthetic fixtures only; analytics are unvalidated against real NIFTY breadth.
- Returns use each constituent's own observation sequence (no exchange-calendar alignment).
- No corporate-action adjustment; weight revisions not modelled; weighted contribution is an approximation, not official index contribution.
- Three pre-existing regression failures outside M2.4 scope remain (section 3).
- Outstanding from prior work and untouched here: stale lock files and the untested collector supervision changes.

## 7. Deferred

- Genuine constituent ingestion (blocked on licensing / Zerodha confirmation and owner approval).
- Historical validation of breadth regimes on genuine data.
- Any integration with `TradeDecisionEngine`, risk, execution or the desktop UI.
- M2.5 and later milestones.
