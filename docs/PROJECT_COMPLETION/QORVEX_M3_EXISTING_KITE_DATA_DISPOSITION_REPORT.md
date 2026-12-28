# QORVEX Milestone 3: Existing Stored Kite Data Disposition Report

**Status: inventory and recommendations only. Nothing was deleted, truncated, migrated, overwritten or moved.**
Any disposition below is an owner decision; each one touches production data and needs explicit approval
before it is carried out.

Prepared 25 Dec 2026 under the Zerodha guidance the owner has accepted as final:

- (Z1) live data may be used for personal analysis;
- (Z2) it must not be used for paper or mock trading;
- (Z3) permanent storage of Kite data is not allowed;
- (Z4) no redistribution or public display.

## 1. How the facts were gathered

| Source | Method | Limits |
|---|---|---|
| SQLite stores under `data/` | Opened with `mode=ro` URIs; table row counts only, no row contents read | Counts as of 25 Dec 2026 ~14:30 IST |
| `logs/` | File sizes; key-name scan (`latest_price`, `last_price`, `close`, `ltp`, `price`, `spot`) without printing values | — |
| PostgreSQL | **Not queried** in this milestone (DSN withheld; no production DB access) | Counts below come from the M2 audit and `docs/research/M2_0_EXISTING_DATA_INVENTORY.md` |
| `.kite/` | **Not inspected** (off-limits: credentials, tokens, session evidence) | Owner must review personally |

## 2. Inventory

| # | Location | Content | Provenance | Size / rows | Writers (before M3) | Writer status after M3 | Current readers | Retention dependencies |
|---|---|---|---|---|---|---|---|---|
| D1 | PostgreSQL `nifty_market_ops.market_bars` | NIFTY 1m/5m OHLC | `kite_websocket` (live candles) and `kite_historical` (gap-fill) | Not re-queried | `LiveCandlePersistenceWorker` → `database/bars.py`; `NiftyHistoricalReconciler` | **Blocked.** `bars.py` refuses any Kite-sourced bar before SQL runs; the collector refuses `--persist` and writes only to its in-memory store; the supervisor launches without `--persist` and withholds the DSN | None in the live path: the engine/UI/intelligence now read `TRANSIENT_KITE_MEMORY`. Readable only by an explicitly injected test connection | Nothing in production depends on it any more |
| D2 | PostgreSQL `nifty_market_ops.instruments` | NIFTY instrument row | Kite instrument metadata | 1 row expected | `bars.register_instrument` | No new writer in the live path (collector registers in memory) | `bars.get_instrument` (tests/tools only) | None |
| D3 | PostgreSQL `trading_desk.market_bars` | ~270,804 1m + 54,170 5m NIFTY bars, 2024–2026 | Tagged `kite_historical` (per earlier inventory) | ~325k rows (not re-queried) | Earlier historical ingestion runs (no current writer) | `bars.py` now refuses Kite sources, so no repository write can add to it | `database/connection.py` users, `desk_control/dataset.py`, `monitoring/paper_session.py:66` (paper/research tooling, not the live engine) | Legacy research/paper tooling only |
| D4 | PostgreSQL `paper_test` schema (migrations 005–009) | Paper shadow trades/positions | Paper runs over Kite-derived bars | Existence unverified | `monitoring/paper_session.py`, `paper_trading/*` | Not part of any production path | Paper reports | None in production |
| D5 | PostgreSQL settlement tables (migrations 012/013) | Settlement observations, canonical versions | Would be `kite_historical` | Only if migrations were applied (believed **not applied**) | `settlement/pg.py` | **Blocked.** `append` refuses Kite observations; `append_failure`/`record_assessment` always refuse; `settlement_provider_from_env` always returns the unavailable provider | None | Do not apply 012/013 |
| D6 | `data/paper_session.sqlite` → `nifty_analysis_history` | Analysis results incl. last close, VWAP, support/resistance, momentum, volatility | Derived from live Kite bars | 120 rows | `nifty_intelligence.record_analysis_history` (engine) | **Stopped in code**: now process memory only (`TransientRecordBuffer`). The running engine (PID 21832) still uses the old code until it is restarted | `list_analysis_history` now reads memory; nothing reads the old table | None |
| D7 | `data/paper_session.sqlite` → `nifty_trade_decisions` | Decision records embedding close/S/R/volatility | Derived from live Kite bars | 3 rows | `trade_decision_engine.record_trade_decision` | **Stopped in code** (memory only); old engine still running | `list_trade_decisions` now reads memory | None |
| D8 | `data/paper_session.sqlite` → `options_paper_*` | PAPER candidates/trades/events/sessions | — | 0 rows (meta 1) | Options paper repository | Kite-to-paper route removed (assembly, app start, CLI, observation source all refuse) | Offline/synthetic tests | Keep for offline simulated execution (synthetic/licensed data only) |
| D9 | `data/compliance_audit.sqlite` | Decision audit events (candle timestamps, decision text; earlier events include the explanation with prices) | Derived | 13 events | `audit_trail` via the decision engine | New decision events carry `final_decision` and `market_data_omitted: true` only | Compliance tooling | **Tension**: the audit store is designed for multi-year retention and is hash-chained; redacting rows would break the chain. Needs an owner/compliance decision, not an engineering one |
| D10 | `data/live_intelligence/live_intelligence.sqlite` | Forecast/event records with close, ATR, quantiles, PDH/PDL prices | Derived from live Kite bars (UI process) | event_records 6, event_forecasts 18, event_outcomes 18, forecast_records 0 | `LiveIntelligenceService` in the UI | **Stopped in code**: the UI now uses an in-memory store. The running UI (PID 29660) still uses the old code until it is restarted | Old UI only | None |
| D11 | `logs/nifty_collector_status.jsonl` | Collector status lines incl. `latest_price`, tick timestamps, gap windows | Raw live Kite price | 107,065,116 bytes; last written 22 Dec 2026 12:00 | `collector_cli._append_status_jsonl` | **Stopped in code**: prices are stripped before the status is written, printed or served | `desk_ops/health.py`, `desktop_app/boundary.py`, `live_paper_provider.py` read collector health fields (not prices) from the tail | Health readers need only recent, price-free lines; the historical body is not needed |
| D12 | `logs/nifty_monitoring_alerts.jsonl` | Feed-health alerts | Kite feed state, no prices | 3,770,421 bytes; key scan found no price fields | Monitoring | Unchanged | Monitoring/UI | Operational log; no market data found |
| D13 | `.kite/s0/run_*`, `.kite/options_smoke/run_*`, `.kite/instruments_nse.json` | Possible raw packet evidence, NFO lists, token cache | Kite | **Not inspected** | Earlier probes/smoke tools | No M3 writer change (off-limits) | Operator | Owner review required |
| D14 | `data/historical_intelligence/*.sqlite` (lab 30.6 MB, evidence 12.3 MB, discovery, m34–m37 research) | CSV-derived OHLC and research outputs | `NIFTY 50_5minute.csv`: origin/licence **unknown**, not shown to be Kite | See sizes | Research scripts | Unchanged (historical CSV licensing block still respected) | Research/lab UI | Research only |

## 3. What changed for new data (summary)

- No code path can write Kite bars to PostgreSQL (`bars.py`, `settlement/pg.py`), whatever the configuration.
- The collector keeps bars in a bounded in-memory store (1m: 2000, 5m: 500) and serves them read-only on loopback.
- Analysis history, trade decisions and the UI live-intelligence store are process memory only.
- Status logs and status summaries are stripped of price fields; decision audit events omit the price-bearing explanation.

## 4. Recommended dispositions (owner decision required for each)

| # | Recommendation | Why | Risk if done | Pre-requisites |
|---|---|---|---|---|
| D1, D2 | **Archive then purge**, or purge, the Kite rows in `nifty_market_ops.market_bars` / `instruments` | Z3: permanent storage not allowed; no production reader remains | Irreversible; loses gap-fill history (not needed by the transient design) | Owner approval; restart the collector/engine first so nothing depends on it; take a decision on whether an encrypted offline archive is itself permitted (likely **not**, under Z3) |
| D3 | Purge `trading_desk.market_bars` Kite rows | Same (Z3) | Breaks legacy research/paper tooling that reads it | Owner approval; retire `desk_control/dataset.py` and `paper_session.py` readers or point them at licensed data |
| D4 | Confirm whether `paper_test` exists; if so, purge | Z2 + Z3 | Loses old paper results | Owner confirmation |
| D5 | Keep migrations 012/013 unapplied | No storage target needed | None | — |
| D6, D7 | Purge the 120 + 3 rows after the engine restart | Derived, price-revealing data; no reader remains | Loses the old analysis log | Engine restart on M3 code first (otherwise the old code may add rows) |
| D8 | Keep | Offline simulated execution (synthetic/licensed only) | — | — |
| D9 | **Do not edit rows.** Ask compliance whether the 13 events may be retained as-is, or whether the store should be sealed and replaced | Hash-chained audit integrity vs Z3 | Editing breaks the chain and the audit's evidential value | Owner/compliance decision |
| D10 | Delete the file after the UI restart | Derived prices; no reader once the UI runs M3 code | Loses 6 events/18 forecasts | UI restart first |
| D11 | Truncate or delete the 107 MB log, keeping (optionally) a price-stripped tail for health readers | Raw live prices persisted indefinitely | Health readers show "not reported" until the collector writes fresh, price-free lines | Collector/supervisor restart on M3 code first |
| D12 | Keep | No market data | — | — |
| D13 | Owner to inspect `.kite/s0` and `.kite/options_smoke` personally and remove raw packet evidence; keep only the token store the collector needs | Possibly raw Kite data | Removing the wrong file breaks authentication | Owner only (`.kite/` is off-limits to engineering) |
| D14 | Keep under the existing licensing block | Not shown to be Kite | — | Establish CSV origin/licence separately |

Suggested order once approved:

1. Restart the collector/supervisor, engine and UI on M3 code.
2. Verify no new rows appear in D6, D7 and D10 and no prices appear in D11.
3. Dispose of D11, D10, D6 and D7.
4. Dispose of D1 and D2.
5. Dispose of D3 and D4.
6. Take the D9 decision.

Record each step (what, when, row counts before and after) so the remediation can be shown to Zerodha if asked.
