# QORVEX B1 End-to-End Pipeline Verification

**Pipeline:** `Kite Connect -> Collector -> Tick Validation -> Candle Generation -> PostgreSQL -> Engine API -> Desktop UI`

| Stage | Stage 1 Engineering Verification | Stage 2 Live Session Status |
|---|---|---|
| **Kite Connect** | `KiteAuthService` `--verify-only` & `KiteSessionExpiredError` verified (`exit 1`, token expired). | `PENDING_MANUAL_2FA` on Monday 08:40 IST |
| **Collector & Supervisor** | `test_collector_supervision_tick_evidence.py`, `test_feed_health_monitoring.py`, `test_recovery_runtime_integration.py`, `test_restart_and_recovery.py` pass; stale lock `logs/nifty_collector_supervisor.lock` (PID `28424`) safely handled by `start_nifty_collector_supervisor.ps1`. | `PENDING_MONDAY_START` |
| **Tick Validation & Candles** | `test_kite_ticks_and_quality.py` & `test_kite_persistence.py` verify duplicate/late-tick rejection, 1m/5m boundaries, and `is_complete=True` persistence. | `PENDING_MONDAY_TICKS` |
| **PostgreSQL (`nifty_market_ops`)** | `SELECT` & `INSERT` privileges verified (`nifty_collector`); `1,875` 1m and `375` 5m `NIFTY` bars verified. | `PENDING_MONDAY_INSERTS` |
| **Engine API (`127.0.0.1:8765`)** | PID `7112` `OK`/`IDLE`; `/api/bars`, `/api/intelligence`, `/api/decision` match PostgreSQL exact OHLC & timestamps. | `READY` |
| **Desktop UI** | `pythonw` PIDs `3056`, `28096` running; `test_dashboard_chart_and_feed_status.py` (6/6) & `test_paper_engine_process_separation.py` (7/7) pass. | `READY` |
