# QORVEX Architecture & Module Map

**Repository:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Python:** `.\.venv\Scripts\python.exe` (Python `3.13.7` on Windows)  
**UI Stack:** PySide6 + PyQtGraph  
**Databases:** PostgreSQL `18` (`trading_desk`, `nifty_market_ops`) + Independent SQLite WAL stores  

## 1. Process Separation & Core Runtime

- **Desktop UI (`src/qorvex_ui/`, `src/desktop_app/`):**
  - 10-page PySide6 institutional terminal (`Dashboard`, `Trading Workspace`, `Strategies`, `Positions & Orders`, `Trade Journal`, `Performance`, `Risk & Configuration`, `Market Intelligence`, `System & Monitoring`, `Settings`).
  - Connects to the independent Paper Engine over local HTTP IPC (`127.0.0.1:8765`) via `RemoteDeskEngineBoundary`; does **not** own the engine lifecycle.
- **Independent Paper Engine (`src/desk_ops/paper_engine_service.py`, `src/desk_ops/live_paper_app_server.py`):**
  - Runs as a separate background process (`127.0.0.1:8765`) with `EndpointResultCache`.
  - Exposes `/api/health`, `/api/snapshot`, `/api/intelligence`, `/api/decision`, and controlled PAPER lifecycle commands.
- **Collector & Supervisor (`src/integrations/kite/`, `src/monitoring/`, `scripts/start_nifty_collector_supervisor.ps1`):**
  - Ingests live Kite WebSocket NIFTY 50 spot ticks (token `256265`), validates tick quality, builds 1m/5m candles, and persists to PostgreSQL.

## 2. Verified `src/` Module Map

| Directory | Responsibility | Independence / Notes |
| :--- | :--- | :--- |
| `src/qorvex_ui/` | PySide6 10-page desktop terminal, charts, adapters, main window | UI only; communicates via `DeskEngineBoundary` |
| `src/desktop_app/` | Composition root and desktop launch wiring | Normal launch attaches to external engine |
| `src/desk_ops/` | Independent `PaperEngineService` HTTP server & `RemoteDeskEngineBoundary` | Owns engine lifecycle & caching |
| `src/desk_control/` | Desk command/state models | Shared boundary contracts |
| `src/application/` | `LivePaperApplication` orchestration & assembly | Core app coordinator |
| `src/integrations/kite/` | Kite WebSocket collector (`live_feed.py`, `collector_cli.py`), tick validation, candle builder, persistence | Live NIFTY spot only |
| `src/market_data/` | Market calendar, data models, validation and synthetic helpers | No live collector code |
| `src/monitoring/` | Feed health monitor & collector recovery supervisor | Emits operational alerts |
| `src/market_regime/` | Deterministic Market Regime Classifier v1 (`A2.1`) & validation (`A2.2`) | Index-only regime classification |
| `src/agents/` | Strategy agents (momentum, market sentiment) | Consumes NIFTY intelligence; no options assumptions |
| `src/desk_ops/trade_decision_engine.py` | `TradeDecisionEngine` evaluation | Not wired to M2.x research modules |
| `src/risk/` & `src/operational_risk/` | Deterministic risk engine, per-trade/daily bounds | Owner-approved bounds enforced |
| `src/compliance/` | Tamper-evident `AuditTrailStore`, `CentralOrderRateController`, Algo ID | P3–P7 compliance controls |
| `src/execution/` | `ExecutionGateway` (`REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`) | Fail-closed; live orders disabled |
| `src/paper_trading/` & `src/trade_journal/` | Simulated PAPER execution & SQLite trade journal (`data/paper_session.sqlite`) | Isolated from broker orders |
| `src/knowledge_library/` | Institutional Research & Knowledge Library (`M1`/`M1.2`, SQLite WAL) | Standalone research store |
| `src/macro_data/` | Official Macro Data Foundation (`M2.1`/`M2.1.1`, SQLite WAL) | Standalone research store |
| `src/sector_intelligence/` | Sector Intelligence Foundation (`M2.2`, SQLite WAL) | Standalone research store |
| `src/volatility_research/` | India VIX & Volatility Research Foundation (`M2.3`, SQLite WAL) | Standalone research store |
| `src/database/` & `src/data_pipeline/` | PostgreSQL repositories & candle persistence | Do not alter schemas without migration plan |
| `src/integrations/` | Kite Connect auth & read providers | Never expose credentials/tokens |
| `src/options_engine/` & `src/options_paper/` | Deferred options architecture | **Inactive until NFO is enabled** |

## 3. Operational Scripts (`scripts/`)

- `launch_nifty_desktop.ps1` / `launch_nifty_paper_desk.bat` — Desktop & engine launch path
- `start_nifty_paper_engine.ps1` / `stop_nifty_paper_engine.ps1` — Independent Paper Engine lifecycle
- `start_nifty_collector_supervisor.ps1` / `stop_nifty_collector_supervisor.ps1` — Collector supervisor lifecycle
- `paper_test_preflight.py`, `paper_test_connect_diagnose.py`, `paper_test_dsn_diagnose.py`, `run_operator_preflight.bat`, `s0_evidence_verify.py`, `generate_qorvex_assets.py`
