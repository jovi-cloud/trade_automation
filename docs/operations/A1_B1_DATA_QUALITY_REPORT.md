# QORVEX A1 + B1 Data Quality Report

## Thresholds & Rules Verified
- **1-Minute Freshness Threshold:** `120` seconds.
- **5-Minute Freshness Threshold:** `420` seconds.
- **Tick Quality:** Duplicate and late ticks are rejected and tracked (`max_rejected_ticks = 0` triggers `DATA_QUALITY_DEGRADED` without suppressing genuine alerts).
- **Candle Integrity:** Only `is_complete = True` candles are persisted (`test_kite_persistence.py`); missing candles are never fabricated (`test_restart_and_recovery.py`).
- **State Classification:** `MARKET_CLOSED` / `WEEKEND` (`nse_calendar.json`) is distinguished from `FEED_DISCONNECTED`, `FEED_STALE`, and `DATA_QUALITY_DEGRADED` (`test_feed_health_monitoring.py`, `test_dashboard_chart_and_feed_status.py`).
- **Live DB Check (`nifty_market_ops.market_bars`):** Latest `1m` (`2026-12-18 15:29+05:30`) and `5m` (`2026-12-18 15:25+05:30`) bars have valid OHLC (`L <= O, C <= H`), `Asia/Kolkata` timezone, and `is_complete = True`.
