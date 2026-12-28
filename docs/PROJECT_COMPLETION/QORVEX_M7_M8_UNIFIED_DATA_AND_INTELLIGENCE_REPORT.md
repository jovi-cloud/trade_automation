# QORVEX M7+M8 — Unified Data and Intelligence Report

**Date:** 26 Dec 2026  
**Scope:** Genuine read-only Zerodha account integration architecture, live NIFTY market intelligence, unified observational orchestration, desktop presentation, isolated testing, and security/performance verification.  
**Verdict:** Safe M7+M8 implementation is complete. Genuine live Zerodha account retrieval remains **PENDING AUTHORIZATION**. Genuine live-market evidence was observed from the existing collector memory path as weekend **STALE** NIFTY bars; a fresh in-session live observation is not currently available. Production engine PID 5248 and desktop UI PIDs 13564/24284 were not restarted, so the running processes still serve the pre-M7/M8 code until the owner authorizes relaunch. Execution remains disabled.

Approved risk-profile SHA-256 after verification:

`config/operator/desk_config.json` = `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

This is **not** authorization to execute real trades. M9 was assessed only; it was not implemented.

---

## 1. Architecture changes

QORVEX now has independent observational subsystems joined by an engine-owned orchestration layer:

1. Broker account provider and snapshot service
2. Live NIFTY market-data reader over the existing collector transient store
3. Historical research provenance observer
4. Engine-side data-quality assessment
5. Existing NIFTY intelligence engine, extended in place
6. Risk and readiness assessment
7. Desktop monitoring presentation

Collector import-closure modules (`src/market_data/*`, collector CLI, agents) were not edited in this milestone. No duplicate collector or duplicate market-data store was created.

New modules:

- `src/execution/account_snapshot_service.py`
- `src/execution/account_reconciliation.py`
- `src/desk_ops/engine_observation.py`
- `src/desk_ops/unified_observation.py`
- `src/desk_ops/live_market_quality.py`
- `src/desk_ops/candle_processing.py`
- `src/desk_ops/market_session_state.py`
- `src/desk_ops/historical_research_context.py`

Existing modules extended:

- `src/execution/broker_account.py`
- `src/integrations/kite/order_read.py`
- `src/execution/execution_readiness.py`
- `src/desk_ops/nifty_intelligence.py`
- `src/desk_ops/live_paper_app_server.py`
- `src/desktop_app/models.py`, `remote_boundary.py`, `boundary.py`
- `src/qorvex_ui/screens.py`, `main_window.py`, `broker_connection_panel.py`

New endpoints on the engine HTTP surface:

- `GET /api/health` now attaches computed readiness, `account_observation`, and `unified_health`
- `GET /api/account`
- `GET /api/unified`

Production account composition uses `AccountSnapshotService(provider=None)` while `LIVE_BROKER_AUTH_ENABLED` is False. That path does not load session files or `.kite/` contents.

---

## 2. Account integration implementation

### 2.1 Read-only provider

`KiteReadOnlyAccountProvider` now requires:

- account identity
- connection status
- available funds
- available margin
- used margin
- positions
- open orders
- realised P&L
- unrealised P&L
- timezone-aware observation timestamp
- source `KITE_READ_ONLY`
- provider health / freshness via the snapshot service

`KiteBrokerReadClient` now exposes documented read calls: `profile()`, `margins()`, `positions()`, and `orders()`. Mutation methods remain refused by `ReadOnlyKiteClient`.

`MockOfflineAccountProvider` and `PaperSimulationAccountProvider` remain non-genuine. They cannot satisfy the genuine snapshot service.

### 2.2 Validation and fail-closed reasons

Machine-readable refusals include:

- `broker_identity_unverified`
- `broker_funds_unavailable`
- `broker_used_margin_unavailable`
- `broker_positions_unavailable`
- `broker_orders_unavailable`
- `broker_pnl_unavailable`
- `broker_account_timestamp_naive`
- `broker_account_timestamp_in_future`
- `broker_account_timeout`
- `broker_account_rate_limited`
- `broker_session_expired`
- `broker_account_identity_mismatch`
- `broker_account_not_genuine`
- `broker_account_stale`
- `broker_account_unreconciled`
- `live_broker_auth_disabled`

A stale cached snapshot is retained only as `last_successful`. Public figures are `UNAVAILABLE` unless the current snapshot is genuine, fresh, and reconciled. Identity is masked. Credentials and tokens are omitted.

### 2.3 Reconciliation

`reconcile_account_records()` compares broker positions/orders with internal QORVEX records and reports:

- `EXTERNAL_POSITION`
- `MISSING_BROKER_POSITION`
- `QUANTITY_MISMATCH`
- `UNMATCHED_BROKER_ORDER`
- `UNMATCHED_INTERNAL_ORDER`
- `INCOMPLETE_SNAPSHOT`

Discrepancies are explained. They are never repaired through broker mutation.

Readiness now requires timezone-aware account evidence no older than `DEFAULT_MARGIN_MAX_AGE_SECONDS = 60`, plus verified positions and reconciled orders.

---

## 3. Genuine account verification status

| Check | Result |
|---|---|
| Read-only provider architecture | Implemented and synthetically tested |
| Production default while auth is disabled | `live_broker_auth_disabled`; figures `UNAVAILABLE` |
| Genuine read-only Zerodha snapshot obtained | **PENDING AUTHORIZATION** |
| `.kite/` or session-token files accessed | No |
| `LIVE_BROKER_AUTH_ENABLED` | Remains False |

Independent verification of a genuine account snapshot was not performed. Synthetic fixtures were used only for parsing, fail-closed, freshness, mock/genuine separation, and reconciliation tests. Those tests are not genuine broker validation.

The running desktop Broker Connection screen currently shows:

- Broker session `UNKNOWN`
- `Account: -   Broker: -`
- Market data `MARKET CLOSED`
- Collector `RUNNING`
- Supervisor header `WAITING_FOR_AUTH`

That visible state is consistent with the authentication boundary. It is the pre-restart UI.

---

## 4. Market-data improvements

The existing live path remains:

Kite collector → in-memory `TransientBarStore` → authenticated loopback transient server → `ops_bars_reader` → engine intelligence.

Engine-side additions validate:

- missing, duplicate, and out-of-order candles
- invalid OHLC and invalid volume
- candle alignment
- 1m → 5m aggregation, omitting incomplete buckets
- stale quote / stale underlying using approved thresholds
- provenance
- session state

Approved thresholds are read from `config/operator/desk_config.json`:

- `max_quote_age_seconds = 10`
- `max_underlying_age_seconds = 120`
- `max_collector_evidence_age_seconds = 120`
- `max_spread_pct = 2`

The risk profile was not modified.

Session classification covers `PRE_MARKET`, `MARKET_OPEN`, `INTRADAY`, `MARKET_CLOSE`, `WEEKEND`, `HOLIDAY`, `FEED_DISCONNECTED`, and `STALE_DATA`. Weekend evidence is not classified as fresh live data.

Collector restart and supervisor behaviour were not changed.

---

## 5. Historical / live provenance

The approved dataset `research/candidate_datasets/NIFTY 50_5minute.csv` remains on disk.

`observe_historical_research_context()` reports presence and provenance `HISTORICAL_RESEARCH`. It does not merge live Kite bars into historical storage, and it does not relabel live observations as historical. Isolated tests never read the licensed CSV; they use a temporary fixture path.

On this workstation, an out-of-test presence check found the CSV present. `used_in_live_intelligence` remains False. Licensing status remains `LICENSING_BLOCKED`.

Kite live data:

- is not persisted by the new modules
- is not fed into PAPER OMS
- is not used as a virtual-trading substitute

---

## 6. Intelligence improvements

The existing live NIFTY intelligence path was extended. No duplicate sentiment agent, momentum scanner, candidate evaluator, orchestrator, or Daily Desk service was created.

Each intelligence report now carries:

- regime and display class: `TRENDING`, `RANGE_BOUND`, `HIGH_VOLATILITY`, `LOW_VOLATILITY`, `UNCLEAR`
- regime evidence and confidence
- session state
- news sentiment kept `UNAVAILABLE` unless independently sourced
- market-derived sentiment labelled separately
- data-quality status
- contradictory / no-trade explanation
- `non_executable = True`

Analytical candidates remain observational. Existing status labels `REJECTED` and `NO_SUITABLE_CANDIDATE` were preserved.

On the current weekend runtime, isolated new engine code produced:

- session `WEEKEND`
- candidate `REJECTED`
- regime `UNCLEAR`
- `non_executable True`
- no-trade reason including stale/closed-session evidence and `account:live_broker_auth_disabled`

---

## 7. Unified orchestration

`collect_engine_observation()` collects account and market evidence independently. Account failure does not suppress market observation. Market failure does not suppress account observation. Historical unavailability does not cause live bars to be relabelled.

`build_unified_observation()` publishes independent status, freshness, provenance, and fault-isolation flags.

Verified on a temporary isolated engine process bound to an ephemeral loopback port, without touching PID 5248:

- account reason `live_broker_auth_disabled`
- market source `TRANSIENT_KITE_MEMORY`, freshness `STALE`, session `WEEKEND`
- historical provenance `HISTORICAL_RESEARCH`, live merge False
- readiness `NOT_READY`, `execution_ready False`
- no `access_token` / `api_secret` / `request_token` in the payloads

---

## 8. UI changes

The existing desktop UI was improved rather than replaced. No order ticket or execution control was added.

New Safety / account rows:

- Account Identity, Funds, Margin, Positions, Orders, P&L, Freshness, Reconciliation
- Unified Account, Unified Market, Unified Historical

Genuine figures are shown only when observation `genuine=True`, `figures_display=GENUINE`, and source `KITE_READ_ONLY`. Mock, PAPER, stale, or missing evidence remains `UNAVAILABLE`.

Market Intelligence now shows regime, session, `NON_EXECUTABLE`, and no-trade reason. News sentiment remains distinct from market-derived sentiment.

Broker Connection gained a genuine-account observation label. The running UI process does not yet contain this label because the UI was not restarted.

---

## 9. Desktop verification evidence

The visible QORVEX window was observed without restarting it. Window title: `QORVEX — Autonomous Trading System`. Process PIDs: 13564 / 24284.

Observed header:

- `PAPER MODE`
- `REAL EXEC: DISABLED`
- `MKT: CLOSED`
- `FEED: MARKET_CLOSED`
- `COL: RUNNING`
- `DB: AVAILABLE`
- `SUP: WAITING_FOR_AUTH`
- `ENG: CONNECTED`

Observed Dashboard / Trading Workspace:

- NIFTY 50 spot `NOT AVAILABLE`, `WEEKEND (CLOSED)`
- last 1m candle `15:29:00 IST`, close `25263.65`, source `kite_historical`, `STALE` / `DEGRADED`
- chart remained rendered
- decision `REJECTED`
- `Exec NOT_READY`
- PAPER session idle

Observed Market Intelligence:

- NIFTY 50 value `25263.65`
- last candle `2026-12-24 15:25:00+05:30`
- feed `CONNECTED (MARKET_CLOSE)`
- options functionality deferred
- news sentiment `UNAVAILABLE`
- decision explanation: 5m candle data is STALE

Observed System & Monitoring Safety tab, which still reflects the running old engine PID 5248:

- Owner risk approved
- `REAL=False | MUT=False`
- readiness `NOT_READY`
- A Market Data `market_data_unverified`
- B Account Data `broker_account_unavailable`
- Genuine Account `UNAVAILABLE`
- Exec Ready `NOT_READY`

Refresh and tab navigation were exercised on Dashboard, Trading Workspace, Market Intelligence, System & Monitoring, Safety, and Broker Connection. The window was returned to Dashboard afterwards.

Live API comparison against the still-running old engine:

| Surface | Live value |
|---|---|
| `/api/health` PID | 5248 |
| overall readiness | `NOT_READY` |
| account observation on live health | absent, because engine was not restarted |
| `/api/account` on live engine | HTTP 404 |
| `/api/bars` 1m | `TRANSIENT_KITE_MEMORY`, `kite_historical`, `STALE`, last `2026-12-24T15:29:00+05:30`, close `25263.65` |
| `/api/intelligence` | `REJECTED`, last close `25263.65`, sentiment `UNAVAILABLE` |

UI last-close and weekend/stale labels match the live bars and intelligence payloads. New M7/M8 UI rows cannot appear until the owner authorizes UI relaunch against a restarted engine.

---

## 10. Security verification

Confirmed after implementation:

- `REAL_EXECUTION_AVAILABLE = False`
- `order_mutation_enabled() = False`
- `LIVE_BROKER_AUTH_ENABLED = False`
- `broker_cancel_all_enabled() = False`
- risk hash unchanged
- account provider remains read-only
- production account service does not load session files
- public account payloads mask identity and omit secrets
- mock/PAPER figures cannot display as genuine funds
- new modules do not persist Kite live market data
- isolated tests keep PostgreSQL blocked
- transient loopback / HMAC / replay protections were not modified
- collector import-closure files were not edited in this milestone
- no `.kite/` contents were read
- supervisor 19096/18020, collector 26224/29908, engine 14512/5248, UI 13564/24284 remained running

`src/integrations/kite/collector_cli.py` remains dirty from earlier work; this milestone did not change it.

Git: the working tree was already dirty from prior milestones and user work. Nothing was staged, committed, stashed, reset, or cleaned. After this milestone the tree contains the new M7+M8 modules, tests, and the two required reports, alongside the pre-existing dirty paths.

---

## 11. Performance observations

- `collect_engine_observation()` against the live collector memory path completed in **0.077 s**
- observation does not persist bars
- in-memory bar limits were not changed
- account polling is demand-driven by health/account/unified/intelligence requests, not a new background trader
- freshness and security controls were not relaxed

Health, account, unified, and intelligence endpoints each assemble observation independently. That preserves fault isolation. After engine restart, UI refresh may recompute observation more than once per cycle. This is acceptable for current observational load.

---

## 12. Test results

Synthetic isolated tests only: `scripts\run_isolated_tests.py`. `NIFTY_OPS_DSN` withheld. Protected paths and PostgreSQL blocked.

### Focused M7+M8 suite

`tests.test_m7_m8_unified_observation`: **27 tests, OK**

Coverage includes provider parsing, missing identity/funds/margin/positions/orders/P&L, timeout, rate limit, session expiry, naive/future timestamps, mock/genuine separation, mutation refusal, stale snapshot suppression, cross-account refusal, reconciliation discrepancies, candle boundaries, 1m→5m partial-bucket refusal, approved quality thresholds, weekend/holiday/session states, historical/live separation, NON_EXECUTABLE intelligence, fault isolation, UI mock-fund refusal, and engine `/api/health` `/api/account` `/api/unified` fail-closed behaviour.

Related focused suites also passed: M6 readiness, M6R runtime integration, NIFTY intelligence pipeline, system monitoring telemetry, M3 Kite data compliance.

### Broader isolated regression

Modules: M7+M8, M6, M6R, M4.3, M3, M4B, dashboard chart/feed, M4.2 OMS, M4.5 OMS scenarios, PAPER OMS route, system monitoring telemetry, M4.0 desktop integration, desk health, M2 admission safety, NIFTY intelligence pipeline, M2.6 institutional intelligence, trade decision engine, A2.1 market regime, NSE calendar.

Result: **447 tests, OK (skipped=5)**.

Skipped cases remain the existing isolated-run skips:

- four M2 admission `LivePaperApp.start()` cases, because M3 refuses Kite live data in PAPER
- one live PostgreSQL intelligence case, because `NIFTY_OPS_DSN` is withheld

### Failure classification

| Class | Result |
|---|---|
| A. New regression | One Safety-key mismatch after new account/unified rows were added. `tests/test_system_monitoring_telemetry.py` was updated to the intended Safety surface. Subsequent runs passed. |
| B. Existing baseline failure | None remaining in the 447-test suite. |
| C. Environment failure | The five skipped cases above. |
| D. Test infrastructure failure | `tests.test_candle_quality_validation.test_20_no_database_writes_during_validation` errors under the isolated runner because it opens PostgreSQL and isolation blocks that connect. The other 19 candle-quality tests passed. This module is outside the M6R 399-test baseline and was not modified in M7+M8. It was not weakened or hidden. |

Synthetic tests do not constitute genuine broker or live-market validation.

---

## 13. Remaining limitations

1. Genuine Zerodha account snapshot was not retrieved. Status: **PENDING AUTHORIZATION**.
2. Supervisor remains `WAITING_FOR_AUTH`. Kite session-expired events are visible in the operations stream.
3. Current genuine market evidence is weekend **STALE** last-session data from 24 Dec 2026, not a fresh in-session live observation.
4. Running engine PID 5248 still serves the old `/api/health` and returns 404 for `/api/account`.
5. Running UI does not yet display the new account/unified/intelligence fields.
6. Production `MarginPort` / safety-gate wiring to a live account snapshot is prepared at the observation layer and is not live until auth is authorized.
7. Internal QORVEX position/order books used for reconciliation are currently empty observational records unless later OMS evidence exists. After a genuine snapshot, any broker position would be reported as an external discrepancy until internal records exist. That is fail-closed and correct.
8. NIFTY options remain deferred.
9. Production PAPER OMS remains inactive.

---

## 14. Required owner approvals

Do not proceed without separate owner authorization for any of the following:

1. Enable `LIVE_BROKER_AUTH_ENABLED` and complete a genuine read-only Zerodha login.
2. Restart the engine so `/api/health`, `/api/account`, and `/api/unified` serve the new observation layer.
3. Relaunch the desktop UI so the new account, market, and unified-health presentation is visible.
4. Any collector or supervisor restart.
5. Production PAPER OMS activation.
6. Any execution-gate change.
7. M9 implementation.

**Stop condition:** safe M7+M8 work is complete. Waiting for owner review.
