# QORVEX A2 Volatility Intelligence Audit

## 1. Implemented Metric
- **Rolling Close-to-Close Return Standard Deviation (`volatility_pct`):** Computed in `src/options_engine/underlying.py` (lines 205–211) over `volatility_bars = 9` 5-minute closes. Used in `trade_decision_engine.py` as a single upper cap (`MAX_INDEX_VOLATILITY_PCT = Decimal("0.50")`).

## 2. Missing Volatility Capabilities
- **Candle True Range (TR):** Missing (ignores high-low intrabar range and gaps).
- **Average True Range (ATR) & Normalized ATR (%):** Missing.
- **Range Expansion / Contraction Ratio (short ATR / baseline ATR):** Missing.
- **Volatility Percentile / Historical Rank:** Missing.
- **Abnormal Price Movement / Gap Classification:** Missing beyond the single `> 0.50%` return-std cap.
