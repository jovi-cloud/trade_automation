# QORVEX A2.1 Classification Rules & Hysteresis

1. **Fail-Closed Precedence (`UNKNOWN_STALE_OR_UNAVAILABLE`):** Invalid/forming bars, stale `5m` data (`age > max_5m_age_seconds`), or insufficient `5m`/`15m` bars bypass hysteresis immediately and return `UNKNOWN_STALE_OR_UNAVAILABLE` while preserving `historical_bias` separately.
2. **Candidate Precedence:**
   - `CONFLICTING` timeframes -> `TRANSITIONAL_UNCERTAIN`
   - `BULLISH` + `HH_HL` + `ER >= 0.35` + aligned/neutral anchor + non-contracting vol -> `TRENDING_BULLISH`
   - `BEARISH` + `LH_LL` + `ER >= 0.35` + aligned/neutral anchor + non-contracting vol -> `TRENDING_BEARISH`
   - `EXPANDING` vol + sideways -> `VOLATILITY_EXPANSION`
   - `CONTRACTING` vol + non-trending -> `VOLATILITY_CONTRACTION`
   - `ER <= 0.25` + sideways -> `SIDEWAYS_RANGE`
   - Else -> `TRANSITIONAL_UNCERTAIN`
3. **Hysteresis:** Requires `persistence_bars` (default `2`) consecutive candidate matches to confirm a new regime, preventing single-candle whipsaws.
