# QORVEX Interface Functionality Audit (Stage 2)

**Audit Scope:** Complete PySide6 Desktop Workstation (`src/qorvex_ui/`) and Application Boundary (`src/desktop_app/`)  
**Safety Baseline Verified:** `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`, PAPER-only execution.

---

## 1. Overall Interface Implementation Assessment

The QORVEX PySide6 workstation has a complete 10-screen visual shell, a 4-band multi-panel Dashboard, a 4-pane PAPER Trading Workspace, and read-only bindings to `DeskEngineBoundary` / `LocalDeskEngineBoundary` (`src/desktop_app/boundary.py`) composed with `LivePaperApplication` (`src/desktop_app/composition.py`).

- **What works end-to-end today:**
  - Global header status derivation (`PAPER MODE`, `REAL EXEC: DISABLED`, `MKT`, `FEED`, `COL`, `DB`, `SUP`, IST clock, `↻ Refresh`) and 10-tab navigation.
  - `Trading Workspace` PAPER session lifecycle controls (`Confirm Risk`, `Start PAPER`, `Pause`, `Resume`, `Stop PAPER`, `Refresh`) wired through `DeskEngineBoundary.send_command(...)` to `LivePaperApplication`.
  - `Positions & Orders` read-only blotters (`read_positions_orders()`).
  - `Trade Journal` live text filtering, row selection, and forensic inspector (`read_trade_journal()`).
  - `Performance` metrics (`read_performance()`) and `Equity Curve` (`analyze_sqlite_journal()`).
- **What is incomplete or defective:**
  - **1 Defective control:** `Risk & Configuration` → `Validate Active Policy via Engine` sends `action="validate_risk_config"`, which `LocalDeskEngineBoundary.send_command()` rejects as `UNSUPPORTED` (it expects `validate_risk_draft`).
  - **2 Subtle data/display mismatches:** `Performance` labels per-trade `EquityPoint.net_pnl` bars as `Daily Net P&L` / `DAILY P&L DISTRIBUTION`; `Settings` hardcodes `5000 ms` instead of reading `self._prefs.refresh_interval_ms` and does not reflect bundled `Manrope` in its font status row.
  - **Missing interactive workflows:** Risk profile editing/saving (backend `LivePaperApplication.save_risk_profile()` exists but is not exposed in `DeskEngineBoundary`), Settings editing/persistence (`save_ui_preferences()` exists but is not wired), System & Monitoring alert filtering/acknowledgement, and Dashboard blotter row-click drilldowns.
  - **Genuine backend-unavailable placeholders:** Multi-strategy catalog (`Strategies`), Bid/Ask Depth & Order Book (`Dashboard`), Options Chain IV / PCR / Macro Sentiment (`Dashboard`, `Trading Workspace`, `Market Intelligence`).

*(Note: `src/qorvex_ui/composition.py` does not exist; composition lives in `src/desktop_app/composition.py`.)*

---

## 2. Screen-by-Screen Functionality Matrix

| # | Workspace | Primary Data Source | Interactive Controls | Status Summary |
|---|---|---|---|---|
| 0 | **Global Header & Nav** | `DashboardSnapshot` via `read_dashboard()` | `↻ Refresh`, 10 `TopNavTab` buttons | **Functional** (all 7 pills + clock derive from live snapshot) |
| 1 | **Dashboard** | `DashboardSnapshot`, `PaperWorkspaceSnapshot`, `PerformanceSnapshot`, `RiskConfigSnapshot`, `TradeJournalSnapshot`, `completed_bars.json` | `1m` / `5m` buttons, 4 `blotter_tabs`, 3 `QSplitter`s | **Partial** (`1m`/`5m` & tabs work; blotters are display-only; Depth/IV `UNAVAILABLE`) |
| 2 | **Trading Workspace** | `PaperWorkspaceSnapshot`, `completed_bars.json` | `1m` / `5m`, `Confirm Risk`, `Start PAPER`, `Pause`, `Resume`, `Stop PAPER`, `Refresh` | **Functional** (complete PAPER lifecycle via `LivePaperApplication`) |
| 3 | **Strategies** | `PaperWorkspaceSnapshot` | None | **Display-Only + Placeholder** (single pipeline shown; catalog `UNAVAILABLE`) |
| 4 | **Positions & Orders** | `PositionsOrdersSnapshot` (`LivePaperApplication` + `BrokerOrderLedger`) | `Refresh` | **Display-Only** (PAPER-safe read-only blotters; no filtering/export) |
| 5 | **Trade Journal** | `TradeJournalSnapshot` (`SqliteOptionsPaperRepository`) | `search_edit`, `Refresh`, `table` row select | **Functional** (search, refresh, and forensic inspector work) |
| 6 | **Performance** | `PerformanceSnapshot`, `analyze_sqlite_journal()` | None (splitter only) | **Partial** (metrics & equity curve work; bar chart mislabeled `Daily Net P&L`; no date filter/refresh) |
| 7 | **Risk & Configuration** | `RiskConfigSnapshot` (`config/operator/desk_config.json`) | `Validate Active Policy via Engine` | **Defective** (sends `validate_risk_config` instead of `validate_risk_draft`; no edit/save UI) |
| 8 | **Market Intelligence** | `DashboardSnapshot` | None | **Display-Only + Placeholder** (NIFTY/candle telemetry shown; IV/PCR/Macro `UNAVAILABLE`) |
| 9 | **System & Monitoring** | `DashboardSnapshot` (`OperationalFeedHealthMonitor`, `SingleInstanceCollectorLock`, logs) | None | **Display-Only** (no severity filter, log tail viewer, or alert export) |
| 10 | **Settings** | `UiPreferences`, `resolve_qt_fonts()`, static paths | None | **Defective / Display-Only** (`5000 ms` hardcoded; no editable refresh/preferences) |

---

## 3. Complete Inventory of Audited Controls

**Summary Counts (39 total audited elements across Header + 10 Screens):**
- **A. Fully Functional:** 21
- **B. Partially Functional:** 3
- **C. Display Only:** 8
- **D. Placeholder:** 4
- **E. Defective:** 3

| ID | Screen | Control / Element | Classification | UI Handler | Boundary / Backend Call | Authoritative Source | Persists? | Error Reporting & Refresh |
|---|---|---|---|---|---|---|---|---|
| H1 | Header | `QorvexBrandLockup` | C (Display Only) | `paintEvent` | `load_bundled_brand_fonts()` | `assets/fonts/Manrope.ttf` | No | N/A |
| H2 | Header | 7 Status Pills (`pill_mode`..`pill_sup`) | C (Display Only) | `_on_snapshot()` | `read_dashboard()` | `DashboardSnapshot` | No | Footer status on error; 5s timer |
| H3 | Header | `clock_lbl` (IST) | C (Display Only) | `_on_snapshot()` | `datetime.now(IST)` | System clock | No | Updates on refresh |
| H4 | Header | `↻ Refresh` button | A (Functional) | `self.refresh` | `read_dashboard()` + `_refresh_active_screen()` | Boundary snapshots | No | Footer `Refresh error (...)` |
| H5–H14 | Header | 10 `TopNavTab` buttons | A (Functional) | `select_section(s)` | `_refresh_active_screen()` | Boundary read methods | No | Updates `stack` + `last_section` on close |
| D1 | Dashboard | `kpi_spot`..`kpi_sup` strip | C (Display Only) | `DashboardScreen.render()` | `read_dashboard()`, `read_paper_workspace()`, `read_risk_config()` | Authoritative snapshots | No | Updates on refresh |
| D2–D3 | Dashboard | `1m` / `5m` chart buttons | A (Functional) | `_set_timeframe()` | `load_completed_bar_closes()` | `config/operator/completed_bars.json` | No | Shows `UNAVAILABLE` if empty |
| D4 | Dashboard | `price_chart` (`FinancialLineChart`) | B (Partial) | `_refresh_price_chart()` | `load_completed_bar_closes()` | `completed_bars.json` only (not DB) | No | Crosshair readout; empty label |
| D5 | Dashboard | `equity_chart` (`FinancialLineChart`) | A (Functional) | `DashboardScreen.render()` | `load_equity_curve_points()` | `analyze_sqlite_journal()` | No | Empty label when 0 closed trades |
| D6 | Dashboard | `meter_exposure/loss/trades` | A (Functional) | `DashboardScreen.render()` | `read_paper_workspace()`, `read_risk_config()` | Approved limits + PAPER state | No | Color thresholds |
| D7–D10 | Dashboard | `blotter_tabs` (4 tabs) | A (Functional) | `QTabWidget` switch | `Dashboard/Paper/Journal` snapshots | In-memory & SQLite | No | Tables are read-only |
| D11 | Dashboard | `MARKET DEPTH / ORDER-FLOW & IV` | D (Placeholder) | `DashboardScreen.render()` | None for Depth/IV | Hardcoded `UNAVAILABLE` | No | Honest `UNAVAILABLE` |
| T1–T2 | Trading WS | `1m` / `5m` chart buttons | A (Functional) | `_set_tf()` | `load_completed_bar_closes()` | `completed_bars.json` | No | Updates chart |
| T3 | Trading WS | `Confirm Risk` | A (Functional) | `_run_action("paper_confirm_risk")` | `send_command` → `confirm_risk_profile()` | `LivePaperApplication` | Yes (risk state) | `lbl_feedback` + `_on_refresh()` |
| T4 | Trading WS | `Start PAPER` | A (Functional) | `_run_action("paper_start")` | `send_command` → `start()` | `LivePaperApplication` | Yes (session) | `lbl_feedback` + `_on_refresh()` |
| T5 | Trading WS | `Pause` | A (Functional) | `_run_action("paper_pause")` | `send_command` → `pause()` | `LivePaperApplication` | Yes (session) | `lbl_feedback` + `_on_refresh()` |
| T6 | Trading WS | `Resume` | A (Functional) | `_run_action("paper_resume")` | `send_command` → `resume()` | `LivePaperApplication` | Yes (session) | `lbl_feedback` + `_on_refresh()` |
| T7 | Trading WS | `Stop PAPER` | A (Functional) | `_run_action("paper_stop")` | `send_command` → `stop()` | `LivePaperApplication` | Yes (session) | `lbl_feedback` + `_on_refresh()` |
| T8 | Trading WS | `Refresh` | A (Functional) | `self._on_refresh` | `QorvexMainWindow.refresh()` | Boundary | No | Updates all active panes |
| S1 | Strategies | `ACTIVE STRATEGY PIPELINE` | C (Display Only) | `StrategiesScreen.render()` | `read_paper_workspace()` | `PaperWorkspaceSnapshot` | No | Updates on tab/refresh |
| S2 | Strategies | `STRATEGY CATALOG & REGISTRY` | D (Placeholder) | Static label | None | Engine is single-pipeline | No | Marked `NOT IMPLEMENTED` |
| P1 | Pos & Orders | `Refresh` button | A (Functional) | `self._on_refresh` | `read_positions_orders()` | `LivePaperApplication` + `BrokerOrderLedger` | No | Updates tables |
| P2 | Pos & Orders | `pos_table` & `ord_table` | C (Display Only) | `PositionsOrdersScreen.render()` | `read_positions_orders()` | In-memory + ledger | No | Read-only (no broker mutation) |
| J1 | Trade Journal | `search_edit` filter | A (Functional) | `_apply_filter()` | Filters `self._trades` in memory | `TradeJournalSnapshot` | No | Instant table re-render |
| J2 | Trade Journal | `Refresh` button | A (Functional) | `self._on_refresh` | `read_trade_journal()` | `SqliteOptionsPaperRepository` | No | Reloads SQLite trades |
| J3 | Trade Journal | `table` row selection | A (Functional) | `_on_select()` | Inspects selected `JournalTradeRecord` | `TradeJournalSnapshot` | No | Populates forensic inspector |
| PF1 | Performance | `eq_chart` & `perf_matrix` | A (Functional) | `PerformanceScreen.render()` | `read_performance()`, `load_analytics_series()` | `analyze_sqlite_journal()` | No | Updates on refresh |
| PF2 | Performance | `daily_chart` (`DAILY P&L DISTRIBUTION`) | E (Defective) | `PerformanceScreen.render()` | `load_analytics_series()` | `EquityPoint.net_pnl` (per-trade, not daily) | No | Label says Daily; data is per-trade |
| R1 | Risk & Config | `Validate Active Policy via Engine` | E (Defective) | `_validate()` | Sends `validate_risk_config` (unsupported!) | `boundary.py` expects `validate_risk_draft` | No | Always returns `UNSUPPORTED` |
| R2 | Risk & Config | Policy table & governance matrix | C (Display Only) | `RiskConfigScreen.render()` | `read_risk_config()` | `desk_config.json` | No | Read-only; no edit/save UI |
| M1 | Market Intel | `NIFTY SESSION & CANDLE TELEMETRY` | C (Display Only) | `MarketIntelligenceScreen.render()` | `read_dashboard()` | `DashboardSnapshot` | No | Updates on refresh |
| M2 | Market Intel | `OPTIONS CHAIN IV / PCR / MACRO` | D (Placeholder) | Static label | None | No backend feed | No | Marked `UNAVAILABLE` |
| SY1 | System Mon | Health matrix & event stream | C (Display Only) | `SystemMonitoringScreen.render()` | `read_dashboard()` | `OperationalFeedHealthMonitor` + logs | No | No filter/export/search |
| ST1 | Settings | `UI Refresh: 5000 ms` & font status | E (Defective) | `SettingsScreen.__init__` | Hardcoded `"5000 ms"` | Ignores `self._prefs.refresh_interval_ms` | No | Read-only; no save control |
| ST2 | Settings | `RUNTIME PATHS & LAUNCHERS` | D (Placeholder) | Static matrix | Static strings | Hardcoded paths | No | Display-only |

---

## 4. Defects & Misleading Indicators

1. **Broken Risk Validation Button (`RiskConfigScreen._validate`)**:
   - `src/qorvex_ui/screens.py:822` sends `DeskCommand(action="validate_risk_config")`, while `LocalDeskEngineBoundary.send_command()` (`src/desktop_app/boundary.py:1016`) only implements `validate_risk_draft` with `command.payload`. Clicking the button always displays `[UNSUPPORTED] Command 'validate_risk_config' is not enabled.`
2. **Mislabeled Performance Bar Chart (`PerformanceScreen.daily_chart`)**:
   - `load_analytics_series()` (`src/qorvex_ui/data_adapters.py:57-59`) extracts `[float(pt.net_pnl) for pt in report.equity_curve]` (each `EquityPoint` is one closed trade), but `PerformanceScreen` titles the panel `DAILY P&L DISTRIBUTION` and `Daily Net P&L`.
3. **Hardcoded Settings Values (`SettingsScreen`)**:
   - Displays `5000 ms` regardless of `UiPreferences.refresh_interval_ms`, and reports `Fallback active (Segoe UI & Consolas)` without noting `Manrope` is bundled and active on the brand lockup.

---

## 5. Reusable Backend Capabilities & Gaps

**Already implemented in backend (ready to reuse):**
- `LivePaperApplication.save_risk_profile(profile)` and `confirm_risk_profile()` (`src/desk_ops/live_paper_app.py:220,259`).
- `validate_profile_dict()` (`src/desk_ops/risk_profile.py`) and `load_desk_config_payload()` (`src/desk_ops/owner_inputs.py`).
- `load_ui_preferences()` / `save_ui_preferences()` (`src/desktop_app/preferences.py`).
- `analyze_sqlite_journal()` (`src/desk_ops/analytics.py`) — can group `equity_curve` by `exit_time.date()` for true daily P&L.
- `src/desk_ops/live_paper_app_server.py` — existing HTTP server pattern for future separate-process UI attachment.

**Genuinely missing backend capabilities (keep `UNAVAILABLE` unless separately scoped):**
- Multi-strategy catalog / parameter registry (`Strategies`).
- Live Bid/Ask order book depth, IV surface, PCR, and macro sentiment feeds (`Dashboard`, `Market Intelligence`).
- In-app Zerodha Kite Connect authentication button/workflow (explicitly deferred to future roadmap).

---

## 6. Recommended Implementation Sequence & Acceptance Criteria

### Group 1: Defect Closure & Data Integrity Fixes (Immediate)
- **Scope:**
  1. Fix `RiskConfigScreen._validate()` to send `validate_risk_draft` with `snap.raw_payload` (or support `validate_risk_config` in `boundary.py` using the active `desk_config.json` payload).
  2. Group `EquityPoint` by `exit_time.astimezone(IST).date()` for `DAILY P&L DISTRIBUTION` (or label clearly as `PER-TRADE NET P&L` if <2 days), and add a `Refresh` button to `PerformanceScreen`.
  3. Wire `self._prefs.refresh_interval_ms` and bundled `Manrope` status into `SettingsScreen`.
- **Acceptance Criteria:** Clicking `Validate Active Policy via Engine` returns `VALIDATED_NOT_SAVED` or `INVALID_RISK_CONFIG` accurately; `Performance` chart title matches its data granularity; `Settings` reflects actual `ui_preferences.json` values.

### Group 2: Controlled Risk Policy & Preferences Persistence
- **Scope:**
  1. Expose `paper_save_risk_profile` in `DeskEngineBoundary.send_command()` calling `LivePaperApplication.save_risk_profile(payload)` with explicit owner confirmation (`confirm_risk_profile()`), keeping `REAL_EXECUTION_AVAILABLE = False`.
  2. Add editable UI controls on `SettingsScreen` for `refresh_interval_ms` (`save_ui_preferences()` + live `self._timer.setInterval(...)` update).
- **Acceptance Criteria:** Valid risk drafts can be validated and saved only through `LivePaperApplication.save_risk_profile()` with re-confirmation required; changing refresh interval updates the live Qt timer and persists to `config/operator/ui_preferences.json`.

### Group 3: Operational Usability & Drilldowns
- **Scope:**
  1. Add severity/source filter + text search on `System & Monitoring` event stream.
  2. Add date-range filter on `Performance` and double-click row drilldown from `Dashboard` blotters (`Open Positions` → `Positions & Orders`, `Trade History` → `Trade Journal`, `Operational Events` → `System & Monitoring`).
  3. Optional: read `completed_bars` fallback from PostgreSQL read-only repository if `completed_bars.json` is empty.
- **Acceptance Criteria:** Operators can filter alerts, filter performance by date range, and navigate directly from Dashboard blotter rows to forensic views without duplicating engine logic.

### Group 4: Separate Engine Process & Future Kite Auth (Deferred Roadmap)
- **Scope:** Run `LivePaperApplication` as a standalone local service (reusing `live_paper_app_server.py` / IPC boundary) with UI detach/reattach, plus secure in-app Zerodha Kite Connect login flow.
