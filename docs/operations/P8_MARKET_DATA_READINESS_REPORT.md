# QORVEX P8 Market Data Readiness Report

**Scope:** Genuine **NIFTY 50 index** market data only (`Kite Connect -> Collector -> Quality Validation -> PostgreSQL -> Trading Engine -> QORVEX UI`).  
**Safety Gates:** `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`.

## 1. Verified Current Operational State (20 December 2026, ~16:20 IST)
- **Kite Authentication (`--verify-only`):** **EXPIRED / INVALID** (`Kite Connect authentication failed: Kite access token is invalid or expired. Re-authenticate to obtain a new session.`). **Monday Blocker until manually renewed by operator via 2FA.**
- **Collector & Supervisor:** Stopped over the weekend. `logs/nifty_collector_supervisor.lock` exists from `2026-12-18T08:30:21Z` (PID `28424`, process not running); `scripts/start_nifty_collector_supervisor.ps1` safely ignores stale locks when PID is absent and refuses startup if `--verify-only` fails.
- **PostgreSQL (`nifty_market_ops` as `nifty_collector`):** Reachable (`SELECT=True`, `INSERT=True` on `market_bars`).
  - `1m` NIFTY bars: `1,875` rows, latest `2026-12-18 15:29:00+05:30`.
  - `5m` NIFTY bars: `375` rows, latest `2026-12-18 15:25:00+05:30`.
- **Paper Engine (`http://127.0.0.1:8765`):** Running (PID `7112`), `/api/health` = `OK`, `app_state = IDLE`, `session_id = None`. `/api/intelligence` reports `available = True`, `last_1m_at = 2026-12-18T15:29:00+05:30`, `last_5m_at = 2026-12-18T15:25:00+05:30`, `freshness_1m = STALE`, `freshness_5m = STALE`, `candidate_status = REJECTED`.
- **Desktop UI:** Running (`pythonw` PIDs `3056`, `28096`).
- **NSE Calendar (`config/nse_calendar.json`):** `2026-12-21` is not a holiday (regular Monday trading session).
- **NFO Options Access:** Unavailable/deferred; system operates strictly in NIFTY index-only mode.
