# QORVEX M2.1: Official Macroeconomic Data Foundation — Implementation

## 1. Architecture & Isolation

`src/macro_data/` is implemented as a standalone research data foundation using an independent SQLite WAL database (`MacroDataStore`). It has **no** dependency on `nifty_market_ops`, `trading_desk.market_bars`, `research/candidate_datasets/NIFTY 50_5minute.csv`, or live execution components.

## 2. Implemented Modules

- [`src/macro_data/models.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/macro_data/models.py): Domain dataclasses (`MacroSource`, `MacroIndicator`, `MacroObservationInput`, `MacroObservation`, `MacroIngestionSummary`), frequency/quality constants, `RELEASE_UNKNOWN`, and exception hierarchy (`MacroDataError`, `MacroSourceUnavailableError`, `MacroValidationError`).
- [`src/macro_data/store.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/macro_data/store.py): Independent SQLite WAL store with 6 tables (`macro_sources`, `macro_indicators`, `macro_observations`, `macro_ingestion_batches`, `macro_revision_history`, `macro_quality_events`) and transient lock retry logic.
- [`src/macro_data/adapters.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/macro_data/adapters.py): `MacroSourceAdapter` protocol and official adapters (`UsTreasuryYieldAdapter`, `EiaCrudeOilAdapter`, `RbiPolicyRateAdapter`, `MospiMacroAdapter`), plus `register_default_m2_1_catalog()`.
- [`src/macro_data/ingestion.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/macro_data/ingestion.py): `MacroIngestionService` providing unit/frequency validation, SHA-256 observation checksums, idempotent duplicate prevention, non-overwriting revision tracking, missing-period detection, fail-closed batch logging, and point-in-time `query_as_of()`.
- [`src/macro_data/service.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/macro_data/service.py): `MacroResearchService` read-only inspection API (`get_indicator_catalog()`, `get_indicator_history()`, `get_revision_history()`, `get_freshness_and_quality_summary()`).
- [`tests/test_m2_1_macro_data.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/tests/test_m2_1_macro_data.py): Deterministic unit and integration test suite.

## 3. Temporal & Look-Ahead Bias Controls

Every observation separates:
- `observation_period`: Economic period the value describes.
- `publication_timestamp`: Official release timestamp (or `UNKNOWN`).
- `retrieval_timestamp`: UTC timestamp when QORVEX ingested the record.
- `revision_timestamp`: Official revision timestamp when superseded.

`MacroIngestionService.query_as_of(indicator_id, as_of)` enforces point-in-time visibility:
1. Observations with `publication_timestamp > as_of` are excluded.
2. Observations with `publication_timestamp == 'UNKNOWN'` are excluded by default (`include_unknown_release=False`).
3. For revised observations, only revisions with `effective_timestamp <= as_of` are eligible, returning the latest revision known at `as_of`.
