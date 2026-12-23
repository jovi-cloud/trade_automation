# QORVEX F1 Activation Runbook: Settlement Verification and Settlement-Aware Qualification

| Status | State | Evidence |
|---|---|---|
| Preparation complete | **YES** (code, migrations 012 + 013, rollbacks, tests, this runbook) | Disposable PostgreSQL: `C:\Users\jovin\qorvex_evidence\F1_activation\migration_012_013_disposable_*.txt` (8/8). Synthetic: `tests.test_f1_*` |
| Activation approved | **NO** | Owner approval per step (section 10) |
| Activation executed | **NO** | Activation log (to be written during execution) |
| Runtime verified | **NO** | Sections 4, 6, 8 checks against the live system |

Every step below needs explicit owner approval. Nothing here starts a PAPER session, enables real execution,
changes risk settings, activates M2 or touches the 10-year CSV. Canonical policy: `docs/f1/F1_CANONICAL_CANDLE_POLICY.md`.

Open items that do not block activation of verification but limit its value: the settlement thresholds are a
**candidate** policy (F1-F probe evidence pending), and the engine restart in section 4 also loads the M2 code
the running engine (started before M2) does not have yet. The engine's PAPER admission path does not consume
M2 reconciliation health (hard-coded caught-up stub, DEGRADED admitted); changing that needs separate approval.

## 0. What activation changes

| Component | Change | Needs |
|---|---|---|
| `nifty_market_ops` | Migration 012 adds `market_bar_observations`, `market_bar_settlement`, `market_bar_settlement_events` (additive; `market_bars` untouched) | Migration approval |
| `nifty_market_ops` | Migration 013 adds append-only `market_bar_canonical_versions`, the `market_bar_settlement.canonical_version` pointer (FK) and the read model `market_bars_canonical` (additive; requires 012) | Migration approval |
| Engine (`paper_engine_service`, port 8765) | `/api/decision` returns `qualification`; `/api/bars` returns per-candle `settlement_state`; cache stamp includes settlement | Engine restart approval |
| Desktop UI | Chart settlement styling and status line, Qualification / Provisional Plan rows | UI restart approval |
| Settlement worker (`src.settlement.worker_cli`) | **New process**: timed read-only Kite historical fetches; writes only the 012/013 tables | Approval to start a new process |
| Collector / supervisor | **No change, no restart required.** No module in the collector import closure was modified (verified: 32–33 modules, none under `src.settlement`, `src.desktop_app`, `src.qorvex_ui`, `live_paper_app_server`, `trade_decision_engine`) | — |

Safe ordering means each step can stop without harm: migrations without restart change nothing visible;
engine restart without the worker shows `WAIT` (inputs `UNVERIFIED`); worker without engine restart only
records evidence; 012 without 013 verifies candles but qualification stays `WAIT` (`CANONICAL_UNRESOLVED`,
"migration 013 pending").

Recommended window: before 09:00 IST or after 15:45 IST. Run all commands from
`C:\Users\jovin\Projects\ai_trading_desk` in PowerShell. Never paste passwords or DSNs into commands or logs;
`pg_dump` / `psql` will prompt.

```powershell
$PG = "C:\Program Files\PostgreSQL\18\bin"
$TS = Get-Date -Format yyyyMMdd_HHmmss
$BK = "C:\Users\jovin\qorvex_backups\F1_$TS"
New-Item -ItemType Directory -Force $BK | Out-Null
```

## 1. Production backup

```powershell
# 1a. Full logical backup of nifty_market_ops (as postgres; password prompt)
& "$PG\pg_dump.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -Fc -f "$BK\nifty_market_ops_pre012.dump"
& "$PG\pg_restore.exe" --list "$BK\nifty_market_ops_pre012.dump" | Select-String "TABLE DATA"
# Expect TABLE DATA entries for public.instruments and public.market_bars.

# 1b. Baseline counts (record the output in the activation log)
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT timeframe, count(*), max(bar_time) FROM market_bars GROUP BY 1 ORDER BY 1;"
```

1c. Local SQLite: migration 012 does not touch SQLite. Optionally copy the engine journal named by
`paper_journal` in `config/operator/launch_paths.json` with a read-only backup (engine may stay running):

```powershell
$J = (Get-Content config\operator\launch_paths.json -Raw | ConvertFrom-Json).paper_journal
.\.venv\Scripts\python.exe -c "import sqlite3,sys; s=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro', uri=True); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" $J "$BK\paper_journal_pre012.sqlite"
```

Do **not** copy, modify or remove `data/compliance_audit.sqlite` or its WAL/SHM files.

Stop condition: any backup command fails, or `pg_restore --list` shows no `market_bars` data.

## 2. Migration 012

Validated on a disposable PostgreSQL 18 cluster (`scripts/f1/run_disposable_migration_012.py`; evidence in
`C:\Users\jovin\qorvex_evidence\F1_activation\`): fresh install, upgrade of the real bootstrap schema with data,
constraints, append-only triggers, least-privilege grants, worker integration, refusal to re-apply, refusal for
non-postgres users, rollback, backup/restore and re-apply.

```powershell
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -v ON_ERROR_STOP=1 -f migrations\012_candle_settlement_versions.sql
```

Expected: completes without error (single transaction; on any error nothing is applied). It refuses if the
database is not `nifty_market_ops`, the user is not `postgres`, prerequisites are missing, or 012 objects exist.

### 2b. Migration 013 (immediately after 012 verification, section 3)

Validated on the same disposable harness: refusal before 012, refusal for non-postgres users, refusal to
re-apply, upgrade with existing settlement rows (012 data unchanged, pointer NULL), versions v1/v2, pointer FK,
append-only triggers, grants, view, rollback order, backup/restore and automatic pointer repair.

```powershell
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -v ON_ERROR_STOP=1 -f migrations\013_canonical_candle_versions.sql
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT to_regclass('public.market_bar_canonical_versions'), to_regclass('public.market_bars_canonical'), (SELECT count(*) FROM information_schema.columns WHERE table_name = 'market_bar_settlement' AND column_name = 'canonical_version');"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgrelid = 'public.market_bar_canonical_versions'::regclass ORDER BY 1;"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT table_name, privilege_type FROM information_schema.role_table_grants WHERE grantee = 'nifty_collector' AND table_name IN ('market_bar_canonical_versions', 'market_bars_canonical') ORDER BY 1, 2;"
```

Expected: two non-null relation names and `1`; triggers `market_bar_canonical_versions_append_only`,
`market_bar_canonical_versions_no_truncate`; grants exactly versions SELECT/INSERT and view SELECT. Existing
settlement rows have `canonical_version` NULL until the worker's next cycle writes version 1 for each settled
candle (qualification fails closed meanwhile).

Stop condition: any mismatch → roll back 013 only (section 9, step 3).

## 3. Migration verification

```powershell
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT to_regclass('public.market_bar_observations'), to_regclass('public.market_bar_settlement'), to_regclass('public.market_bar_settlement_events');"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal AND tgrelid::regclass::text LIKE 'market^_bar^_%' ESCAPE '^' ORDER BY 1;"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT table_name, privilege_type FROM information_schema.role_table_grants WHERE grantee = 'nifty_collector' AND table_name LIKE 'market^_bar^_%' ESCAPE '^' ORDER BY 1, 2;"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT timeframe, count(*), max(bar_time) FROM market_bars GROUP BY 1 ORDER BY 1;"
```

Expected:
- three non-null relation names;
- triggers `market_bar_observations_append_only`, `market_bar_observations_no_truncate`,
  `market_bar_settlement_events_append_only`, `market_bar_settlement_events_no_truncate`;
- grants exactly: observations SELECT/INSERT, settlement SELECT/INSERT/UPDATE, settlement_events SELECT/INSERT;
- `market_bars` counts equal to step 1b, apart from rows the live collector added since then.

Stop condition: any mismatch → go to section 9 (rollback).

## 4. Controlled engine restart

The engine must be started from a shell where `NIFTY_OPS_DSN` is set exactly as for the current engine (do not
print it). Same command line as the running engine (no PAPER confirmation flag, so no PAPER session starts):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\stop_nifty_paper_engine.ps1
# Wait until the old engine processes have exited:
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'src.desk_ops.paper_engine_service' } | Select-Object ProcessId
Start-Process -FilePath .\.venv\Scripts\python.exe -WorkingDirectory (Get-Location) -ArgumentList @(
  "-m", "src.desk_ops.paper_engine_service", "--paths-file", "config/operator/launch_paths.json",
  "--project-root", "C:\Users\jovin\Projects\ai_trading_desk", "--bind", "127.0.0.1", "--port", "8765")
```

Verify (read-only):

```powershell
$d = Invoke-RestMethod http://127.0.0.1:8765/api/decision
$d.qualification | ConvertTo-Json -Depth 4      # outcome present; executable = false
(Invoke-RestMethod "http://127.0.0.1:8765/api/bars?timeframe=1m&limit=5").bars | Select-Object timestamp, settlement_state
.\.venv\Scripts\python.exe -c "from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled; print(REAL_EXECUTION_AVAILABLE, order_mutation_enabled())"
```

Expected: `qualification.executable` is `false`; before the worker runs, inputs report `UNVERIFIED` and the
outcome is never `QUALIFIED`; recent bars show `PROVISIONAL`/`SETTLEMENT_PENDING`; gates print `False False`;
no PAPER session is active (`app_state` unchanged from before the restart); `qualification.canonical` is
present once inputs are canonical. The restarted engine also runs the M2 feed-health code for the first time.

Stop condition: engine fails to start, `/api/decision` errors, gates not `False False`, or any PAPER session
appears → stop the engine and restart the previous command line; F1 code degrades to `WAIT` but the restart
itself must be reported.

## 5. Controlled UI restart

Close the desktop window, then:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\launch_nifty_desktop.ps1
```

Expected: the chart shows hollow candles for `PROVISIONAL`, a `Settlement:` status line under the crosshair
readout, and Trading Workspace rows `Qualification` and `Provisional Plan` (marked PROVISIONAL, target
`UNAVAILABLE`).

## 6. Collector compatibility verification (no restart)

```powershell
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'collector_cli|supervisor_cli' } | Select-Object ProcessId, CreationDate
Get-Content logs\nifty_collector_status.jsonl -Tail 1
```

Expected: same collector/supervisor processes as before activation; status lines continue every ~5 s; latest
`market_bars` timestamps keep advancing. The collector never reads or writes the 012 tables.

## 7. Start the settlement worker (verifier activation)

Optional read-only rehearsal first (reads `market_bars`, makes 2 read-only Kite historical requests, writes nothing):

```powershell
.\.venv\Scripts\python.exe -m src.settlement.worker_cli --dry-run --once
```

Production worker (after a valid Kite login for the day; same shell environment as the engine):

```powershell
New-Item -ItemType Directory -Force C:\Users\jovin\qorvex_evidence\F1_activation | Out-Null
Start-Process -FilePath .\.venv\Scripts\python.exe -WorkingDirectory (Get-Location) `
  -ArgumentList "-m", "src.settlement.worker_cli" `
  -RedirectStandardOutput "C:\Users\jovin\qorvex_evidence\F1_activation\settlement_worker_$TS.jsonl" `
  -RedirectStandardError  "C:\Users\jovin\qorvex_evidence\F1_activation\settlement_worker_$TS.err"
```

Behaviour: one cycle every 30 s; requests are boundary-aligned; observation time is the request start; a candle
settles after two identical historical observations at age ≥ 120 s at least 60 s apart; each settlement or
confirmed late correction appends a canonical version (013); a one-off end-of-day re-check after 15:50
re-observes settled candles to catch late corrections; stops at 16:15. Each cycle is one transaction (a failed
cycle leaves nothing behind); fetch failures are recorded and never count as verification. After a lost
database connection the worker reconnects and re-takes the advisory lock, or exits 3 (`lock_lost`) if another
worker took it. Exit codes: 2 Kite session expired, 3 another worker running / lock lost, 4 repeated errors,
5 migration missing, 6 stop file or Ctrl+C, 7 database target not configured. Stop it at any time with:

```powershell
New-Item -ItemType File data\settlement_worker.STOP    # remove the file before the next start
```

Settlement policy: defaults (`min_age_seconds=120`, `required_matching_observations=2`,
`min_observation_gap_seconds=60`, `unstable_after_disagreements=3`) unless an owner-approved
`config/operator/settlement_policy.json` exists; the worker logs the policy status and fingerprint at start.

## 8. Read-only operational checks (during the first session)

```powershell
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT timeframe, state, count(*) FROM market_bar_settlement WHERE bar_time >= current_date GROUP BY 1, 2 ORDER BY 1, 2;"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT timeframe, canonical_status, raw_matches_canonical, count(*) FROM market_bars_canonical WHERE bar_time >= current_date GROUP BY 1, 2, 3 ORDER BY 1, 2, 3;"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT timeframe, reason, count(*) FROM market_bar_canonical_versions WHERE bar_time >= current_date GROUP BY 1, 2 ORDER BY 1, 2;"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -c "SELECT observation_kind, count(*) FROM market_bar_observations WHERE observed_at >= current_date GROUP BY 1;"
```

Expected: most candles older than ~3–5 minutes `CANONICAL`; `CANONICAL_UNRESOLVED` only for candles settled in
the current cycle; `CANONICAL_CONFLICT` zero; `fetch_failure` rows rare; `late_correction` versions rare.
`raw_matches_canonical = false` means `market_bars` (collector-owned) holds an early snapshot that Kite later
revised: the chart shows the candle as `SUPERSEDED` with the canonical value, and qualification uses the
canonical value and re-evaluates the engine on it. Report the count; do not modify `market_bars`.
`CANONICAL_CONFLICT` > 0 is a defect: stop the worker and report.

## 9. Rollback and recovery

Partial rollbacks are independent:

1. **Stop the worker:** create `data\settlement_worker.STOP` (or end the process). No other effect.
2. **Disable engine settlement use without schema changes:** none needed; with the worker stopped, inputs stop
   settling and qualification falls back to `WAIT`. The UI tolerates missing settlement fields.
3. **Remove migration 013 only** (stop the worker first; back up the versions first). 012 stays; the engine
   reports `CANONICAL_UNRESOLVED` ("migration 013 pending") and qualification stays `WAIT`:

```powershell
& "$PG\pg_dump.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -Fc -t public.market_bar_canonical_versions -f "$BK\canonical_013_before_rollback.dump"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -v ON_ERROR_STOP=1 -f migrations\013_canonical_candle_versions_rollback.sql
```

4. **Remove migration 012** (only after step 3 — the 012 rollback refuses while 013 objects exist; destroys
   settlement evidence, back it up first):

```powershell
& "$PG\pg_dump.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -Fc -t public.market_bar_observations -t public.market_bar_settlement -t public.market_bar_settlement_events -f "$BK\settlement_012_before_rollback.dump"
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -v ON_ERROR_STOP=1 -f migrations\012_candle_settlement_versions_rollback.sql
```

   The engine keeps running: the provider detects the missing tables and reports
   "settlement verification not deployed (migration 012 pending)"; `market_bars` and `instruments` are untouched.
5. **Restore evidence after re-applying** (validated on the disposable cluster; order matters — 012 data before
   013 data):

```powershell
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -v ON_ERROR_STOP=1 -f migrations\012_candle_settlement_versions.sql
& "$PG\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops -X -v ON_ERROR_STOP=1 -f migrations\013_canonical_candle_versions.sql
& "$PG\pg_restore.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops --data-only --disable-triggers "$BK\settlement_012_before_rollback.dump"
& "$PG\pg_restore.exe" -h 127.0.0.1 -p 5432 -U postgres -d nifty_market_ops --data-only --disable-triggers "$BK\canonical_013_before_rollback.dump"
```

   Restored versions have no pointer yet (qualification fails closed); the worker's first cycle sets every
   pointer to the latest stored version without creating new versions.

6. **Full database recovery** (only if `market_bars` were damaged, which 012 cannot do): restore
   `$BK\nifty_market_ops_pre012.dump` into a new database first, compare, and decide with the owner. Never drop the
   production database during a live session.
7. **Engine code:** the F1 engine changes degrade safely (missing tables → `WAIT`, missing fields → old UI
   behaviour). There is no pre-F1 file snapshot of the modified untracked files; reverting code is a manual
   edit and needs its own approval.

### Recovery after partial activation

| Stopped after | State | Safe? | Recovery |
|---|---|---|---|
| Backup only | nothing changed | yes | none |
| 012 applied | tables empty, engine still old | yes | continue, or step 4 |
| 012 + 013 applied | tables empty, engine still old | yes | continue, or steps 3–4 |
| Engine restarted, no worker | `WAIT`, inputs `UNVERIFIED` | yes | start worker, or leave |
| Engine restarted, 013 missing | `WAIT`, `CANONICAL_UNRESOLVED` | yes | apply 013 |
| Worker running, engine old | evidence recorded only | yes | restart engine when approved |
| Worker exited 3 (`lock_lost`) | another worker holds the lock | yes | find and stop the duplicate; never delete lock files (advisory locks have none) |
| Worker exited 2 | Kite session expired | yes | log in again, restart worker |

## 10. Approval checklist

- [ ] Backup (section 1)
- [ ] Migration 012 (sections 2–3)
- [ ] Migration 013 (section 2b)
- [ ] Engine restart (section 4; also loads M2 code)
- [ ] UI restart (section 5)
- [ ] Start settlement worker (section 7)
- [ ] F1-F convergence probe (separate approval; read-only; `C:\Users\jovin\qorvex_evidence\F1F_convergence\f1f_probe.py`)
- Collector/supervisor restart: **not required**

After execution, update the status table at the top: "Activation executed" only when every approved step has
run, "Runtime verified" only after the section 4, 6 and 8 checks pass on the live system.
