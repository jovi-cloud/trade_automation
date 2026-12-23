# QORVEX M2.0 India VIX and Volatility Data Audit

## 1. Methodology & Current Status
- **Official Methodology:** India VIX is computed by NSE from NIFTY index option bid-ask quotes across near- and next-month expiries. **It cannot and must not be reconstructed from NIFTY spot candles.**
- **Current Availability:** **MISSING.** Neither `trading_desk` nor `nifty_market_ops` stores India VIX bars.
- **Intraday & Historical Access:** Available as an NSE index instrument via Kite Connect (`NSE:INDIA VIX` spot index value) without requiring NFO options-chain permissions, subject to Kite storage clarification (`AVAILABLE_PERMISSION_UNCONFIRMED`).
- **Existing Volatility Proxy:** `src/market_regime/features.py` computes Wilder `ATR(5)` / `ATR(14)` on 5m NIFTY spot bars as realised range volatility, explicitly separate from implied volatility (India VIX).
