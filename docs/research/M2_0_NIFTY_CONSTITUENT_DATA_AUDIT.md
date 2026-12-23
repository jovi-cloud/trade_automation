# QORVEX M2.0 NIFTY Constituent Data Audit

## 1. Required Fields for Point-in-Time NIFTY 50 Constituents
- Stable security identifier (ISIN / exchange token), NSE trading symbol, company name, `membership_start_date`, `membership_end_date`, historical index weight, free-float factor (where licensed), daily/intraday OHLCV, corporate-action adjustments (splits/bonuses/mergers), sector classification, and source/publication timestamp.

## 2. Current Availability & Survivorship-Bias Safeguards
- **Current Availability:** **MISSING.** Only `NIFTY` index bars exist in PostgreSQL (`instruments` count = `1`). `src/agents/momentum/` contains F&O stock scanner logic, but no historical or live NIFTY 50 constituent bars or membership history are ingested.
- **Survivorship-Bias Risk:** Using today's 50 constituents to reconstruct historical breadth for 2024–2026 introduces severe survivorship bias (omitting delisted/demoted constituents and including newly added outperformers). **QORVEX MUST NOT reconstruct historical breadth from a current constituent snapshot.**
- **Licensing:** NSE index constituent weights and point-in-time historical membership typically require NSE Indices / licensed vendor feeds (`PAID_SUBSCRIPTION_REQUIRED` or `AVAILABLE_PERMISSION_UNCONFIRMED`).
