# L10.1: Existing Operational AI Trading Desk Audit

**Programme:** L10 — Operational AI Trading Desk Readiness  
**Stage:** L10.1 — Existing Operational System Audit (READ-ONLY)  
**Project Path:** `C:\Users\jovin\Projects\ai_trading_desk`  
**Audit Date:** 2026-12-10  
**Frozen Baselines:** L4 (`bf89b0b`), L5 (`d679a4b`), L6 (`4502356`), L7 (`17e3802`)

---

## 1. Executive Summary

This read-only audit evaluates the existing AI Trading Desk codebase against the 12 operational capabilities required for a dependable, NIFTY-focused daily trading workstation (automated live order placement explicitly excluded).

**Key Conclusions:**
- **Market Data & Feed Health Foundation (`IMPLEMENTED_AND_VERIFIED` at CLI/library level):** Live Kite Connect session verification (`user_id=KSY274`, `ZERODHA`), WebSocket tick/candle collection (`live_feed.py`, `ticks.py`, `candle_builder.py`), live quality & operational feed health (`live_quality.py`, `feed_health.py`), PostgreSQL persistence (`persistence.py`, `bars.py`), and historical/session-renewal reconciliation (`reconciler.py`, `collector_cli.py`) are implemented and verified. However, `collector_cli.py` is a CLI process with no operational UI, no alert delivery, and a known Twisted-reactor limitation preventing in-process WebSocket restart after token renewal.
- **NIFTY Operational Applicability of Legacy Desk (`PARTIALLY_IMPLEMENTED` / `BLOCKED_BY_EXTERNAL_DEPENDENCY`):** The existing `DeskRunController`, `DailyDeskService`, `TradeDeskOrchestrator`, `MarketSentimentAgent`, `MomentumScanner`, and `TradeCandidateEvaluator` are built for an F&O equity universe during a narrow `09:45–10:00 IST` window and depend on multi-stock breadth and volume data that are unavailable in the NIFTY-only (`NSE:NIFTY 50`, `VOLUME_UNAVAILABLE`) PostgreSQL dataset.
- **Risk Engine Readiness (`PARTIALLY_IMPLEMENTED`):** `RiskConfig` and `RiskEngine` (`src/risk/`) support `max_trades_per_day=3`, integer share sizing, and stateless P&L math, but default to `₹200,000` starting equity / `0.5%` risk per trade rather than the target `₹10,000` capital / `₹100` risk per trade / `₹400` daily loss cap (including charges). They also lack a hard daily rupee loss cap, persistent daily risk state across restarts, open-position tracking, duplicate-trade prevention, and NIFTY options lot-size handling.
- **Trade Journal, Paper Trading, Alerts & Dashboard (`MISSING`):** PostgreSQL `schema.sql` defines `trade_signals`, `trades`, and `trade_events` tables, but no Python repository, service, paper-trading engine, daily/historical P&L reporter, operational dashboard, or alert/notification delivery exists in `src/`.
- **L9 Strategy Research Status:** No validated trading setup was promoted in L9 (`L9-H-01`–`L9-H-04` failed to demonstrate an outlier-independent net edge), so candidate evaluation currently has no approved live setup to surface.

---

## 2. Actual Architecture Inventory

| Layer / Package | Observed Modules | Operational Role | Status |
|---|---|---|---|
| **Kite Integration** (`src/integrations/kite/`) | `auth.py`, `callback.py`, `candle_builder.py`, `cli.py`, `collector_cli.py`, `config.py`, `errors.py`, `feed_health.py`, `historical.py`, `instruments.py`, `live_feed.py`, `live_quality.py`, `persistence.py`, `reconciler.py`, `redact.py`, `storage.py`, `ticks.py` | Kite auth/session verify, live WebSocket tick-to-1m/5m candle pipeline, feed health (`11` states), historical API + reconciliation | `IMPLEMENTED_AND_VERIFIED` (CLI/collector; see Section 4 for limitations) |
| **Market Data & Calendar** (`src/market_data/`) | `calendar.py`, `session_integrity.py`, `quality_validation.py`, `discrepancy.py`, `bars.py`, `session.py`, `validation.py`, plus `config/nse_calendar.json` | Centralized `NseMarketCalendar` (2024–2026 verified), session completeness, candle quality, historical-vs-WS discrepancy | `IMPLEMENTED_AND_VERIFIED` |
| **PostgreSQL Layer** (`src/database/`) | `schema.sql`, `connection.py`, `bars.py`, `agent_runs.py`, `desk_reports.py`, `report_codec.py` | DB schema (`8` tables), `market_bars`, `agent_runs`, `desk_reports` repositories; **no** Python repos for `trade_signals`, `trades`, `trade_events` | `PARTIALLY_IMPLEMENTED` |
| **Risk Engine** (`src/risk/`) | `config.py`, `engine.py` | `RiskConfig`, `TradeCosts`, `PositionSize`, `TradeTarget`, `ProfitAndLoss`, stateless `max_trades_per_day=3` & `calculate_pnl` | `PARTIALLY_IMPLEMENTED` |
| **Desk Control & Application** (`src/desk_control/`, `src/application/`, `src/orchestration/`) | `controller.py`, `cli.py`, `dataset.py`, `jobs.py`, `process.py`, `window.py`, `service.py`, `orchestrator.py` | Scheduled/manual F&O desk run locking (`desk_jobs`), `09:45–10:00 IST` window, Sentiment → Scanner → Evaluator → `desk_reports` | `PARTIALLY_IMPLEMENTED` (F&O equity oriented, not NIFTY intraday) |
| **Legacy Trading Agents** (`src/agents/`) | `market_sentiment/agent.py`, `momentum/scanner.py`, `candidate_evaluator/evaluator.py` | F&O equity market breadth, momentum scan, and trade candidate evaluation | `BLOCKED_BY_EXTERNAL_DEPENDENCY` (requires F&O breadth & volume unavailable in NIFTY-only DB) |
| **Research & Backtesting** (`src/research/`, `src/backtest/`) | L6/L7 `src/research/` (`dataset_builder`, `analytics`, `coverage`, `lab`), L9 `src/backtest/` | Offline research datasets, coverage/readiness, L7 lab, deterministic NIFTY index backtester | `IMPLEMENTED_AND_VERIFIED` (offline research/backtest only) |
| **Dashboard, Alerts & Paper Trading** | *(none found in `src/`)* | Operational UI/dashboard, alerts/notifications, paper-trading execution & state | `MISSING` |

---

## 3. Component Verification Results

Verification checks conducted in this read-only audit and preserved from the verified L9.5 baseline:
- **Environment configuration (`.env` keys checked without reading/printing values):** Present keys are `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `KITE_API_KEY`, `KITE_API_SECRET`.
- **Live Kite Connect session verification:** `.\.venv\Scripts\python.exe -m src.integrations.kite --verify-only` exited with code `0`:
  `Kite Connect session is valid. user_id=KSY274 user_shortname=Jovins broker=ZERODHA exchanges=NSE, BSE, MF`
- **Dashboard / Alerts / Paper-Trading codebase scan:** `Select-String -Path "src\**\*.py" -Pattern "dashboard|alert|notify|notification|paper_trad|slack|telegram|webhook|streamlit|fastapi|flask" -CaseSensitive:$false` returned **0 matches**.
- **Test suites (verified intact on unchanged codebase):**
  - `tests.test_backtest_engine`: `8/8 passed` (`0.083s`)
  - L7 research suite: `52/52 passed`
  - Full discovery (`unittest discover -s tests`): `532/533 passed`; the single non-passing case (`test_08_to_15_session_renewal_lifecycle_and_provider_token_reload`) passed `5/5` standalone and `15/15` in repeated runs (timing-sensitive test wait condition, not a production defect).

---

## 4. Live Kite Integration Readiness

**Status:** `IMPLEMENTED_AND_VERIFIED` (headlessly via CLI), `PARTIALLY_IMPLEMENTED` (for unattended operational workstation use).

- **Authentication & Session Renewal:** `KiteAuthService` and `--verify-only` work cleanly against live Zerodha (`user_id=KSY274`). Session renewal detection refreshes the historical provider token for reconciliation (`reconciler.py`).
- **Live Tick & Candle Pipeline:** `live_feed.py`, `ticks.py`, `candle_builder.py`, and `persistence.py` ingest NIFTY ticks, build 1m and 5m candles, persist them to PostgreSQL `market_bars`, and reconcile gaps via `reconciler.py`.
- **Feed Health & Freshness:** `feed_health.py` evaluates `TickFreshnessHealth`, `CandleFreshnessHealth`, persistence/reconciliation state, and `NseMarketCalendar` across **11 explicit operational states**:
  `HEALTH_HEALTHY`, `HEALTH_MARKET_CLOSED`, `HEALTH_MARKET_HOLIDAY`, `HEALTH_SPECIAL_SESSION`, `HEALTH_FEED_CONNECTING`, `HEALTH_FEED_DISCONNECTED`, `HEALTH_FEED_STALE`, `HEALTH_PERSISTENCE_DEGRADED`, `HEALTH_RECONCILIATION_DEGRADED`, `HEALTH_DATA_QUALITY_DEGRADED`, `HEALTH_UNKNOWN`.
  It performs zero Kite API calls and zero DB I/O directly.
- **Operational Limitations:**
  1. **Twisted-reactor WebSocket restart limitation:** As documented in L5.6.3/L5.8, after a Kite session expiry/renewal, the running collector process can resume historical reconciliation, but cannot restart the Twisted WebSocket reactor in-process; a collector process restart is required to resume live WebSocket ticks.
  2. **Headless CLI only:** Metrics and `feed_health` status are emitted to stdout / JSONL `--status-log-path`; there is no live dashboard view or alert push when `HEALTH_FEED_STALE`, `HEALTH_FEED_DISCONNECTED`, or degraded states occur.

---

## 5. Database and Trade Journal Readiness

**Status:** `PARTIALLY_IMPLEMENTED`

- **Schema (`src/database/schema.sql`):** Defines 8 tables:
  - Market & system tables: `instruments`, `market_bars`, `agent_runs`, `desk_reports`, `desk_jobs`
  - Trade lifecycle tables: `trade_signals`, `trades`, `trade_events`
- **Python Repository Coverage (`src/database/`):**
  - Implemented: `connection.py`, `bars.py`, `agent_runs.py`, `desk_reports.py`, `report_codec.py`.
  - **Missing:** Python repositories, domain models, and query services for `trade_signals`, `trades`, and `trade_events`.
- **Operational Consequence:** While PostgreSQL has schema placeholders for signals, trades, and trade lifecycle events, there is currently **no** application code to record paper/live trades, attach rationale/tags, track open vs. closed trades, or generate daily and historical P&L / expectancy reports.

---

## 6. Risk Engine Readiness (`₹10,000` Capital, `₹100` Risk/Trade, `₹400` Daily Loss Incl. Charges, `3` Trades/Day)

**Status:** `PARTIALLY_IMPLEMENTED`

| Requirement | Current Implementation (`src/risk/config.py`, `src/risk/engine.py`) | Readiness | Gap |
|---|---|---|---|
| **Starting capital `₹10,000`** | `RiskConfig.starting_equity` defaults to `Decimal("200000")` | `PARTIALLY_IMPLEMENTED` | Configurable via `RiskConfig`, but no operational `₹10,000` profile/preset wired into a NIFTY desk |
| **Risk per trade `₹100`** | `RiskConfig.risk_per_trade` defaults to `Decimal("0.005")` (`0.5%` of equity) | `PARTIALLY_IMPLEMENTED` | `1%` of `₹10,000` = `₹100`, but no explicit rupee-risk cap or NIFTY lot-size rounding |
| **Daily loss limit `₹400` (incl. charges)** | Not implemented in `RiskEngine` | `MISSING` | `apply_realized_pnl` tracks equity, but there is **no** hard daily net-loss stop (`<= -₹400` incl. `TradeCosts`) |
| **Max `3` trades per day** | `RiskConfig.max_trades_per_day = 3`; `count_trades_on_trading_date` + `ensure_daily_trade_allowed` | `IMPLEMENTED_AND_VERIFIED` | Stateless only: caller must supply timestamps; not backed by PostgreSQL `trades` state |
| **Stateful operational safeguards** | Stateless pure functions only | `MISSING` | No persistent daily risk state across restarts, no open-position tracker, no duplicate-trade guard, no NIFTY options/futures lot sizing |

---

## 7. Dashboard and Alert Readiness

**Status:** `MISSING`

- **Dashboard:** `0` matches in `src/` for `dashboard`, `streamlit`, `fastapi`, or `flask`. No local web UI or terminal status dashboard exists to inspect live NIFTY feed health, session status, risk budget remaining, open paper positions, or trade journal history.
- **Alerts & Notifications:** `0` matches in `src/` for `alert`, `notify`, `notification`, `slack`, `telegram`, or `webhook`. No mechanism exists to alert the operator on feed staleness/disconnection, session expiry, daily loss limit approach/breach, or market-condition transitions.

---

## 8. Operational Gap Matrix

| # | Required Operational Capability | Current Status | Priority | Key Evidence / Gap Summary |
|---|---|---|---|---|
| 1 | Live NIFTY market-data monitoring | `IMPLEMENTED_AND_VERIFIED` | High | `collector_cli.py`, `live_feed.py`, `candle_builder.py` work headlessly; needs UI surfacing & Twisted restart handling |
| 2 | Market-data feed health & freshness monitoring | `IMPLEMENTED_AND_VERIFIED` | High | `feed_health.py` (`11` states) & `live_quality.py` verified; needs live operator visibility + alerting |
| 3 | NSE market-session awareness | `IMPLEMENTED_AND_VERIFIED` | High | `NseMarketCalendar` + `config/nse_calendar.json` verified for 2024–2026 |
| 4 | NIFTY market condition & volatility reporting | `PARTIALLY_IMPLEMENTED` | Medium | Offline L6 analytics exist (`src/research/analytics/`), but no live intraday NIFTY regime/volatility monitor |
| 5 | Market sentiment monitoring (supported data) | `BLOCKED_BY_EXTERNAL_DEPENDENCY` | Low | `MarketSentimentAgent` requires multi-stock F&O breadth & volume unavailable in NIFTY-only DB |
| 6 | Deterministic risk monitoring | `PARTIALLY_IMPLEMENTED` | Critical | `max_trades_per_day=3` exists; missing `₹400` hard daily loss cap (incl. charges), `₹10,000 / ₹100` operational profile, persistent state, & open-position lock |
| 7 | Trade candidate evaluation (if validated setup exists) | `BLOCKED_BY_EXTERNAL_DEPENDENCY` | Low | `TradeCandidateEvaluator` targets F&O equities, and L9 found no robust validated NIFTY setup |
| 8 | Alerts and notifications | `MISSING` | High | Zero notification/alert modules in `src/` |
| 9 | Trade journaling | `MISSING` | Critical | Schema tables (`trade_signals`, `trades`, `trade_events`) exist, but Python repo/service layer is absent |
| 10 | Daily and historical performance reporting | `MISSING` | High | No daily/historical P&L or expectancy reporting service over `trades` |
| 11 | Operational dashboard | `MISSING` | High | Zero UI/dashboard modules in `src/` |
| 12 | Paper-trading infrastructure | `MISSING` | Critical | No paper order/fill simulator, position lifecycle, or costed paper execution store |

---

## 9. Proposed Daily Operating Workflow (Before / During / After Market)

### A. Before Market (`08:30 – 09:14 IST`)
1. **Calendar & Session Check:** Query `NseMarketCalendar` for today's classification (`REGULAR`, `SPECIAL_SESSION`, `HOLIDAY`). Abort live collection if `HOLIDAY`.
2. **Kite Auth & DB Preflight:** Verify Kite session (`--verify-only`) and PostgreSQL connectivity; refresh session if expired.
3. **Collector & Reconciliation Startup:** Start NIFTY live collector (`collector_cli.py`) with `config/nse_calendar.json` so startup reconciliation backfills any prior-session gaps before market open.
4. **Risk Budget Initialization (Target L10):** Load today's persisted risk state (`₹10,000` capital, `₹100` max risk/trade, `₹400` max daily net loss incl. charges, `0/3` trades used).

### B. During Market (`09:15 – 15:30 IST`)
1. **Feed & Session Health Monitoring:** Monitor `feed_health.py` states (`HEALTH_HEALTHY` vs `HEALTH_FEED_STALE` / `HEALTH_FEED_DISCONNECTED` / `HEALTH_PERSISTENCE_DEGRADED` / `HEALTH_RECONCILIATION_DEGRADED`). Emit operator alert immediately on non-healthy state during active session.
2. **Intraday NIFTY Context:** Compute live 1m/5m range, session drift, and volatility context from persisted `market_bars` (observational only; no unvalidated trade signals).
3. **Paper Execution & Risk Gate (Target L10):** Any manual or paper trade ticket passes deterministic risk checks (`trades_today < 3`, `daily_net_pnl > -400`, no duplicate open position, `risk <= ₹100`) and logs to `trade_signals` / `trades` / `trade_events`.

### C. After Market (`15:35 – 16:00 IST`)
1. **Post-Close Reconciliation & Audit:** Confirm final `kite_historical` reconciliation (`caught_up=True`), `MarketSessionIntegrityChecker`, and `CandleQualityValidator` pass for the day.
2. **Trade Journal & Daily Summary (Target L10):** Close/reconcile any paper positions, compute daily net P&L (including `TradeCosts`), update cumulative journal metrics, and archive daily operational summary.
3. **Clean Shutdown:** Stop collector cleanly with zero unpersisted candles.

---

## 10. Critical Gaps Blocking Operational Readiness

1. **No Persistent Risk Guard for `₹400` Daily Loss Limit & `₹100` Trade Risk:** Risk Engine v1 cannot enforce a hard `₹400` daily loss cap (including charges) or persist intraday trade/loss state across restarts.
2. **Missing Trade Journal & Performance Reporting Layer:** `trade_signals`, `trades`, and `trade_events` tables have no Python repository or reporting service.
3. **Missing Paper-Trading Infrastructure:** There is no safe paper-trading execution/position-tracking workflow wired to live NIFTY candles and deterministic risk rules.
4. **Zero Alerting & Zero Operational Dashboard:** Operators have no visual workstation or automated alert on feed disconnection, staleness, session expiry, or risk-limit breach.
5. **WebSocket Restart Limitation on Token Renewal:** Running `collector_cli.py` requires manual/external process restart to re-establish WebSocket ticks after session renewal.
6. **Legacy Desk Mismatch:** `DeskRunController` / `DailyDeskService` (`09:45–10:00 IST`, F&O equities) cannot operate on NIFTY-only index data without breadth/volume.

---

## 11. Prioritised Implementation Roadmap

| Phase | Focus Area | Scope |
|---|---|---|
| **L10.2 (Recommended Next)** | **Operational Risk Guard & Trade Journal Foundation** | Implement `₹10,000 / ₹100 / ₹400 / 3-trade` stateful daily risk guard + PostgreSQL repositories for `trade_signals`, `trades`, `trade_events` (isolated from frozen L4–L7). |
| **L10.3** | **Paper-Trading Engine & Daily Performance Reporter** | Build manual/paper NIFTY trade lifecycle manager wired to live `market_bars`, `TradeCosts`, and journal persistence + daily/historical P&L summary. |
| **L10.4** | **Operational Health & Alerting Service** | Wrap `feed_health.py`, risk-limit events, and session-expiry events into structured alert rules and pluggable notification sinks (console/log/webhook). |
| **L10.5** | **NIFTY Operational Dashboard & Daily Runbook** | Build read-only local operational dashboard (live NIFTY feed health, session status, intraday volatility context, risk budget, paper trades, journal) and end-to-end daily workflow scripts. |

---

## 12. Recommended L10.2 Scope

**Stage L10.2: NIFTY Operational Risk Guard & PostgreSQL Trade Journal Repository**
1. Add an additive operational risk module (preserving frozen `src/risk/` behaviour or extending cleanly without breaking existing tests) supporting:
   - `₹10,000` capital profile, `₹100` max risk per trade, `₹400` hard daily net loss limit (inclusive of `TradeCosts`), and `3` trades/day limit.
   - Open-position lock and duplicate-trade guard.
   - Restart-safe daily risk state backed by PostgreSQL.
2. Implement Python repositories in `src/database/` for the existing `trade_signals`, `trades`, and `trade_events` tables in `schema.sql` (no schema migrations required).
3. Add comprehensive unit and PostgreSQL integration tests for risk enforcement and journal persistence.

---

## 13. Exact Test Results & Git / Isolation Audit

### Test Results (Unchanged Codebase)
- `.\.venv\Scripts\python.exe -m src.integrations.kite --verify-only` → **Exit 0** (`Kite Connect session is valid. user_id=KSY274 user_shortname=Jovins broker=ZERODHA exchanges=NSE, BSE, MF`).
- `tests.test_backtest_engine`: **8/8 passed** (`0.083s`).
- L7 research suite: **52/52 passed**.
- Full test discovery (`unittest discover -s tests`): **532/533 passed**; `test_08_to_15_session_renewal_lifecycle_and_provider_token_reload` failed once under full discovery due to a timing-sensitive wait condition, and passed **5/5** standalone and **15/15** repeated runs.

### Git & Frozen-Layer Isolation Audit
- `git diff --stat 17e3802 -- src/agents/ src/application/ src/database/ src/desk_control/ src/integrations/ src/market_data/ src/orchestration/ src/research/ src/risk/ config/nse_calendar.json`:
  - Only `config/nse_calendar.json` shows modifications (`396 insertions(+), 3 deletions(-)` from L8.2B).
  - **Zero** modifications to any frozen L4 (`bf89b0b`), L5 (`d679a4b`), L6 (`4502356`), or L7 (`17e3802`) Python source files or tests.
- Uncommitted L8/L9 work preserved untouched: `config/nse_calendar.json`, `docs/research/L8_*`, `docs/research/L9_*`, `src/backtest/` (10 files), `tests/test_backtest_engine.py`.
- Read-only compliance: No source, test, config, `.env`, or PostgreSQL records were modified; no secrets or token values were exposed; no commits or pushes were made.
