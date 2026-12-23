# QORVEX P8 Collector Operational Checklist

**Start Script:** `.\scripts\start_nifty_collector_supervisor.ps1`  
**Stop Script:** `.\scripts\stop_nifty_collector_supervisor.ps1`

## Pre-Start & Runtime Checks
1. **Authentication Gate:** `start_nifty_collector_supervisor.ps1` runs `--verify-only` and refuses to start if Kite session is expired.
2. **Lock Handling:** `logs/nifty_collector_supervisor.lock` prevents duplicate running supervisors; stale locks from dead PIDs are safely bypassed on start and cleaned on stop without manual deletion.
3. **Persistence & Quality:** `LiveCandlePersistenceWorker` writes only `is_complete=True` 1m and 5m `NIFTY` bars to `nifty_market_ops.market_bars`. Duplicate and late ticks are rejected cleanly (`max_rejected_ticks = 0` quality threshold preserved).
4. **Supervision & Cadence:** Default status cadence `5.0s`, `tick_stale_after_seconds = 15`, bounded restarts (`MaxRestarts = 5`), startup evidence grace and candle-boundary grace prevent false `5m_candle_stale` triggers.
5. **Graceful Shutdown:** Run `.\scripts\stop_nifty_collector_supervisor.ps1` after `15:35 IST` and verify `final_status` in `logs/nifty_collector_status.jsonl` reports `shutdown_clean = true` and `persistence_shutdown_clean = true`.
