# QORVEX A2 Market Regime Intelligence v1 Proposal

**Design Principle:** Deterministic, causal, explainable, and strictly separated from trade-setup selection and order execution.

## 1. Proposed Architecture
- **Inputs & Timeframes:** Confirmed `5m` bars (primary structure, `min_bars >= 30`), `15m` or aggregated `5m->15m` bars (higher-timeframe anchor), and `1m` bars (execution/freshness confirmation only — never overrides higher-timeframe regime).
- **Deterministic Features:**
  - **Trend Structure:** Swing HH/HL vs LH/LL count + normalized EMA/SMA slope + directional efficiency ratio (`|close_t - close_{t-n}| / sum(|delta_close|)`).
  - **Volatility:** True Range (`TR`), `ATR(14)` as `% of close`, and `ATR_ratio = ATR(5) / ATR(20)` for expansion/contraction.
- **Regime Categories:** `TRENDING_BULLISH`, `TRENDING_BEARISH`, `SIDEWAYS_RANGE`, `VOLATILITY_EXPANSION`, `VOLATILITY_CONTRACTION`, `TRANSITIONAL_UNCERTAIN`, `UNKNOWN_STALE_OR_UNAVAILABLE`.
- **Confidence & Hysteresis:** Deterministic confidence `[0.00, 1.00]` from feature agreement + minimum-persistence hysteresis (`N` consecutive 5m bars) to prevent single-bar flip-flops.
- **Stale / Unavailable Handling:** Any stale/missing/incomplete input MUST emit `UNKNOWN_STALE_OR_UNAVAILABLE` as the current regime/setup (never `STALE_BULLISH`), storing any prior historical bias in a separate `historical_bias` field.
- **Integration Boundary:** Regime v1 outputs `RegimeContext` as read-only context consumed by `trade_decision_engine.py`; it never directly authorises orders or mutates risk limits.
