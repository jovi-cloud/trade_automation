# QORVEX A2.1 Multi-Timeframe Implementation

**Module:** `src/market_regime/timeframe.py` (`aggregate_5m_to_15m`)

- **Primary Timeframe:** `5m` completed candles (`validate_completed_5m_bars()`).
- **Secondary Timeframe:** `15m` completed candles derived strictly from 3 consecutive completed `5m` bars (`+0m`, `+5m`, `+10m`) within the same `Asia/Kolkata` trading date.
- **Safety:** Skips incomplete `15m` buckets, rejects forming `5m` bars, never fabricates missing candles, and never crosses session boundaries.
- **Conflict Detection:** `_timeframe_agreement()` explicitly outputs `ALIGNED`, `CONFLICTING` (5m vs 15m opposite directions -> `TRANSITIONAL_UNCERTAIN`), `NEUTRAL_ANCHOR`, or `UNAVAILABLE`.
