# QORVEX A2 Existing Intelligence Audit

**Mode:** Read-Only Audit & Gap Assessment (no trading logic modified).  
**Safety Gates:** `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`.

## 1. Actual Source Architecture & Data Flow
1. **Market Sentiment (`src/agents/market_sentiment/regime.py`):** `classify_regime(benchmark, breadth, config)` classifies `BULLISH`, `BEARISH`, `NEUTRAL`, or `INSUFFICIENT` from NIFTY previous-close change + F&O breadth (`advancing_percent` / `declining_percent`). In current NIFTY-index-only mode, breadth is unavailable so `sentiment_regime = None`.
2. **Underlying Context (`src/options_engine/underlying.py`):** `assess_underlying(bars, config, sentiment_regime)` consumes confirmed `5m` `MarketBar` candles (`min_bars=10`), computing:
   - `sma_short=3` vs `sma_long=8` (`neutral_band_pct=0.02%`) -> `factors["trend"]`
   - `momentum_bars=5` (`momentum_threshold_pct=0.05%`) -> `factors["momentum"]`
   - `price_vs_vwap` (`SIG_UNAVAILABLE` for NIFTY index because `volume=0`)
   - `volatility_pct`: std dev of last `9` close-to-close percentage returns
   - `support` / `resistance`: min low / max high over `levels_lookback=20` bars
3. **NIFTY Intelligence Pipeline (`src/desk_ops/nifty_intelligence.py`):** `evaluate_live_nifty_intelligence()` reads `1m` and `5m` completed bars from `nifty_market_ops.market_bars`, normalizes `NIFTY -> NIFTY 50`, runs `assess_underlying()` on **5m bars only**, and persists deduplicated history to SQLite `nifty_analysis_history`.
4. **Trade Decision Engine (`src/desk_ops/trade_decision_engine.py`):** `evaluate_trade_decision()` builds `regime = f"TREND:{intel.trend}|MOM:{intel.momentum}|VOL:{intel.volatility_pct}%"`, enforces `freshness_5m == "FRESH"`, `vol <= MAX_INDEX_VOLATILITY_PCT (0.50%)`, `strength >= MIN_CONFIRMATION_STRENGTH (0.60)`, and combines with deterministic `evaluate_risk_constraints()`.

## 2. Classification Determination
Market regime classification in the NIFTY index pipeline is **IMPLICITLY INFERRED FROM INDICATORS** (`TREND:...|MOM:...|VOL:...`), rather than an explicit structural regime classifier (Trend vs Sideways vs Expansion vs Contraction vs Transitional).
