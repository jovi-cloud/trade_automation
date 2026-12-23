# QORVEX M0: Data Source and Dependency Register

| Data Source | Current Status | Access / Licensing Constraint | Used By Departments |
|---|---|---|---|
| **NIFTY 50 Index 1m/5m Bars** (`trading_desk`, `nifty_market_ops`) | **AVAILABLE** (historical + live when Kite 2FA active) | Private `PAPER_LIVE_DATA` storage clarification `PENDING_ZERODHA` | Dept 1, Dept 4, Dept 7, Dept 8 |
| **NSE Sector Indices** (BankNifty, IT, etc.) | **NOT_INGESTED** (tokens available via NSE instruments) | Kite Connect instrument subscription | Dept 3 |
| **NIFTY 50 Constituent OHLCV** (50 stocks) | **NOT_INGESTED** (`src/agents/momentum/` exists for F&O list) | Kite Connect subscription & rate-limit budget | Dept 2 |
| **India VIX** | **NOT_INGESTED** | Kite NSE index feed / NSE official data | Dept 4 |
| **NFO Options Chain, IV, Greeks, L2 Depth** | **BLOCKED / DEFERRED** | Zerodha NFO access unavailable; `REAL_EXECUTION_AVAILABLE=False` | Dept 6 (options/futures) |
| **Macro & FII/DII Series** (RBI, CPI, US10Y, DXY) | **NOT_IMPLEMENTED** | Official public/licensed feeds only (no scraping) | Dept 5 |
| **Authorised Research Documents** | **NOT_IMPLEMENTED** | User-supplied / public official PDFs only (no copyrighted downloads) | Knowledge Library |
