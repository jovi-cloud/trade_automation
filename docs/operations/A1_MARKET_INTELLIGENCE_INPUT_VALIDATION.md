# QORVEX A1 Market Intelligence Input Validation

**Track A Status (Stage 1 Engineering Verification):** **PASS**  
**Stage 2 (Live Monday Market Session):** **PENDING_MARKET_OPEN** (Sunday weekend; Kite auth expired)

## 1. Verified Intelligence Input Path
- **PostgreSQL Source (`nifty_market_ops.market_bars`):**
  - `1m` NIFTY: `2026-12-18 15:29+05:30` (`O=25816.40`, `H=25817.70`, `L=25804.10`, `C=25805.75`, `source=kite_historical`, `is_complete=True`).
  - `5m` NIFTY: `2026-12-18 15:25+05:30` (`O=25804.15`, `H=25819.05`, `L=25801.15`, `C=25805.75`, `source=kite_historical`, `is_complete=True`).
- **Engine `/api/intelligence` (`http://127.0.0.1:8765/api/intelligence`):**
  - `available = True`, `source = POSTGRES_NIFTY_OPS (kite_historical)`, `last_close = 25805.750000`, `last_1m_at = 2026-12-18T15:29:00+05:30`, `last_5m_at = 2026-12-18T15:25:00+05:30`, `freshness_1m = STALE`, `freshness_5m = STALE`, `bias = BULLISH`, `candidate_status = REJECTED`, `rejection_reason = '5m candle data is STALE; fresh live bars required for admission'`.
- **Engine `/api/decision`:** `setup_classification = STALE_BULLISH`, `decision = None` (fails closed on stale data).
- **Test Evidence:** `test_nifty_intelligence_pipeline.py` (5/5), `test_trade_decision_engine.py` (9/9), `test_live_postgres_bars_integration.py` (6/6).
