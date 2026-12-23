# QORVEX Testing and Validation Record

## 1. Historical Reported Test Results (Pre-Handover)

The following results were recorded during completed milestones prior to this handover (not re-run during handover to avoid unnecessary full-suite runs):

| Milestone / Suite | Scope | Reported Result |
| :--- | :--- | :--- |
| **M1.2 Reliability** | Knowledge library atomic withdrawal, WAL retry, retrieval matrix | `36/36` regression tests |
| **M2.0.1 Historical Validation** | Historical data integrity & validation suite | `77/77` tests |
| **Historical Decision Validation** | Deterministic Trade Decision Engine historical evaluation | `364/364` deterministic evaluations, `77/77` tests |
| **M2.1 Focused** | `tests.test_m2_1_macro_data` | `7/7` passed |
| **M2.1.1 Focused** | `tests.test_m2_1_macro_data` + `tests.test_m2_1_1_macro_audit` | `12/12` passed |
| **M2.1 / M2.1.1 Regression** | 6-module regression (`M2.1`, `M2.1.1`, `M1.2`, `A2.2`, `nifty_intelligence`, `trade_decision_engine`) | `35/35` passed |
| **M2.2 Focused** | `tests.test_m2_2_sector_intelligence` | `5/5` passed |
| **M2.2 Regression** | 7-module regression (`M2.2` + above 6 modules) | `40/40` passed |
| **M2.3 Focused** | `tests.test_m2_3_volatility_research` | `5/5` passed |
| **M2.3 8-Module Regression** | `M2.3` + `M2.2` + `M2.1` + `M2.1.1` + `M1.2` + `A2.2` + `nifty_intelligence` + `trade_decision_engine` | `45/45` passed |

## 2. Checks Actually Executed During Handover

- `git status --short --untracked-files=all | Measure-Object -Line`
- Python runtime, safety flags (`REAL_EXECUTION_AVAILABLE= False`, `order_mutation_enabled= False`), and `config/operator/desk_config.json` SHA-256 verification (`7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`).
- Repository directory, script, and config inspection.

## 3. Known Limitations & Unvalidated Assumptions

- Live Kite sector index and India VIX ingestion are unverified in production because permanent storage/replay clarification is `PENDING_ZERODHA`.
- `EiaCrudeOilAdapter.fetch_live()` hardcodes `RBRTE` and `length=30` without pagination.
- On Windows inside a restricted network/socket sandbox, importing `src.execution` (which imports `kiteconnect` -> `twisted.internet.reactor`) requires local socket permission; pure research suites (`M2.1`, `M2.2`, `M2.3`) run without socket access.
- M2.1–M2.3 analytical modules have **not** yet been integrated into live trading decisions (`TradeDecisionEngine`), which remains strictly out of scope until M2.6/M3 validation.
