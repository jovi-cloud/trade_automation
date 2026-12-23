# QORVEX A2 Market Regime Capability Matrix

| Condition | Current Status | Existing Calculation / Threshold | Timeframe | Confidence | Known Limitations |
|---|---|---|---|---|---|
| **A. Bullish trend** | **PARTIAL** (SMA + momentum proxy) | `sma_short(3) > sma_long(8)` by `> 0.02%` AND `5-bar return > 0.05%` | `5m` only | `strength` (`0.00`–`1.00` factor ratio) | No higher-high/higher-low swing structure; 8-bar SMA (~40m) reacts to short spikes. |
| **B. Bearish trend** | **PARTIAL** (SMA + momentum proxy) | `sma_short(3) < sma_long(8)` by `< -0.02%` AND `5-bar return < -0.05%` | `5m` only | `strength` (`0.00`–`1.00` factor ratio) | No lower-high/lower-low swing structure; no ADX/directional persistence metric. |
| **C. Sideways / range-bound** | **NOT IMPLEMENTED** (falls into `NEUTRAL`) | `abs(trend_dev) <= 0.02%` or `abs(momentum) <= 0.05%` | `5m` only | `0.00` | Cannot distinguish tight consolidation from choppy wide range or false breakouts. |
| **D. Volatility expansion** | **NOT IMPLEMENTED** (only hard spike cap) | `volatility_pct > 0.50%` triggers `REJECTED` in decision engine | `5m` only | None | Close-to-close return std dev misses intrabar range/wicks and expansion rate. |
| **E. Volatility contraction** | **NOT IMPLEMENTED** | None | N/A | None | No ATR compression, range ratio, or percentile rank exists. |
| **F. Uncertain / transitional** | **PARTIAL** | `BIAS_CONFLICTING` (factors disagree) or `BIAS_NONE` (`< 2` factors / `< 10` bars) | `5m` only | `strength` / `UNAVAILABLE` | Does not model regime transition hysteresis or multi-timeframe divergence. |
