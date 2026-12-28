# QORVEX final completion report (PAPER)

Date: 23 Dec 2026. Scope: finish QORVEX as a validated **PAPER** trading system on the Windows laptop.
No AI/ML, no new strategies, no cosmetic work, no live authentication or execution.

Classification vocabulary: **COMPLETE**, **COMPLETE BUT NOT ACTIVATED**, **BLOCKED EXTERNALLY**,
**OWNER ACTION REQUIRED**, **INCOMPLETE**, **DEFERRED**.

**Verdict in one line:** the PAPER system is **COMPLETE BUT NOT ACTIVATED**. Every essential
acceptance test passes on synthetic, labelled data. Activation of a production PAPER session
needs owner approval and an engine restart, and live operation stays blocked by external approvals
(see §9 and §12).

---

## 1. Original audit (Phase 0)

- **Git baseline:** branch `main`; 50 status entries saved before any change. They are the
  uncommitted M4.1–M4.6 work, the M4 consolidated report, and the owner's own
  `config/operator/ui_preferences.json` change (preserved, never touched).
- **Running processes (not restarted at any point):**
  - paper engine: PIDs 29916 and 24140, started 21 Dec 2026 10:21:38;
  - supervisor: PIDs 28120 and 30912, started 21 Dec 2026 10:36:02.
  - The desktop UI processes from the earlier session had already exited; this programme did not
    cause that.
- **Regression baseline (M4 close):** 2,962 tests, failures 30, errors 45, skipped 123. All 75
  failures are pre-existing (operator-state, PostgreSQL and timing dependent) except one:
  `test_m4_0_desktop_integration…test_auth_market_data_and_collector_are_independent`, which
  failed only in the full suite.
- **Completion matrix at the start:**

| Area | Status at start |
|---|---|
| OMS state machine, tags, timeouts, idempotency (M4.2) | Implemented and tested |
| Mandatory safety gate, risk-profile pinning, emergency-stop integrity (M4.3) | Implemented and tested |
| Operational reliability (M4.1) | Implemented and tested |
| Reconciliation service (M4.4) | **Not implemented** (plan only) |
| End-to-end scenario harness L3 (M4.5) | **Not implemented** (plan only) |
| Desktop race in the full suite | **Defect** |
| Security review of local endpoints and secrets | **Not done** |
| Operational database backup and restore | **Partial** (audit trail only) |
| PAPER acceptance test across the whole workflow | **Partial** (separate pieces only) |
| Compliance register (M4.6) | Complete; categorisation for this report not done |

## 2. Pre-existing features (verified, not rebuilt)

| Feature | Evidence | Classification |
|---|---|---|
| OMS order lifecycle, 20-character tag, timeout to UNCERTAIN, fills-only positions | `tests/test_m4_2_oms.py` (44 tests, OK) | COMPLETE |
| Mandatory `ExecutionSafetyGate`, pinned and attested risk profile, pre-trade validation | `tests/test_m4_3_risk_safety.py` (38 tests, OK) | COMPLETE |
| Emergency stop: persistence, anchor, rollback detection, human-only recovery | `EmergencyStopIntegrityTests` (9 tests, OK) | COMPLETE |
| Read-only Kite proxy for every read path | `ReadOnlyKiteTests` | COMPLETE |
| Truthful component status, cached auth probe, alert dedup, sleep/resume, graceful stop | `tests/test_m4_1_operational_reliability.py` | COMPLETE |
| Audit trail hash chain, backup with SHA-256 manifest, restore | `test_compliance_*`, `test_p7_compliance_infrastructure.py` | COMPLETE |
| Market data: tick quality, candle builder, session integrity, candle quality, persistence, collector tick evidence | `test_kite_ticks_and_quality`, `test_kite_candle_builder`, `test_session_integrity`, `test_candle_quality_validation`, `test_kite_persistence`, `test_collector_supervision_tick_evidence` (in the full regression) | COMPLETE |
| Historical-versus-live separation and dataset provenance | `test_historical_evidence_engine`, `test_m3_2_genuine_research`; approved dataset hash checked (§7) | COMPLETE |
| Options PAPER pipeline: analysis, candidate evaluation, deterministic sizing, PAPER ledger, daily report | `test_options_pipeline`, `test_options_paper`, `test_r1_2_pipeline_execution_gateway` | COMPLETE |

## 3. New implementation

### 3.1 Reconciliation service (M4.4, Phase 1.1) — COMPLETE

- `src/execution/oms/reconciliation_store.py`: append-only, hash-chained store of reconciliation
  runs and discrepancies. Update and delete are blocked by triggers. Each run is written in one
  transaction.
- `src/execution/oms/reconciliation.py`: compares the OMS book with a broker read snapshot.
  - Orders are matched by tag (falling back to broker order id), trades by trade id, and positions
    by net quantity derived from fills.
  - Integrity checks cover the emergency-stop anchor, the OMS event chain, the audit chain and the
    reconciliation chain.
  - 21 discrepancy codes, each with BLOCK, ALERT or INFO severity.
  - Auto-resolution goes only through `OMS.sync_order`. Reconciliation never writes to the broker;
    a source scan in the tests enforces this.
  - An incomplete, timed-out or failed broker read is never treated as "flat".
- `src/execution/oms/reconciliation_runner.py`: runs reconciliation at startup (after stranded-order
  recovery), after an uncertain outcome, after resume, periodically (30 s active, 300 s idle, 5 s
  while any order is unresolved), at end of day (15:30 IST), and before admission when the last
  status is not fresh and clean.
- `src/execution/execution_safety.py`: reconciliation is a **mandatory** gate dependency.
  - Entries need a CLEAN status no older than 60 s.
  - Exits are refused only on emergency-stop integrity failure, and are capped at
    min(OMS, broker) quantity on a mismatched symbol.
  - Cancels are always allowed.
- `src/execution/oms/mock_broker.py`: a read port for the deterministic mock broker, with
  injectable faults (hang, error, incomplete read, external orders and positions, duplicate trades).

### 3.2 L3 scenario harness (M4.5, Phase 2) — COMPLETE

`tests/test_m4_5_oms_scenarios.py` drives the full stack: OMS, safety gate, reconciliation,
emergency stop and audit trail against the mock broker. It has three parts:

1. The 13 scenarios requested in the brief, as named test classes `S01`–`S13`.
2. The crash matrix P1–P5. Each point simulates process death, then recovery in a new process from
   persisted state only:
   - P1: after the AUTHORISED insert;
   - P2: after the SUBMITTED write-ahead;
   - P3: inside the broker call;
   - P4: after the broker acknowledgement, before the state update;
   - P5: in the middle of a sync, before the trade insert.
3. A seeded random soak. Invariants are checked after every step:
   - I1: positions equal the signed sum of fills;
   - I2: terminal states never change;
   - I3: no order is ever resubmitted;
   - no order is ever overfilled.
   At the end of each seed the run is drained, and the test requires the OMS and broker books to
   be equal and every hash chain to verify.

**Defect found and fixed by the soak:** an order rejected by the exchange but not yet synced could
be cancelled. The cancel moved it to PENDING_CANCEL, the broker refused because the order was
already terminal, and the follow-up sync attempted PENDING_CANCEL → REJECTED. The transition table
did not allow that, so `cancel()` raised and the order was stuck.
- Fix: `src/execution/oms/states.py` allows PENDING_CANCEL → REJECTED. This is a broker-truth
  outcome, and PENDING_MODIFY already allowed it.
- A deterministic regression test was added:
  `S07CancellationFailures.test_cancel_racing_unsynced_exchange_rejection_ends_rejected`.

### 3.3 Desktop full-suite race (Phase 2) — COMPLETE

- **Root cause:** `test_auth_market_data_and_collector_are_independent` injects feed and collector
  context into the window, then pumps the Qt event loop while the authentication helper runs. Two
  engine-snapshot writers run during that pump: the window's periodic refresh timer and boundary
  snapshot callbacks. Either one replaces the injected context with the window's own isolated
  snapshot. When the test runs alone, authentication finishes inside the 5 s refresh interval. In
  the loaded full suite it does not, so the test failed.
- **Product behaviour is correct:** the engine snapshot is meant to be the source of truth.
- **Fix (test only):** `freeze_engine_context()` stops the refresh timer, unsubscribes from
  snapshots and waits for any in-flight refresh, so the test is the only context writer. No sleeps
  were added and no assertion was weakened.
- **Proof:** with the refresh timer forced to 10 ms, the old sequence failed 3 of 3 runs and the
  fixed sequence passed 3 of 3. The module passes 9 of 9.

### 3.4 Local engine endpoint hardening (Phase 1.3) — COMPLETE

The finding was rated HIGH by the security inventory.
- **Problem:** the engine's local HTTP server (`127.0.0.1:8765`) had no Host, Origin or bind
  checks. Any web page open on the laptop could send forged POSTs to rewrite and confirm the risk
  configuration, start or stop PAPER, or shut the engine down. The audit would record `OWNER` as
  the actor.
- **Fix** in `src/desk_ops/live_paper_app_server.py`:
  - non-loopback binds are refused at construction;
  - requests whose `Host` is not `127.0.0.1`, `localhost` or `[::1]` on the bound port get 403,
    which blocks DNS rebinding;
  - POSTs with a foreign or `null` `Origin`, or with `Sec-Fetch-Site: cross-site`, get 403, which
    blocks browser-forged requests;
  - the dashboard's `esc()` now HTML-escapes text inserted with `innerHTML`.
- **Compatibility:** legitimate local clients are unaffected. The running engine was launched with
  `--bind 127.0.0.1`, so the change is compatible with its next restart. It takes effect only after
  an owner-approved restart.

### 3.5 Operational database backup and restore (Phases 1.4 and 3) — COMPLETE

- `src/operations/db_backup.py` makes an online SQLite backup of every operational store (audit,
  emergency stop, OMS, rate control, reconciliation, decisions) plus the emergency-stop anchor file.
  - Each copy passes a SQLite integrity check, and the set carries a SHA-256 manifest.
  - Restore verifies the set first and **refuses to overwrite any existing database**.
- Tests on disposable directories (`BackupRestoreRecovery`):
  - a current backup restores to an identical, clean, consistent state;
  - a **stale** backup is detected by startup reconciliation (`UNKNOWN_QORVEX_TAGGED_ORDER`) and
    blocks entries;
  - a tampered or incomplete set is refused;
  - restore onto existing data is refused;
  - a corrupt source is never backed up.

### 3.6 PAPER acceptance test (Phase 5) — COMPLETE

`tests/test_qc_paper_acceptance.py` uses labelled synthetic fixtures only.
- **Desk PAPER pipeline day:**
  - flat and bearish set-ups are not admitted;
  - the bullish set-up goes through analysis, candidate evaluation and deterministic risk sizing
    (worst-case loss ≤ per-trade risk) to PAPER admission;
  - an identical replay gives DUPLICATE;
  - an out-of-order mark is ignored, and a stop mark exits;
  - net P&L equals the gross-minus-costs formula;
  - the daily report is journal-consistent;
  - after a restart the same report is rebuilt and the trace is not re-admitted;
  - a second run in a separate directory gives identical results (determinism).
- **Execution-stack day:**
  - startup reconciliation is CLEAN;
  - an entry is approved by the pinned profile, with the audit record carrying the profile
    fingerprint;
  - the order fills in two partials, and reconciliation is CLEAN;
  - with the emergency stop active, entries are refused and the exit is allowed;
  - the stop survives a restart, and recovery needs a human;
  - end-of-day reconciliation is CLEAN;
  - realised P&L is 142.50 from fills;
  - the audit, OMS and reconciliation chains verify;
  - a verified backup is taken;
  - exactly two broker submits occur.
- **Safety flags:** all three remain False.

## 4. Files modified

New in this programme:

- `src/execution/oms/reconciliation.py`
- `src/execution/oms/reconciliation_runner.py`
- `src/execution/oms/reconciliation_store.py`
- `src/operations/db_backup.py`
- `tests/oms_fixtures.py`
- `tests/test_m4_4_reconciliation.py`
- `tests/test_m4_5_oms_scenarios.py`
- `tests/test_qc_paper_acceptance.py`
- `tests/test_qc_security_hardening.py`
- `docs/PROJECT_COMPLETION/QORVEX_FINAL_COMPLETION_REPORT.md`

Modified:

- `src/execution/execution_safety.py` (mandatory reconciliation dependency)
- `src/execution/oms/mock_broker.py` (read port, `net_positions`)
- `src/execution/oms/states.py` (PENDING_CANCEL → REJECTED)
- `src/desk_ops/live_paper_app_server.py` (bind, Host and Origin guard; `esc()`)
- `tests/test_m4_3_risk_safety.py` (`CleanReconciliation` stub for the new dependency)
- `tests/test_m4_0_desktop_integration.py` (race fix)

The first five modified files were already uncommitted M4 work, so their Git status entry is
unchanged. None of the 98 modules in the collector's import closure was modified.

## 5. Focused tests

| Suite | Result |
|---|---|
| `test_m4_4_reconciliation` | 38 tests, OK |
| `test_m4_2_oms` + `test_m4_3_risk_safety` (after the gate change) | 82 tests, OK |
| `test_m4_5_oms_scenarios` (13 scenarios, P1–P5, race regression, 5 backup/restore, soak) | 26 tests, OK |
| L3 soak, default size (20 seeds × 50 steps) | OK; included in every module run |
| L3 soak, 40 seeds × 60 steps | OK (178 s) |
| L3 soak, extended (200 seeds × 100 steps = 20,000 random steps) | OK (1,191 s), zero invariant violations |
| `test_m4_0_desktop_integration` | 9 tests, OK; forced-race probe: unfixed 0/3, fixed 3/3 |
| `test_qc_paper_acceptance` | 3 tests, OK |
| `test_qc_security_hardening` + `test_m16_3_live_paper_app` | 19 tests, OK |

**Soak scale versus plan:** the M4.5 plan asked for 500 seeds × 200 steps in under 120 s. With the
real SQLite stack each step costs about 60–75 ms, so that target is not achievable in that time. The
regression default is 20 × 50, configurable with `QORVEX_L3_SEEDS` and `QORVEX_L3_STEPS`. The
extended 200 × 100 run above is the evidence of scale.

## 6. Regression comparison

One consolidated full run through `scripts/run_isolated_tests.py` (184 modules, DSN withheld,
protected-path guard on), compared with the M4 close using the normalised diff script.

| Run | Tests | Failures | Errors | Skipped |
|---|---|---|---|---|
| M4 close (baseline) | 2,962 | 30 | 45 | 123 |
| This programme | 3,033 | 30 | 45 | 123 |

- **+71 tests:** the new suites (38 reconciliation + 26 scenarios + 3 acceptance + 4 hardening).
- **Resolved:** `test_m4_0_desktop_integration…test_auth_market_data_and_collector_are_independent`
  (the race fix, §3.3).
- **New, classified environment-dependent:**
  `test_ui_performance_optimisation…test_large_file_tail_read_incomplete_leading_chunk_and_truncation_rotation`.
  - It asserts a wall-clock read time below 50 ms and measured 54.1 ms under full-suite load.
  - It passed in three isolated re-runs.
  - The code under test (`src/operations/log_tail.py`) was not changed by this programme.
- **Also observed while re-running that module:** `test_http_endpoint_cache_hit_under_10ms` failed
  intermittently (it passed in the full run). It times a full loopback HTTP round trip against
  10 ms. A probe ran it 20 times each way:
  - with the new Host/Origin guard: 5 of 20 failed;
  - with the guard patched out: 9 of 20 failed;
  - with the guard again: 4 of 20 failed.
  - Classification: environment-dependent and pre-existing; not caused by the guard.
- **Every other failure** is identical to the baseline. They are pre-existing failures that depend
  on operator state, PostgreSQL or `.kite/`, and the isolation guard blocks them by design.
- The guard recorded 31 protected-path access attempts, all blocked: PostgreSQL connections,
  `data/paper_session.sqlite` and a `.kite/options_smoke` directory. They come from modules that
  reference operator state. None of the new test modules appears among them. Their count was not
  compared with the baseline run.

## 7. Operational evidence

- **Approved dataset provenance:** `research/candidate_datasets/NIFTY 50_5minute.csv`, 11,217,782
  bytes. Its SHA-256 is `48c3a7b0044fa1158696d7efdc7b6762d4ffb1f562244226fa71819facc67362`, which
  matches the hash recorded in `docs/research/M3_2_INGESTION_AND_REPRODUCIBILITY.md`. The file was
  hashed by a one-off read-only check outside the test suite; tests are blocked from `research/`.
- **Market data:** the market was closed during this programme (evening IST). No live data was
  used or fabricated. Market-data behaviour is covered by the existing synthetic suites listed in
  §2. No options chain, Greeks, IV, PCR, option prices or executable option signals were added.
  The option-chain rows in the acceptance test are the existing labelled `SYNTHETIC_TEST` fixtures.
- **Processes:** engine PIDs 29916/24140 and supervisor PIDs 28120/30912 were unchanged throughout;
  nothing was restarted.
- **Endpoints and configuration:** all servers default to loopback and take `--bind`/`--port`.
  Machine-specific settings live in `config/operator/` (`launch_paths.json`). No user-home paths
  are hard-coded in `src/`.

## 8. Outstanding defects

None is critical. All are documented and none blocks PAPER acceptance.

| # | Item | Severity | Classification |
|---|---|---|---|
| D1 | The engine HTTP endpoint has no per-launch auth token. The Origin and Host guard closes the browser and DNS-rebinding route, but any local process can still call it. | MEDIUM | DEFERRED (protocol change for the engine, UI and remote boundary) |
| D2 | `.kite/session.json` has no current-user-only Windows ACL (`chmod 0o600` is a no-op on Windows). | MEDIUM | OWNER ACTION REQUIRED (`.kite/` is off-limits to engineering here; the storage module is in the collector closure) |
| D3 | `src/database/connection.py` calls `load_dotenv` at import time, which copies every `.env` value into the importing process. | MEDIUM | DEFERRED (shared module; needs a scope review) |
| D4 | `.gitignore` misses `*.sqlite-wal`/`*.sqlite-shm` (16 such files are tracked), `research/**/*.csv` (the licensed dataset is untracked but not ignored) and `data/**`. | MEDIUM | OWNER ACTION REQUIRED (`git rm --cached` is a Git index operation reserved for the owner) |
| D5 | Two stray root files that look like shell-redirect output from a Kite login command (one is tracked). Contents unreviewed. | LOW–MEDIUM | OWNER ACTION REQUIRED (manual review) |
| D6 | 156 test modules rely on the isolated runner and do not call `isolation.install()` themselves. The guard does not cover `os.open`/`mkstemp`, which is how a full run leaves stray `.kite/.kite_instruments_*.tmp` files. | LOW | DEFERRED |
| D7 | Reconciliation does not yet compare margin or clock skew (`MARGIN_SNAPSHOT_DRIFT`). | LOW | DEFERRED |
| D8 | UI reconciliation pill and operator resolution commands (M4.4 R8). | LOW | DEFERRED (needs a UI restart) |
| D9 | The desk options pipeline admits PAPER directly (or through the legacy `ExecutionGateway`). It does not go through the new OMS stack. | — | OWNER ACTION REQUIRED (design decision before any live path; see §12) |
| D10 | Legacy `algo_id.py` 8-character tag rule versus the OMS 20-character tag. | LOW | DEFERRED (legacy path, not used by the OMS) |
| D11 | Lower-severity security findings:<br>- the Kite login callback has no `state` check and also accepts `/`;<br>- the command-line login doesn't check the expected account;<br>- there is no global log-redaction filter;<br>- engine error responses echo exception text;<br>- the auth helper inherits the UI's environment;<br>- the desktop UI process reads `NIFTY_OPS_DSN` when it is set. | LOW | DEFERRED (several are in or next to the collector closure, which needs a scope review) |

## 9. External blockers (Phase 6 categorisation of the compliance register)

**A — engineering, done now:**
- C5 algo tagging;
- C6 order-frequency control;
- C7 market protection (SL-M refused on options);
- C8 risk controls (synthetic providers);
- C9 audit chain and backup (now including operational stores);
- C10 emergency stop, with persistence and human recovery;
- reconciliation (new).

**B — external approvals:**
- C12: Zerodha's **written** answer on Kite Connect terms §2(e) versus fully automated orders.
  The staff forum replies conflict with the published terms; silence is not permission.
- C3 / C11: static-IP registration and the hosting decision.
- C7: SL-M confirmation for options.
- C13 (new): market-data storage and replay rights. The published terms forbid redistribution of
  live market data. Whether storing ticks and candles and replaying them internally is permitted
  has not been confirmed in writing. Historical CSVs stay under the existing licensing block.

**C — owner actions and declarations:**
- C1 eligibility judgement;
- C2 undertakings (not signed by engineering);
- C4 the manual daily login procedure;
- C9 the off-host backup target for 5-year retention;
- C10 the written manual emergency-stop fallback;
- D2, D4, D5 above.

**D — not yet verifiable:**
- broker-side risk controls and emergency bulk cancel against the real broker;
- egress-IP preflight against the registered static IP;
- behaviour of real margin, quote and P&L providers;
- order-frequency compliance in live operation.
- None of these can be verified without live access, which stays disabled.

An order-frequency threshold (for example, below 10 orders per second) is **not** treated as
permission for unattended execution.

## 10. Intentionally disabled features

| Feature | State |
|---|---|
| Real order placement, modification and cancellation | Disabled: `REAL_EXECUTION_AVAILABLE=False`, `order_mutation_enabled()=False` |
| Live broker authentication | Disabled: `LIVE_BROKER_AUTH_ENABLED=False` |
| Non-mock broker in the OMS | Refused unless all gates are open and the safety gate is present |
| Production PAPER session | Not started (needs owner approval and an engine restart) |
| Engine endpoint hardening | Implemented, active only after an owner-approved engine restart |
| Options chain, Greeks, IV, PCR, executable option signals | Deferred (NFO is out of scope) |
| Broker bulk cancel on emergency stop | Deferred, behind the gates |

## 11. Final safety flags

Verified after the full regression:

| Check | Value |
|---|---|
| `REAL_EXECUTION_AVAILABLE` | False |
| `order_mutation_enabled()` | False |
| `LIVE_BROKER_AUTH_ENABLED` | False |
| Owner risk-profile hash | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| Engine PIDs | 29916, 24140 (started 21 Dec 10:21:38; not restarted) |
| Supervisor PIDs | 28120, 30912 (started 21 Dec 10:36:02; not restarted) |
| Collector import closure | 98 modules, none modified |
| `.kite/` | Not opened. Only the stray `.kite_instruments_*.tmp` files were counted: 8 before and 8 after |
| Git | Branch `main`, HEAD `31d672f`. 50 entries before, 62 after: 12 additions, all listed in §4, and none removed. Nothing staged, committed, stashed, reset or discarded. The owner's `config/operator/ui_preferences.json` change is intact. |
| Live broker orders or authentication | None |
| Production PAPER session, migrations, restarts | None |
| Secrets or DSNs in this report or the tests | None |

## 12. PAPER acceptance verdict

**PAPER acceptance: PASSED on synthetic, labelled data. Classification: COMPLETE BUT NOT ACTIVATED.**

Each essential criterion passes with reproducible evidence:

| Criterion | Evidence |
|---|---|
| Ingestion, analysis, candidate evaluation, deterministic risk approval | Desk PAPER pipeline day (§3.6) |
| Order lifecycle: submit, reject, partial and full fill, modify, cancel, exit | S01–S07, execution-stack day |
| Accounting and daily reporting | Net P&L formula check, journal-consistent daily report, OMS P&L from fills |
| Reconciliation | 38 focused tests; CLEAN, BLOCKED and FAILED paths; gate integration |
| Emergency stop | S11, acceptance drill, M4.3 integrity tests |
| Audit | Hash chains verified after every scenario and after the soak |
| Recovery | Crash points P1–P5, restart tests, stale and current backup restore |
| Robustness | 20,000-step seeded soak with zero invariant violations |
| Safety | All three gates False; risk profile unchanged |

**What this verdict does not cover:**

1. **Production PAPER activation (OWNER ACTION REQUIRED).** Starting a production PAPER session
   needs explicit owner approval. The engine must also be restarted to load the endpoint hardening
   and the reconciliation-aware gate. Neither was done.
2. **OMS as the production order path (OWNER ACTION REQUIRED, D9).** Today the desk pipeline admits
   PAPER directly. Routing pipeline admissions through the new OMS, safety gate and reconciliation
   stack is a design decision for the owner before any live path is considered.
3. **Live operation (BLOCKED EXTERNALLY).** This stays blocked by C12 (Zerodha's written position
   on automated orders), C1/C2 (eligibility and undertakings) and C3/C11 (static IP and hosting).
   Engineering has not signed or assumed any of these.
4. **Live market-data validation (DEFERRED).** This needs a market-hours session with the owner's
   approval. All market-data validation here used labelled fixtures, because the market was closed.

**Recommended next step (not a new milestone):**
- The owner approves an engine restart, so the hardening and the gate take effect.
- Then a supervised PAPER session during market hours, using the M4.5 L5 checklist (A13–A17).
- In parallel, the owner actions D2, D4 and D5 and the external confirmations in §9.
