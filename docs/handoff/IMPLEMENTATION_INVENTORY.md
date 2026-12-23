# IMPLEMENTATION INVENTORY

Status vocabulary:

- **Complete:** implemented and tested, within the stated scope.
- **Partial:** implemented for part of the scope, or only in a probe or script.
- **Stub:** exists, but refuses or returns placeholders.
- **Missing:** not present in code.

Evidence class (see `TESTING_AND_VALIDATION.md` section 1): **Real-data** (user-run live market), **Tested** (a test was run in this audit), **Fixture** (tests on synthetic data), **Historical** (recorded in a report, not re-run), **Code** (read, not run), **UNVERIFIED**.

Architecture context: `PROJECT_ARCHITECTURE.md`. Current position: `CURSOR_START_HERE.md`.

## 1. Kite integration

| Component | Purpose | Source files | Dependencies | Inputs | Outputs | Status | Test coverage | Known limitations |
|---|---|---|---|---|---|---|---|---|
| Config | Load Kite settings from the approved configuration | `src/integrations/kite/config.py` | `PROJECT_ROOT` | Environment and config | Settings object | Complete | `test_kite_auth.py` (Fixture) | Variable names not listed here, by design. Verify before use. |
| Token storage | Local session store | `src/integrations/kite/storage.py` | `.kite/session.json` (never read in audit) | Session record | Session record | Complete | `test_kite_auth.py` (Fixture) | Contents must never be printed. Daily re-login required. |
| Auth and errors | Auth exceptions, redaction | `errors.py`, `redact.py`, `auth.py` | Kite SDK | Responses | Typed errors, redacted text | Complete | `test_kite_auth.py` (Fixture) | Token expiry rule E5 unconfirmed. |
| Instrument master (NSE) | Fetch and cache NSE instruments | `src/integrations/kite/instruments.py` | Kite SDK, cache file | `kite.instruments("NSE")` | Catalog, cache | Complete for NSE | `test_kite_instruments.py` (Fixture) | NFO is **not** handled here. The NFO fetch exists only in `s0_probe.py`. |
| NFO master (options) | Fetch options master | `src/integrations/kite/s0_probe.py` (`fetch_nfo_master`) | Kite SDK | `kite.instruments("NFO")` | Rows (in memory) | Partial | S0 probe tests (Fixture) | No cache. No production module. |
| Historical data | Historical candles | `src/integrations/kite/historical.py` | Kite SDK | Requests | Candles | UNVERIFIED | `test_kite_historical.py` (not run here) | Not checked in this audit. |
| Live NIFTY index feed | WebSocket feed, NIFTY 50 | `live_feed.py`, `ticks.py` | KiteTicker | Packets | Normalised ticks | Complete for NIFTY index | `test_kite_ticks_and_quality.py`, `test_kite_live_collector.py` (Fixture); L12.1 smoke (Real-data) | Index only. No depth or OI fields (`ticks.py` has none). |
| Candle builder | Build NIFTY candles | `src/integrations/kite/candle_builder.py` | Ticks, session times | Ticks | Candles | Complete for NIFTY | `test_kite_candle_builder.py` (Fixture) | NIFTY only. Option candles missing (S6). |
| Collector CLI | Supervised collection | `src/integrations/kite/collector_cli.py` (`python -m src.integrations.kite.collector_cli`) | live feed, status log | Config | Status JSONL | Complete (per L12.1) | `test_kite_live_collector.py` (Fixture); L12.1 smoke (Real-data) | Persistence target not approved (O6). |
| Feed health | Health and admission status | `feed_health.py` | Collector status | Status | Health | Complete for NIFTY | `test_feed_health_monitoring.py` (Fixture) | NIFTY only. |
| Reconciler | Reconcile index data | `reconciler.py` | Persistence (**DB imports**) | Stored bars | Status | Partial | `test_kite_reconciler.py` (Fixture) | Imports database code. No per-token options reconciliation (S8). Check target before use. |
| Persistence | Write Kite data to PostgreSQL | `persistence.py` | `DB_*` defaults | Candles | Rows | UNVERIFIED for safe target | `test_kite_persistence.py` (Fixture) | **Defaults to production `DB_*`.** Do not run outside an approved target. |
| Previous close | Prior session close | Module not identified in this audit | Kite | Requests | Close | UNVERIFIED | `tests/test_kite_previous_close.py` (not run here) | Not checked in this audit. |

## 2. Options ingestion (L12.2)

| Component | Purpose | Source files | Status | Test coverage | Known limitations |
|---|---|---|---|---|---|
| S0 probe (read-only) | NFO master validation, expiry and window selection, index-first subscription, options packet capture, evidence | `src/integrations/kite/s0_probe.py` | Complete for S0 scope. 10-minute live run COMPLETE 2026-12-14. | `tests/test_s0_probe.py`: 96 pass (Tested this audit) | Probe only. Not a production feed. Post-anchor index ticks not re-validated. **Code hygiene: four top-level names are defined twice** (`fetch_nfo_master`, `CaptureResult`, `index_tick_verdict`, `_live_anchor_record`). Each pair is byte-identical, so behaviour is unchanged. Remove the duplicates in a separate approved cleanup. |
| G1 evidence fields | Receipt time per packet, token lists, quote assessment file | `s0_probe.py` (`reproduce_quote_decisions`, subscribe record, `s0_quote_assessment.json`) | Implemented. Not verified live. | Fixture tests (Tested this audit) | Receipt time is per callback batch, not per packet (accepted). |
| G1 verifier | Read-only evidence checks, A and B freshness views | `scripts/s0_evidence_verify.py` | Complete | `tests/test_s0_evidence_verify.py`: 21 pass (Tested this audit) | C (continuous stale state) **NOT EVIDENCED**. Earlier run fails closed (no token list). |
| Options master validation | NIFTY OPT validation, expiry, step | `s0_probe.py` | Complete in probe; **Partial** as production code (S1, S2) | S0 tests | Not a production module. Needs a daily cache (S1). |
| Index-first subscription | Subscribe index, anchor ATM, then options | `s0_probe.py` (`capture_quotes`) | Complete in probe | S0 tests (index first, timeout, no-option on failure) | Subscription acceptance inferred from packets (SDK gives no acknowledgement). |
| Five-level depth and OI validation | Depth, OI, book rules | `s0_probe.py` (`extract_quote`, `book_verdict`) | Complete in probe | S0 tests; 10-minute run: 31,889 of 31,889 packets with five levels per side | Probe only. `LiveTick` still has no depth fields (B1). |
| Book rules R1–R5 | Zero-tolerance book rules | `s0_probe.py` | Complete in probe | S0 tests | Live rejection path not exercised (no bad book in the run). |
| Quote freshness (end-of-run) | 15 s exchange and receipt age | `s0_probe.py` (`freshness_verdict`) | Complete in probe | S0 tests; verifier A view | Only the latest quote per contract at run end. |
| Packet-silence analysis (B) | Receipt gaps per contract | `scripts/s0_evidence_verify.py` | Complete as an evidence view | 21 verifier tests | Gap is missing packet activity, not proof of stale state. |
| Continuous stale-state monitoring (C) | Stale transitions during capture | None | **Missing.** NOT EVIDENCED. | None | Would need a probe change (separate approval). |
| Graceful shutdown | Close with code 1000 and `on_close` | `s0_probe.py` (`_close_ticker`) | Complete in probe | S0 tests; 10-minute run: close 1000, `on_close` observed | Not `stop()`, which only stops the reactor. |
| Evidence containment | Writes only under `.kite/s0/` | `s0_probe.py` (`EvidenceWriter`) | Complete | Tests (no `.kite/s0` written by tests) | No command-line option changes the root. |
| Options engine (candidates) | Candidate evaluation | `src/options_engine/` | Code. Synthetic-tested; live data not verified. | Not run in this audit | Not fed by live options data. |
| Option sizing | Deterministic sizing | `src/operational_risk/option_sizing.py` | Historical (accepted milestone) | Not run in this audit | Contract multiplier O4 open. |
| Options paper | Paper service and repositories | `src/options_paper/` | Historical (accepted milestone); PostgreSQL tests Historical | Not run in this audit | Target must be `paper_test`. |
| KiteOptionsFeed (desk adapter) | Options feed for the desk | `src/desk_ops/feeds.py` + `options_chain_snapshot.py` | **Enabled (M12.2).** Snapshot from injected `OptionsLiveFeed`; O4 multiplier = 1. | Mocked S7 tests | Live market-hours validation open; no broker orders. |

## 3. Options ingestion stages S1–S10 (design section 5)

| Stage | Design work | Actual state | Evidence |
|---|---|---|---|
| S0 | Confirm E2 and E3, record one full-mode sample | Probe implemented; 10-minute live run COMPLETE; G1 fields implemented; **full S0 acceptance not claimed** (gates G2–G6) | Real-data run; Tested |
| S1 | NFO master fetch, daily cache, validation | **Partial.** Fetch and validation exist in the probe. No daily cache. No production module. | Code |
| S2 | Contract identification and selection (pure logic) | **Partial.** Logic exists in the probe; not in a production module. | Code, Tested in probe |
| S3 | Tick model with depth and OI fields | **Missing** in production (`ticks.py` has no depth or OI) | Code |
| S4 | Multi-token subscription manager, resubscription, limits | **Missing** | Code (no manager found) |
| S5 | Option quote validation (production) | **Missing** in production (validation exists in the probe) | Code |
| S6 | Option candles 1m and 5m | **Missing** | Code |
| S7 | `KiteOptionsFeed` adapter to `OptionsChainSnapshot` | **Done (M12.2)** — mocked; live validation open | Code |
| S8 | Per-token gap reconciliation for options | **Missing** | Code |
| S9 | 15-minute live data-only options smoke test | **Not started** (requires S0–S8 gaps closed per design) | Design |
| S10 | Option candle persistence | **Not started**; target O6 undecided | Design |

## 4. Trading desk and risk

| Component | Purpose | Source files | Status | Known limitations |
|---|---|---|---|---|
| Desk runtime | Desk orchestration | `src/desk_ops/runtime.py`, `config.py` | Partial | No runtime entry point with live feeds (B6). |
| Desk health | Health for the desk | `src/desk_ops/health.py` | Partial | Depends on feeds that are stubs. |
| Desk CLI | Desk commands | `src/desk_control/cli.py` | Partial | UNVERIFIED in depth. |
| Desk orchestration | Orchestration | `src/orchestration/` (5 files) | UNVERIFIED | Not inspected in depth. |
| Application services | Application layer | `src/application/` (4 files) | UNVERIFIED | Not inspected in depth. |
| Deterministic risk | Admission risk checks | `src/risk/` (4 files) | UNVERIFIED in depth | Authoritative by design. |
| Operational risk | Risk guard and option sizing | `src/operational_risk/` (7 files) | Historical (accepted) | Contract multiplier O4 open. |
| Trade journal | Journal records | `src/trade_journal/` (4 files) | UNVERIFIED in depth | |

## 5. Paper trading, monitoring and research

| Component | Purpose | Source files | Status | Known limitations |
|---|---|---|---|---|
| Paper trading | Paper runner, sessions, reports | `src/paper_trading/` (16 files) | Historical (L10 work; untracked in git; not closed) | L10 not ready for formal closure. |
| Monitoring and database access | Paper DB, guarded connection, supervisor | `src/monitoring/` (19 files) | Historical (L10 work; untracked) | `paper_db.py` is the guarded path. Open safety items (see `ROADMAP_AND_OPEN_BLOCKERS.md`). |
| Market data | Bars, session times, calendar | `src/market_data/` (12 files), `config/nse_calendar.json` | Complete for calendar code; calendar data partly unverified | Calendar 2027 UNKNOWN (B7). See section 6 below. |
| Backtest | Controlled backtesting | `src/backtest/` (10 files) | Historical (L9 formally closed) | No strategy approved for live execution. |
| Research | L8–L9 research programme | `src/research/` (37 files) | Historical (L8 and L9 formally closed) | Documentation says formally closed. Not re-verified. |
| Agents and GPT | Agent runs and intelligence | `src/agents/` (25 files), `src/database/agent_runs.py` | **UNVERIFIED** | Not inspected in this audit. Behaviour and cost unknown. |
| Database layer | Connection, bars, reports | `src/database/` | Complete for its tests (DB-gated) | `connection.py` loads `.env` (see `DATABASE_AND_ENVIRONMENT.md`). |

## 6. Market calendar

The working-tree file `config/nse_calendar.json` has 53 entries, all labelled `verification_status: VERIFIED`, and a `default_source` covering 2024-01-01 to 2026-12-31. These four facts are separate:

1. The working-tree configuration includes 2026-12-25 as a Christmas holiday (`session_type` HOLIDAY).
2. The committed HEAD version of `config/nse_calendar.json` does not include 2026-12-25.
3. Source verification remains unresolved where an official source URL is not established. Several working-tree entries still say "direct URL unresolved". The L10 closure assessment's count of 23 VERIFIED entries with no traceable source is not the same as these 53 VERIFIED labels.
4. 2027 coverage remains unverified (B7). Reconciliation for 2027 stays blocked.

The file is modified in git and uncommitted. Do not change it without approval.

### Revision 2026-12-15

The 2026-12-14 sentence that December 2026 had no entries, and that 25-Dec-2026 was absent from the file, was incorrect for the working tree. The four facts above replace that sentence. `config/nse_calendar.json` was not edited for this correction.

## 7. Untracked and unexplained files

- 115 untracked git entries, including most L8–L12 source, scripts, migrations and reports.
- Two untracked files in the repository root, dated 9 December and not created in this session, have unusual names: `ersjovinProjectsai_trading_desk>` and `rc.integrations.kite --timeout-seconds 600`. Their origin is unexplained. Do not delete without review.
- `docs/handoff/` did not exist before this audit.
