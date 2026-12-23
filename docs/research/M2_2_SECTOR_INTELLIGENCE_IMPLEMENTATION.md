# QORVEX M2.2: Institutional Sector Intelligence Foundation — Implementation

## 1. Architecture & Isolation

`src/sector_intelligence/` is implemented as a standalone research foundation using an independent SQLite WAL database (`SectorIntelligenceStore`). It does not modify `nifty_market_ops`, `trading_desk.market_bars`, `research/candidate_datasets/NIFTY 50_5minute.csv`, or any live trading/execution component.

## 2. Implemented Modules

- [`src/sector_intelligence/models.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/sector_intelligence/models.py): Permission classifications, observation mode separation (`HISTORICAL_RESEARCH`, `GENUINE_LIVE`, `DERIVED_ANALYTICS`), quality/trend constants, `SectorDefinition`, `SectorSourcePermission`, `SectorCandle`, `SectorRelativeStrengthRow`, `SectorBreadthSummary`, and fail-closed exceptions.
- [`src/sector_intelligence/registry.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/sector_intelligence/registry.py): `DEFAULT_NSE_SECTORS` (NIFTY 50 benchmark + 9 candidate sectors: NIFTY Bank, NIFTY IT, NIFTY Auto, NIFTY FMCG, NIFTY Pharma, NIFTY Metal, NIFTY Realty, NIFTY Energy, NIFTY Financial Services) and `DEFAULT_SECTOR_SOURCE_PERMISSIONS`.
- [`src/sector_intelligence/store.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/sector_intelligence/store.py): `SectorIntelligenceStore` with `sector_registry`, `sector_source_permissions`, `sector_candles` (`UNIQUE(sector_id, timeframe, timestamp, observation_mode)`), and `sector_quality_events`.
- [`src/sector_intelligence/analytics.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/sector_intelligence/analytics.py): `compute_relative_strength_report()` calculating aligned multi-horizon returns, relative performance vs `NIFTY_50`, deterministic rankings, momentum delta, realized volatility, descriptive trend classification, leadership persistence, and breadth/participation regime.
- [`src/sector_intelligence/service.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/sector_intelligence/service.py): `SectorResearchService` read-only inspection API and `assert_source_authorised()` permission gate.
- [`tests/test_m2_2_sector_intelligence.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/tests/test_m2_2_sector_intelligence.py): Deterministic test suite.
