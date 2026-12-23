# QORVEX Master Project Context

## 1. Vision & Core Pillars

QORVEX is designed as an institutional-grade NIFTY market intelligence and deterministic trading desk:
- **Institutional NIFTY Market Intelligence:** Multi-dimensional market understanding across price structure, market regime (`src/market_regime/`), macroeconomic drivers (`src/macro_data/`), sector leadership (`src/sector_intelligence/`), volatility (`src/volatility_research/`), and upcoming breadth (`M2.4`).
- **Historical Market Research:** Reproducible offline research over verified historical NIFTY bars and isolated SQLite WAL research stores (`M1`–`M3`).
- **Live Market Observation:** Real-time Kite Connect NIFTY 50 spot ingestion -> data-quality validation -> PostgreSQL persistence -> analysis pipeline -> Desktop UI.
- **Forward-Looking Conditional Scenario Analysis (Planned M3+):** Historical analogue matching, evidence-based probability estimation, explicit scenario invalidation criteria, and forecast outcome tracking.
- **Autonomous Decision-Making & Risk Governance:** Deterministic `TradeDecisionEngine` constrained by owner-approved risk bounds (`config/operator/desk_config.json`), compliance rate/algo controls (`src/compliance/`), and tamper-evident audit trails.
- **Trading Journal & Execution:** SQLite PAPER trading journal (`data/paper_session.sqlite`) and fail-closed `ExecutionGateway` (`REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`).

## 2. Four-Environment Separation

QORVEX enforces strict boundaries between four environments:

1. **Historical Research Environment** (`src/knowledge_library/`, `src/macro_data/`, `src/sector_intelligence/`, `src/volatility_research/`, `research/candidate_datasets/NIFTY 50_5minute.csv`):
   - Isolated SQLite WAL stores and offline CSV research.
   - Zero write path to live trading tables or execution.
2. **Live Market Intelligence Environment** (`src/integrations/kite/`, `src/monitoring/`, `src/market_regime/`, `nifty_market_ops` / `trading_desk` PostgreSQL):
   - Observes genuine live NIFTY index ticks and 1m/5m bars.
   - Never mixed with synthetic fixtures or unverified offline CSVs.
3. **Forward-Looking Research & Scenario Environment** (Planned M3+):
   - Conditional scenario probabilities and analogue validation using strict chronological `as_of` cutoffs.
   - Descriptive only; cannot issue orders.
4. **Trading Execution Environment** (`src/execution/`, `src/risk/`, `src/paper_trading/`, `src/desk_ops/`):
   - Strictly deterministic, owner-approved risk limits, dual safety gates disabled (`False`), and explicit operator session confirmation required.

## 3. Evidence Flow & Promotion Rules

- Research findings from Environment 1 or 3 may **never** directly alter trading decisions or risk limits.
- Promotion into the deterministic `TradeDecisionEngine` requires:
  1. Source permission verification (`AVAILABLE_AND_AUTHORISED`).
  2. Chronological out-of-sample validation without look-ahead or survivorship bias.
  3. Explicit owner approval and regression verification.
