# QORVEX M2.0 Sector Data Audit

## 1. Priority NSE Sectoral Indices for NIFTY 50 Context
- `NIFTY BANK` (Financials/Banking weight), `NIFTY IT`, `NIFTY FIN SERVICE`, `NIFTY AUTO`, `NIFTY PHARMA`, `NIFTY METAL`, `NIFTY ENERGY`, `NIFTY FMCG`, `NIFTY REALTY`.

## 2. Current State & Gaps
- **Current Availability:** **MISSING.** Zero sector index bars or sector classification tables exist in `trading_desk` or `nifty_market_ops`.
- **Available Path:** NSE sector index spot quotes/historical bars via Kite Connect NSE index tokens (subject to Kite historical/storage clarification), or official NSE daily index reports (subject to NSE terms).
- **Classification Changes:** Sector mappings and constituent weights change over time; point-in-time `effective_from` / `effective_to` dates are required in the target schema.
