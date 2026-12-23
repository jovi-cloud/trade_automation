# QORVEX M2.3: India VIX & Institutional Volatility Research Foundation — Implementation

## 1. Architecture & Isolation

`src/volatility_research/` is an independent SQLite WAL research module (`VolatilityResearchStore`) with zero write or execution links to `nifty_market_ops`, `trading_desk.market_bars`, `research/candidate_datasets/NIFTY 50_5minute.csv`, or live trading/order execution.

## 2. Data Classification Separation

Every stored VIX observation carries an explicit `data_classification`:
- `GENUINE_HISTORICAL`
- `GENUINE_LIVE`
- `DERIVED_REALISED_VOLATILITY`
- `SYNTHETIC_TEST_FIXTURE`

`VolatilityResearchStore.list_vix_observations(..., allow_synthetic=False)` and `VolatilityResearchService` exclude `SYNTHETIC_TEST_FIXTURE` by default so synthetic test fixtures can never be presented as real market observations.

## 3. Implemented Modules

- [`src/volatility_research/models.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/volatility_research/models.py)
- [`src/volatility_research/store.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/volatility_research/store.py)
- [`src/volatility_research/analytics.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/volatility_research/analytics.py)
- [`src/volatility_research/service.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/volatility_research/service.py)
- [`src/volatility_research/__init__.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/src/volatility_research/__init__.py)
- [`tests/test_m2_3_volatility_research.py`](file:///C:/Users/jovin/Projects/ai_trading_desk/tests/test_m2_3_volatility_research.py)

## 4. Analytics & Validation

- **India VIX**: Level, absolute change, percentage change, rolling change, regime classification (`LOW_VOLATILITY`, `NORMAL_VOLATILITY`, `ELEVATED_VOLATILITY`, `VOLATILITY_SHOCK`), and shock flags.
- **NIFTY Realised Volatility**: Rolling & annualised realised volatility (with explicit `sqrt(trading_days_per_year * bars_per_day)` assumption), ATR/ATR%, intraday range %, and expansion/contraction/stable states.
- **Combined & Chronological Validation**: Exact-timestamp VIX-vs-realised alignment, implied-minus-realised spread, VIX-change vs NIFTY-return correlation, and zero-look-ahead chronological train/out-of-sample validation (`ChronologicalValidationReport`).
