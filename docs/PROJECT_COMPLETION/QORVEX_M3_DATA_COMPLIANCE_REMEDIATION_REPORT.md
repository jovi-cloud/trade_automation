# QORVEX Milestone 3: Data Compliance Remediation and Real-Trading Architecture

**Outcome:** in code, Kite market data can no longer be written to permanent storage or routed into
paper/simulated execution. Live analysis now runs from a bounded in-memory store owned by the collector.
Safety gates and the owner risk profile are unchanged.

**Not yet active.** Nothing was restarted. The running engine (PID 21832) and UI (PID 29660) still run
pre-M3 code until a controlled restart (section 9). No collector or supervisor is running.

Companion document: `QORVEX_M3_EXISTING_KITE_DATA_DISPOSITION_REPORT.md` (inventory of stored Kite data; nothing deleted).

## 1. New architecture and data flow

```mermaid
flowchart LR
  subgraph REAL["REAL pipeline (Kite, personal analysis only)"]
    K[Kite WebSocket / historical gap-fill] --> COL[Collector]
    COL --> TS[(TransientBarStore in memory, 1m 2000 / 5m 500 bars)]
    TS --> SRV[Loopback read-only GET 127.0.0.1:8766]
    SRV --> ENG[Engine: bars, intelligence, decisions in memory]
    ENG --> RISK[Deterministic risk + gates]
    RISK -.future, disabled.-> ZA[Real Zerodha adapter]
    ENG --> UI[Desktop UI; live-intel store in memory]
  end
  subgraph OFFLINE["OFFLINE pipeline"]
    SYN[Synthetic or licensed data] --> ST[Strategy tests]
    ST --> SIM[Test-only simulated PAPER execution]
  end
  K -. refused .-> PG[(PostgreSQL market_bars)]
  K -. refused .-> SIM
```

- **REAL.** Kite data stays in process memory. The collector serves completed bars on loopback
  (`no-store`, GET only, request logging off). The engine reads them through `fetch_transient_bars`;
  their source label is `TRANSIENT_KITE_MEMORY`.
- **OFFLINE.** PAPER and simulation accept only non-Kite origins (synthetic, recorded test, licensed).
  Every Kite-to-paper entry point refuses with `kite_live_data_paper_prohibited`.
- **Single policy module.** `src/market_data/data_policy.py` holds:
  - `PERSISTENT_KITE_STORAGE_ENABLED = False` and `KITE_DATA_IN_SIMULATION_ENABLED = False`;
  - `refuse_kite_persistence` and `refuse_kite_in_simulation`;
  - `strip_market_prices`.

## 2. Persistence paths disabled

| Path | Before | After |
|---|---|---|
| `database/bars.py` `save_bars` / `save_bars_with_outcomes` | Upserted Kite bars into `market_bars` | Refuses any `kite_*` source before any SQL (`KiteDataPolicyViolation`) |
| Collector `--persist` | Live candles → PostgreSQL | Refused (exit 1); candles go to the in-memory store |
| Collector `--reconcile` | Historical gap-fill → PostgreSQL | Gap-fill → in-memory store |
| Supervisor / recovery runners | Launched `--persist` with the DSN in the child env | Launch `--reconcile` only; DSN (`NIFTY_OPS_DSN`, `DATABASE_URL`) withheld from the child |
| `settlement/pg.py` | Settlement observations/assessments to PostgreSQL | `append` refuses Kite observations; `append_failure`/`record_assessment` always refuse; `settlement_provider_from_env` always returns the unavailable provider |
| Collector status JSONL, stdout status, final summary, bars-server `/health` | Included `latest_price` | Price fields stripped recursively |
| `nifty_analysis_history` (SQLite) | Persisted price-bearing analysis | Process memory only (`TransientRecordBuffer`, 500, dedup) |
| `nifty_trade_decisions` (SQLite) | Persisted decisions with prices | Process memory only |
| Decision audit event | Included the price-bearing explanation | `{"final_decision", "market_data_omitted": true}` |
| UI `live_intelligence.sqlite` | Append-only file of forecasts/levels | In-memory SQLite (`TRANSIENT_STORE_PATH`) |
| Kite-to-paper | `assemble_live_continuous_paper`, `LivePaperApplication.start`, `continuous-kite-live` CLI, `KiteLiveObservationSource`, `ContinuousSession` with `KITE_LIVE` | All refuse; `KITE_LIVE` removed from allowed origins |

## 3. Modified and new files

**New (src):**
- `src/market_data/data_policy.py`
- `src/market_data/transient_store.py`
- `src/market_data/transient_bars_server.py`
- `src/market_data/observations.py` (`MarketObservation` moved here; same class object)
- `src/desk_ops/transient_records.py`

**Modified (src):**
- Persistence and settlement: `database/bars.py`, `settlement/pg.py`.
- Collector and launchers: `integrations/kite/collector_cli.py`, `monitoring/recovery.py`, `operations/supervisor_runtime.py`.
- Engine read path, analysis and decisions: `desk_ops/ops_bars_reader.py`, `desk_ops/nifty_intelligence.py`, `desk_ops/trade_decision_engine.py`.
- Live intelligence and UI: `live_intelligence/store.py`, `qorvex_ui/main_window.py`.
- Kite-to-paper refusals: `desk_ops/continuous.py`, `desk_ops/live_paper_runtime.py`, `desk_ops/live_paper_app.py`, `desk_ops/kite_live_source.py`, `desk_ops/cli.py`.
- `MarketObservation` imports: `desk_ops/replay.py`, `integrations/kite/option_quotes.py`, `integrations/kite/options_live_feed.py`.
- Package wiring: `execution/__init__.py`.

**New (tests):** `tests/test_m3_kite_data_compliance.py` (33 tests).

**Updated tests:**
- `test_m16_5_nifty_ops_integration`, `test_m4_1_operational_reliability`, `test_collector_exit_status`
- `test_m16_live_paper_runtime`, `test_m16_3_live_paper_app`, `test_m16_6_risk_settings_and_snapshots`
- `test_kite_live_market_data`, `test_m14_paper_lifecycle`, `test_f1_activation`, `test_m3_5_live_intelligence`
- `test_m15_readiness_audit`, `test_options_live_feed_reliability`, `test_m16_1_live_paper_harness`, `test_m16_2_live_paper_composition`
- `test_m2_admission_safety`, `test_paper_operational_validation`

**Docs:** this report and the disposition report.

## 4. Shared components preserved / paper dependencies separated

- **Kept:**
  - risk engine and deterministic risk constraints;
  - `execution/gates.py`;
  - emergency stop (`EmergencyStopController`);
  - reconciliation logic (now writing to memory);
  - audit trail (the store is untouched; only the decision payload is reduced);
  - OMS with the mock-broker-only rule;
  - engine endpoints `/api/health`, `/api/bars`, `/api/intelligence`, `/api/shutdown`;
  - desktop boundary;
  - NIFTY options access boundary.
- **Separated:**
  - `src.execution` no longer imports `paper_adapter`/`integration` at import time. They are lazy (PEP 562), so a real-execution path does not load paper modules.
  - `MarketObservation` lives in `src.market_data.observations`. Kite options modules no longer import the paper replay module to get it.
- **Paper modules kept** for the offline pipeline (synthetic/licensed data). They were not deleted.
- **Collector import closure** went from 98 modules to 36:
  - removed: monitoring, risk, agents, trade_journal, operational_risk and others, which came in via `nifty_ops_connection`;
  - added: `src.database` and the three new `market_data` modules.

## 5. Tests and results

**Focused M3 suite.** `tests/test_m3_kite_data_compliance.py` has 33 tests, all passing. They cover:

1. Kite data cannot enter paper: session, assembly, app start, CLI, observation source.
2. Persistence blocked: `bars.py` runs no SQL; settlement; `--persist`; supervisor command and env; isolated-run launch refusal; status stripping; no files from records or the live-intel store; audit payload without prices.
3. In-memory path: store precedence, range and eviction; worker writes into memory; loopback round-trip; read-only; non-loopback refused; reader source label; intelligence on transient bars; fast-fail when the collector is down.
4. Offline origins still accepted; one shared `MarketObservation` type; `src.execution` import does not load paper modules (checked in a subprocess).
5. Real engine HTTP server: `/api/health`, `/api/bars` (served from a transient server), `/api/intelligence`, `/api/shutdown`.
6. Gates: execution, broker auth and cancel-all disabled.
7. Emergency stop activates and blocks admissions; integrity intact.
8. No real execution: forbidden adapter refused; OMS refuses a non-mock broker.

**Full regression:**
- Isolated runner, all `tests/test_*.py`: 3,124 tests; 19 failures, 52 errors, 150 skipped.
- Baseline (24 Dec): 3,091 tests; 29 failures, 45 errors.
- 13 failures were new. All were by design: Kite-to-paper harness/composition/CLI tests in `test_m16_1`, `test_m16_2`, `test_m15`, `test_options_live_feed_reliability`. They were updated or retired, and those 5 modules were re-run: 81 tests OK, 8 skipped.
- **16 baseline failures now pass**: 14 in `test_collector_exit_status`, plus `test_01_and_02_runtime_loads_calendar…` and `test_cli_with_and_without_reconcile_flag`.
- **Remaining 58 failures/errors are all in the baseline.** They are PostgreSQL-dependent cases blocked by isolation, `test_restart_and_recovery`, `test_kite_reconciler` postgres cases, `test_07_unified_decision_state…` (same `KeyError: 'Current Decision'` as the baseline), and the flaky `test_http_endpoint_cache_hit_under_10ms`. None were hidden or skipped.

**Regression found and fixed during M3.** With no collector running, each bars read waited about 2 s, because Windows is slow to refuse a loopback connection. Engine endpoints timed out in three UI/engine tests. Fix: a 1 s connect timeout plus a 5 s negative cache per URL. The test proves the second call fails in under 0.2 s.

**Retired tests (35).** Each is skipped with a reason naming the M3 replacement coverage. All of them start a PAPER session over a mocked Kite live feed, which is now prohibited:

| Module | Tests |
|---|---|
| `test_m16_live_paper_runtime` | 06, 07, 08, 10, 11, 12, 14_15, 17 |
| `test_m16_3_live_paper_app` | 01, 02, 03, 04, 05, 07, 08, 09, 10, 14, 15 |
| `test_m16_1_live_paper_harness` | 07, 10, 11, 12 |
| `test_m16_2_live_paper_composition` | 07, 10, 11, 13 |
| `test_m2_admission_safety` | `LivePaperAppTests` (4 tests) |
| `test_m16_6_risk_settings_and_snapshots` | `test_save_refused_while_running_requires_pause` |
| `test_kite_live_market_data` | `test_feed_failure_blocks_new_admissions_in_continuous` |
| `test_m14_paper_lifecycle` | `test_08_missing_quote_waits_no_fabricated_exit` |
| `test_paper_operational_validation` | `test_02_full_12_stage_paper_lifecycle_and_ui_integration` |

Feed-gate, admission and lifecycle semantics stay covered by synthetic tests: `RuntimeFeedGateTests`, `test_m14` synthetic cases, `test_paper_operational_validation` 03–08 and `test_continuous_session`.

## 6. Safety incident during this milestone (disclosure)

After the collector runner's DSN requirement was removed, one existing test
(`test_m16_5…test_subprocess_start_refuses_without_ops_dsn`) used the real `subprocess.Popen` and
**started a real collector process**:

- **When and where:** PIDs 18644 and 592, at 13:53:58, with the status log in a temp directory.
- **What it did:**
  - read the existing `.kite` token store, which held an expired session;
  - attempted Kite WebSocket connections, all rejected with HTTP 403;
  - made one historical call, which failed with `session_expired`.
- **What did not happen:** no market data was received, nothing was persisted, and no credentials were changed.
- **Resolution:** with your approval, both processes were stopped.

**Fix:** a launch guard in three places: `collector_cli.main`, `SubprocessCollectorRunner.start` and
`GracefulSubprocessCollectorRunner.start`. When the isolated runner's marker (`QORVEX_ISOLATED_TEST_RUN`) is set, they refuse to
start the real collector. The test now asserts that refusal. The full regression afterwards spawned no
collector and made no WebSocket attempt.

## 7. Safety verification (after all changes)

| Check | Result |
|---|---|
| Risk config hash | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| `REAL_EXECUTION_AVAILABLE` / `order_mutation_enabled()` | False / False |
| `LIVE_BROKER_AUTH_ENABLED` / `broker_cancel_all_enabled()` | False / False |
| Risk profile | Unchanged: ₹10,000 capital, ₹100/trade, ₹400 daily loss, 3 trades/day, 1 open position, ₹10,000 exposure (owner config untouched) |
| Processes | Engine 3092/21832 and UI 28992/29660 untouched; collector/supervisor: none |
| `.kite/` | Not read, not modified by me (the incident above was a test subprocess) |
| Databases | No production DB access; SQLite counts unchanged (120 / 3 / 13); nothing deleted |
| Git | 0 staged; no commit/reset/stash/clean. Baseline had 93 entries; now 131. All additions are M3 source/test/doc files |

## 8. Remaining blockers and follow-ups

1. **Controlled restart required** before any of this is live (section 9).
2. `supervisor_cli.py` still requires the DSN and a database readiness target as start gates. The collector
   no longer needs the database, so these gates should be relaxed. This was deferred because it is in the supervisor start path and needs your approval.
3. The `paper_engine_service --confirm-live-market-data-paper` flag is now inert. The unreachable PostgreSQL read in
   `live_paper_app._compose` can be removed in a cleanup milestone.
4. `recorded_quotes` uses the origin `RECORDED_MARKET_DATA`. Its provenance must be confirmed as non-Kite before it is used offline.
5. Any local process can read the loopback bars endpoint. Consider a per-session token if that matters to you.
6. `live_feed.status_summary` still carries `latest_price` internally. It is stripped at every collector output.
7. Disposition of existing stored Kite data awaits your decisions (companion report).
8. CSV-history licensing remains blocked (unchanged).

## 9. Work requiring a controlled restart (owner approval needed)

| Restart | Activates |
|---|---|
| Collector + supervisor | In-memory bar store, loopback bars server (127.0.0.1:8766), non-persistent launch, price-free status log |
| Engine (`paper_engine_service`) | Reading bars from the transient store, in-memory analysis/decisions, no SQLite writes, price-free audit payload, PAPER refusal |
| UI (`qorvex_ui`) | In-memory live-intelligence store |

Suggested order: collector and supervisor first, then the engine, then the UI.

After restarting, verify:
- `/health` on 8766;
- the engine `/api/bars` reports `TRANSIENT_KITE_MEMORY`;
- the SQLite row counts stay flat;
- no `latest_price` appears in new status lines.

## 10. Next recommended milestone

M4: the real Zerodha execution adapter, built behind the existing gates with all activation switches off. It
would start from the M2 architecture plan and go through owner-approved activation stages.
Before it starts:
- restart (section 9);
- relax the supervisor DSN gate;
- take the stored-data disposition decisions.

**This milestone stops here. No real broker execution was implemented or enabled.**
