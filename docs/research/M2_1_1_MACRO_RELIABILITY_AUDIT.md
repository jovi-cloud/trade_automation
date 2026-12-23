# QORVEX M2.1.1: Macro Data Reliability & Temporal Integrity Audit

**Audit Result:** **PASS WITH LIMITATIONS**  
**M2.1 Closure Recommendation:** **APPROVE M2.1 CLOSURE** (research foundation is reliable, temporally sound, and isolated; remaining adapter live-fetch limitations are explicitly documented and fail closed).

---

## 1. Audit Scope & Safety Verification

- **Safety gates verified unchanged:**
  - `REAL_EXECUTION_AVAILABLE = False`
  - `order_mutation_enabled() = False`
  - `config/operator/desk_config.json` SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`
- **Isolation verified:** No NIFTY PostgreSQL tables (`nifty_market_ops`, `trading_desk.market_bars`), `research/candidate_datasets/NIFTY 50_5minute.csv`, or running processes (Paper Engine PID `7112`) were modified or restarted.

---

## 2. Persistence & Transaction Audit (`src/macro_data/store.py`)

- **Confirmed capabilities:**
  - SQLite WAL mode (`PRAGMA journal_mode=WAL`) is verified on initialization with bounded lock-retry (`wal_max_retries=10`, `wal_retry_delay_seconds=0.05`), raising `MacroDataError("macro_wal_init_failed:...")` on exhaustion.
  - `MacroIngestionService.ingest_observations()` wraps the entire batch (`macro_ingestion_batches`, `macro_observations`, `macro_revision_history`, `macro_quality_events`) inside a single `with conn:` + `BEGIN IMMEDIATE` transaction.
  - Partial batch failure (e.g., 1 valid observation followed by 1 invalid observation) rolls back atomically with zero partial inserts.
  - `UNIQUE(indicator_id, observation_period, revision_id)` enforces revision-level uniqueness and indexes `(indicator_id, observation_period, revision_id)`.
- **Test note resolved during audit:** In `tests/test_m2_1_1_macro_audit.py`, direct `sqlite3.Connection` context managers in tests must use `contextlib.closing(...)` on Windows so file handles are released before temporary directory cleanup.

---

## 3. Temporal Integrity Audit (`src/macro_data/ingestion.py`)

- **Confirmed capabilities (`query_as_of()`):**
  - Observations with `publication_timestamp > as_of` are excluded.
  - Multi-revision series (`PROVISIONAL` -> `REVISED` rev 2 -> `REVISED` rev 3) return the exact latest revision whose effective timestamp (`revision_timestamp` or `publication_timestamp`) is `<= as_of`, preventing look-ahead leakage of future revisions.
  - Missing/unknown `publication_timestamp` is stored as `RELEASE_UNKNOWN` (`"UNKNOWN"`) with `QUALITY_UNKNOWN_RELEASE`, never inferred from `observation_period`, and excluded by default from `query_as_of()` (`include_unknown_release=False`).
  - Historical backfills (`publication_timestamp <= as_of < retrieval_timestamp`) remain visible at `as_of` because visibility is governed by official `publication_timestamp`/`revision_timestamp`, not ingestion time.
  - Multi-frequency series (`DAILY`, `MONTHLY`, `QUARTERLY`, `EVENT`) query independently without cross-indicator contamination.

---

## 4. Official Adapter Operational Status (`src/macro_data/adapters.py`)

| Adapter | Parsing Status | Live Fetch Status | Findings & Limitations |
| :--- | :--- | :--- | :--- |
| `UsTreasuryYieldAdapter` | **Verified (Fixture + Live)** | **Operational (Read-Only)** | Parses `Date`, `10 Yr`, `2 Yr`, `3 Mo`; skips blank/missing yield cells cleanly without fabricating data; live read-only CSV fetch returned 242 rows (`2026-12-18: 4.98`). |
| `EiaCrudeOilAdapter` | **Verified (Fixture)** | **API-Key Gated (Fails Closed)** | Fails closed with `MacroSourceUnavailableError` when `EIA_API_KEY` is absent and on API `{"error": ...}` payloads. **Identified minor limitation:** `fetch_live()` currently hardcodes `facets[series][]=RBRTE` and `length=30` without pagination, so `EIA_WTI_SPOT_USD` live fetch is not yet parameterized in `fetch_live()`. |
| `RbiPolicyRateAdapter` | **Verified (Fixture)** | **Fixture-Only (Fails Closed)** | Parses structured RBI JSON payloads and preserves `RELEASE_UNKNOWN` when publication timestamp is absent. `fetch_live()` intentionally raises `MacroSourceUnavailableError` until an official automated endpoint/session export is configured. |
| `MospiMacroAdapter` | **Verified (Fixture)** | **Fixture-Only (Fails Closed)** | Parses CPI (`MONTHLY`), IIP (`MONTHLY`), and GDP (`QUARTERLY`), preserving `PROVISIONAL` and `REVISED` statuses and revision timestamps. `fetch_live()` intentionally raises `MacroSourceUnavailableError` until an official automated feed URL is configured. |

---

## 5. Ingestion Reliability & Research API (`src/macro_data/service.py`)

- **Confirmed capabilities:**
  - Repeated identical ingestion is idempotent (`duplicate_count` incremented, no duplicate rows or spurious revisions).
  - Network timeouts (`TimeoutError`), HTTP/URL errors, and malformed payloads during `ingest_live()` / `ingest_from_payload()` record `FAILED` in `macro_ingestion_batches` and `INGESTION_FAILED` in `macro_quality_events` without corrupting previously stored observations; subsequent valid retries succeed cleanly.
  - `detect_missing_periods()` records `MISSING_PERIODS` quality events without fabricating missing observations.
  - `MacroResearchService.get_freshness_and_quality_summary()` distinguishes `NO_DATA` / `NEVER_RUN` (unavailable), `UNKNOWN_RELEASE` (missing release timestamp), `retrieval_age_hours` (staleness), and `SUCCEEDED` / `FAILED` batch status with full source attribution.

---

## 6. Test Evidence

- **Focused M2.1 + M2.1.1 tests** (`tests.test_m2_1_macro_data` + `tests.test_m2_1_1_macro_audit`): **12/12 passed** (`OK`).
- **6-module regression suite** (`tests.test_m2_1_macro_data`, `tests.test_m2_1_1_macro_audit`, `tests.test_m1_2_reliability`, `tests.test_a2_2_historical_regime_validation`, `tests.test_nifty_intelligence_pipeline`, `tests.test_trade_decision_engine`): **35/35 passed** (`OK`).
