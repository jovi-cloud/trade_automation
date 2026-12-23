# QORVEX P8 Monday NIFTY Index Observation Runbook (21 December 2026)

**Objective:** Observe genuine NIFTY 50 index data end-to-end. **No real orders, no production PAPER session, no NFO options assumptions.**

| Time (IST) | Activity | Verification |
|---|---|---|
| **08:30** | Pre-market safety & DB check | Confirm `REAL_EXECUTION_AVAILABLE=False`, `order_mutation_enabled()=False`, `nifty_market_ops` reachable, Engine `/api/health` = `OK`. |
| **08:40** | Manual Kite 2FA renewal | Operator runs `.\.venv\Scripts\python.exe -m src.integrations.kite --timeout-seconds 300`, then `--verify-only` (exit `0`). |
| **08:50** | Collector startup | Run `.\scripts\start_nifty_collector_supervisor.ps1`; confirm collector `RUNNING` and waiting for `09:15` market open. |
| **09:00** | Engine & UI check | Confirm Paper Engine `IDLE` and QORVEX UI connected (`ENG: CONNECTED`, `DB HEALTHY`). |
| **09:15** | NSE market open | Confirm WebSocket `connected = true` and `accepted_ticks` incrementing. |
| **09:20–09:30** | Initial completed candles | Verify `1m` candles from `09:16` onward and `5m` candles from `09:20` onward in `nifty_market_ops.market_bars`, Engine `/api/intelligence`, and UI chart. |
| **During session** | Pipeline observation | Monitor freshness (`1m <= 120s`, `5m <= 420s`), `rejected_ticks`, reconnects, and `TradeDecisionSnapshot` consistency across screens. |
| **After 15:30** | Final bar verification | Run read-only SQL check confirming `1m` (`15:29`) and `5m` (`15:25`) bars persisted. |
| **~15:35** | Graceful shutdown | Run `.\scripts\stop_nifty_collector_supervisor.ps1` and record final observation log. |

## Structured Observation Log Template
- Observation Timestamp (IST): `__________` | Kite Auth: `__________` | Collector Status: `__________`
- Engine Health: `__________` | UI Health: `__________` | Latest 1m / 5m Bar: `__________` / `__________`
- Freshness (1m / 5m): `__________` | Rejected/Duplicate Ticks: `__________` | Interruptions/Recovery: `__________`
