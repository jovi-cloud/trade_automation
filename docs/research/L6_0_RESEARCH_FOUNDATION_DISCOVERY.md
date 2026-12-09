# Stage L6.0: Market Data Intelligence and Research Foundation Discovery Audit

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`, 429/429 tests passed)  
**Scope:** Read-only architecture and requirements discovery for Stage L6 (NSE:NIFTY 50 research & analytics foundation; no trading strategies, indicators, signals, or execution).

---

## 1. Existing Architecture Map

```
[KiteTicker WS] ---> NiftyLiveCollector ---> LiveCandleBuilder (1m, 5m)
                             |                        |
                             v                        v
                   LiveFeedHealthMonitor     LiveCandlePersistenceWorker
                             |                        |
                             +------------+-----------+
                                          |
                                          v
[Kite Historical] -> KiteMarketDataProvider -> NiftyHistoricalReconciler -> PostgresMarketDataRepository (market_bars)
                             ^                        ^                              |
                             |                        |                              v
                     SessionRenewalWatcher     NseMarketCalendar        MarketSessionIntegrityChecker
                             ^                        ^                 CandleQualityValidator
                             |                        |                 CandleDiscrepancyComparator
                      collector_cli.py ----------------+                 OperationalFeedHealthMonitor
```

- **Ingestion & Candle Construction (L1–L3)**: `src/integrations/kite/live_feed.py` (`NiftyLiveCollector`), `ticks.py`, `live_quality.py` (`LiveFeedHealthMonitor`), `candle_builder.py` (`LiveCandleBuilder`).
- **Historical & Persistence (L4)**: `historical.py` (`KiteMarketDataProvider`), `persistence.py` (`LiveCandlePersistenceWorker`), `reconciler.py` (`NiftyHistoricalReconciler`), `src/database/bars.py` (`PostgresMarketDataRepository`), `src/database/connection.py` (`get_connection()`).
- **Quality, Calendar & Operational Health (L5)**: `src/market_data/calendar.py` (`NseMarketCalendar`), `session_integrity.py` (`MarketSessionIntegrityChecker`), `quality_validation.py` (`CandleQualityValidator`), `discrepancy.py` (`CandleDiscrepancyComparator`, `DiscrepancyTelemetryAuditor`), `src/integrations/kite/feed_health.py` (`OperationalFeedHealthMonitor`), `collector_cli.py` (`load_runtime_calendar()`, `SessionRenewalWatcher`).

---

## 2. Current Data Access Capabilities

Via `PostgresMarketDataRepository` (`src/database/bars.py`) and `MarketDataProvider` (`src/market_data/provider.py`):
- **1m & 5m historical candles**: Supported via `get_historical_bars(symbol, timeframe, start, end)`.
- **Date-range & timestamp filtering**: Inclusive `start`, exclusive `end` (`bar_time >= %s AND bar_time < %s`), ordered ascending by `bar_time`, requires timezone-aware bounds (`require_aware`).
- **Symbol-based retrieval**: Parameterized by `symbol` (uppercased, joined with `instruments` for `exchange`).
- **Timezone handling**: PostgreSQL `TIMESTAMPTZ` converted via `.astimezone(IST)` in `_bar_from_row()`.
- **Volume availability**: Preserved explicitly via `volume_status` (`AVAILABLE` / `UNAVAILABLE`) and `volume` (`0` when `UNAVAILABLE`).
- **Data completeness & missing intervals**: Stored `is_complete` flag on `MarketBar`; missing intervals and completeness diagnostics provided by `MarketSessionIntegrityChecker.check_session()` and `check_date_range()`.
- **Duplicate handling**: Protected in DB by `PRIMARY KEY (symbol, timeframe, bar_time)`; detected in batches by `CandleQualityValidator.validate_batch()`.

---

## 3. Reusable Modules and Functions

- `src/database/bars.py`: `PostgresMarketDataRepository.get_historical_bars()`, `get_instrument()`
- `src/database/connection.py`: `get_connection()`
- `src/market_data/provider.py`: `MarketDataProvider` protocol (`CsvMarketDataProvider`, `PostgresMarketDataRepository`, `SyntheticMarketDataProvider` all implement it)
- `src/market_data/models.py`: `MarketBar`, `VOLUME_AVAILABLE`, `VOLUME_UNAVAILABLE`, `TIMEFRAME_5M`
- `src/market_data/session.py`: `IST`, `TIMEFRAME_1M`, `require_aware()`
- `src/market_data/calendar.py`: `NseMarketCalendar`, `DEFAULT_CALENDAR_PATH`
- `src/market_data/session_integrity.py`: `MarketSessionIntegrityChecker`, `SessionIntegrityReport`
- `src/market_data/quality_validation.py`: `CandleQualityValidator`, `CandleQualityConfig`, `BatchValidationResult`
- `src/market_data/discrepancy.py`: `CandleDiscrepancyComparator`, `DiscrepancyTelemetryAuditor`
- `src/desk_control/dataset.py`: Existing pattern for `load_dataset_bundle()` (for agent orchestration runs; separate from L6 research datasets)

---

## 4. Data Access Limitations

1. **No read-only NIFTY research dataset builder**: `get_historical_bars()` returns raw `tuple[MarketBar, ...]` for a single `(symbol, timeframe, start, end)` with no attached integrity report, quality validation summary, calendar metadata, or content fingerprint.
2. **No multi-timeframe alignment or dataset manifest**: No standardized way to package `1m` and `5m` NIFTY bars together with session completeness and provenance.
3. **No research export layer**: No deterministic CSV/JSON/JSONL dataset exporter with accompanying metadata manifest and SHA-256 fingerprint.
4. **No analytical summary / market-structure primitives**: No reusable, strategy-free statistical/descriptive NIFTY analytics (e.g., session return distributions, range/volatility summaries, gap distributions, intraday time-of-day profiles) on top of validated `MarketBar` series.
5. **Empty calendar template**: `config/nse_calendar.json` has `verified_date_ranges: []`, so session-completeness assertions on historical dates require either an injected populated calendar or explicit `UNVERIFIED` tagging in dataset metadata.
6. **No `pandas` or `numpy` installed**: `.venv` currently has pure Python stdlib + `psycopg` (3.3.9), `kiteconnect` (5.2.2), `python-dateutil` (4.0.0), `python-dotenv` (1.2.4), `tzdata` (2026.6), `requests` (2.34.2), `Twisted` (26.10.0), `cryptography` (51.0.1).

---

## 5. Research Dataset Architecture Proposal

Create a read-only, additive `src/research/` package (keeping L4/L5 untouched):
- **`ResearchDatasetRequest`**: Immutable request (`symbol="NIFTY"`, `timeframes=("1m", "5m")`, `start`, `end`, `include_incomplete=False`, `require_verified_calendar=False`, `quality_config=None`).
- **`ResearchDataset` / `ResearchDatasetManifest`**:
  - `bars_by_timeframe: dict[str, tuple[MarketBar, ...]]`
  - `integrity_reports: tuple[SessionIntegrityReport, ...]` (from L5.2 `MarketSessionIntegrityChecker`)
  - `quality_results: dict[str, BatchValidationResult]` (from L5.3 `CandleQualityValidator`)
  - `manifest: ResearchDatasetManifest` (dataset_id, symbol, timeframes, start/end IST, source_summary, calendar_source, validation_passed, integrity_summary, bar_counts, `sha256_fingerprint`, created_at IST).
- **`ResearchDatasetBuilder`**: Dependency-injected (`repository: MarketDataProvider`, `calendar: NseMarketCalendar`, `integrity_checker`, `quality_validator`) — pure read-only construction, deterministic sorting and fingerprinting.
- **`ResearchDatasetExporter`**: Deterministic export of bars (CSV/JSONL) + companion `manifest.json` so any external tool (including Python/SQL/notebooks) can consume exact versioned snapshots without touching PostgreSQL directly.

---

## 6. Reproducibility Requirements

Every `ResearchDatasetManifest` must record:
- `dataset_id` & deterministic `sha256_fingerprint` over canonical `(symbol, timeframe, timestamp_ist, OHLC, volume, volume_status, source, is_complete)` tuples.
- `source` (`postgres_store`, `historical_csv`, etc.), `symbol` (`NSE:NIFTY 50` / `NIFTY`), `timeframes`.
- Exact IST `[start, end)` boundaries and `created_at` IST timestamp.
- Calendar source, verification status per date, and whether `require_verified_calendar` was enforced.
- L5.2 `SessionIntegrityReport` status counts and L5.3 `BatchValidationResult` error/warning counts.
- Any analytical report generated in L6 must embed the input `dataset_id` and `sha256_fingerprint` in its output metadata.

---

## 7. Analytics Foundation Proposal

- **Recommended runtime stack**: **Python stdlib (`Decimal`, `statistics`, `math`, `csv`, `json`, `hashlib`, `dataclasses`) + PostgreSQL (`psycopg`) + existing `MarketBar` / `MarketDataProvider` abstractions.**
- **Additional dependencies (`pandas` / `numpy`)**: **NOT required initially** for L6.1–L6.3. Pure Python with `Decimal` preserves exact financial precision (matching L4/L5 `MarketBar` invariants), avoids binary wheel/dependency bloat, and keeps the core research engine deterministic and zero-dependency. Optional `pandas`/`pyarrow` export adapters can be added later only if large multi-year vectorized research requires them and is explicitly approved.

---

## 8. Recommended L6 Stage Sequence

1. **L6.1: Research Dataset Builder & Manifest (`src/research/dataset.py`)**
   - Read-only `ResearchDatasetBuilder` over `MarketDataProvider` (`PostgresMarketDataRepository`), `NseMarketCalendar`, `MarketSessionIntegrityChecker`, and `CandleQualityValidator`, with deterministic `sha256_fingerprint`.
2. **L6.2: Deterministic Dataset Export & CLI (`src/research/export.py`)**
   - Export `ResearchDataset` to CSV/JSONL + `manifest.json`, plus manifest verification (re-hash & integrity check on reload).
3. **L6.3: Descriptive Market-Structure Analytics (`src/research/analytics.py`)**
   - Strategy-free, indicator-free NIFTY 50 descriptive statistics (session returns, intraday range/volatility profiles, overnight gaps, time-of-day range buckets, `1m` vs `5m` consistency) linked to `dataset_id` and `sha256_fingerprint`.
4. **L6.4: Historical Coverage & Research Readiness Diagnostic**
   - Multi-day NIFTY PostgreSQL coverage, gap, and quality summary report across date ranges to guide historical backfill before any strategy research begins.
5. **L6.5: L6 Acceptance Audit & Release Freeze**
   - Full regression verification and freeze.

---

## 9. Risks and Dependencies

- **Unpopulated NSE Calendar (`config/nse_calendar.json`)**: Until verified NSE trading dates/holidays are populated, session integrity reports for historical dates will show `UNVERIFIED` unless an explicit calendar is supplied.
- **Historical Data Coverage in PostgreSQL**: Research datasets are bounded by what has been collected/reconciled into `market_bars`; missing historical ranges must be surfaced honestly in `ResearchDatasetManifest`, never silently interpolated.
- **L4/L5 Freeze**: All L6 code must live in new modules (`src/research/`) and consume L4/L5 via public interfaces only.

---

## 10. Exact Files Inspected

- `src/database/bars.py`, `src/database/connection.py`
- `src/market_data/__init__.py`, `provider.py`, `models.py`, `calendar.py`, `session_integrity.py`, `quality_validation.py`, `discrepancy.py`
- `src/integrations/kite/feed_health.py`, `collector_cli.py`, `reconciler.py`, `historical.py`, `live_feed.py`, `persistence.py`
- `src/desk_control/dataset.py`
- `.venv` package inventory via `pip list`

---

## 11. Explicitly Excluded Features

- Individual stock scanners (beyond existing frozen `src/agents/`)
- Trading strategies, entry/exit signals, or technical indicators
- Position sizing, risk allocation, or portfolio optimization
- Broker order execution or automated trading
- Options-chain analytics
- Database schema migrations or modifications to frozen L4 (`bf89b0b`) / L5 (`d679a4b`) behavior
