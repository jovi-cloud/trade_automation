# DATABASE AND ENVIRONMENT

Scope: database architecture, environment variables by name, safety restrictions, and safe commands. **No database was connected to, queried, migrated or written during this audit.** No credential, DSN, password or session content was read or printed.

Companion files: `CURSOR_START_HERE.md` (section 10), `PROJECT_ARCHITECTURE.md` (section 10), `TESTING_AND_VALIDATION.md`.

## 1. Databases

| Name | Role | Endpoint | Data directory | Permitted use |
|---|---|---|---|---|
| `trading_desk` | **Production.** | port 5432 (host and credentials from `.env`) | UNVERIFIED | **Never** for tests, paper trading, options persistence, or any operational write. Do not connect. |
| `paper_test` | **Disposable test database.** | `127.0.0.1:55432` | `C:\pgdata\paper_test` | Tests and rehearsals only, through `PAPER_L11_TEST_DSN`. |

Earlier milestone reports record migration 010 applied to `paper_test` by the user, and integration results on that database. Those results are historical and were not re-checked.

## 2. Schema and migrations

Files:

| Path | Content | Notes |
|---|---|---|
| `src/database/schema.sql` | Base schema | Present. Not read in detail in this audit. Not applied or verified. |
| `src/database/migrations/002_desk_reports.sql` | Desk reports | |
| `src/database/migrations/003_desk_jobs.sql` | Desk jobs | |
| `src/database/migrations/004_market_bars_volume_status.sql` | Market bars volume status | |
| `migrations/005_operational_risk_and_trade_journal.sql` (+ rollback) | Operational risk and trade journal | Rollback file present |
| `migrations/006_paper_shadow_trades.sql` (+ rollback) | Paper shadow trades | **Must not be modified** (standing instruction) |
| `migrations/007_paper_persistent_workflow.sql` (+ rollback) | Paper persistent workflow | **Must not be modified** |
| `migrations/008_paper_fix_forward_event_integrity.sql` (+ rollback) | Fix-forward event integrity | **Must not be modified** |
| `migrations/009_paper_runner_observation_identity.sql` (+ rollback) | Paper runner observation identity | **Must not be modified** |
| `migrations/010_options_paper_trading.sql` (+ rollback) | Options paper trading | Applied to `paper_test` by the user (historical) |

- **Migration order:** two directories, with overlapping numbers (002–004 under `src/database/migrations/`, 005–010 under `migrations/`). No migration 001 file was found in either directory. The base schema is `schema.sql`. **UNVERIFIED** whether 001 is absorbed into `schema.sql`.
- **Current migration state:** not verifiable without a database connection, which this audit does not make. **UNVERIFIED** for every target.
- **Foreign keys and transactions:** not traced in this audit. Check the individual SQL files and repositories before relying on them.

## 3. Repository and persistence architecture

- **Desk repositories:** `src/database/desk_reports.py`, `bars.py`, `agent_runs.py`, `report_codec.py`. Use `get_connection()` from `connection.py`. Production by default.
- **Options paper:** `src/options_paper/repository.py` (in-memory) and `postgres_repository.py`.
- **Paper and monitoring:** `src/monitoring/paper_db.py` (guarded) and `paper_test_connection.py`.
- **Kite persistence:** `src/integrations/kite/persistence.py`. Defaults to production `DB_*`.

## 4. Environment variables (names only)

| Name | Read by | Effect | Risk |
|---|---|---|---|
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | `src/database/connection.py`, `src/monitoring/paper_db.py` (required-settings list), `persistence.py` | Production connection settings | **Default to `trading_desk` through `.env`.** Must never feed a test or paper path. |
| `PAPER_L11_TEST_DSN` | `src/monitoring/paper_test_connection.py`, `paper_db.py`, several tests and scripts | The approved `paper_test` target | Not set in new terminals by default. Set it deliberately, for `paper_test` only. Never print. |
| `PAPER_RUNNER_TEST_DSN` | Tests and paper runner | Test target for the runner | Same rules as `PAPER_L11_TEST_DSN`. Never print. |

Variable names only. Do not record values in any document, log or chat.

## 5. Critical safety findings

1. **`connection.py` loads `.env` on import** (`load_dotenv(PROJECT_ROOT / ".env")`). Importing it sets `DB_*` from `.env`, so `get_connection()` targets **production** when `.env` points there.
2. **Several test modules use `get_connection()`** and are skipped only if PostgreSQL is unreachable. Examples: `tests/test_desk_jobs_repository.py`, `tests/test_daily_desk_service_repository.py`, `tests/test_candle_quality_validation.py`. If production PostgreSQL is reachable from the machine, a full-suite run could connect to and write to `trading_desk`. This is an **open hazard**. It was not triggered in this audit because the full suite was not run.
3. **L10 closure blocker 1:** two production connection incidents recorded in L10.4.5 reports (sections 15.8 and 16.9) have **no confirmed outcome** (`docs/research/L10_FINAL_CLOSURE_ASSESSMENT.md`).
4. **L10 closure blocker 2:** the `paper_test` guard exists only in tests. Production CLI paths take their target from `.env`.
5. **Persistence default:** `persistence.py` defaults to `DB_*`. Do not run it outside an approved target. O6 (persistence target) is still open.
6. **No `.env` contents may be read or quoted.** This document names the variables only.

## 6. Safe command patterns

**Safe (no database):**

```powershell
./.venv/Scripts/python.exe -B -m unittest tests.test_s0_probe tests.test_s0_evidence_verify
```

This subset imports no database module. Verified in this audit (117 pass) with database variables cleared for the child process.

**Database-gated tests against `paper_test` only.** Set the test DSN in the same shell, for `paper_test` only, then run only modules that use the guarded path:

```powershell
$env:PAPER_L11_TEST_DSN = "<set in the shell from the approved source; never printed>"
./.venv/Scripts/python.exe -B -m unittest tests.test_paper_db_connection
```

Do not run this without confirming the DSN points at `paper_test` on port 55432. **UNVERIFIED** that every named module is free of `get_connection()` calls. Check each module before running it.

**Forbidden:**

- Running the full suite while `.env` points to production and PostgreSQL is reachable (see section 5).
- Running `persistence.py`, `reconciler.py` or any CLI with its default target.
- Any command that drops, truncates, migrates or cleans `trading_desk`.
- Any write to `trading_desk` by any path.

## 7. Credentials and sessions

- **Kite session:** `.kite/session.json`. Never read, print, copy, document or expose its contents. Account identifiers are not to be recorded.
- **Kite API key and secret:** from `.env` by name (variable names are in `src/integrations/kite/config.py`). Never printed.
- **Manual steps (user only):** the daily Kite login in the browser. Password entry and approvals are the user's. Do not enter credentials on the user's behalf.

## 8. Manual steps and approvals

| Action | Who | Approval needed |
|---|---|---|
| Daily Kite login | User | Yes, performed by the user |
| Any live market capture | User runs; Cursor may prepare | Yes, explicit chat approval for the exact command |
| Any database write | Never for `trading_desk`. `paper_test` only. | Explicit approval for each run |
| Migration of any database | User | Explicit approval; 006–009 not to be modified |
| Commit or push | User | Explicit approval |
