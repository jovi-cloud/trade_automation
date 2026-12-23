# L9.1: Existing System Audit & Strategy Hypothesis Register

**Date:** 2026-12-09  
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Programme:** L9 — Strategy Hypothesis Formulation & Controlled Backtesting Architecture  
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`) | L8 Closed (`L8.13`)  
**Status:** **READ-ONLY AUDIT & REGISTER** (no code, test, config, schema, or database modifications)

---

## 1. Executive Summary
A read-only audit of the AI Trading Desk repository confirms that **data ingestion, quality validation, calendar governance, dataset management, and descriptive statistical research (L4–L8) are mature and reusable**, whereas **strategy backtesting, execution simulation, Indian brokerage/slippage modelling, historical NIFTY options data, and trade-journal persistence do not yet exist**. Existing desk agents (`MarketSentimentAgent`, `MomentumScanner`, `TradeCandidateEvaluator`) target an F&O equity watchlist rather than `NSE:NIFTY 50` index/options strategies. This document establishes a falsifiable **Strategy Hypothesis Register (`L9-H-01` through `L9-H-07`)** grounded in L8 empirical findings, defines L9 backtesting standards, maps the user's provisional ₹10,000 risk configuration, and scopes **L9.2** to a controlled, index-level backtesting engine & cost/risk simulator.

---

## 2. Actual Component Inventory (Verified Read-Only)

| Component | Actual Location | Current Functionality | Test Evidence | Dependencies | Known Limitations | Reusable for L9? |
|---|---|---|---|---|---|---|
| **Backtesting Engine & Execution Simulator** | *Not present* (`0` matches in `src/`) | Missing | `—` | L6 datasets, Risk Engine, Cost model | No bar-by-bar order/fill/stop/target simulator exists | **Missing (Build in L9.2)** |
| **Commission & Slippage Model** | `TradeCosts` in `src/risk/config.py`; `calculate_pnl()` in `src/risk/engine.py` | Accepts caller-supplied `transaction_costs` and `slippage` `Decimal`s | Covered in `tests/test_risk_engine.py` | `Decimal` | No NSE fee schedule (brokerage, STT, exchange, SEBI, GST, stamp) or slippage model | **Partial (Extend in L9.2)** |
| **Risk Engine v1** | `src/risk/config.py`, `src/risk/engine.py`, `src/risk/errors.py` | Position sizing (`quantity: int`), target R:R, `max_trades_per_day=3`, `calculate_pnl`, `apply_realized_pnl` | `tests/test_risk_engine.py` (passed in full suite) | `zoneinfo`, `Decimal` | Defaults to `₹200,000` equity / `0.5%` risk; equity-share centric (`int` qty); no hard ₹ daily loss cap (`₹400`) or options lot sizing | **Yes (Extend for L9)** |
| **Historical Market Data & PostgreSQL** | `src/integrations/kite/historical.py`, `src/database/bars.py`, `src/database/schema.sql` | Stores/loads `NSE:NIFTY 50` `1m` (`270,804` rows) and `5m` (`54,162` rows); `kite_historical` precedence; `volume_status` | `test_market_data_repository.py`, `test_kite_historical.py` | PostgreSQL, `psycopg`, `kiteconnect` | `NIFTY` volume is `UNAVAILABLE`; `2026-08-03..12-04` `15:15–15:29` zero-range anomaly; no options data | **Yes (Core Data Layer)** |
| **NIFTY `1m`/`5m` Datasets & L6** | `src/research/` (`dataset_builder.py`, `export.py`, `verification.py`, `coverage/`) | Builds immutable SHA-256 `ResearchDataset`s with L5 calendar/integrity/quality readiness gates | `test_research_dataset_builder.py`, `test_research_export_verification.py`, `test_research_coverage_readiness.py` | L5 calendar, `PostgresMarketDataRepository` | `250,000`-row execution cap in L7.4; `1m` partitioned annually; `READY_WITH_LIMITATIONS` | **Yes (Directly Reusable)** |
| **L7 `ResearchLabService`** | `src/research/lab/` (`workflow.py`, `protocol.py`, `executor.py`, `stats_engine.py`, `store.py`) | Question workspace, hypotheses, frozen protocols, deterministic AST execution, block bootstrap, Holm/BH tests | `52/52` passed across 6 L7 test files (`3.690s`) | L6 datasets, local JSON/JSONL store | Single-timeframe, single-session AST scope (blocks `D9`–`D12`); not a stateful trade/position simulator | **Yes (Provenance & Stats)** |
| **Market Sentiment Agent** | `src/agents/market_sentiment/` (`agent.py`, `regime.py`, `breadth.py`) | Deterministic NIFTY benchmark + F&O breadth regime classification | `tests/test_market_sentiment.py` | F&O universe bars + benchmark | Requires F&O stock breadth unavailable in NIFTY-only DB | **No (F&O Equity Scope)** |
| **Momentum Scanner** | `src/agents/momentum/` (`scanner.py`, `metrics.py`, `prepare.py`, `rank.py`) | Scans F&O universe `09:45–10:00 IST` using `pct_change` and `relative_volume` | `tests/test_momentum_scanner.py` | F&O universe bars + volume | Explicitly excludes `NIFTY` benchmark from scan; requires volume | **No (F&O Equity Scope)** |
| **Trade Candidate Evaluator** | `src/agents/candidate_evaluator/` (`evaluator.py`, `dimensions.py`, `classify.py`) | Classifies `WatchlistCandidate` + `MarketSentimentResult` | `tests/test_candidate_evaluator.py` | Scanner + Sentiment outputs | Coupled to F&O equity scanner outputs | **No (F&O Equity Scope)** |
| **Trade Desk Orchestrator & Daily Desk Service** | `src/orchestration/orchestrator.py`, `src/application/service.py`, `src/database/desk_reports.py` | Coordinates Sentiment -> Scanner -> Evaluator -> `desk_reports` + `agent_runs` DB persistence | `test_trade_desk_orchestrator.py`, `test_daily_desk_service.py` | PostgreSQL `desk_reports`, `agent_runs` | Orchestrates F&O equity scan reports, not backtest runs | **Pattern Reusable Only** |
| **PostgreSQL Schema & Trade Journal** | `src/database/schema.sql`, `migrations/002..004` | Defines `instruments`, `market_bars`, `agent_runs`, `trade_signals`, `trades`, `trade_events`, `desk_reports`, `desk_jobs` | `test_desk_reports_repository.py`, `test_desk_jobs_repository.py` | PostgreSQL | `trade_signals`, `trades`, `trade_events` tables exist in SQL, **but no Python trade-journal repository/reporting module exists** | **Schema Reusable; Code Missing** |

*Latest Full-Suite Evidence:* `532/533` passed in `unittest discover -s tests` (`BypassSandbox: true`), with 1 timing-sensitive test (`test_08_to_15_session_renewal_lifecycle_and_provider_token_reload`) passing `5/5` standalone and `15/15` repeated.

---

## 3. L8 Evidence-to-Hypothesis Mapping
- **D1 (`L8-Q-D1-01`):** No unconditional open-to-close drift (`-0.0228%` vs `-0.0071%`, `p = 0.7532`) → **rules out** naive buy-and-hold intraday drift strategies.
- **D2 (`L8-Q-D2-01`) & D3 (`L8-Q-D3-01`):** Opening `09:15–10:00 IST` has `+70–83%` wider `5m` bars (`d = 1.22–1.57`) and `09:15–09:45 IST` captures `51.8%–53.6%` of daily range → motivates **both** opening-range breakout (`L9-H-01`) and opening-range fade (`L9-H-03`) tests, without assuming either is profitable.
- **D4 (`L8-Q-D4-01`) & D5 (`L8-Q-D5-01`):** Right-skewed ranges, clustering (`lag1 = 0.40–0.54`), and elevated `30m` range after top-decile bars (`> 39.20` pts, `d = 0.92`, `p_adj = 0.00400`) with `91%–95%` contraction vs the spike bar → supports **volatility-regime conditioning (`L9-H-02`)**, NOT directional prediction.
- **D7 (`L8-Q-D7-01`), D7-02 (`L8-Q-D7-02`) & D6 (`L8-Q-D6-01`):** Narrow-body (`< 0.25`) transitions (`11/12` null) and 3-bar directional runs (`~50/50` in `2026`) show no reliable next-bar directional edge → **do not promote** `D7-02` or `D6` into standalone strategy hypotheses.

---

## 4. Prioritised Strategy Hypothesis Register (`NSE:NIFTY 50`)

### Group A: Directly Motivated by L8 Findings (Index-Signal Level)

| Field | `L9-H-01`: Opening 30m Range (`09:15–09:45`) Breakout | `L9-H-02`: Post-Top-Decile (`D5`) Volatility-Conditioned Range Expansion |
|---|---|---|
| **L8 Evidence** | `D2` (`B1` `+70–83%` range), `D3` (`~52–54%` daily range in first `30m`) | `D5` (`d = 0.92` `30m` range elevation after `> 39.20` pt `5m` bar), `D4` (`lag1 = 0.40–0.54`) |
| **Behaviour Investigated** | Directional continuation after `5m` close breaks `09:15–09:45` High/Low | Whether conditioning `L9-H-01` (or intraday breakouts) on prior `> 39.20` pt volatility regime alters net expectancy |
| **Instrument & Timeframe** | `NSE:NIFTY 50` index (`5m`, `1m` for intra-bar stop/target ordering checks) | `NSE:NIFTY 50` index (`5m`) |
| **Entry Condition** | First `5m` bar after `09:45` closing strictly above `OR_High` (LONG) or below `OR_Low` (SHORT) before `14:00 IST` | Same breakout trigger conditioned on at least one `bar_range > 39.20` pts in prior 6 bars (`D5` active) vs inactive |
| **Exit / Stop / Target** | Stop: opposite `OR` bound or `1×` `OR_Width`; Target: `1R` / `1.5R` / `EOD 15:10 IST` (pre-registered); flat by `15:10 IST` | Stop: `1×` trigger bar range or `ATR`; Target: `1R` / `1.5R` / `EOD 15:10 IST` |
| **Time Restrictions** | Entries `09:45–14:00 IST`; hard exit `15:10 IST` (**excludes `15:15–15:29` zero-range anomaly**) | Entries `09:45–14:00 IST`; hard exit `15:10 IST` (**excludes `15:15–15:29` anomaly**) |
| **Required Data** | OHLC (`5m`, `1m`), `is_complete`, verified `NseMarketCalendar` | OHLC (`5m`), `is_complete`, `P90_exp = 39.20` frozen threshold |
| **Execution & Costs** | Next-bar open fill (`t+1`); explicit brokerage + STT + taxes + configurable slippage (points/bps) | Next-bar open fill (`t+1`); explicit costs & slippage |
| **Risk Controls** | Max 3 trades/day; max ₹100 risk/trade; max ₹400 daily loss incl. costs | Max 3 trades/day; max ₹100 risk/trade; max ₹400 daily loss incl. costs |
| **Confounders & Look-Ahead** | `D1` zero session drift; `D3` `52–54%` range already spent by `09:45`; intra-bar stop-vs-target order | `~40%` of `D5` events occur in `B1` (`09:15–10:00`); `91–95%` contraction after spike bar |
| **Exp / Conf Splits** | Exploratory: `2024-01-01`–`2025-12-31` (`492` sess); Confirmation: `2026-01-01`–`2026-12-09` (`230` sess) | Exploratory: `2024–2025`; Confirmation: `2026` (frozen `39.20` threshold) |
| **Falsification Criteria** | Net expectancy `<= 0` after costs in Exploratory OR fails to replicate (`p_adj >= 0.05` / negative net Sharpe) in `2026` | Conditioned net expectancy does not exceed unconditional control (`p_adj >= 0.05`) or fails in `2026` |
| **Robustness Tests** | Cost/slippage stress (`1×, 2×, 3×`), `1m` intra-bar stop-first tie-breaking, parameter stability, session-block bootstrap | Non-overlapping regime windows, cost stress, Holm correction across `R:R` variants |

### Group B: Independent Hypotheses Requiring New Evidence

- **`L9-H-03`: Opening 30m (`09:15–09:45 IST`) Failed-Breakout / Mean-Reversion Fade** — Tests whether failed breakouts of `OR_High`/`OR_Low` (re-entering the opening range before `13:30 IST`) revert toward `OR_Mid` (exit by `15:10 IST`), motivated independently by `D1` zero drift and `D3` `~52–54%` range exhaustion, subject to the same `₹400/day`, `₹100/trade`, `3 trades/day` controls, `2024–2025` vs `2026` split, and falsification if net expectancy `<= 0` or fails `2026` confirmation.
- **`L9-H-04`: Mid-Day / Afternoon (`12:30–14:45 IST`) Range-Expansion Breakout** — Independent hypothesis testing whether afternoon breakouts out of `10:00–12:30` (`B2`) compression bands (`D2` flat mid-day) exhibit different payoff profiles than morning breakouts, hard-exiting at `15:10 IST` (avoiding `15:15–15:29`), falsified if net expectancy `<= 0` or fails `2026` confirmation.

### Group C: Blocked Hypotheses (Unavailable Data or Infrastructure)

- **`L9-H-05`: NIFTY Session VWAP Reversion / Trend (`D8`)** — **BLOCKED** (`VOLUME_UNAVAILABLE` on `NSE:NIFTY 50` index).
- **`L9-H-06`: Prior-Session High/Low & Overnight Gap (`D9`/`D10`) Conditioning** — **BLOCKED** in L7.4 AST (requires cross-session context in the L9 backtesting engine).
- **`L9-H-07`: NIFTY Weekly Options Buyer Strategy (`₹10,000` capital, `₹100` risk/trade)** — **BLOCKED for Options Simulation** until verified historical NIFTY options OHLC (`1m`/`5m`), strike/expiry master, lot-size history, bid/ask spread, and option-execution/margin rules are acquired. Index OHLC alone cannot model theta decay, IV crush, delta/gamma convexity, or ₹100/trade option premium sizing.

---

## 5. Data Availability, Backtesting Standards & Provisional Risk Limits
- **Data State:** `NSE:NIFTY 50` (`1m`: `270,804` rows; `5m`: `54,162` rows; `2024–2026` calendar verified; `2020–2023` `UNVERIFIED`). All L9 backtests **must hard-exit or mask `15:15–15:29 IST`** to avoid the `2026-08-03..12-04` zero-range anomaly and exclude `2025-10-21` Muhurat (`12` bars).
- **Backtesting Standards:** Chronological `2024–2025` Exploratory vs `2026` Confirmation splits; zero look-ahead (`t+1` open fills; `1m` conservative stop-first tie-breaking); explicit brokerage/taxes/slippage (`TradeCosts`); session-level & trade-level metrics (net PnL, max drawdown, Sharpe/Sortino, win rate, profit factor); Holm correction across parameter variants; deterministic SHA-256 run configs; explicit rejection of failed hypotheses.
- **Provisional User Risk Limits (Subject to Pre-Live Verification):** Capital `₹10,000` | Max daily loss `₹400` (incl. charges) | Max risk/trade `₹100` | Max trades/day `3`. *(Note: On `NSE:NIFTY 50` index points, `₹100` risk cannot buy 1 NIFTY futures/options lot with arbitrary stop widths without options-lot sizing; index-level L9.2 backtests must separate **R-multiple / index-point expectancy** from **rupee-capital sizing** until options data is available.)*

---

## 6. Recommended L9.2 Implementation Scope & Unresolved Decisions
- **Recommended L9.2 Scope (Bounded):** Build an isolated, deterministic **`src/backtest/`** package (reusing L6 `ResearchDataset`s, L5 `NseMarketCalendar`, and `src/risk/` `TradeCosts`/limits) supporting:
  1. Single-instrument `NSE:NIFTY 50` (`5m` signal + `1m` intra-bar stop/target resolution) bar-by-bar simulator (`t+1` open fills, `15:10 IST` EOD flat).
  2. Explicit Indian cost & slippage model (`TradeCosts`) + hard daily loss (`₹400`) & max-trades-per-day (`3`) enforcement.
  3. Trade-level & session-level performance/drawdown reporting + Exploratory/Confirmation runner.
- **Explicit Unresolved Decisions (Require User Input Before L9.2):**
  1. Should L9.2 focus strictly on **NIFTY 50 index-level R-multiple & point-expectancy backtesting** first (`L9-H-01` / `L9-H-03`), deferring options contract simulation (`L9-H-07`) until historical options data is sourced?
  2. Confirm whether the provisional `₹10,000` / `₹400` daily loss / `₹100` per-trade / `3` trades/day limits are approved as the L9.2 default `RiskConfig` preset.
  3. Confirm whether to acquire historical NIFTY options data in a separate data-ingestion stage or evaluate index-level falsification first.
