# QORVEX A2.1 Feature Calculation Specification

1. **Swing Structure (`detect_confirmed_swings`):** Causal pivot detection (`left_bars=2`, `right_bars=2`). A pivot at index `i` is confirmed only once `i + right_bars` completes (`confirmed_at = bars[i + right_bars].timestamp`), preventing look-ahead and repainting. Classifies `HH_HL`, `LH_LL`, `MIXED`, or `INSUFFICIENT`.
2. **Directional Efficiency Ratio (`compute_efficiency_ratio`):** `ER = |close_t - close_{t-n}| / sum(|close_k - close_{k-1}|)` clamped to `[0, 1]` over `efficiency_lookback = 10`.
3. **True Range (`compute_true_ranges`):** First bar uses `High - Low`; subsequent bars use `max(H - L, |H - prev_C|, |L - prev_C|)`.
4. **Average True Range (`compute_atr_series`):** Wilder smoothing after `period`-bar SMA warm-up (`None` during warm-up). Computed separately on `5m` (`atr_short=5`, `atr_long=14`) and `15m`.
5. **Volatility Ratio (`atr_ratio = atr_short / atr_long`):** `>= 1.30` -> `EXPANDING`, `<= 0.75` -> `CONTRACTING`, else `NORMAL`.
