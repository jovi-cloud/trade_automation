# QORVEX A2.2 Historical Dataset & Provenance Report

## Available Genuine NIFTY 5m Data
1. **`trading_desk.market_bars`** (`NIFTY`, `5m`, `is_complete=true`): `54,170` bars across `724` NSE sessions (`2024-01-01 09:15 IST` to `2026-12-10 09:50 IST`).
   - **Training/Calibration Split:** `2026-11-02` to `2026-11-30` (`1,425` bars, `1,083` evaluation samples).
   - **Out-of-Sample Split A:** `2026-12-01` to `2026-12-10` (`533` bars, `399` evaluation samples).
2. **`nifty_market_ops.market_bars`** (`NIFTY`, `5m`, `is_complete=true`): `375` bars across `5` complete NSE sessions (`2026-12-14 09:15 IST` to `2026-12-18 15:25 IST`).
   - **Out-of-Sample Split B:** `2026-12-14` to `2026-12-18` (`375` bars, `285` evaluation samples).

## Exclusions & Limitations
- First `18` bars of each session are excluded from evaluation (`start_index=18`) to allow causal warm-up without fabricating history.
- No NFO/options data is used.
