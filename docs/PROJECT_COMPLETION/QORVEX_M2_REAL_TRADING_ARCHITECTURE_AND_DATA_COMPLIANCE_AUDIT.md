# QORVEX Milestone 2: Real-Trading Architecture and Data-Compliance Audit

**Type:** READ-ONLY audit. No code, configuration, database, process, credential or Git state was changed.
**Date:** 25 Dec 2026. **Branch / HEAD:** `main` / `31d672f`.
**Method:** four parallel read-only code explorations (market data, analysis/paper, execution, UI). I spot-checked the load-bearing claims myself; a ✔ next to a claim marks one I checked against code or the running system.

> **Headline.** The architecture's single biggest problem is not missing execution code. It is that the market-data layer
> **permanently stores Kite candles in PostgreSQL**, which Zerodha's written response says is not allowed. Everything
> downstream (analysis, decisions, the UI charts and the PAPER path) is built on that store.
> **Data-compliance remediation must come before any real-trading work.**

Paths are relative to `C:\Users\jovin\Projects\ai_trading_desk\`. `file:N` means line N.

---

## 0. Live state at the time of the audit (verified)

| Fact | Evidence |
|---|---|
| The engine runs **without** `--confirm-live-market-data-paper` | PID 21832 command line: `-m src.desk_ops.paper_engine_service --paths-file config/operator/launch_paths.json --project-root … --bind 127.0.0.1 --port 8765`; `/api/snapshot` reports `confirm_live_market_data_paper=False` ✔ |
| As launched, PAPER START is refused, so no Kite REST calls and no PAPER session | `src/desk_ops/live_paper_app.py:370-372` refuses with `confirm_live_market_data_paper_required`. Kite masters and quote are fetched only in `_compose`, called from `start` (`:416`, `:524`) ✔ |
| No PAPER trades exist in the SQLite journal | `data/paper_session.sqlite`: `options_paper_candidates=0`, `options_paper_events=0`, total of 124 rows = 120 `nifty_analysis_history` + 3 `nifty_trade_decisions` + 1 meta ✔ |
| The collector is stopped (Kite session expired 22 Dec) | No `collector_cli`/`supervisor_cli` process; status log last written 2026-12-22 12:00:06 ✔ |
| PostgreSQL bars are being read live by the engine | `/api/intelligence` reports `source=POSTGRES_NIFTY_OPS (kite_historical)`, `last_1m_at=2026-12-21T15:29` ✔ |
| Safety gates | `src/execution/gates.py:13-15`, `:33-35`, `:40-44`; `src/broker_auth/gates.py:9` all False; risk hash `7e8211f7…a6fa16` ✔ |

---

## A. Current architecture diagram

```mermaid
flowchart LR
  subgraph Kite["Zerodha Kite (external)"]
    KWS[KiteTicker WebSocket]
    KREST[REST: historical_data, instruments, quote, profile]
  end
  subgraph Sup["Supervisor (stopped)"]
    SUP[monitoring/supervisor_cli] --> LAUNCH[operations/collector_launcher]
    LAUNCH --> COL["integrations/kite/collector_cli --persist --reconcile"]
  end
  KWS --> COL
  KREST --> COL
  COL -->|LiveCandlePersistenceWorker + NiftyHistoricalReconciler| PG[(PostgreSQL nifty_market_ops.market_bars)]
  COL -->|latest_price etc.| STATUS[[logs/nifty_collector_status.jsonl]]
  LEG[(PostgreSQL trading_desk.market_bars ~325k kite_historical rows, per doc)]
  subgraph Engine["PAPER engine process (PID 21832)"]
    SRV[desk_ops/live_paper_app_server :8765] --> ADV[Advisory flow: intelligence → decision → qualification]
    SRV --> PAPP[LivePaperApplication: PAPER session START refused]
  end
  PG --> ADV
  PG -.on START only.-> PAPP
  KREST -.on START only.-> PAPP
  ADV --> SQL1[(data/paper_session.sqlite: nifty_analysis_history, nifty_trade_decisions)]
  ADV --> AUD[(data/compliance_audit.sqlite)]
  PAPP -.-> SQL2[(options_paper_* tables, 0 rows)]
  subgraph UI["Desktop UI (PID 29660)"]
    QT[qorvex_ui main_window/screens] --> RB[desktop_app/remote_boundary HTTP]
    QT --> LI[LiveIntelligenceService in UI process]
    QT --> BAP[BrokerConnectionPanel → broker_auth helper subprocess]
  end
  RB --> SRV
  RB -.404 fallback.-> PG
  QT -->|direct SQLite reads| SQL1
  LI --> SQL3[(data/live_intelligence/live_intelligence.sqlite)]
  STATUS --> QT
  BAP --> KREST
  subgraph Exec["Execution stack (tests only, not wired)"]
    OMS[execution/oms OMS + ExecutionSafetyGate + rate limiter + reconciliation]
    MOCK[DeterministicMockBroker / PaperVenueBroker]
    OMS --> MOCK
  end
```

## B. Current market-data flow

```mermaid
flowchart TD
  T[KiteTicker on_ticks<br/>integrations/kite/live_feed.py:241] --> Q[bounded queue 1000<br/>live_feed.py:226]
  Q --> N[normalize_ticker_packet<br/>ticks.py:95]
  N --> H[LiveFeedHealthMonitor<br/>live_quality.py:177]
  N --> CB[LiveCandleBuilder.process_tick<br/>candle_builder.py:217]
  CB -->|completed 1m/5m| PW[LiveCandlePersistenceWorker._write_batch<br/>persistence.py:285]
  PW --> UPS["database/bars.py:18-43 INSERT INTO market_bars … ON CONFLICT (persistent)"]
  R[NiftyHistoricalReconciler._reconcile_window<br/>reconciler.py:813 → kite.historical_data] --> UPS2[_persist_confirmed_bars reconciler.py:752 → save_bars_with_outcomes bars.py:192]
  UPS --> PG[(nifty_market_ops.market_bars)]
  UPS2 --> PG
  CB --> ST["status_summary latest_price live_feed.py:~632 → collector_cli._append_status_jsonl:33"]
  ST --> LOG[[logs/nifty_collector_status.jsonl 107 MB]]
  PG --> RD[desk_ops/ops_bars_reader.read_ops_completed_bars:76]
  RD --> INT[nifty_intelligence.evaluate_live_nifty_intelligence:218]
  RD --> BARS["/api/bars → UI charts"]
  RD --> UILI[UI LiveIntelligenceService]
  INT --> HIST[(nifty_analysis_history SQLite)]
  INT --> DEC[trade_decision_engine.run_trade_decision_cycle:555]
  DEC --> TD[(nifty_trade_decisions SQLite + compliance_audit)]
  UILI --> LIS[(live_intelligence.sqlite)]
```

## C. Current order-execution flow

```mermaid
flowchart TD
  subgraph Production_today
    D1[Advisory decision<br/>trade_decision_engine.py:555] --> X1["executable_options_ready = False (hard-coded :435, :549)"]
    P1["PAPER START (refused: no confirm flag)"] -.-> P2[DeskRuntime.evaluate runtime.py:128]
    P2 -.-> P3[options_engine/pipeline.py:129 → engine.evaluate_chain → size_option_trade]
    P3 -.->|execution_route None| P4["OptionsPaperService.admit (direct simulated ledger) pipeline.py:306-324"]
  end
  subgraph Built_but_not_wired
    G1[ExecutionSafetyGate execution_safety.py:262] --> G2[CentralOrderRateController rate_control.py:112]
    G2 --> G3[OrderManagementSystem oms/service.py:108]
    G3 --> G4{broker}
    G4 -->|today| M1[DeterministicMockBroker / PaperVenueBroker]
    G4 -->|MISSING| M2[Real Kite BrokerOrderPort adapter]
    G3 --> RC[OmsReconciliationService oms/reconciliation.py:88]
    RC -.not connected.-> KR[KiteBrokerReadClient integrations/kite/order_read.py:180 read-only]
  end
  GATES["gates.py: REAL_EXECUTION_AVAILABLE=False; OMS refuses non-mock brokers oms/service.py:123-131"] --- G3
```

---

## 1. Market data architecture (component inventory)

| Component | File : symbol | Purpose | Data type | Active? |
|---|---|---|---|---|
| Kite config | `src/integrations/kite/config.py:72` `load_kite_config` | Loads API key/secret from env or `.env` | credentials | Yes |
| Token store | `src/integrations/kite/storage.py:47` `LocalTokenStore` (`save:53`, `load:89`) | Atomic `.kite/session.json` | credentials | Yes (collector closure) |
| Auth service | `src/integrations/kite/auth.py:73` `KiteAuthService` | Login URL, token exchange, profile verify | credentials | Yes (supervisor `--verify-only`) |
| Secure helper | `src/broker_auth/helper.py:149` `cmd_login`, `:219` `cmd_disconnect`; `controller.py:194` `AuthController` | UI-driven login with state-bound callback | credentials | UI panel; live use gated off |
| Collector entry | `src/integrations/kite/collector_cli.py:207` `main` | Wires feed, persistence, reconciler, status log | live Kite | Supervised; **stopped now** |
| Supervisor launch | `src/operations/supervisor_runtime.py:67`, `src/monitoring/recovery.py:160-161` | Always passes `--persist --reconcile` ✔ | — | Yes when supervisor runs |
| WebSocket client | `src/integrations/kite/live_feed.py:40` `NiftyLiveCollector` | KiteTicker, NIFTY token, MODE_FULL | live Kite | Yes |
| Tick normalisation | `src/integrations/kite/ticks.py:95` | Validate packets | live Kite | Yes |
| Candle builder | `src/integrations/kite/candle_builder.py:152` `LiveCandleBuilder` | 1m/5m candles (`source=kite_websocket`) | live Kite | Yes |
| Live persistence | `src/integrations/kite/persistence.py:51` `LiveCandlePersistenceWorker._write_batch:285` | Writes completed candles to PostgreSQL | live Kite → **persistent** | Yes |
| Historical client | `src/integrations/kite/historical.py:225` `KiteMarketDataProvider` (`historical_data` at `:322`) | REST historical candles | historical Kite | Yes (reconciler) |
| Gap reconciler | `src/integrations/kite/reconciler.py:218`; persist `:752` | Fills gaps from Kite historical into PostgreSQL | historical Kite → **persistent** | Yes (`--reconcile`) |
| Instrument master | `src/integrations/kite/instruments.py:351` `fetch_nse_master`; cache `:220` → `.kite/instruments_nse.json` | NIFTY token resolution | Kite metadata | Yes |
| PostgreSQL repository | `src/database/bars.py:18-43` `_UPSERT_BAR`, `save_bars:160`, `register_instrument:87` ✔ | The only `market_bars` writer | — | Yes |
| Ops DB connection | `src/monitoring/nifty_ops_connection.py:71` (`REQUIRED_DBNAME="nifty_market_ops"`) | Connection factory | — | Yes |
| Bars reader | `src/desk_ops/ops_bars_reader.py:76` `read_ops_completed_bars` | Engine and UI read bars | Kite-derived | **Yes (engine, now)** ✔ |
| Settlement | `src/settlement/pg.py`, `worker_cli.py` (migrations 012/013) | Versioned candle settlement | Kite-derived | Not activated |
| Feed health / validation | `live_quality.py:95`, `feed_health.py:402`, `market_data/validation.py`, `quality_validation.py:147`, `session_integrity.py:106`, `monitoring/feed_admission.py:318` | Quality and staleness gates | in-memory | Yes |
| Status logging | `collector_cli.py:33` `_append_status_jsonl` (`latest_price` from `live_feed.py:~632`) | Collector telemetry | live Kite price → **persistent log** ✔ (value seen in log) | Yes |
| Engine endpoint cache | `src/desk_ops/live_paper_app_server.py:350` `EndpointResultCache` (4 s TTL) | Response cache | temporary | Yes |
| Indicators | `src/options_engine/underlying.py:122` `assess_underlying` (VWAP `:161-171`, S/R `:214-215`) | Trend, momentum, volatility, VWAP, S/R | derived | Yes |
| Live intelligence | `src/live_intelligence/analysis.py:380`, `service.py:72`, `store.py:67` | Forecasts and PDH/PDL events | derived → **persistent** | Yes (UI process) |
| Options market data | `integrations/kite/nfo_instruments.py`, `option_quotes.py:119`, `options_live_feed.py:95`, `options_chain_snapshot.py:86`; assembly `desk_ops/live_paper_provider.py:391` | NFO chain and quotes | live Kite | **Inactive** (START refused; WebSocket `connect` never called) |
| Probe and smoke tools | `desk_ops/kite_options_smoke.py:463`, `s0_probe` EvidenceWriter | Operator evidence under `.kite/` | live Kite → persistent | Operator-run only; `.kite/` not inspected |

## 2. Market analysis pipeline (trace and reusability)

| Stage | Production component | Reusable for real trading? |
|---|---|---|
| Market data | `ops_bars_reader.py:76` (PostgreSQL) | **Logic yes; source must change** (see H1) |
| Analysis | `nifty_intelligence.py:218` → `underlying.py:122` | Yes |
| Candidate generation | Advisory flow: none (`nifty_intelligence.py:293-297` hard-sets `NO_SUITABLE_CANDIDATE`). PAPER flow: `options_engine/engine.py:161` `evaluate_chain` | `evaluate_chain` yes, after options access is enabled |
| Strategy evaluation | `trade_decision_engine.py:182` `evaluate_trade_decision` | Yes |
| Risk evaluation | `trade_decision_engine.py:85` (config validity only; counters default to 0 at `:89-92`); `operational_risk/option_sizing.py:271`; `desk_ops/risk_profile.py:261`; `ExecutionSafetyGate` | Yes, but the advisory "APPROVED" is not position-aware; the real path must use `ExecutionSafetyGate` |
| Order eligibility | `executable_options_ready=False` (`trade_decision_engine.py:435`, `:549`); `settlement/qualification.py:153` | Keep the hard-off until real execution is approved |
| Execution | PAPER ledger only (`pipeline.py:306-324`) | Replace with OMS route (I, M11) |

Strategy logic was not changed or redesigned.

## 3 / D. Production paper-trading component inventory

Classes: **A** = remove from production, **B** = keep for offline testing, **C** = shared (keep), **D** = uncertain or coupled.

| Component | Evidence | Class |
|---|---|---|
| `src/desk_ops/live_paper_app.py` (PAPER session controller) | START `:365`, compose `:476` | A |
| `live_paper_runtime.py`, `live_paper_harness.py`, `live_paper_provider.py`, `live_paper_operator.py`, `paper_lifecycle.py`, `continuous.py` | `assemble_live_continuous_paper` `live_paper_runtime.py:159` | A |
| `src/desk_ops/paper_engine_service.py` | Hosts the HTTP server **and the advisory flow** | D (rename/refactor, not delete) |
| `src/desk_ops/live_paper_app_server.py` | PAPER endpoints, plus shared `/api/health`, `/api/bars`, `/api/decision`, `/api/intelligence`, `/api/shutdown` | D (split) |
| PAPER HTTP routes | `GET /` page `:615-618`; `/api/snapshot` `:776`; `/api/risk/confirm` `:820`; `/api/control/*` `:829-840`; `paper_*` commands `:503-530` | A |
| Shared HTTP routes | `/api/health` `:757`, `/api/bars` `:619`, `/api/decision` `:681`, `/api/intelligence` `:691`, command blocklist `:452-485` | C |
| `src/options_paper/*` (service, repositories) | Simulated ledger, marks, P&L (`service.py:302`, `:356`) | A (`validate_stop` / `ManualStop` are generic: D) |
| `src/execution/oms/paper_venue.py`, `paper_route.py` | No `src` caller; tests only | A in production / B as test fixture |
| `src/execution/paper_adapter.py` | Imported by `execution/__init__.py:67` ✔ | A, but coupled (see K) |
| `src/execution/integration.py` | Gateway admit typed to `OptionsPaperService` | D |
| `src/paper_trading/*`; `monitoring/paper_session*.py`, `paper_runner_*.py`, `paper_feed_gate.py` | Index-point shadow runner (PostgreSQL `paper_test`) | A (`synthetic_*`, `signal_source` B) |
| `monitoring/paper_collector_supervision.py` | Used by the real read-only host (`real_readonly_desk_host.py:39`) | C (misnamed) |
| `monitoring/paper_health_providers.py` | Used by `desktop_app/boundary.py:581`, `:860` | D |
| `desk_ops/analytics.py` | Paper P&L analytics | A |
| `desk_ops/operator_preflight*.py`, `scripts/run_operator_preflight.bat` | Paper preflight | A |
| `desk_ops/replay.py` | Synthetic replay, but defines `MarketObservation` used by Kite feeds ✔ | D |
| `desk_ops/recorded_quotes.py`, `dataset.py`, `fixtures/*`, `feeds.Synthetic*`, `execution/oms/mock_broker.py`, `execution/mock_kite.py` | Offline/test | B |
| `desk_ops/runtime.py` `DeskRuntime`, `options_engine/pipeline.py` | Generic gates, but the ledger is `OptionsPaperService` | D (split behind a port) |
| `desk_ops/cli.py` paper modes | `--once`, `--session`, `--continuous`, `--analytics` | A (`--replay` B, `--kite-options-smoke` C) |
| SQLite paper tables | `options_paper_meta/candidates/trades/events/sessions` (`options_paper/sqlite_repository.py:26-55`); `paper_venue_orders` (`paper_venue.py:35`) | A |
| PostgreSQL paper tables | `migrations/006`, `007`, `008`, `010` (paper_shadow_trades, paper_signals, paper_positions, …, options_paper_trades) | A (needs migration approval; existence in DB unverified) |
| Scripts | `scripts/start_nifty_paper_engine.ps1`, `stop_nifty_paper_engine.ps1`, `launch_nifty_paper_desk.bat` | A/D (the stop script's `/api/shutdown` is shared) |
| Config | `config/operator/manual_stop.json`, `completed_bars.json` (templates); `launch_paths.json` `paper_journal` | A/D |
| Risk config | `config/operator/desk_config.json` (`environment: PAPER_LIVE_DATA`) | C; **owner-only, not to be changed** |
| UI paper surfaces | See section 7 | A/redesign |

## 4. Real Zerodha execution architecture: existing vs missing

| Capability | Exists (file : symbol) | Wired in production? |
|---|---|---|
| Authentication | `broker_auth/helper.py:149`, `callback.py:100`, `file_protection.py:89`, `integrations/kite/auth.py:73`; expiry `broker_auth/models.py:16`, `:127` (informational) | UI auth panel (gated off) |
| Order placement | `execution/oms/broker.py:104` `BrokerOrderPort`; `oms/service.py:214` `submit` | No real adapter; **`kite.place_order` is never called** |
| Order status | `oms/service.py:324` `sync_order` (pull), `:346` `_apply_status`, `:596` `recover_stranded` | Tests only; no postback/WebSocket order updates |
| Modify / cancel | `oms/service.py:407`, `:536`; cap `MAX_MODIFICATIONS_PER_ORDER=25` `:64` | Tests only |
| Partial fills | `oms/service.py:99` `_vwap`; `store.py:525-530`, `_apply_position:578` | Tests only |
| Broker positions (read) | `integrations/kite/order_read.py:180` `KiteBrokerReadClient` (`fetch_positions:214`) | R1.5/R1.6 CLIs only; **no margins/holdings/quote reads** |
| Reconciliation | `oms/reconciliation.py:88`, `reconciliation_runner.py:37`, `reconciliation_store.py:104` | Paper venue only (`paper_route.py:210-217`) |
| Rate limiting | `compliance/rate_control.py:112` | Inside OMS (tests) |
| Algo tagging | `oms/model.py:52` `broker_tag_for` (20 chars); `compliance/algo_id.py:36` (≤8 chars, mode UNVERIFIED) | **Conflict: 20 vs 8 chars; no `algo_id` field in payload** |
| Order validation | `oms/model.py:134` `validate_order_request`; `execution_safety.py:262` `ExecutionSafetyGate`, `:90` `sign_owner_approval` | Tests only |
| Emergency stop | `compliance/emergency_stop.py:92` (tier 1 only); `estop_cli.py`; `oms/emergency.py:39` (cancel-all, gated) | CLI only; engine and UI don't construct it |
| Audit | `compliance/audit_trail.py:217`; OMS hash chain `store.py:436-467`; `operations/evidence_archive.py:70` | Audit store yes; archive not scheduled |
| Static egress IP | `compliance/egress_ip.py:98` **and** `compliance/network_security.py:67` (two incompatible APIs) | Neither constructed; no IP lookup provider |

## E. Components to retain

- **Kite authentication:** `broker_auth/*` (secure helper, state callback, ACL, revocation), `integrations/kite/auth.py`, `storage.py`.
- **Market data acquisition:** WebSocket, normalisation, candle building and validation (`live_feed.py`, `ticks.py`, `candle_builder.py`, `live_quality.py`, `feed_health.py`, `market_data/validation*.py`). The *persistence* step changes (see G).
- **Analysis and decision logic:** `underlying.py`, `nifty_intelligence.py` evaluation, `trade_decision_engine.py`, `options_engine/engine.py`, `operational_risk/option_sizing.py`, `desk_ops/risk_profile.py`, `settlement/qualification.py`. The strategy logic stays unchanged.
- **Execution core:** OMS (`execution/oms/service.py`, `store.py`, `model.py`, `states.py`, `reconciliation*.py`, `emergency.py`), `execution_safety.py`, `compliance/rate_control.py`, `emergency_stop.py`, `estop_cli.py`, `audit_trail.py`, `egress_ip.py`, `evidence_archive.py`, `integrations/kite/order_read.py`, `operations/read_only_kite.py`, `execution/gates.py`.
- **Offline test infrastructure (B):** `DeterministicMockBroker`, `mock_kite.py`, synthetic feeds, fixtures, recorded-quote loader, `tests/isolation`.
- **Desktop UI shell:** broker connection panel, system health, strategy intelligence, journal framework.

## F. Components to remove (production paper trading)

Removal is **not authorised** by this audit. Each item needs the decoupling in J first.

1. The PAPER session controller and runtime: `live_paper_app.py`, `live_paper_runtime.py`, `live_paper_harness.py`, `live_paper_provider.py`, `live_paper_operator.py`, `paper_lifecycle.py`, `continuous.py`.
2. The simulated ledger `src/options_paper/*` from production composition (keep `validate_stop` by moving it).
3. PAPER HTTP routes (`GET /`, `/api/snapshot` in its paper form, `/api/control/*`, `/api/risk/confirm`, `paper_*` commands).
4. The index-point paper runner `src/paper_trading/*` and its `monitoring/paper_*` wiring.
5. `desk_ops/analytics.py`, paper preflight, paper CLI modes, paper launch scripts and templates.
6. `execution/paper_adapter.py` and the PAPER special cases in `execution/integration.py`. `paper_venue.py`/`paper_route.py` stay only as test fixtures (B).
7. UI paper surfaces (section 7), the legacy Tk shell, and the engine HTML control page.
8. PostgreSQL paper tables (`migrations/006-010`): only by a separately approved migration, after confirming they exist.

## G. Components requiring modification

| Component | Change needed | Why |
|---|---|---|
| `collector_cli` (`--persist --reconcile`), `supervisor_runtime.py:67`, `recovery.py:160-161`, `persistence.py`, `reconciler.py` | Stop permanent PostgreSQL writes; replace with a non-persistent (in-memory or bounded rolling) bar store; reconciler fills memory, not the DB | H1/H2. **Collector closure: needs scope review and restart approval** |
| `ops_bars_reader.py` and its callers (engine, UI, intelligence) | Read bars from the new non-persistent source | Depends on above |
| `collector_cli._append_status_jsonl` / `live_feed.status_summary` | Stop writing `latest_price` (and other prices) to the persistent JSONL | H5. Collector closure |
| `nifty_intelligence.record_analysis_history`, `trade_decision_engine.record_trade_decision`, audit payloads | Stop or minimise persistence of price-derived values, pending clarification | H6–H8 |
| `live_intelligence` service and store | Stop persisting forecasts/event prices in the UI process; move into the engine | H9; "engine is sole writer" |
| `desktop_app/boundary.py`, `qorvex_ui/data_adapters.py`, `remote_boundary.py` 404 fallbacks | Remove UI direct PostgreSQL/SQLite access and UI-side writes | Engine as sole writer; DSN out of UI |
| `src/execution/__init__.py:67` | Stop importing the paper adapter at package import | Decoupling |
| `desk_ops/replay.py` `MarketObservation` | Move to a neutral module (imported by `integrations/kite/option_quotes.py:15`, `options_live_feed.py:14`) ✔ | Decoupling |
| `desk_ops/runtime.py`, `options_engine/pipeline.py` | Depend on an execution/ledger port, not `OptionsPaperService` | Decoupling |
| `paper_engine_service.py` / `live_paper_app_server.py` | Split into an analysis/real-trading engine service with shared endpoints | Removal of A without losing health/decision APIs |
| `oms/model.py` tag vs `compliance/algo_id.py` | Resolve the 20- vs 8-character conflict; add `algo_id` field once Zerodha confirms | M10 |
| `compliance/egress_ip.py` vs `network_security.py` | Unify into one verifier API | M9 |
| `integrations/kite/cli.py` `secure_login` | Gate CLI login consistently (currently bypasses `helper.main` gate) | M14 |
| UI risk/positions/P&L widgets | Remove hard-coded fallbacks (₹10,000, ₹400, 3 trades at `screens.py:749`, `:834-844`) | Avoid fabricated limits |

## 5 / H. Data-compliance risk register

Zerodha's written response, as quoted by the owner:
- (Z1) live data may be used for permitted personal analysis;
- (Z2) it must not be used for paper or mock trading;
- (Z3) the proposed permanent PostgreSQL storage of Kite data is not allowed;
- (Z4) public redistribution or display is prohibited.

Derived data is **not** assumed to be unrestricted. "Clarification" means a written answer from Zerodha is needed.

| # | Data | Where stored | Temp / persistent | Writer | Reader(s) | Clearly permitted? | Clarification needed? |
|---|---|---|---|---|---|---|---|
| H1 | NIFTY 1m/5m OHLC from WebSocket (`kite_websocket`) | PostgreSQL `nifty_market_ops.market_bars` | Persistent | `persistence.py:285` → `bars.py:160` | `ops_bars_reader.py:76` (engine, UI, intelligence), reconciler | **No (conflicts with Z3)** | Only on retention alternatives (e.g. how long a rolling buffer may last) |
| H2 | NIFTY OHLC gap-fill from Kite historical (`kite_historical`) | Same table | Persistent | `reconciler.py:752` → `bars.py:192` | Same | **No (Z3)** | Same |
| H3 | ~270,804 1m + 54,170 5m NIFTY bars, 2024–2026, tagged `kite_historical` | PostgreSQL `trading_desk.market_bars` | Persistent | No current writer (earlier runs, inferred) | `database/connection.py` users, `desk_control/dataset.py`, `paper_session.py:66` | **No (Z3)** | Owner decision on disposition; **counts are from `docs/research/M2_0_EXISTING_DATA_INVENTORY.md:9-12`, not re-queried** |
| H4 | NIFTY instrument row | PostgreSQL `instruments` (both DBs) | Persistent | `bars.py:87` | `bars.py:283` | Unclear (Kite metadata) | Yes (low risk) |
| H5 | Latest tick price, tick timestamps, gap windows | `logs/nifty_collector_status.jsonl` (107 MB) | Persistent log | `collector_cli.py:33` | `desk_ops/health.py:241`, `boundary.py:460`, `live_paper_provider.py:32` | **Not clearly** (raw live price kept on disk indefinitely) | Yes |
| H6 | Analysis results: last_close, VWAP, support, resistance, momentum, volatility (120 rows) | SQLite `data/paper_session.sqlite` `nifty_analysis_history` | Persistent | `nifty_intelligence.py:112` (also on engine `GET /api/intelligence`, `server:700`) | `list_analysis_history:162`, UI | Analysis itself is Z1; **persisting price-revealing results is not clearly permitted** | Yes |
| H7 | Trade decision records with embedded close/S/R/volatility (3 rows) | SQLite `nifty_trade_decisions` | Persistent | `trade_decision_engine.py:465` (POST `/api/decision/evaluate`) | Engine, UI | Not clearly | Yes |
| H8 | Decision audit events (candle timestamps, decision text) | SQLite `data/compliance_audit.sqlite` (13 events) | Persistent (designed for 5-year retention) | `audit_trail.py:255` via `trade_decision_engine.py:616-660` | Compliance | **Tension:** audit retention obligations vs Z3 | Yes: what market-data content audit records may contain |
| H9 | Forecasts and events: close, ATR, quantiles, PDH/PDL prices | SQLite `data/live_intelligence/live_intelligence.sqlite` (append-only) | Persistent | `live_intelligence/service.py:72/98` **in the UI process** | UI panels | Not clearly | Yes |
| H10 | PAPER candidates, trades, premiums, P&L | SQLite `options_paper_*` | Persistent | `options_paper/sqlite_repository.py:223/238/261` | Engine, UI | **No if sourced from Kite (Z2)** | No. Currently 0 rows ✔; the code path must be removed |
| H11 | Paper shadow trades/positions (prices) | PostgreSQL `paper_test` (migrations 005–009) | Persistent | `monitoring/paper_session.py`, `paper_trading/*` | Paper reports | **No (Z2, Z3)** | Existence unverified; owner to confirm |
| H12 | Settlement observations and canonical versions | PostgreSQL migrations 012/013 tables | Persistent if applied | `settlement/pg.py:203/245/289` | Settlement | **No (Z3)** | Do not apply these migrations |
| H13 | Raw live packets, NFO contract list, smoke reports | `.kite/s0/run_*`, `.kite/options_smoke/run_*` | Persistent if present | `s0_probe` EvidenceWriter, `kite_options_smoke.py:463` | Operator | Not clearly | **Not inspected** (`.kite/` is off-limits); owner should check |
| H14 | Instrument token cache | `.kite/instruments_nse.json` | Persistent cache | `instruments.py:220` | `KiteInstrumentService` | Unclear (tokens only) | Yes (low risk) |
| H15 | In-memory ticks, candles, quotes, endpoint cache (4 s) | Process memory | Temporary | `live_feed.py:226`, `candle_builder.py:217`, `server:350` | Same process | **Yes, for personal analysis (Z1)** | Confirm acceptable buffer duration |
| H16 | UI display of spot, ticks, candles, levels | Private desktop window; engine bound to loopback (`server:873-874`) | Display only | — | Owner | Personal display appears consistent with Z1/Z4 | Yes if screenshots/sharing are planned. **Do not publish** |
| H17 | CSV-derived OHLC (`NIFTY 50_5minute.csv`) and research stores | SQLite `historical_lab.sqlite` `raw_records`, research DBs, `data/historical_intelligence/live_evidence/*.json` (tracked) | Persistent | `historical_intelligence/store.py`, `scripts/run_m3_*` | Research | Source not shown to be Kite; **licensing UNKNOWN** | Yes: confirm origin and licence |
| H18 | PAPER engine use of Kite data (REST masters/quote, Kite-derived bars) | — | — | `live_paper_provider.py:391`, `kite_options_smoke.py:1075` | PAPER path | **No (Z2)** | No. Currently not exercised (START refused) ✔; must be removed |

**What this register does not do:** it doesn't recommend deleting or hiding existing data. Any deletion of H1–H3, H11 and H13 is an owner decision with production-data risk. It should be documented, not concealed, and Zerodha may need to be told how prior storage was remediated.

## 6. Options access boundary (preserved)

- **Greeks, IV and PCR are not computed anywhere in `src`.** They appear only as "UNAVAILABLE" labels (`qorvex_ui/screens.py:799`, `:1313`, `:1410`).
- **The advisory flow never emits a contract** (`nifty_intelligence.py:293-297`; `trade_decision_engine.py:385-388`, `:435`).
- **The only contract-selecting path is the PAPER session**, which is refused as launched and whose options WebSocket is never connected.
- **Gates in force:**
  - `gates.py:13-15`;
  - the OMS allows only NFO and refuses SL-M on options (`oms/model.py:29`, `:173-174`);
  - the historical evidence gate defaults to DISABLED (`historical_evidence.py:47`).
- **Recommendation:** keep NIFTY index analysis (advisory flow) as its own module, separate from any future NFO execution path. Do not activate NFO or synthesise option data until the owner enables options access.

## 7. Desktop UI audit

All 12 pages are listed with their nav entries at `src/desktop_app/models.py:18-29`, and the page stack is built at `src/qorvex_ui/main_window.py:280-338`.

| Area | Items (file : line) | Recommendation |
|---|---|---|
| Paper session controls | Confirm Risk / Start / Pause / Resume / Stop PAPER (`screens.py:1017-1028`, handler `:1138-1157`); PAPER state panel (`:1013`, `:1355-1363`); engine HTML page (`live_paper_app_server.py:85-101`); Tk shell (`desktop_app/views.py:265-316`) | **Remove**; later **Add** a real-session arm/disarm with typed confirmation |
| Simulated positions | Dashboard positions tab (`screens.py:532-537`); "POSITIONS MONITOR (PAPER / SIMULATED)" (`:1992-2009`) | **Redesign** around broker positions plus reconciliation |
| Simulated P&L | SESSION P&L (`:391`), EQUITY CURVE (PAPER) (`:466-475`, direct SQLite); Performance page (`:2994-3088`); hard-coded "Live Trading Results" (`:1749-1760`) | **Redesign** (engine-sourced, real/paper separated); **remove** hard-coded blocks |
| Live market analysis | Three duplicate NIFTY charts (`:410-431`, `:948-969`, `:4082-4107`); session metrics computed in UI (`:4217-4255`); LiveIntel panels (`live_intel_panels.py:42-131`) | **Redesign**: one chart, engine-computed, personal use only (H16) |
| Strategy intelligence | Decision panel (`:981-990`), KPIs (`:927-938`), decision flow (`:1543-1553`), hard-coded parameter registry (`:1555-1583`) | **Retain**; redesign the hard-coded registry |
| Positions & orders | Order blotter (`:2016-2042`, always empty: no `order_ledger_path`), static "REAL EXEC: DISABLED" badges (`:1946-1949`) | **Redesign** to a broker orderbook; drive badges from engine state; **Add** cancel/modify/flatten/kill-switch as engine commands |
| Trade journal | KPIs (`:2470-2491`), ledger and inspector (`:2506-2610`); "SQLITE READ-ONLY" badge but the connection is read-write (`options_paper/sqlite_repository.py:101-103`) | **Retain**; fix read-only access; add broker trade ID and charges |
| Zerodha connection | `broker_connection_panel.py:54-145` | **Retain**; **Add** expiry countdown and daily re-login prompt |
| Risk management | Policy matrix (`:3553-3559`, reads local config, not `/api/risk`); draft editor and Save/Activate with no confirmation (`:3597-3648`); hard-coded meter fallbacks (`:834-844`) | **Redesign**: engine-sourced, confirmation for real-money limits; **Add** margin utilisation |
| System health | Header pills (`main_window.py:215-222`), monitoring page (`screens.py:4573-5047`) | **Retain**; **Add** broker API and rate-limit row |
| Historical Lab | `historical_intelligence/lab_screen.py:671` (own SQLite) | **Remove** from the trading UI (separate research tool) |
| Settings | `screens.py:5170-5378`; `confirm_sensitive_actions` stored but never enforced | **Retain**; enforce confirmations |

**PAPER labelling:** the header pill (`main_window.py:215`) and roughly 40 screen strings (`screens.py`).

**Direct data access that bypasses the engine:**
- a read-write journal connection;
- `live_intelligence.sqlite` writes from the UI;
- PostgreSQL fallback via `NIFTY_OPS_DSN` on engine 404s (`remote_boundary.py:467`, `:521`, `:625`);
- `nifty_analysis_history` writes in fallback (`boundary.py:1407-1411`).

## I. Missing real-trading infrastructure

| # | Missing | Evidence of the gap |
|---|---|---|
| M1 | Real Kite `BrokerOrderPort` adapter (mutable client; variety, product, market protection, tag/algo_id mapping, error to outcome, session-expiry handling) | `oms/broker.py:1-5`; `oms/service.py:123-131` |
| M2 | Production market-data/instrument port for the safety gate (tick size, freeze qty, quote age), **without persistent storage** | Only `PaperMarketData` (`paper_route.py:84`) |
| M3 | Margin port (`margins`, `order_margins`) | No such calls in `src` |
| M4 | Broker-derived P&L port | Only `LedgerRealisedLoss` (`paper_route.py:142-151`) |
| M5 | Verified real Kite payload mapping (transient statuses, trade_id) | `order_read.py:28-35`, `:106` |
| M6 | OMS reconciler wired to `KiteBrokerReadClient` | `paper_route.py:210-217` only |
| M7 | Order-update stream/postbacks (optional; pull sync exists) | None in `src` |
| M8 | Attestation key provisioning | `kms.py:47`, `:68` (unconfigured / test-only) |
| M9 | Egress-IP lookup provider, config, unified verifier | `egress_ip.py:118-119`; two APIs |
| M10 | Algo-ID/tag resolution | `oms/model.py:52` vs `compliance/algo_id.py:27`, `:85-87` |
| M11 | Real-mode OMS composition and `DeskRuntime` route | `live_paper_runtime.py:191-201` has no route |
| M12 | Emergency-stop tiers 2/3 (broker cancel-all command, flatten workflow) | `emergency_stop.py:1-7`; `oms/emergency.py:8-10` |
| M13 | Engine commands and UI for real orders/positions/margins/uncertain-order resolution | Blocklists `server:452-485`, `remote_boundary.py:681-687` |
| M14 | Session-expiry enforcement (refuse submits near/after 06:00 IST); gate the CLI login | `broker_auth/models.py:127`; `integrations/kite/cli.py:51`, `:58` |
| M15 | Activation path (readiness config producer, owner gate flips, restarts) | `live_readiness.py:32-52` |
| M16 | **Compliant market-data store** (non-persistent bars for analysis and gate) | H1–H3 |
| M17 | External: Zerodha written answers (automation, static IP, algo ID, SL-M, data retention), static IP registration | M4.6 register; closure report §7 |

## J. Dependency and implementation sequence

1. **Owner and external, in parallel:**
   - written Zerodha clarifications on H4–H9, H13–H17 and retention-buffer duration;
   - a decision on existing stored data (H1–H3, H11);
   - static IP and algo-ID questions (M17).
2. **Data-compliance remediation (blocking everything else):**
   1. Design the non-persistent bar store (M16).
   2. Change the collector to stop PostgreSQL writes and status-log prices. This needs collector-closure scope review and restart approval.
   3. Point `ops_bars_reader` consumers at the new source.
   4. Stop or minimise derived-data persistence per the clarifications.
   5. Remove UI-side DB writes and PostgreSQL fallbacks.
3. **Paper decoupling:**
   1. Move `MarketObservation` out of `replay.py`.
   2. Remove the paper import from `execution/__init__.py`.
   3. Put `DeskRuntime`/`pipeline` behind an execution port.
   4. Split the engine service into shared and paper parts.
4. **Paper removal (F)** and UI paper-surface removal. Any PostgreSQL paper-table changes need a separate migration approval.
5. **Real-trading read-only foundation:** M5 → M2, M3, M4 → M9 → M6.
6. **Order path:** M10 → M1 (fixture-tested only) → M11 → M14, M12 → M13.
7. **Activation (M15):** only after M17 answers, owner gate flips and approved restarts.

## K. Risks of removing each paper-trading component

| Component | Risk if removed naïvely | Mitigation |
|---|---|---|
| `execution/paper_adapter.py` | **Breaks every `src.execution.*` import** (including `execution.gates` used by the engine and UI) because `execution/__init__.py:67` imports it ✔ | Remove the package-level import first |
| `desk_ops/replay.py` | **Breaks Kite options market-data modules** (`option_quotes.py:15`, `options_live_feed.py:14`) ✔, and `kite_live_source`, `recorded_quotes`, `dataset`, `continuous` | Move `MarketObservation` to a neutral module |
| `options_paper/*` | 20 `src` importers, including `runtime.py`, `pipeline.py`, `owner_inputs.py`, `desktop_app/boundary.py`, `qorvex_ui/data_adapters.py`; `owner_inputs` feeds `execution_safety` / `real_operator` | Port abstraction, then remove |
| `live_paper_runtime.py` | `owner_inputs.py:22` imports it, and the real path depends on owner inputs | Move the shared validators out |
| `paper_engine_service.py` / `live_paper_app_server.py` | Removes `/api/health`, `/api/bars`, `/api/decision`, `/api/intelligence`, `/api/shutdown`, which the UI and the stop script depend on; `remote_boundary.py:23`, `composition.py:12` import the service | Split, rename, keep the shared endpoints |
| `live_paper_app.py` | Imported by `composition.py` (in-process mode) | Adapt composition |
| `paper_trading/*`, `monitoring/paper_*` | `monitoring/paper_collector_supervision.py` is used by the real read-only host and `collector_liveness.py`; `paper_health_providers` by `boundary.py` | Keep/rename the shared modules |
| `trade_journal/*`, `operational_risk/guard.py` | **In the collector import closure** via `monitoring/__init__.py:53` → `risk_gate` → `guard` → `trade_journal` | Needs collector restart approval |
| `desk_ops/analytics.py` | UI Performance and equity widgets go blank | Replace with an engine-sourced real P&L first |
| PostgreSQL paper tables | Production data loss; needs migration | Separate approved migration with backup |
| `nifty_analysis_history` / `nifty_trade_decisions` | Live in the paper journal file; removing the file loses decision history and audit linkage | Relocate or decide retention per H6–H8 |
| Tests | About 32 test files import `options_paper`; many paper tests encode current behaviour | Retire or convert alongside, classified per baseline |

## L. Recommended next implementation milestone

**Milestone 3: Kite data-compliance remediation and paper decoupling (no execution changes).**

Scope:
1. Implement a **non-persistent market-data store** (bounded in-memory, session-scoped) that feeds the analysis pipeline and UI charts.
2. Stop PostgreSQL persistence in the collector and remove `latest_price` from the status log. This touches the collector closure, so **owner scope review and restart approval are required**.
3. Stop UI-process DB writes and PostgreSQL fallbacks.
4. Apply the derived-data retention rules once Zerodha clarifies.
5. Do the decoupling steps in J item 3.
6. Disable the production PAPER session path while keeping offline test fixtures.

**Pre-conditions for owner action:**
- written clarification from Zerodha on derived data, buffers, logs and audit content;
- a documented decision on the existing PostgreSQL Kite data;
- approval for collector code changes and restart.

**Out of scope:** real order placement, options activation, gate changes, risk-config changes.

---

## Safety statement for this audit

- `REAL_EXECUTION_AVAILABLE`, `order_mutation_enabled()`, `LIVE_BROKER_AUTH_ENABLED` and `broker_cancel_all_enabled()` are all False.
- The risk hash `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` is unchanged.
- No process was started, stopped or restarted. No Zerodha login, no orders.
- `.kite/` and `.env` were not read. No database was queried except the read-only SQLite row counts and integrity checks above, and the engine's own read-only HTTP endpoints.
- No code, configuration, schema or Git state was changed. The only file written is this report (one new untracked file).

## Uncertainties

1. PostgreSQL contents (H3 row counts, whether paper tables exist, whether migrations 010/012/013 are applied) come from documents and migration headers, not live queries.
2. The origin of the `trading_desk.market_bars` data and of `NIFTY 50_5minute.csv` is not established.
3. `.kite/` evidence files (H13) were not inspected.
4. Whether any external process ever connects the options WebSocket; no `src` caller was found.
5. Whether the UI's 404 fallbacks ever fire against the running engine; latent unless an endpoint 404s.
6. Zerodha's response is taken as quoted by the owner. This audit is not a legal opinion.
