# QORVEX A2 Multi-Timeframe Analysis

## 1. Current Timeframe Usage
- **5-Minute Candles (`5m`):** Sole input to `assess_underlying()` (`src/options_engine/underlying.py`). Drives `trend`, `momentum`, `volatility_pct`, `support`, `resistance`, `bias`, and `strength`.
- **1-Minute Candles (`1m`):** Used ONLY for `last_1m_at`, `freshness_1m` (secondary confirmation in `trade_decision_engine.py`), and fallback `last_close` when 5m bars are empty. **No 1m indicators are computed.**
- **Higher Timeframes (`15m`, `1h`, `1d`):** **Not implemented** in `nifty_intelligence.py` or `trade_decision_engine.py`.

## 2. Findings
- **Timeframe Agreement / Conflict:** Not checked, because 1m and higher timeframes are not evaluated analytically.
- **Short-Term Noise:** A 3-bar vs 8-bar 5m SMA (15m vs 40m) can flip bias during minor intraday pullbacks without higher-timeframe context.
- **Causality & Look-Ahead Protection:** Verified strong. `_validate_bars()` rejects `is_complete=False` forming candles, and `decision_validation_harness.py` (`_build_causal_bars_result`) enforces `_bar_completion_time(b) <= eval_time`.
