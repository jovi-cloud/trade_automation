# M16.4.2 — NIFTY Collector Operational Dependency Investigation

**Verdict: NO APPROVED OPERATIONAL DATABASE TARGET (intentional fail-closed)**  
**Date:** 2026-12-16  
**Scope:** Read-only architecture investigation  
**Not performed:** Code changes, collector start, Kite connect, DB connect/migrate/write, secret inspection, Git, fake status JSONL

This report explains why offline preflight reports  
`collector_status=FAIL` / `collector_status_log_missing:logs\nifty_collector_status.jsonl`,  
why the supervised collector refuses with `NO_APPROVED_TARGET`, and what a legitimate owner-approved path would require.

---

## 1. Current architecture and dependency flow

### 1.1 End-to-end path (operator → status JSONL → PAPER desk)

```text
Operator
  └─ scripts/start_nifty_collector_supervisor.ps1
       ├─ python -m src.integrations.kite --verify-only   (Kite session check; live)
       └─ python -m src.monitoring.supervisor_cli
            ├─ operational_target()  → currently None → REFUSED NO_APPROVED_TARGET (stops here today)
            ├─ DatabaseReadiness(target, connect=…)
            ├─ SingleInstanceCollectorLock (logs/nifty_collector_supervisor.lock)
            └─ CollectorRecoverySupervisor
                 └─ SubprocessCollectorRunner.start()
                      └─ python -m src.integrations.kite.collector_cli
                           --persist --reconcile
                           --status-log-path logs/nifty_collector_status.jsonl
                           ├─ NiftyLiveCollector (Kite WebSocket NSE:NIFTY 50)
                           ├─ LiveCandlePersistenceWorker → PostgreSQL (when --persist)
                           ├─ NiftyHistoricalReconciler + KiteMarketDataProvider (when --reconcile)
                           └─ append JSONL: {"event":"status"|"final_status","status":{…}}

Live-data PAPER app / operator (separate process)
  └─ CollectorStatusSource(status_log_path=logs/nifty_collector_status.jsonl)
       └─ DeskRuntime health gate: collector must be HEALTHY
  └─ completed_bars.json → BufferedUnderlyingFeed   (SEPARATE from collector DB)
  └─ PAPER journal SQLite                           (SEPARATE from collector DB)
  └─ reconciliation_factory today: status adapter   (not live reconciler object by default)
```

### 1.2 Collector entry point and startup sequence

| Step | Component | File |
|------|-----------|------|
| Windows operator start | PowerShell launcher | `scripts/start_nifty_collector_supervisor.ps1` |
| Session verify | Kite CLI `--verify-only` | same script → `src.integrations.kite` |
| Supervisor CLI | Fail-closed DB target gate **before** loading Kite config for supervision | `src/monitoring/supervisor_cli.py` |
| Lock | Role `nifty_collector_supervisor` | `src/monitoring/lock.py`, default `logs/nifty_collector_supervisor.lock` |
| Child process | Always `--persist` + `--reconcile` + `--status-log-path` | `src/monitoring/recovery.py` (`SubprocessCollectorRunner`) |
| Collector loop | WebSocket ticks → 1m/5m candles → optional persist/reconcile → periodic status JSONL | `src/integrations/kite/collector_cli.py`, `live_feed.py` |

**DeskConfig is not an input to the collector.**  
`DeskConfig` / `PAPER_LIVE_DATA` belong to the desk runtime (`src/desk_ops/`). The collector uses Kite config, NSE calendar (`config/nse_calendar.json`), and optional persistence/reconciliation.

### 1.3 Supervisor ownership requirements

- Single-instance lock under `logs/nifty_collector_supervisor.lock` (`SUPERVISOR_ROLE = "nifty_collector_supervisor"`).
- Paper runner / desk only **verify** supervision; they do not start the collector (`src/monitoring/paper_collector_supervision.py`).
- Supervisor `start()` calls `_require_ready()`: if readiness is not ready → `SupervisorStartRefused` (`src/monitoring/recovery.py`).

### 1.4 Status JSONL writer and expected schema

Writer: `_append_status_jsonl` in `src/integrations/kite/collector_cli.py`.

Each line (conceptually):

```json
{"event": "status", "status": { …collector.status_summary()… }}
```

or `"event": "final_status"` on shutdown (includes `exit_code`, `exit_reasons`).

`NiftyLiveCollector.status_summary()` (`live_feed.py`) always includes base fields such as:

- `persistence_enabled`, `backpressure_active`, `dropped_ticks`, `backpressure_dropped_ticks`
- tick/candle counts, `connected`, etc.

When `--persist` is on, it also includes:

- `persistence_healthy`, `unpersisted_candles`, `capacity_exhausted`, `overflow_events`, …

When `--reconcile` is on, it also includes reconciler fields (`reconcile_healthy`, `caught_up`, gap windows, …).

Desk consumer: `CollectorStatusSource` in `src/desk_ops/health.py`.

- Required base keys: `persistence_enabled`, `backpressure_active`, `dropped_ticks`, `backpressure_dropped_ticks`.
- If `persistence_enabled` is true, also requires persistence keys above.
- Evidence is dated by **observation after the desk starts watching the file**, not by timestamps inside the JSON.
- `persistence_enabled: false` → warning `PERSISTENCE_DISABLED` → state **DEGRADED**, not HEALTHY.

Offline preflight (`src/desk_ops/operator_preflight.py`) additionally wants a fresh file mtime and a `persistence_healthy: true` hint for PASS.

### 1.5 How live PAPER consumes collector / reconciliation evidence

| Dependency | Construction today | Notes |
|------------|-------------------|--------|
| Collector | `CollectorStatusSource` over existing JSONL (`live_paper_provider.build_collector_from_status_log`) | Desk does **not** launch the collector |
| Underlying bars | `BufferedUnderlyingFeed` from **`completed_bars.json`** | Not read from collector Postgres |
| Reconciliation | Local app/operator binds `build_reconciliation_from_status(...)` status adapter | Status-only; no live Postgres reconciler object unless a factory is replaced |
| PAPER ledger | SQLite journal path | Separate from collector persistence |
| Admit gate | `DeskRuntime._health_gates`: collector must be **HEALTHY**; reconciliation HEALTHY or DEGRADED | `src/desk_ops/runtime.py` |

---

## 2. Exact cause of `NO_APPROVED_TARGET`

### 2.1 Code fact

In `src/monitoring/supervisor_readiness.py`:

```python
def operational_target() -> ApprovedTarget | None:
    """The owner-approved operational paper database target. None: none has been approved (fail closed)."""
    return None
```

Module docstring states explicitly:

> No operational target is approved in this code. `operational_target()` returns None, so every check refuses with NO_APPROVED_TARGET … Test targets such as `paper_test` are not operational targets and are never returned here. Nothing in this module reads `.env`.

In `src/monitoring/supervisor_cli.py`, **before** loading Kite config for the supervision path:

```python
target = operational_target()
if target is None:
    print("[SUPERVISOR] REFUSED NO_APPROVED_TARGET: … no collector launched")
    return EXIT_NOT_READY  # 3
```

### 2.2 Why this is intentional

This is **not** a missing file or a forgotten environment variable in the supervisor readiness module.  
The project deliberately left the operational collector DB target **unapproved** so the supervisor cannot launch a persisting collector against an undefined or production database.

Verified by focused unit coverage: `tests/test_p03_supervisor_readiness.py` asserts `operational_target()` is `None` and CLI refuses with `NO_APPROVED_TARGET`.

### 2.3 Immediate consequence for M16.4 preflight

1. Supervised collector never starts →  
2. `logs/nifty_collector_status.jsonl` is never written →  
3. Offline preflight: `collector_status_log_missing` → **FAIL**.

That FAIL is correct given current approvals.

### 2.4 Second latent blocker (even after a target is approved)

If `operational_target()` later returned an `ApprovedTarget`, current `supervisor_cli.py` still constructs:

```python
DatabaseReadiness(target=target, connect=None, …)
```

With `connect is None`, readiness returns `TARGET_NOT_CONNECTABLE` (“the approved target has no verified connector”).  
So approving a target **and** wiring a verified connector are both required. Neither exists for operational use today.

---

## 3. Existing supported database and provider options

### 3.1 Databases known to the project (names / roles only — no secrets inspected)

| Target | Role | How selected | Allowed for operational collector? |
|--------|------|--------------|------------------------------------|
| `trading_desk` | Production PostgreSQL | Typical `DB_*` / `.env` via `src/database/connection.get_connection()` | **No.** Standing rule: never for paper/tests/ops writes (`docs/handoff/DATABASE_AND_ENVIRONMENT.md`, ENGINEERING_DECISIONS). |
| `paper_test` on `127.0.0.1:55432` | Disposable **test** PostgreSQL | `PAPER_L11_TEST_DSN` via `src/monitoring/paper_test_connection.py` → `PAPER_TEST_TARGET` | **Explicitly not for operational paper CLIs.** Docstring: “No operational paper CLI may use it.” Also excluded by `operational_target()`. |
| *(none)* | Operational collector persistence | `operational_target()` | **None approved.** |

SQLite PAPER journal (`data/paper_session.sqlite` etc.) is **not** a collector candle store. Collector persistence is PostgreSQL-oriented (`LiveCandlePersistenceWorker` → `PostgresMarketDataRepository`).

**Do not treat SQLite and PostgreSQL as interchangeable.**

### 3.2 What `--persist` would connect to if the supervisor were bypassed

`LiveCandlePersistenceWorker._open_connection()` (`persistence.py`):

- If no `connect=` injected → imports `src.database.connection.get_connection`
- `get_connection()` loads `.env` and uses `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD`

Project handoff docs record that this default path targets **production** when `.env` does.  
**Therefore:** starting `collector_cli --persist` without an injected approved connector is unsafe and is not a legitimate workaround for `NO_APPROVED_TARGET`.

### 3.3 Market-data providers (genuine bars — capability, not live proof)

| Provider | Source label | Role |
|----------|--------------|------|
| `KiteMarketDataProvider` | `kite_historical` | Historical 1m/5m OHLCV via Kite API (`src/integrations/kite/historical.py`) |
| Live WebSocket collector / candle builder | `kite_websocket` | Completed 1m/5m candles from NSE:NIFTY 50 ticks (`candle_builder.py`, `live_feed.py`) |
| Historical reconciler | uses historical provider | Gap fill into PostgreSQL when `--reconcile` (`reconciler.py`) |

**No live evidence is claimed in this report.** These are implemented code paths only.

### 3.4 Schema / migrations for collector candles

Collector persistence uses the market-bars PostgreSQL repository path (`PostgresMarketDataRepository` / `src/database/bars.py` and related schema/migrations under `src/database/` and `migrations/`).  

**Whether any specific database already has the required schema applied is UNVERIFIED** without connecting (not done here). Any newly approved operational DB would need owner-approved migration/application — not invented in this milestone.

---

## 4. Safest recommended solution and rationale

### 4.1 What not to do

| Anti-pattern | Why refused |
|--------------|-------------|
| Fake / hand-written `nifty_collector_status.jsonl` | Bypasses real health; can false-PASS preflight |
| Bypass `operational_target()` / hard-code readiness true | Removes ownership and DB safety |
| Run supervised path pointed at `trading_desk` | Production write risk |
| Quietly use `paper_test` as “operational” without policy change | Code and docs forbid operational CLI use of test DB |
| Run `collector_cli --persist` with default `get_connection()` | Defaults to `DB_*` / production path |
| Assume SQLite journal can host collector candles | Different store; not implemented |
| Invent a DSN or target in code without owner approval | Violates fail-closed approval model |

### 4.2 Smallest maintainable legitimate path (recommendation only)

Reuse existing infrastructure; add **one** owner-approved operational PostgreSQL target and wire it through the existing gates:

1. **Owner decision (required):** Approve a **non-production** PostgreSQL database identity for **operational NIFTY collector persistence** (label, `dbname`, `host`, `port`).  
   - Must **not** be `trading_desk`.  
   - Must **not** silently reuse `paper_test` unless the owner explicitly revises the standing rule that operational CLIs may not use the test DB.  
   - Prefer a dedicated operational paper/collector database if one does not already exist under policy.

2. **Implementation (future approved milestone — not done now):**  
   - Make `operational_target()` return that `ApprovedTarget`.  
   - Supply a **verified connector** via `src.monitoring.db_target.connect_verified` (or equivalent) using an owner-supplied DSN env var **dedicated to that target** — not `get_connection()` / unrestricted `DB_*`.  
   - Pass the same `connect` into `DatabaseReadiness` **and** into `LiveCandlePersistenceWorker` (and reconciler persistence path) so `--persist` cannot fall back to production.  
   - Keep single-instance supervisor + status JSONL path unchanged.  
   - Keep desk consuming `CollectorStatusSource` over `logs/nifty_collector_status.jsonl`.

3. **Operator runtime (after approval + wiring):**  
   - Valid Kite session (user login).  
   - Start supervisor via existing script during market hours.  
   - Confirm JSONL grows with `persistence_enabled: true` and `persistence_healthy: true`.  
   - Re-run offline preflight; collector check can then PASS on evidence (still not proof of six-hour endurance).

### 4.3 Why this is the safest small change

- Reuses supervisor, lock, collector CLI, JSONL schema, and desk health source.  
- Preserves fail-closed DB identity checks.  
- Separates PAPER SQLite journal from candle Postgres.  
- Does not invent synthetic bars or fake status.  
- Forces an explicit human approval where the project already left a deliberate hole (`operational_target() → None`).

---

## 5. Required owner approvals and configuration

| Item | Who | Status |
|------|-----|--------|
| Choose / create non-production PostgreSQL identity for operational collector | Owner | **Missing** |
| Approve that identity as the operational target (and DSN env name) | Owner | **Missing** (`operational_target()` is None) |
| Approve that persistence/reconcile may write only to that target | Owner | **Missing** (O6-style persistence-target decision still open in handoff docs) |
| Confirm schema/migrations applied on that target | Owner / ops | **UNVERIFIED** (no DB connection in this investigation) |
| Valid Kite session for collector | Operator | Path may exist; validity live-only |
| Written approval to start live collection | Owner | Required before any live run |
| `completed_bars.json` genuine bars (`kite_historical` / `kite_websocket`) | Owner / approved export path | Separate from collector status log |
| DeskConfig `owner_approved` + ManualStop | Owner | Separate M16.4.1 gates |

---

## 6. Exact remaining blockers (collector status path)

1. **`operational_target()` returns `None`** → supervised collector will not start → no status JSONL.  
2. **No verified `connect` wired in `supervisor_cli`** → even a future target would currently hit `TARGET_NOT_CONNECTABLE`.  
3. **Default persistence connector is production-oriented `get_connection()`** → unsafe to run `--persist` without an injected approved connector.  
4. **`paper_test` is not an approved operational target** under current code/docs.  
5. **Healthy TRADING collector evidence effectively needs persistence** (`HEALTHY` vs `PERSISTENCE_DISABLED` → DEGRADED).  
6. **Live options feed / M13 / token validity / six-hour endurance** remain separate live gates (unchanged).  
7. **Completed-bars JSON for the PAPER underlying feed is a separate dependency** (see §7) — fixing the collector alone does not auto-fill `completed_bars.json`.

---

## 7. Data path: genuine completed NIFTY underlying bars

### 7.1 Two separate dependencies (verified)

| Dependency | Consumed by | Produced by | Store |
|------------|-------------|-------------|-------|
| Collector status JSONL | Preflight + `CollectorStatusSource` / desk health | Live collector process | File under `logs/` |
| `completed_bars.json` | `BufferedUnderlyingFeed` for strategy/underlying freshness | Operator-supplied JSON from approved source | Operator config file |
| Candle rows in PostgreSQL | Reconciler / historical repository consumers | Collector `--persist` / reconciler | PostgreSQL (when approved) |

There is **no** existing M16 operator command that exports Postgres or live completed candles into `config/operator/completed_bars.json`.

### 7.2 Can existing providers supply completed bars?

| Path | Capability in code | Live evidence in this report |
|------|--------------------|------------------------------|
| `KiteMarketDataProvider` (`kite_historical`) | Yes — fetch completed 1m/5m | Not exercised |
| Live WebSocket collector (`kite_websocket`) | Yes — builds completed candles in memory; can persist with `--persist` | Not exercised |
| Synthetic / template bars | Refused on live PAPER path (M16.4.1) | N/A |

### 7.3 Handoff without synthetic data

Supported labels for PAPER underlying JSON today: **`kite_historical`**, **`kite_websocket`** (M16.4.1).  
Until an approved export/refresh procedure exists, the owner must obtain genuine completed bars through an approved use of those providers — **without** inventing OHLC and **without** claiming the live path works until it is run under approval.

---

## 8. Beginner-friendly operator explanation

**What you are seeing**

Preflight says the collector status file is missing. That file is supposed to be written by the long-running NIFTY collector while it is connected to Kite and (in the supervised design) persisting candles.

**Why the collector will not start today**

The project’s supervisor is built like a locked door: it will not start the collector until an **owner-approved operational database** is configured in code (`operational_target()`). Right now that function returns “none,” on purpose. So the supervisor prints `NO_APPROVED_TARGET` and exits. No status file appears. Preflight correctly FAILs.

**What that database is for**

It is **PostgreSQL** storage for live NIFTY candles (and reconciliation), **not** your PAPER trade journal (SQLite), and **not** the production `trading_desk` database. The disposable `paper_test` database is for tests only and is **not** allowed as the operational collector target under current rules.

**What you should not do**

- Do not create a fake status log to trick preflight.  
- Do not start the collector with default persistence settings that may point at production.  
- Do not invent market bars for `completed_bars.json`.

**What must happen before this FAIL can legitimately clear**

1. Owner approves a **safe, non-production** PostgreSQL target for operational collection.  
2. A later approved engineering change wires that target into `operational_target()` **and** a verified connector (so persistence cannot fall back to production).  
3. With a valid Kite login and written approval, start the existing supervisor during market hours.  
4. Confirm `logs\nifty_collector_status.jsonl` updates and reports healthy persistence.  
5. Re-run offline preflight.  
6. Separately, supply genuine `completed_bars.json` (≥12 bars from `kite_historical` or `kite_websocket`) — that is a **different** checklist item from the collector status file.

---

## 9. File reference index

| Topic | Path |
|-------|------|
| Supervisor refuse / target gate | `src/monitoring/supervisor_cli.py`, `src/monitoring/supervisor_readiness.py` |
| ApprovedTarget / identity | `src/monitoring/db_target.py` |
| paper_test (test-only) | `src/monitoring/paper_test_connection.py` |
| Supervisor runner / `--persist` | `src/monitoring/recovery.py` |
| Windows start script | `scripts/start_nifty_collector_supervisor.ps1` |
| Collector CLI + JSONL | `src/integrations/kite/collector_cli.py` |
| Status summary | `src/integrations/kite/live_feed.py` |
| Persistence → `get_connection` fallback | `src/integrations/kite/persistence.py`, `src/database/connection.py` |
| Desk health consumer | `src/desk_ops/health.py`, `src/desk_ops/runtime.py` |
| PAPER compose / collector from log | `src/desk_ops/live_paper_provider.py` |
| Offline preflight collector check | `src/desk_ops/operator_preflight.py` |
| DB policy handoff | `docs/handoff/DATABASE_AND_ENVIRONMENT.md` |
| Readiness unit proof | `tests/test_p03_supervisor_readiness.py` |

---

## 10. Stop

Investigation complete. **No fix implemented.**  
Await owner review and explicit approval before any code, database-target, or live-collector work.

Do not start another milestone from this report alone.
