# QORVEX P6 Monday NIFTY Index Observation Runbook

**Scope:** Genuine **NIFTY 50 index** market-data observation ONLY (`PAPER_LIVE_DATA` / read-only).  
**Strictly Out of Scope:** NFO options data (unavailable/deferred), real broker execution (`REAL_EXECUTION_AVAILABLE=False`), order mutations (`order_mutation_enabled()=False`), and production PAPER sessions.

---

## 1. Pre-Market Checklist (08:45–09:10 IST)

1. **Confirm safety gates remain disabled:**
   ```powershell
   .\.venv\Scripts\python.exe -c "from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled; print(REAL_EXECUTION_AVAILABLE, order_mutation_enabled())"
   ```
   Expected: `False False`.
2. **Renew Kite authentication manually (interactive 2FA):**
   ```powershell
   .\.venv\Scripts\python.exe -m src.integrations.kite --timeout-seconds 300
   ```
3. **Verify stored session without exposing secrets:**
   ```powershell
   .\.venv\Scripts\python.exe -m src.integrations.kite --verify-only
   ```
   Expected: Valid user profile and exchanges confirmed (`NSE`).
4. **Verify PostgreSQL & Paper Engine health:**
   - Confirm PostgreSQL is reachable and latest persisted bars from Friday, 18 December 2026 are intact.
   - Confirm `PaperEngineService` (`http://127.0.0.1:8765/api/health`) is healthy and `app_state = IDLE`.

## 2. Market-Open Observation (09:15–09:30 IST)

1. Start collector & supervisor using the established launch command (only on Monday market hours).
2. **Verify genuine NIFTY index tick arrival:**
   - Confirm WebSocket `connected = True` and `accepted_ticks` increments cleanly.
   - Confirm `last_tick_at` updates in IST with freshness < 15s.
   - Record `rejected_ticks` (`duplicate_tick`, `late_tick`) without suppressing genuine `DATA_QUALITY_DEGRADED` alerts.
3. **Verify 1m and 5m completed candles:**
   - Confirm completed 1-minute candle persists after `09:16 IST`.
   - Confirm completed 5-minute candle persists after `09:20 IST`.
   - Confirm PostgreSQL tables receive new `NIFTY` rows with Monday timestamps.
4. **Verify UI & Decision Consistency:**
   - Open QORVEX Desktop (`http://127.0.0.1:8765/`).
   - Confirm Dashboard candlestick chart, Market Intelligence, Trading Workspace, and Strategies show consistent `NIFTY 50` timestamps and `TradeDecisionSnapshot` without creating spurious decision rows on polling.

## 3. End-of-Session Verification (After 15:30 IST)

1. Stop collector cleanly and confirm shutdown accounting.
2. Verify local SQLite audit trail integrity (`AuditTrailStore.verify_integrity()`).
3. Record observed tick counts, candle counts, freshness metrics, and any `DATA_QUALITY_DEGRADED` or `FEED_DISCONNECTED` events.
