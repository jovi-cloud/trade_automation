# CURSOR START HERE

Read this first. It is the entry point for the AI NIFTY Trading Desk handover. Companion documents are listed in section 12.

Status of this document: written during the handover audit on 2026-12-14. Facts are tagged with an evidence class (see `TESTING_AND_VALIDATION.md`, section 1). Anything not verified in the audit is marked **UNVERIFIED**.

## 1. Project purpose

- An AI-assisted **NIFTY index and NIFTY options** trading desk. Paper trading and analysis only.
- **No broker orders, no live execution, no autonomous trading.** This is a hard rule (see `ENGINEERING_DECISIONS.md`).
- Individual stock selection is not part of the trading universe.

## 2. Current verified project state

| Area | State | Evidence class |
|---|---|---|
| Repository | Git HEAD `17e3802` (L7 freeze). 191 files tracked, **115 untracked entries**, 12 tracked files modified. Most L8–L12 work is **uncommitted**. | Verified (git status, audit) |
| L8, L9 | Formally closed per their closure documents (`docs/research/L8_13_*`, `L9_FINAL_*`). | Documented, not re-verified |
| L10 | **NOT READY FOR FORMAL CLOSURE** (`docs/research/L10_FINAL_CLOSURE_ASSESSMENT.md`). Four blockers, listed in `ROADMAP_AND_OPEN_BLOCKERS.md`. | Documented |
| L12.1 | NIFTY index live feed: 15-minute data-only smoke test completed by the user (figures in `docs/research/L12_1_KITE_LIVE_FEED_ACTIVATION_READINESS.md` section 7). | Real market data, user-run |
| L12.2 S0 probe | Read-only NFO/options probe implemented. A **10-minute live market run completed** on 2026-12-14 with outcome COMPLETE (folder `.kite/s0/run_20261214T150851+0530_market`). | Real market data, user-run |
| L12.2 G1 | Receipt-time and token-list evidence fields implemented and tested offline. **Not yet verified by a live run.** | Fixture tests only |
| L12.2 S0 full acceptance | **Not claimed.** Gates G2–G6 are open. | Documented |
| Options ingestion S1–S10 | S0 partly complete; S1–S10 mostly not built (see `IMPLEMENTATION_INVENTORY.md`). | Code inspection |
| Safe test subset | 117 tests pass (S0 probe 96 + verifier 21), run during this audit with database variables cleared. | Verified this audit |
| Full pure suite | **Not run in this audit** (see section 9 below for the reason). Last recorded result, 1,531 passed, 114 skipped, is historical and unverified here. | Historical |

## 3. Architecture overview

Full detail and diagrams: `PROJECT_ARCHITECTURE.md`.

In short:

- **Market data ingestion** (`src/integrations/kite/`, `src/market_data/`) collects and validates NIFTY index data and, from the S0 work, option packets. It makes **no** trade decisions.
- **Options engine** (`src/options_engine/`) evaluates candidates from validated data.
- **Deterministic risk and sizing** (`src/risk/`, `src/operational_risk/`) is authoritative. It can refuse.
- **Paper trading** (`src/paper_trading/`, `src/options_paper/`, `src/monitoring/`) simulates execution and records results.
- **Persistence** goes to PostgreSQL. Only the disposable `paper_test` database may be used by operations and tests. Production `trading_desk` must never be used (see section 10).

## 4. Important source directories

| Path | Role |
|---|---|
| `src/integrations/kite/` | Kite Connect: auth, config, token storage, instrument master, live WebSocket feed, candle builder, reconciler, feed health, collector CLI, persistence, **S0 probe** |
| `src/options_engine/` | NIFTY options candidate engine, pipeline, underlying context |
| `src/options_paper/` | Options paper service, repositories (in-memory and PostgreSQL) |
| `src/operational_risk/` | Option sizing and operational risk |
| `src/risk/` | Deterministic risk checks |
| `src/paper_trading/`, `src/monitoring/` | Paper runner, sessions, health, reports, database access for paper tests |
| `src/desk_ops/`, `src/desk_control/` | Desk runtime, feeds, health, desk CLI |
| `src/market_data/` | Bars, session times, NSE calendar |
| `src/database/` | Connection, bars and reports repositories, `schema.sql`, desk migrations |
| `src/research/`, `src/backtest/` | Research and backtest code from L8–L9 |
| `src/agents/`, `src/orchestration/`, `src/application/` | Agent and orchestration code. **UNVERIFIED** in this audit (not inspected in depth). |
| `migrations/` | Paper and options migrations 005–010 (with rollbacks) |
| `config/nse_calendar.json` | NSE trading calendar. **Modified in git, uncommitted.** |
| `docs/research/`, `docs/release/` | Design, runbook, readiness and closure reports |
| `scripts/` | Operational and diagnostic scripts (see inventory) |
| `tests/` | About 90 test entries (modules and fixtures) |

## 5. Critical files to inspect first

1. `docs/research/L12_2_OPTIONS_INGESTION_DESIGN.md` (design, sections 1–14, including the S0–S10 breakdown in section 5)
2. `docs/research/L12_2_S0_RUNBOOK.md` (procedure, check table, section 11 results, section 12 G1 fields)
3. `src/integrations/kite/s0_probe.py` (the live probe; do not change without approval)
4. `scripts/s0_evidence_verify.py` and `tests/test_s0_evidence_verify.py` (G1 verifier)
5. `src/database/connection.py` (**loads `.env` on import; see section 10**)
6. `src/monitoring/paper_db.py` and `src/monitoring/paper_test_connection.py` (the approved, guarded test-database path)
7. `src/options_engine/pipeline.py` (the options workflow)
8. `docs/research/L10_FINAL_CLOSURE_ASSESSMENT.md` (why L10 is not closed)

## 6. Current milestone and exact stopping point

- **Current milestone:** L12.2, the G1 evidence-integrity live verification.
- **Stopping point:** code, tests and documentation for G1 are finished. The **next live G1 capture has been approved conditionally, but not executed.** It needs preflight checks on the day, and a fresh chat approval for the exact command.
- **Do not** start the live capture, connect to Kite, or start S1 as a development milestone without a fresh instruction.

## 7. Immediate next actions for Cursor

Cursor's first task is to **validate this handover and establish a clean baseline**. Do not refactor or rewrite anything.

1. Confirm the git state and record it (`git status --short`). Do not commit or stage.
2. Confirm the safe test subset passes (command in `TESTING_AND_VALIDATION.md`, section 3).
3. Confirm the handover claims against the code, using `IMPLEMENTATION_INVENTORY.md`. Report any disagreement. Do not silently fix it.
4. Only after 1–3, the next step is a **proposal** for the milestone, which needs approval. Do not implement it unprompted.

## 8. Safe development environment

- Interpreter: the project venv at `.venv` (Python 3.13.7). Use `./.venv/Scripts/python.exe -B`.
- Known packages: `kiteconnect` 5.2.2, `psycopg` 3.3.9, `python-dotenv` 1.2.4. **No requirements file exists** (UNVERIFIED that these are the full set).
- Shell: Windows PowerShell. Use `-B` to avoid writing bytecode.
- Do not create or edit `.env`, `.kite/session.json` or anything under `.kite/`.

## 9. Test commands

Full details: `TESTING_AND_VALIDATION.md`.

Safe now (verified this audit, no database module imported):

```powershell
./.venv/Scripts/python.exe -B -m unittest tests.test_s0_probe tests.test_s0_evidence_verify
```

**Do not run the full suite** until the database-test gating issue in `DATABASE_AND_ENVIRONMENT.md` (section 5) is resolved. Several test modules call `get_connection()`, which reads `.env` and points at production `trading_desk`.

## 10. Database and credential restrictions

- **Production:** `trading_desk` on port 5432. Never use it for tests, paper trading, options persistence or any operational write. Do not connect to it.
- **Disposable test:** `paper_test` on `127.0.0.1:55432`, data directory `C:\pgdata\paper_test`. The only permitted target, through `PAPER_L11_TEST_DSN`.
- `connection.py` loads `.env` and builds its connection from `DB_*`. Do not import or call it from a test or operational path.
- Never print a DSN, password, API key, access token, account identifier or session content. Never read `.env` or `.kite/session.json`.
- Migrations 006–009 must not be modified (standing user instruction). `src/database/connection.py` and `config/nse_calendar.json` are not to be modified without approval.

## 11. Engineering principles

Full list: `ENGINEERING_DECISIONS.md`. Headlines:

- NIFTY index and NIFTY options only.
- Ingestion supplies validated data. It never selects trades.
- Deterministic risk stays authoritative. GPT never overrides it.
- Invalid or stale data never enters admission. Fail closed.
- Every milestone has a deliverable, acceptance criteria, tests or measurable evidence, and stop conditions.
- No claims of completion without evidence. Label anything unverified.

## 12. Keeping the documentation current

- The handover documents live in `docs/handoff/`. They describe the state as of the audit date. Add a dated revision section rather than rewriting history.
- Milestone evidence goes in the research documents (`docs/research/`), following the existing pattern: status, evidence, gates, open items.
- Do not overwrite an existing document without first reporting the conflict.
- Cross-reference instead of duplicating. The handover set is:
  - `CURSOR_START_HERE.md` (this file)
  - `PROJECT_ARCHITECTURE.md`
  - `IMPLEMENTATION_INVENTORY.md`
  - `DATABASE_AND_ENVIRONMENT.md`
  - `TESTING_AND_VALIDATION.md`
  - `ROADMAP_AND_OPEN_BLOCKERS.md`
  - `ENGINEERING_DECISIONS.md`
  - `CURSOR_MASTER_PROMPT.md`
