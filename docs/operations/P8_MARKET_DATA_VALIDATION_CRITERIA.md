# QORVEX P8 Market Data Validation Criteria & Read-Only Queries

## 1. Candle & Freshness Criteria
- **1-Minute Candles:** Symbol `NIFTY`, `Asia/Kolkata` (`+05:30`), valid OHLC (`low <= open, close <= high`), `is_complete = True`, freshness threshold `<= 120s`.
- **5-Minute Candles:** Aggregated on exact 5m boundaries from underlying 1m/ticks, `is_complete = True`, no premature finalisation or fabricated bars, freshness threshold `<= 420s`.
- **State Distinction:** `FeedHealthMonitor` + `nse_calendar.json` distinguish `MARKET_CLOSED` / `WEEKEND` from `FEED_DISCONNECTED`, `FEED_STALE`, and `DATA_QUALITY_DEGRADED` (`rejected_ticks > 0`). Stale 5m data fails closed (`candidate_status = REJECTED`).

## 2. Read-Only Monday PostgreSQL Verification Queries
```powershell
.\.venv\Scripts\python.exe -c "from src.monitoring.nifty_ops_connection import connect_nifty_ops;
with connect_nifty_ops() as conn, conn.cursor() as cur:
    for tf in ('1m', '5m'):
        cur.execute('SELECT count(*), max(bar_time) FROM market_bars WHERE symbol=%s AND timeframe=%s AND is_complete=true', ('NIFTY', tf))
        print(tf, cur.fetchone())"
```
