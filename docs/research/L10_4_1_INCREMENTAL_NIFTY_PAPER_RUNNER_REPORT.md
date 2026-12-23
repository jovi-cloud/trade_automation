# L10.4.1 Incremental NIFTY Index-Point Paper Runner: Report

**Status:** implementation accepted provisionally. Final acceptance pending review of the observation-identity correction (this section).
**Scope:** NIFTY 50 index points only. Shadow simulation only. No broker orders, no live market data, no rupee P&L.
**Not applied to production:** migration 009. Migrations 006, 007 and 008 are unchanged.
**Not committed or pushed.**

---

## 1. Correction: observation identity and content integrity

### Defect (before this correction)

Duplicate detection used only the observation timestamp. A different candle with the same timestamp was silently treated as an ordinary duplicate, so a changed close, high, low or volume could be ignored.

### Behaviour now

| Case | Result | State change |
|---|---|---|
| Same timestamp, identical canonical content (in-process or after restart) | `DUPLICATE`, idempotent | None |
| Same timestamp, different content | `ObservationConflictError` with the changed field names and both payloads | None (rejected before any write) |
| Older timestamp | `OutOfOrderObservationError` (unchanged) | None |
| Newer timestamp | Processed normally | Normal |
| Conflict, then a genuine newer observation | The newer observation processes normally, matching the simulator | Normal |

### Observation identity

- **Canonical fields** (every `MarketBar` field): symbol, exchange, timeframe, timestamp (UTC, microseconds), open, high, low, close, volume, volume_status, source, is_complete. Each one can influence a simulation decision, through prices, the timestamp, or data-quality rules.
- **Canonical form:** JSON with sorted keys, no whitespace, ASCII. Decimals are normalised to plain notation, so `100`, `100.00` and `1E+2` produce one fingerprint.
- **Digest:** SHA-256. Not Python's `hash()`, which is randomised per process.
- **Golden value:** the test `test_fingerprint_is_stable_and_pinned` pins the digest of a reference bar (`83a09528…dcafa`). A change to the canonical form therefore fails a test.

### Persistence (migration 009)

Migration 009 is additive. It adds two nullable columns to `paper_runner_state`:

- `last_observation_fingerprint CHAR(64)`: the SHA-256 of the last processed observation.
- `last_observation_payload JSONB`: its canonical fields, kept for conflict diagnostics.

Constraints:
- `chk_paper_runner_state_identity`: a processed timestamp and its fingerprint and payload must be present together, or absent together.
- `chk_paper_runner_state_fingerprint_hex`: the fingerprint must be 64 lowercase hex characters.

Precheck: refuses to apply if any session already has a processed observation, because such an observation has no stored identity and cannot be verified. Rollback is also guarded: it is refused while any session has a processed observation.

Migration 007's `paper_runner_state` has no triggers, so the additive change does not affect any trigger or lifecycle rule.

### Diagnostics for monitoring

`ObservationConflictError` carries: `session_date`, `timestamp`, `stored_fingerprint`, `incoming_fingerprint`, `stored_payload`, `incoming_payload`, and `changed_fields`. Nothing is written to the database on conflict. Monitoring can read these fields from the exception.

---

## 2. Files changed in this correction

| File | Change |
|---|---|
| `src/paper_trading/observation.py` | **New.** Canonical fields, fingerprint, changed-field diff. |
| `src/paper_trading/errors.py` | `ObservationConflictError` added. |
| `src/paper_trading/incremental.py` | `SessionState` carries `last_bar_fingerprint` and `last_bar_payload`. Duplicate check compares fingerprints. Conflict raised. `finalize_session` also checks the last bar's identity. |
| `src/paper_trading/runner.py` | Locks and loads the stored identity; writes the new identity on every timestamp advance. |
| `migrations/009_paper_runner_observation_identity.sql` | **New.** Additive. Draft, not applied to production. |
| `migrations/009_paper_runner_observation_identity_rollback.sql` | **New.** Guarded rollback. Not applied to production. |
| `tests/test_paper_incremental.py` | 15 new pure identity tests. |
| `tests/test_paper_runner_integration.py` | 7 new database identity tests. |
| `scripts/paper_007/verify_009.py` | **New.** Disposable-database verification of 009 and its rollback. |
| `docs/research/evidence/…` | Run outputs (see section 4). |

Unchanged: `engine.py`, migrations 006, 007, 008, frozen L4–L7, and accepted L10.2/L10.3 (no diff in `src/operational_risk` or `src/monitoring`).

---

## 3. Migration 009: verification in the disposable database

Run: `scripts/paper_007/verify_009.py` → `docs/research/evidence/L10_4_1_migration_009_disposable_run.txt`

**15 of 15 passed.** Covered: precondition, apply, re-apply refusal, exactly two columns added, no other object changed, the identity constraint, the hex constraint, rollback refused while a processed observation exists, refused rollback changes nothing, clean rollback, the catalog restored exactly to its pre-009 state, second rollback refused, re-apply, and the catalog equal to the first post-009 catalog.

---

## 4. Test results

| Suite | Command | Result | Evidence |
|---|---|---|---|
| Pure simulator and identity | `tests.test_paper_incremental` | **32 of 32 OK** | in the regression run |
| Database integration (disposable `paper_test`, migrations 008 + 009) | `tests.test_paper_runner_integration` | **19 of 19 OK** | `L10_4_1_identity_integration_run.txt` |
| Migration 009 | `scripts/paper_007/verify_009.py` | **15 of 15 PASS** | `L10_4_1_migration_009_disposable_run.txt` |
| Mutation checks | see section 5 | **2 of 2 caught** | `L10_4_1_identity_mutation_run.txt` |
| Full repository regression | `unittest discover -s tests` | **645 tests OK, 19 skipped** | `L10_4_1_identity_full_regression_run.txt` |

The 19 skips are the database integration tests, which run only when `PAPER_RUNNER_TEST_DSN` points at the disposable database. They were run separately and passed (above).

### Identity tests

**Pure (`tests/test_paper_incremental.py`):**
- `test_fingerprint_is_stable_and_pinned`
- `test_equal_decimal_values_with_different_notation_have_one_fingerprint`
- `test_payload_covers_every_market_bar_field`
- `test_identical_replay_in_the_same_process_is_an_idempotent_duplicate`
- `test_same_timestamp_changed_close_is_a_conflict`
- `test_same_timestamp_changed_high_is_a_conflict`
- `test_same_timestamp_changed_low_is_a_conflict`
- `test_same_timestamp_changed_open_is_a_conflict`
- `test_same_timestamp_changed_volume_is_a_conflict`
- `test_same_timestamp_changed_source_is_a_conflict`
- `test_conflict_carries_both_payloads_for_monitoring`
- `test_new_observations_still_process_after_a_rejected_conflict`
- `test_older_timestamp_is_still_refused`
- `test_finalise_with_a_changed_last_bar_is_a_conflict`
- `test_unverifiable_identity_is_refused_not_guessed`

**Database (`tests/test_paper_runner_integration.py`):**
- `test_identical_replay_in_the_same_process_changes_nothing`
- `test_identical_replay_after_restart_is_an_idempotent_duplicate`
- `test_changed_close_conflicts_and_leaves_state_unchanged`
- `test_changed_high_conflicts_and_leaves_state_unchanged`
- `test_changed_low_conflicts_and_leaves_state_unchanged`
- `test_changed_close_after_restart_conflicts_against_the_stored_fingerprint`
- `test_changed_volume_conflicts_when_volume_is_available`

Each database conflict test checks the full snapshot (decisions, positions, events, trades, runner timestamp, fingerprint and payload) before and after the rejected observation, then processes the genuine remaining bars and confirms the trades still match the simulator.

The earlier database tests (restart, interruption, replay, two sessions, and others) also pass against the 009 state: 19 of 19 in total.

---

## 5. Mutation checks

Run: `docs/research/evidence/L10_4_1_identity_mutation_run.txt`. Each mutation was applied to a fresh disposable database and then reverted; the source was verified restored afterwards.

| Mutation | Pure suite | Database suite | Result |
|---|---|---|---|
| **M1:** duplicate check ignores the fingerprint (the original timestamp-only defect) | 9 failures | 19 failures | **Caught** |
| **M2:** runner does not load the stored fingerprint | passes | 19 failures | **Caught, but not isolated** (see below) |

**Caveat on M2:** it fails every database test, not only the restart path. The runner then writes a timestamp with no fingerprint, which migration 009's constraint rejects. So M2 shows that the identity is used, but does not isolate the restart comparison. The restart behaviour is covered by `test_identical_replay_after_restart_is_an_idempotent_duplicate` and `test_changed_close_after_restart_conflicts_against_the_stored_fingerprint`, which pass against the correct code.

---

## 6. Regression and audit

- **Full regression:** 645 tests OK, 19 skipped.
- **Frozen L4–L7:** no diff against `17e3802`.
- **Accepted L10.2/L10.3** (`src/operational_risk`, `src/monitoring`): no diff.
- **Migrations 006 and 008:** unchanged. Hashes: 006 `78f792bf055a9795`, 008 `6a5debb1d1e078bf`.
- **Migration 007:** unchanged in this correction (file last written 12:55, before this stage). **Open item:** its current SHA-256 prefix is `0753385a9b952de2`, but my earlier notes record `9608c71b8f2d35c1713d3055c8452f01514a39dfc9948cabc178ff546156f5ed`. I cannot resolve which is the applied text from here. Please confirm against the production apply record.
- **Production (`trading_desk`):** read-only check: migration 009 is **not** present. No runner rows were written by this correction. Earlier production paper tables remain empty.
- **Rollback 008 and 009 not executed on production.**

---

## 6a. Procedure note: disposable-database pipeline

The integration tests need migrations 008 and 009 applied in the disposable database. Rebuild order:
1. `scripts/paper_007/catalog_check.py` (rebuilds 006 and 007 and runs its own checks)
2. apply `migrations/008_paper_fix_forward_event_integrity.sql`
3. apply `migrations/009_paper_runner_observation_identity.sql`
4. run the integration suite with `PAPER_RUNNER_TEST_DSN` set

Each run needs a fresh database. A test that leaves a position open causes later tests to fail with a clear precheck message (see `setUp`).

---

## 7. Limitations

1. **Identity is per timestamp.** Only the last processed observation's fingerprint is stored, because an older timestamp is refused anyway. The identity therefore protects exactly the case that matters: a repeat of the most recent candle.
2. **Legacy rows are refused by design.** Any session with a processed observation but no stored identity cannot be verified. Migration 009's precheck refuses to apply in that case, and no such rows exist in production.
3. **Conflicts are refused, not reconciled.** Resolving a conflict (which candle is right) is a monitoring decision for the next stage. The runner only refuses and reports.
4. **Diagnostics live in the exception and the caller's logs.** Nothing is written to the database on conflict, by design, so there is no persisted conflict record yet.
5. **Feed health is not integrated.** Decisions still carry `feed_state = NOT_INTEGRATED`.
6. **One open position blocks every session** (global rule, unchanged).
7. **The simulator-equivalence results use synthetic data.** No real NIFTY history has been run through this stage, and this is not strategy validation.
8. **Migration 009 is not applied to production** and needs separate approval.
9. **Migration 007 hash discrepancy** (section 6) needs confirmation.
10. **M2 mutation is not isolated** (section 5).

---

## 8. Next step (not started)

Awaiting review of this correction. No further stage has been started, and the runner has not been run against live market data.

---

## 9. Audit: migration 007 SHA-256 discrepancy and production compatibility

**Question:** does the discrepancy between the recorded `9608c71b…` and the current file hash `0753385a…` affect production compatibility?

**Finding: no.** The two values hash the same file content under two different encodings. The earlier value was correct for the SQL that was executed.

| Item | Value | Source |
|---|---|---|
| Current file, raw bytes SHA-256 | `0753385a9b952de2d44610dfeb6090eda28b2fa1042d7bd2557cc82d078485f7` | `sha256sum` |
| File line endings | CRLF throughout (458 CRLF, 0 bare LF) | byte count |
| Text read in Python (universal newlines), UTF-8 encoded SHA-256 | `9608c71b8f2d35c1713d3055c8452f01514a39dfc9948cabc178ff546156f5ed` | reproduced |
| Production apply script | `open(path, encoding="utf-8").read()`, then hashes `sql.encode()` | transcript, apply step |
| Production apply output | `migration 007 sha256: 9608c71b…`, then `EXECUTED WITHOUT ERROR` | transcript, 07:34:34 UTC |
| File last write (mtime) | 12:55:35 IST (07:25:35 UTC), before the apply | filesystem |

So the earlier hash was computed over the LF-normalised text, which is what `psql` executed. The byte-level hash differs only because of line endings. The file has not been modified since before the apply.

**Limitation:** the original SQL was not archived, and the apply log recorded only the normalised-text hash. Byte-identity with the executed text cannot be shown directly; it is established by the matching normalised hash and the mtime ordering.

### Live production definitions versus the file-built schema

Read-only comparison (`scripts/paper_007/audit_definitions_compare.py`, evidence `L10_4_1_audit_007_production_definition_compare.txt`), against a disposable database built from the current migration 007 and 008 files.

| Category | Production | File-built | Result |
|---|---|---|---|
| Columns (paper_* and 006) | 92 | 92 | Identical |
| Constraints | 133 | 133 | Identical |
| Indexes | 21 | 21 | Identical |
| Triggers | 12 | 12 | Identical |
| Views | 1 | 1 | Identical |
| Functions (5) | 5 | 5 | Identical after CRLF→LF normalisation (evidence `L10_4_1_audit_007_normalised_function_check.txt`) |

The only raw difference was the line endings in the three 007 function bodies. Migration 008's functions (`paper_record_transition`, `paper_event_transition_check`) match exactly even before normalisation. Production therefore has the expected 007 and 008 definitions, and migration 008 is consistent with the production 007 definitions.

Owners and privileges were excluded from the comparison; earlier verification recorded all paper objects owned by `trading_app`.

### Production state (read-only, 2026-12-10)

- Connected as `trading_app` on `trading_desk`, read-only session.
- Row counts: `paper_signals` 0, `paper_positions` 0, `paper_trade_events` 0, `paper_signal_decisions` 0, `paper_runner_state` 0, `paper_feed_incidents` 0, `paper_daily_reports` 0, `paper_shadow_trades` 0.
- Migration 009 preconditions: `last_observation_fingerprint` absent (not yet applied); no runner row has a processed observation (precheck satisfied); 007 objects present (8 paper tables, 5 functions, 12 non-internal triggers); 008 function present.

**Conclusion:** production paper tables are empty and migration 009's preconditions are satisfied. Migration 009 has not been applied and is waiting for explicit approval.

## 10. Focused mutation: restart recovery without stored fingerprint

**Mutation:** in `src/paper_trading/runner.py`, the observation path calls `_load_state(cur, session, last, None, None)` instead of loading the stored fingerprint and payload. Only this one line changed.

**Targeted test:** `test_changed_close_after_restart_conflicts_against_the_stored_fingerprint` (field `close`, after restart).

| Phase | Result | Exit |
|---|---|---|
| Baseline (correct code) | `OK` (1 test) | 0 |
| Mutation (stored fingerprint not loaded) | `FAIL`: `AssertionError: Tuples differ: ('<identity unavailable>',) != ('close',)` | 1 |
| Restored code | `OK` (1 test) | 0 |

The failure is the intended one: the runner, having no stored fingerprint, reports the identity as unavailable instead of the changed `close` field. It is a direct failure of the restart-recovery identity check, not a cascade from another test.

`runner.py` was restored byte-identical after each phase, and the original load line is present (count 1, no mutation marker). Each phase rebuilt the disposable database from the migration files first. Evidence: `docs/research/evidence/L10_4_1_focused_restart_identity_mutation_run.txt`.

Note: `runner.py` uses CRLF line endings. An earlier attempt at this mutation matched no lines because of that; it was caught by the anchor check before any edit and changed nothing.

## 11. Migration 009 applied to production trading_desk

**Approval:** explicit owner approval to apply migration 009 to `trading_desk` as `trading_app`, with post-application verification. Rollback not run.

**Application:** `migrations/009_paper_runner_observation_identity.sql` (SHA-256 `8a8a755ab2decc96864ed3999151dd137e951bed9e5bffd33643b37091779345`), executed once as `trading_app` on a writable autocommit session. The file's own `BEGIN`/`COMMIT` governed the transaction. Result: `APPLY: executed without error`. Evidence: `docs/research/evidence/L10_4_1_migration_009_production_apply_run.txt`.

**Verification results**

1. **Transactional execution:** executed without error (single file transaction; no error raised).
2. **New columns:** `last_observation_fingerprint` `character(64)` nullable; `last_observation_payload` `jsonb` nullable.
   - `chk_paper_runner_state_identity`: `(last_processed_bar_time IS NULL) = (fingerprint IS NULL)` and `(fingerprint IS NULL) = (payload IS NULL)`.
   - `chk_paper_runner_state_fingerprint_hex`: `fingerprint IS NULL OR fingerprint ~ '^[0-9a-f]{64}$'`.
3. **Ownership and permissions:** all paper objects owned by `trading_app`; table ACLs identical before and after.
4. **Migrations 006, 007, 008:** indexes, triggers, functions and views identical before and after. Production vs the file-built database (006–009 applied from files), read-only comparison: columns 94/94, constraints 135/135, indexes 21/21, triggers 12/12, view identical. The only raw difference is the known CRLF line-ending difference in the three 007 function bodies (normalised identical, see section 9).
5. **Existing paper tables intact:** all tables present; 007 objects present (8 tables, 5 functions, 12 non-internal triggers).
6. **No unexpected rows:** row counts before and after are all 0 (`paper_signals`, `paper_signal_decisions`, `paper_feed_incidents`, `paper_positions`, `paper_trade_events`, `paper_runner_state`, `paper_daily_reports`, `paper_shadow_trades`).
7. **Fingerprint constraint probes** (writable `trading_app` session, each probe rolled back; counts unchanged after):
   - valid 64-char lowercase hex with payload: **ACCEPTED**
   - uppercase hex: **REJECTED** by `chk_paper_runner_state_fingerprint_hex`
   - 63 characters: **REJECTED** by `chk_paper_runner_state_fingerprint_hex`
   - non-hex character: **REJECTED** by `chk_paper_runner_state_fingerprint_hex`
   - fingerprint without payload: **REJECTED** by `chk_paper_runner_state_identity`

   An earlier probe attempt ran on a read-only connection, so every probe was rejected for that reason. It was invalid and was superseded by the writable run above.
8. **Rollback not executed:** both 009 columns are present (count 2).
9. **Runner source:** `src/paper_trading/runner.py` has no mutation marker and the original fingerprint-load line is present (count 1). Restored byte-identical after the focused mutation (section 10).
10. **Scope:** no runner started, no live market data, no feed-health work, no commit or push. Migrations 006, 007 and 008 not modified.

**Status:** L10.4.1 migration 009 is applied to production and verified. Production paper tables are still empty; no runner state exists.

---

## 12. L10.4.2 feed-health gate (disposable database and pure tests only; no production writes)

### Files

- New: `src/paper_trading/feed_gate.py` (pure contract: `FeedGate`, `FeedGateDecision`, `GatedOutcome`, reason and incident constants).
- Changed: `src/paper_trading/errors.py` (adds `FeedGateBlockedError`).
- Changed: `src/paper_trading/runner.py` (optional `feed_gate` and `clock`; gate checks, incident and position recording, recovery). Rewritten with LF line endings; the earlier version was CRLF.
- New: `src/monitoring/paper_feed_gate.py` (bridge from the existing `OperationalFeedMonitor` to `FeedGate`). It sits in `src/monitoring`, not `src/paper_trading`, so the paper package still imports no integration, risk or monetary module (boundary test passes).
- New tests: `tests/test_paper_feed_gate.py` (15, pure), `tests/test_paper_feed_gate_integration.py` (13, disposable DB).
- New evidence: `docs/research/evidence/L10_4_2_full_regression_run.txt`, `L10_4_2_gate_bypass_mutation_run.txt`.

### Existing components reused (not duplicated)

- `OperationalFeedMonitor` (`src/monitoring/health.py`): feed state, tick freshness, websocket, collector liveness, Kite auth probe, database probe, reconciliation flags, and the market-hours logic.
- `SubsystemHealthSnapshot` and the feed-health constants (`src/integrations/kite/feed_health.py`).
- `NseMarketCalendar` / `TradingSession` (`src/market_data/calendar.py`): verified session, trading day, and session containment.
- `AlertManager` (through the monitor).
- The existing `paper_feed_incidents`, `paper_positions`, `paper_trade_events` and `paper_runner_state` schema from migrations 007–009. No migration was added or changed.
- `RiskMonitoringGate` was **not** used. It is built on the L10.2 guard, which the paper runner must not use.

### Gating behaviour

Checks are in this order (`PaperRunnerFeedGate`); the first failure blocks:

1. Observation later than the assessment time: `OBSERVATION_IN_FUTURE` (incident, DATA_QUALITY).
2. Session unverified: `SESSION_UNVERIFIED` (no incident). Non-trading day (holiday, weekend): `SESSION_NOT_TRADING` (no incident). Observation outside the session: `OUTSIDE_SESSION` (no incident).
3. Database probe false: `DB_UNAVAILABLE` (incident FEED_HEALTH / DATABASE_UNAVAILABLE).
4. Kite auth invalid or reconciliation session expired: `AUTH_INVALID` (incident FEED_HEALTH).
5. Historical reconciliation not caught up: `RECONCILIATION_INCOMPLETE` (incident RECONCILIATION).
6. Market open and not operational: `FEED_STALE` or `FEED_DISCONNECTED` (incident FEED_HEALTH), or `FEED_UNHEALTHY`.
7. Otherwise healthy; decisions record the monitor's feed state.

When blocked, the runner does not process the observation, does not advance `last_processed_bar_time`, does not write decisions, trades or events, and does not close a position. The whole observation is refused rather than only entries. An exit cannot be processed without the feed, so it is not taken from unobserved data.

### Open positions

A blocked observation moves an OPEN position to `RECONCILE_REQUIRED` with a `RECONCILE_REQUIRED` event that names the incident. No exit price is recorded. An unrealised result is never written as a trade.

### Recovery

When the gate is healthy again, the first non-duplicate observation:

- resolves the session's open incidents (`resolved_at` is the recovery time, never before `started_at`);
- moves `RECONCILE_REQUIRED` positions back to `OPEN` with a `RECONCILED` event;
- is then processed normally. Exits in the gap come only from observed bars.

An exact duplicate of the last committed observation is still `DUPLICATE` and changes nothing, even when healthy. An older observation is still refused with `OutOfOrderObservationError`. Replay resumes from the last committed observation.

Without a gate (`feed_gate=None`), the L10.4.1 behaviour is unchanged and decisions record `NOT_INTEGRATED`. Do not use an ungated runner for a paper session.

### Incident persistence

- Kind and type are limited by migration 007 (kind is FEED_HEALTH, RECONCILIATION or DATA_QUALITY). Type is a free-text label.
- One open incident per session, kind and type (existing partial unique index). Repeated blocks reuse it.
- Details are JSONB: reason code, detail text, feed state, observation time.
- Finalise and signal registration are gated too. Registration records the incident, then raises `FeedGateBlockedError`.

### Test results

| Suite | Result |
|---|---|
| Pure feed gate mapping (`test_paper_feed_gate`) | 15 of 15 OK |
| Feed gate integration (`test_paper_feed_gate_integration`, disposable DB) | 13 of 13 OK |
| Full discovery, DSN set, disposable DB rebuilt from migrations 006–009 (`L10_4_2_full_regression_run.txt`) | **673 OK, 0 skipped, exit 0** |
| Gate-bypass mutation (observation path ignores the gate) | caught: stale FAIL, disconnected ERROR, open-position FAIL; `runner.py` restored byte-identical |

Integration tests cover: healthy processing matches the simulator; stale and disconnected feeds block entries and recover to the simulator result; auth failure; reconciliation incomplete; database probe failure (incident persisted); database connection lost mid-run (fails safely, state unchanged, resumes after reconnect); holiday and off-hours (blocked, no incidents); open position survives an outage and exits only from observed bars; repeated checks create one incident and one RECONCILE_REQUIRED event; recovery resumes from the last committed observation with no duplicate decisions or trades; finalise gated; registration refused.

Each test uses its own signal id (`signal_key` is globally unique). `tearDown` finalises any session left with an open position, because only one session may hold an open position at a time.

### Frozen-path audit

- Hashes of `src/operational_risk`, `src/monitoring` (existing files), `src/integrations`, `src/market_data`, `src/risk`, and migrations 006–009 match the baseline recorded before this stage (54 files). The only addition is `src/monitoring/paper_feed_gate.py`.
- No migration was changed. No production write was made in this stage.
- Nothing was committed or pushed.

### Limitations

- **Production wiring is not built.** The collector-summary provider, Kite authentication probe and database probe have no production implementation yet. Without them, no live session can be started safely.
- **A real database outage cannot persist its incident.** The incident is only persisted when the database is reachable again. During the outage, the runner fails with `PaperTradingPersistenceError` and changes nothing. The monitor's `DATABASE_UNAVAILABLE` alert is the only record, and only if its alert sink is configured.
- **Health is judged from the monitor's tick and collector signals.** The gate does not check bar age directly. A feed that delivers stale bars with fresh ticks would not be caught.
- **The monitor emits an alert on every assessment** while a condition persists (its existing behaviour). Incidents do not duplicate, but alert output will repeat.
- **The calendar used in tests is a test calendar**, verified over a fixed range with a single holiday. The production calendar's behaviour is not exercised here.
- **Mutation coverage is one mutation.** It removes the gate from the observation path. The recovery transitions are covered by the integration assertions, not by a separate mutation.
- **`ResourceWarning` (2 per run):** every run that imports `tests/test_operational_monitoring_and_recovery.py` emits two unclosed-socket warnings at import time. The existing incremental suite emits none. The source is that module's import side effect, not the paper or gate code, and I did not change it.

### Status

L10.4.2 is implemented and verified on the disposable database. Production was not touched. Waiting for review. L10.4.3 has not been started.

## 13. L10.4.3 NIFTY paper-trading daily performance report

Scope: read-only deterministic daily report for the NIFTY index-point shadow runner. All figures are NIFTY INDEX POINTS. No rupee conversion, lot size, options premium, brokerage, or monetary return. No order, signal registration, runner advancement, or schema change. No production write or migration.

### 13.1 Files

- Created `src/paper_trading/daily_report.py`: report builder, lifecycle, persistence of FINAL reports only, text and JSON payload.
- Created `src/paper_trading/daily_report_cli.py`: entry point. Read-only unless `--persist-final`. DSN from `PAPER_REPORT_DSN`; refuses to run without it.
- Created `tests/test_paper_daily_report.py` (10 pure tests), `tests/test_paper_daily_report_integration.py` (16 disposable-DB tests), and `tests/test_paper_daily_report_cli.py` (3 disposable-DB CLI tests). The database tests are guarded by `PAPER_RUNNER_TEST_DSN`.
- Created evidence: `docs/research/evidence/L10_4_3_sample_report_deterministic.txt`, `docs/research/evidence/L10_4_3_full_regression_run.txt` (earlier run, 699 OK, before the CLI tests were added; kept unchanged), `docs/research/evidence/L10_4_3_final_full_regression_run.txt` (701 OK, before the FINAL persist test was added), `docs/research/evidence/L10_4_3_signoff_full_regression_run.txt` (sign-off run, 702 OK).
- No migration, schema, frozen, or existing-runner file was modified.

### 13.2 Persistence contract reused

- `paper_runner_state` (run_status, feed_state, reconciliation_state, last_processed_bar_time)
- `paper_signals` and `paper_signal_decisions` (registered vs undecided signals)
- `paper_positions` (OPEN, RECONCILE_REQUIRED, CLOSED, ABANDONED)
- `paper_shadow_trades` (completed trades, via `PostgresPaperTradeRepository.list_session_results`)
- `paper_trade_events` (ENTRY, EXIT, RECONCILE_REQUIRED, RECONCILED, ABANDONED)
- `paper_feed_incidents` (OPEN and RESOLVED incidents)
- `paper_daily_reports` (one row per session, written only for FINAL reports; the source fingerprint is a SHA-256 of the persisted inputs)

### 13.3 Metric definitions (index points, net of paper cost model)

- `completed_trades`: rows in `paper_shadow_trades` for the session.
- wins / losses / breakevens: `net_points` > 0, < 0, = 0.
- `total_net_points`: sum of `net_points`. Gross and costs are reported alongside.
- `average_net_points_per_trade`: total / completed trades. Unavailable with no trades.
- `gross_winning_points` / `gross_losing_points`: sum of positive / negative `net_points`.
- `max_realised_drawdown_points`: trades ordered by (exit_time, signal_id); running net starts at 0; largest fall from running peak. An initial loss counts. Unavailable with no trades.
- Open positions: listed with state and prices; no exit, unrealised, or realised figure.
- `blocked_observation_count`: unavailable. L10.4.2 does not persist blocked observations, so the value is reported as unavailable, never as zero.

### 13.4 Lifecycle

- PROVISIONAL: runner status ACTIVE. Shown, never stored.
- FINAL: runner status COMPLETED, no blockers, no incomplete records. Stored once. Market hours ending alone does not produce FINAL.
- INCOMPLETE: no runner record, open position in a completed session, undecided signal in a completed session, or trade/closed-position/exit-event mismatch.
- BLOCKED: open incident, RECONCILE_REQUIRED or ABANDONED position, or runner HALTED / reconciliation RECONCILE_REQUIRED. Shown, never stored.
- Repeat generation with the same fingerprint writes nothing. A different fingerprint for a stored FINAL report raises `ReportConflictError`; the stored row is never overwritten.

### 13.5 Test results

- Pure tests: `tests.test_paper_daily_report`, 10 OK, 0 skipped.
- Disposable DB integration: `tests.test_paper_daily_report_integration`, 16 OK, 0 skipped.
- CLI verification: `tests.test_paper_daily_report_cli`, 3 OK, 0 skipped. PROVISIONAL and BLOCKED reports are displayed without writing a row. `--persist-final` returns exit 3 for both and writes nothing. For a FINAL session, `--persist-final` exits 0 and stores exactly one row. Repeating it stores no duplicate. A conflicting stored FINAL record is refused with `ReportConflictError` and is left unchanged.
- New tests for L10.4.3: 29 (10 pure + 16 integration + 3 CLI).
- Full regression (sign-off): `unittest discover -s tests -t . -p "test_*.py"` on a freshly rebuilt `paper_test`, output in `docs/research/evidence/L10_4_3_signoff_full_regression_run.txt`: Ran 702, OK, exit 0, 0 skipped. The earlier final run (701 OK) is kept in `L10_4_3_final_full_regression_run.txt`. Two pre-existing `ResourceWarning` lines from the `tests/test_operational_monitoring_and_recovery.py` import remain.
- Idempotency: `test_repeated_generation_is_idempotent_and_conflict_is_refused`. Re-generating an identical FINAL report writes nothing and leaves one row. A conflicting fingerprint raises `ReportConflictError`, and the stored payload is unchanged.
- Drawdown: `summarise_trades` starts running equity and the peak at 0 and takes the largest peak-to-trough fall, over trades in `(exit_time, signal_id)` order. The sample (A −10, B +50, C 0) gives 10 points. Tests: `test_single_losing_trade_counts_initial_loss_as_drawdown`, `test_drawdown_depends_on_exit_order_and_is_defined_by_it`, `test_order_is_by_exit_time_then_signal_id`, and the database `test_multiple_trades_aggregates`.
- Mutation check (earlier run): disabling the open-incident blocker made `test_unresolved_incident_prevents_final_status` fail (`'FINAL' != 'BLOCKED'`). `daily_report.py` was restored byte-identical (SHA-256 verified).

Coverage of the 13 required cases: empty session, single win, single loss, multiple trades, breakeven, deterministic ordering and drawdown, open position without invented exit, feed incident and recovery, unresolved incident blocking FINAL, missing or inconsistent records (missing runner record, undecided signal, trade without closed position), repeated generation, restart and DB reload consistency, and no state change during generation. All 13 map to passing tests.

### 13.6 Sample report (deterministic data, zero cost model)

Session 2025-03-03, signals A (loss -10), B (win +50), C (breakeven 0), generated from the CLI:

```
NSE:NIFTY 50 paper report 2025-03-03 - status: FINAL
unit: INDEX_POINTS
Warnings:
  - BLOCKED_OBSERVATIONS_UNAVAILABLE: blocked observations are not persisted
Completed trades: 3 (wins 1, losses 1, breakeven 1)
Total realised net: +40.00 pts (gross +40.00, costs 0.00)
Average net per trade: +13.33 pts
Gross winning: +50.00 pts; gross losing: -10.00 pts
Max realised drawdown: 10.00 pts
Blocked observations: unavailable (not persisted)
All figures are NIFTY INDEX POINTS, not rupees. No rupee brokerage, STT, exchange, or GST charges are applied. Shadow trades only: no orders are placed.
```

### 13.7 Frozen-file and Git audit

- The 54 frozen files listed in the L10.4.2 baseline hash file are identical to the baseline (sha256 compare, all match), re-verified after the final regression run.
- HEAD remains `17e3802`. No commits, pushes, stashes, resets, or cleans were performed.
- `src/monitoring/` and `src/operational_risk/` appear untracked in git status, as they were before this stage. This stage did not modify them.

### 13.8 Operational prerequisite status (for L10.4.4; not implemented here)

- Collector-summary provider: not implemented in production. `PaperRunnerFeedGate` is constructed only in tests with an injected `collector_provider`; no runner or supervisor entry point builds it.
- Kite auth probe: exists only as a private `_auth_probe` closure inside `src/monitoring/supervisor_cli.py` (calls `auth_service.verify_stored_session`). It is not wired into the paper runner or feed gate.
- DB probe: exists only as a private `_db_probe` function in `src/monitoring/supervisor_cli.py` (`SELECT 1` through `get_connection`). It is not wired into the paper runner or feed gate.
- Remaining prerequisites for L10.4.4: a production collector-summary provider with a defined data source; a paper-runner entry point that constructs `PaperRunnerFeedGate` with real probes; and an approved end-to-end controlled-session plan.

### 13.9 Known limitations

- Blocked observations are not persisted, so the count is unavailable, not zero.
- `paper_daily_reports` keeps one row per session. A regenerated FINAL report with different inputs is refused rather than versioned. Reports are therefore not historically versioned. A schema change would be needed for that and is not made here.
- Drawdown is defined on realised net in exit order. It is not a mark-to-market measure.
- CLI coverage now includes the FINAL `--persist-final` path (store, repeat, conflict; 3 tests). The conflict case is not converted to a clean exit code: `main` lets `ReportConflictError` propagate, so the shell sees a traceback and a non-zero exit. The stored record is still protected. A tidy exit code is a possible follow-up, not implemented here.
- Production database was not read or written for this stage.

## 14. L10.4.4 production feed-health wiring and controlled NIFTY paper-session dry run

Scope: connect the existing feed gate to production-shaped health providers, verify the production calendar, verify the lifecycle, and run a labelled controlled dry run on the disposable database. Index points only. No broker order, no options, no rupee figure, no live market data, no live Kite session, no production database access or write, no migration, no commit or push. L10.4.5 and any live session were not started.

### 14.1 Inspection findings (actual code, not function names)

- Collector status: the collector process (`src/integrations/kite/collector_cli.py`) appends JSONL records `{"event", "status"}` to a status log. The status records have no write timestamp. The only freshness signals are the summary fields (`last_tick_at`, `latest_1m_timestamp`, `latest_5m_timestamp`) and the file modification time.
- Defect found in the existing L10.3 monitor (`src/monitoring/health.py`, frozen, not modified): it reads reconciliation from a nested `summary["reconciliation"]` dict. The real collector writes `caught_up`, `session_expired` and `reconciliation_enabled` FLAT at the top level. Against a real collector summary, `caught_up` was always false, so the gate would block every observation with RECONCILIATION_INCOMPLETE (fail-closed, but unusable). The L10.4.2 test fixture used the nested shape, so the tests did not expose this. Fixed in the new provider layer by a normalisation step. The monitor is unchanged.
- Supervisor probes (`src/monitoring/supervisor_cli.py`, frozen): `_db_probe` and `_auth_probe` are private closures created inside `main()`. They are not reusable and are not wired into the paper runner. They were left unchanged. The paper path uses its own probes, built from the same monitor.
- Kite auth (`src/integrations/kite/auth.py`): `verify_stored_session` loads the stored token and calls the Kite profile endpoint over the network. It is not a local check. Not exercised here; a labelled stub was used.
- Calendar (`src/market_data/calendar.py`, `config/nse_calendar.json`): verified range 2024-01-01 to 2026-12-31; 53 entries (1 REGULAR, 45 HOLIDAY, 4 SPECIAL, 3 MUHURAT). The file has uncommitted modifications from before this stage (`git status`: M); this stage did not modify it.
- Runner (`src/paper_trading/runner.py`): a blocked observation writes its incident and the RECONCILE_REQUIRED transition in the same transaction. If the database is unreachable, the write raises `PaperTradingPersistenceError` and nothing is committed.
- Stale bars: tick freshness alone would miss a stalled candle stream. The existing L10.3 candle-staleness check (`src/integrations/kite/feed_health.py`, `_check_candle_staleness`) uses `latest_1m_timestamp`, which the collector writes. Verified by test: fresh ticks with stale 1-minute candles block the gate (reason FEED_STALE). No new bar-freshness check was added, because the existing data contract already supports it.

### 14.2 Production providers (new file, no existing file modified)

- `src/monitoring/paper_health_providers.py`
  - `CollectorStatusProvider`: reads the collector's summary through the existing `SubprocessCollectorRunner.latest_status_summary` reader. Its `start()` is never called, so it never launches or stops a collector. Liveness is the status file's age against `COLLECTOR_STATUS_MAX_AGE_SECONDS` (90 s). A missing, stale or future-dated file means not alive.
  - `normalise_collector_summary`: adds the nested `reconciliation` dict from the flat keys (the defect fix in 14.1).
  - `kite_auth_probe`: boolean over `verify_stored_session`. Exception text is discarded, never returned or logged, so it cannot carry a token.
  - `database_probe`: `SELECT 1` on the runner's own connection (one connection, one source of truth). Any failure reads as unavailable.
  - `build_paper_feed_gate`: loads the production calendar with `NseMarketCalendar.from_json_file` (no fallback; a load failure raises) and assembles `OperationalFeedMonitor` and `PaperRunnerFeedGate`.

### 14.3 Market session validation (production calendar, read-only)

Evidence: `docs/research/evidence/L10_4_4_calendar_validation.txt`.

- Weekday, verified: 2026-12-07 REGULAR, trading, verified, 09:15 to 15:30.
- Saturday 2026-12-12 and Sunday 2026-12-13: WEEKEND, not trading, verified.
- Listed HOLIDAY 2024-01-22: not trading, verified.
- Listed SPECIAL 2024-03-02: trading, verified, closes 12:30 as listed.
- Outside the verified range (2027-01-04, 2023-12-29): UNKNOWN, unverified. The gate blocks with SESSION_UNVERIFIED, so unverified dates fail closed.
- Boundaries on 2026-12-07: 09:14:59 not contained; 09:15:00 contained; 15:29:59 contained; 15:30:00 not contained.
- No test calendar is used in production code paths. Tests that exercise the production calendar read `config/nse_calendar.json` directly.

### 14.4 Lifecycle verification

Tests: `tests/test_paper_health_providers.py` (25, pure) and `tests/test_paper_health_lifecycle_integration.py` (8, disposable database).

- Healthy feed permits eligible observations: `test_healthy_session_registers_and_processes_eligible_bars`; `test_healthy_observation_in_verified_session_is_permitted`.
- Stale or disconnected feed blocks new observations: `test_stale_feed_blocks_observations_and_puts_open_position_into_reconcile_required` (FEED_STALE incident OPEN, no trade row); `test_missing_collector_status_during_session_fails_closed`.
- Invalid Kite authentication blocks processing: `test_invalid_kite_auth_blocks_processing_with_auth_incident`; `test_invalid_kite_auth_blocks_processing` (pure). The auth exception text is not present in the decision detail.
- Database unavailability fails closed: `test_database_probe_failure_is_recorded_and_fails_closed` (probe false while the database is writable: block recorded as DATABASE_UNAVAILABLE); `test_closed_database_connection_fails_closed_without_writing` (connection closed: `PaperTradingPersistenceError`, no trade, no incident).
- Incomplete reconciliation blocks processing: `test_incomplete_reconciliation_blocks_processing`; `test_incomplete_reconciliation_blocks_processing` (pure).
- Existing open positions enter RECONCILE_REQUIRED when appropriate: the stale-feed test above; the dry run step 3 shows the same state.
- Recovery requires actual healthy evidence: `test_recovery_needs_healthy_evidence_and_reconciled_bars_complete_the_trade`. The incident moves to RESOLVED only after a healthy assessment; the position returns through RECONCILED; the trade completes only from re-delivered reconciled bars.
- No invented exits or missing observations: blocked bars are never converted into trades. Re-delivered bars come from the scenario's reconciled sequence, not from invented values. `test_unresolved_incident_prevents_final_status_and_finalisation` shows the session cannot be finalised while the incident is open.

### 14.5 Controlled dry run (SIMULATED)

Script: `scripts/paper_l1044/dry_run.py`. Output: `docs/research/evidence/L10_4_4_dry_run_output.txt`. Database: `paper_test` only (refuses any other database).

Labelled in the output: SIMULATED TEST SESSION, not a market-hours session; observations are DETERMINISTIC TEST DATA; the status file is written by the script; Kite authentication is a stub with no network call; the calendar is the production file; units are NIFTY index points.

Results, from the output file:
1. Startup and health: gate healthy at 09:20:01 (`feed_state=HEALTHY`).
2. Healthy processing: signal accepted; bars 09:15 to 09:20 processed; position OPEN, entry 100, stop 90, target 150.
3. Feed failure: bar 09:21 blocked, reason FEED_STALE; incident OPEN; position RECONCILE_REQUIRED; 0 completed trades.
4. Recovery and reconciliation: bars 09:21 to 09:24 re-delivered; incident RESOLVED; events ENTRY, RECONCILE_REQUIRED, RECONCILED, EXIT.
5. Finalisation: runner state COMPLETED, feed_state HEALTHY, reconciliation_state RECONCILED.
6. Daily report: FINAL; 1 completed trade (loss, -10.00 index points); max realised drawdown 10.00 index points.
7. Persistence: FINAL report stored once; repeat generation writes nothing (idempotent).

### 14.6 Test results

- Focused: `tests.test_paper_health_providers` 25 OK; `tests.test_paper_health_lifecycle_integration` 8 OK. Total new in L10.4.4: 33.
- Full regression on rebuilt `paper_test`: `unittest discover -s tests -t . -p "test_*.py"`. Output: `docs/research/evidence/L10_4_4_full_regression_run.txt`. Ran 735, OK, exit 0, 0 skipped. The previous total was 702 (L10.4.3 sign-off), and 702 + 33 = 735.
- Two pre-existing `ResourceWarning` lines from an existing test module's import are unchanged.

### 14.7 Production provider wiring evidence

`docs/research/evidence/L10_4_4_production_wiring_evidence.txt`. Callers of the new builder and providers are the new tests and the dry run only. No production entry point constructs `PostgresPaperRunner` with a gate. The supervisor probes remain unwired to the paper runner. No `logs/nifty_collector_status.jsonl` exists on this machine, so no collector has run here.

### 14.8 Frozen-file and Git audit

- The 54 frozen files in the L10.4.2 baseline hash file match the baseline (sha256, 54/54).
- HEAD is `17e3802`. No commits, pushes, stashes, resets or cleans were performed.
- New files in this stage: `src/monitoring/paper_health_providers.py`, `scripts/paper_l1044/dry_run.py`, three test files and the evidence files.

### 14.9 Remaining operational limitations (before any live or controlled paper session)

1. No real market feed was used. The dry run uses deterministic test observations. A genuine market-hours session needs a running collector, a valid Kite session and an approved session plan.
2. No production entry point wires the gate to the runner. Starting a session needs a separately approved CLI or supervisor integration.
3. The Kite auth probe calls the Kite profile endpoint on every observation. Its rate and failure behaviour under real network conditions have not been tested here.
4. Collector liveness is a proxy from the status file's modification time. The status records carry no write timestamp.
5. A missing collector status is reported as RECONCILIATION_INCOMPLETE, not FEED_DISCONNECTED, because the gate checks reconciliation first. The gate is fail-closed in both cases. Its order was not changed, since gate behaviour was out of scope.
6. When the database is unreachable, the runner cannot record the incident. The observation fails with `PaperTradingPersistenceError`, so no state changes, but no incident is stored.
7. The supervisor's probes are private closures in a frozen file, so the DB and auth probe logic is duplicated in the provider layer. This should be consolidated in a later approved change.
8. The frozen L10.3 monitor reads reconciliation from a nested dict, but the collector writes it flat. The provider layer bridges this. The monitor itself remains unchanged and should be reviewed.
9. The calendar is verified only to 2026-12-31. Sessions after that date fail closed until the calendar is extended and verified.
10. The production calendar file has uncommitted modifications from before this stage. They were not changed here.

## 15. L10.4.4 completion: production paper-runner startup integration

Scope: connect the feed gate to the paper runner through a real startup path, with fail-closed refusal. Not done: starting a collector, processing observations, signal registration in production, any session, any broker call, any change to the monetary guard, any production database write or migration, any commit or push.

### 15.1 Entry point

No existing application entry point started the paper runner. Checked:
- `src/desk_control/cli.py` runs batch desk jobs on datasets. It is not a paper-runner entry point and was not used.
- `src/monitoring/supervisor_cli.py` supervises the NIFTY live collector and starts it as a child process. It was not used, because the request forbids starting a collector automatically, and it has no paper runner.
- `src/integrations/kite/collector_cli.py` is the collector itself. Not used.

The new entry point is `src/monitoring/paper_runner_cli.py`, run as `python -m src.monitoring.paper_runner_cli --check`. It sits in `src/monitoring` because `src/paper_trading` may not import the Kite modules (enforced by an existing test). It follows the composition pattern of `supervisor_cli`. `--check` is the only mode. A session mode was deliberately not added.

### 15.2 Exact gate construction and dependency wiring

`build_paper_runner_session` (`src/monitoring/paper_runner_startup.py`), in order:
1. `load_kite_config()`: reads KITE_API_KEY and KITE_API_SECRET from the environment or `.env`. Missing values raise `KiteConfigError` and refuse startup (exit 2).
2. Calendar file check: `config/nse_calendar.json` must exist (exit 2 if not). `build_paper_feed_gate` then loads it with `NseMarketCalendar.from_json_file`. A load failure refuses startup (exit 2). No fallback calendar.
3. `KiteAuthService(config)`: constructs `LocalTokenStore(config.token_store_path)`. No network call.
4. `get_connection()`: production connection settings from DB_* (the existing module). Set to autocommit, as the runner requires. A failure refuses startup (exit 4).
5. `build_paper_feed_gate(connection, status_log_path, auth_service, calendar, stale_seconds=15, alert_manager, auth_probe_timeout_seconds=10)`:
   - collector status provider: `CollectorStatusProvider` over `logs/nifty_collector_status.jsonl` (default), using the existing `SubprocessCollectorRunner` reader, which is never started;
   - Kite auth probe: `KiteAuthProbe` over `verify_stored_session` (bounded, see 15.4);
   - database probe: `SELECT 1` on the runner's own connection;
   - production calendar, through `OperationalFeedMonitor` and `PaperRunnerFeedGate`.
6. `PostgresPaperRunner(connection, cost_model=PointCostModel(), feed_gate=gate, clock=now)`.
7. One startup assessment: `gate.assess(observation_time=now, now=now)`. Any unhealthy result refuses startup.

Verified by source grep (`docs/research/evidence/L10_4_4_completion_wiring_evidence.txt`): the composition is the only production caller of `PostgresPaperRunner` with a gate, and the startup path contains no `start()`, `process_observation`, `register_signal`, `finalize_session` or `Popen` call.

### 15.3 Startup failure behaviour

Exit codes, printed as `startup REFUSED [CATEGORY]: reason`:

| Exit | Category | Triggers |
|---|---|---|
| 0 | (passed) | all checks healthy; runner assembled; no session started |
| 2 | CONFIG / CALENDAR | Kite configuration missing; calendar file missing or invalid; auth service construction fails |
| 3 | HEALTH | invalid or missing Kite session; missing or stale collector status; incomplete reconciliation; non-trading day; date outside the verified calendar |
| 4 | DATABASE | connection fails; database probe fails at startup |
| 1 | UNEXPECTED | any other exception (class name only) |

Refusal messages contain fixed categories and reason codes, or exception class names only. Exception text is never printed, because it may contain tokens or connection details. Tests check that the secret value does not appear in any output (`test_auth_exception_text_never_reaches_output`, `test_missing_kite_configuration_refuses_with_config_category`). When startup is refused, the connection is closed, and no runner is returned.

Startup does not start a collector. A collector must already be running and writing its status log. Otherwise startup refuses with HEALTH (exit 3).

### 15.4 Kite authentication probe: timeout, failure and request limits

`KiteAuthProbe` (`src/monitoring/paper_health_providers.py`):
- Each verification runs in a daemon thread and is waited on for at most 10 seconds. A timeout reads as invalid (fail closed).
- A valid result is cached for 300 seconds. An invalid result is cached for 30 seconds. The gate calls the probe on every observation, so this bounds the number of Kite profile requests.
- At most one verification is in flight. If the previous one has not returned, no new request is started, and the probe reads as invalid until it does.
- Failures are reduced to a boolean. Exception text is discarded.

Existing gap, not changed: `src/integrations/kite/auth.py` builds `KiteConnect(api_key=...)` without a timeout, so the SDK call itself can block. This is bounded in the probe, not in the frozen integration code. A hung thread may remain until the SDK returns; the probe never starts a second one.

Tests (`KiteProbeBoundsTests`, 5): hung verification times out and starts no second request; recovery after the hung request returns and the TTL expires; valid session cached for its TTL; invalid session re-checked after its shorter TTL; non-positive timeout rejected.

### 15.5 Calendar: refresh required for 2027 (documentation only)

`config/nse_calendar.json` is verified only from 2024-01-01 to 2026-12-31. Before any 2027 session, the file must be refreshed from NSE sources and verified. Holiday dates must not be invented. Until then, every 2027 date is refused at startup as SESSION_UNVERIFIED (tested: `test_date_outside_verified_calendar_refuses`). The calendar file also has uncommitted changes from before this stage, which were not modified here.

### 15.6 Tests

- `tests/test_paper_runner_startup.py`: 21 tests.
  - 19 run without a database, through `main` (the CLI) and `build_paper_runner_session` (the composition). They cover: healthy startup (exit 0, no session); production gate wired into the runner; missing Kite configuration (exit 2); missing calendar (exit 2); database unavailable (exit 4); invalid Kite session (exit 3); no stored session, through the real `KiteAuthService`, with no network call (exit 3); missing collector status (exit 3); incomplete reconciliation (exit 3); non-trading day (exit 3); unverified 2027 date (exit 3); auth exception text absent from output; unexpected error reporting class name only; `--check` required; and the probe bounds (5).
  - 2 use the real `get_connection` against the disposable `paper_test` database, behind a guard that checks DB_* before any connection is opened. The healthy startup writes no row to any paper table and starts no session. A role that does not exist makes the real connection fail, giving exit 4.
- Full regression on a rebuilt `paper_test`: `docs/research/evidence/L10_4_4_completion_full_regression_run.txt`. Ran 756, OK, exit 0, 0 skipped. Previous total 735, plus 21 new.
- Two existing provider-test helpers gained a `close()` method on the fake connection (test-only).

### 15.7 Simulated dry run preserved

`scripts/paper_l1044/dry_run.py` was rerun on a rebuilt `paper_test` after the probe change. Output: `docs/research/evidence/L10_4_4_completion_dry_run_output.txt`. Results match the L10.4.4 dry run: healthy at 09:20:01; bar 09:21 blocked with FEED_STALE; incident resolved; position reconciled; exit; session COMPLETED; FINAL report with one losing trade of −10.00 index points; repeat generation writes nothing.

### 15.8 Production database access during test development (disclosed)

During development, one test's observer connection was created before the test environment was patched. The project's `.env` settings were therefore used, which opened one authenticated connection to a database other than `paper_test`. The guard then closed it. No query was run and nothing was written. This was an error in the test harness. It was corrected: the guard now checks DB_* before connecting, and the observer is created inside the patched environment. The production CLI itself was never run. `.env` contents were not read by the assistant.

### 15.9 Frozen-file and Git audit

- The 54 frozen files in the L10.4.2 baseline hash file match the baseline (sha256, 54/54), checked after the final regression.
- HEAD is `17e3802`. No commits, pushes, stashes, resets or cleans were performed.
- Files added in this completion: `src/monitoring/paper_runner_startup.py`, `src/monitoring/paper_runner_cli.py`, `tests/test_paper_runner_startup.py`. Files modified: `src/monitoring/paper_health_providers.py` (bounded probe; probe timeout parameter), `tests/test_paper_health_providers.py` (fake connection `close()`).

### 15.10 Remaining limitations

1. `get_connection` sets no connect timeout. A database host that silently drops connections could block startup for the operating system's default timeout (about 130 seconds on this machine) before refusing. Startup still fails closed.
2. Startup needs a collector that is already running. Nothing starts or supervises it automatically, by design.
3. The paper runner has no session mode. A market-hours session needs a separate, approved change.
4. The Kite profile request is not bounded inside the frozen Kite integration; it is bounded by the probe. A hung request may keep one daemon thread alive until it returns.
5. Alerts from startup and monitoring go to the default structured log sink on stdout, not to a file. Operations may want a JSONL sink, as the supervisor uses.
6. Calendar: refresh and verify for 2027 before any 2027 session (section 15.5).
7. Production startup has not been exercised against the real collector, the real Kite session or the production database. Those require an approved step.

## 16. L10.4.5 A1-A3: bounded database connection, startup refusal and outage recovery

Scope authorised: A1 (configurable PostgreSQL connect timeout), A2 (startup refusal within the timeout), A3 (outage and recovery tests). Not done: B1-B3 (collector lifecycle), C1-C4 (paper session), D1-D2 (calendar), any market-hours session, any production database connection or write, any migration, any commit or push.

### 16.1 Frozen-scope decision for src/database

`src/database/` is named as frozen L4-L7 scope in the L10.2 and L10.4 reports ("Frozen L4-L7 code: verified unchanged ... src/risk, src/database, ..."). It is not listed in the 54-file baseline hash file (`baseline_frozen_hashes.txt`), so the hash baseline does not cover it. Zero diff under `src/database` was confirmed by git. `src/database/connection.py` was NOT modified. The timeout is therefore implemented in a new paper-side module, `src/monitoring/paper_db.py`, which reads the same DB_* settings. Reporting this gap so it can be resolved: the hash baseline should either add `src/database/*` or the frozen manifest should be reconciled.

### 16.2 Files changed

- NEW `src/monitoring/paper_db.py`: `get_paper_connection(*, connect_timeout_seconds=5, environ=None)`, `validate_connect_timeout`. Passes libpq `connect_timeout` to psycopg. Same DB_* contract and `.env` loading as `get_connection`. Errors name missing keys only, never the password.
- MODIFIED `src/monitoring/paper_runner_startup.py` (CRLF preserved): `build_paper_runner_session` gained `db_connect_timeout_seconds` (default 5). The default connection factory now uses `get_paper_connection`. Injected `connection_factory` behaviour is unchanged.
- MODIFIED `src/monitoring/paper_runner_cli.py` (CRLF preserved): new option `--db-connect-timeout-seconds` (integer, 2-60, validated at argument parsing, default 5).
- NEW `tests/test_paper_db_connection.py`: 12 tests.
- NEW evidence: `docs/research/evidence/L10_4_5_A1_A3_full_regression_run.txt`, `L10_4_5_A1_A3_dry_run_output.txt`.
- Not changed: `src/database/*`, `migrations/*`, all L4-L7 files, `src/operational_risk`, `src/monitoring` frozen components, `config/nse_calendar.json` (still the pre-existing uncommitted modification, preserved).

### 16.3 Timeout configuration and default

- Setting: `--db-connect-timeout-seconds` on `python -m src.monitoring.paper_runner_cli --check`, or the `db_connect_timeout_seconds` argument of `build_paper_runner_session`.
- Default: 5 seconds. Accepted range: 2 to 60 seconds (libpq treats 0 as no timeout and values below 2 as 2). Out-of-range values are rejected at argument parsing (argparse exit 2, no connection attempted).
- Scope: libpq `connect_timeout` bounds the whole connection attempt, including the authentication handshake.
- Callers that do not use the paper path are unchanged. `get_connection` still sets no timeout (verified by a test that patches psycopg and checks the kwargs).

### 16.4 Failure and recovery behaviour

- Refused port (database down): psycopg raises at once; startup refuses with exit 4 (DATABASE). Tested.
- Silent server (accepts TCP, never answers): the attempt fails at the configured timeout. Startup refuses with exit 4 within about 2 seconds (test bound: under 10 seconds). Tested with a local socket listener, no real database.
- Connection failures are reduced to the exception class name. Messages never include the password.
- Recovery: a later startup or connection attempt with the database available succeeds with no residual state. Tested on `paper_test`: outage (exit 4), then the same startup reaches the health stage (exit 3, no collector status), which shows the database stage passed.
- Fail-closed: any database failure refuses startup. No runner is returned and no session is started.

### 16.5 Focused test results

`tests.test_paper_db_connection`: 12 tests, OK, with `PAPER_RUNNER_TEST_DSN` set (both `paper_test` recovery tests run). Without the DSN: 10 OK, 2 skipped (the recovery tests).
- Validation: default and bounds, non-integer and boolean rejection, missing settings name keys only, timeout reaches psycopg, existing `get_connection` sets no timeout.
- Outage: refused port fails promptly; silent server fails within the configured timeout; CLI refuses with exit 4 within 10 seconds, no session, secret absent from output; out-of-range CLI value rejected before any connection.
- Recovery on `paper_test`: outage then recovery through the CLI; direct connection after a failure.

### 16.6 Full regression

Rebuilt disposable `paper_test` (migrations 006 to 009 applied with ON_ERROR_STOP, stub `instruments` table with NIFTY row). Command: unittest discover over `tests/` with `PAPER_RUNNER_TEST_DSN` set. Result: **Ran 768, OK, exit 0, 0 skipped**. Previous total 756, plus 12. Four ResourceWarning lines are identical in count and content to the L10.4.4 regression (pre-existing; not introduced here). Evidence: `L10_4_5_A1_A3_full_regression_run.txt`.

### 16.7 Simulated dry run preserved

`scripts/paper_l1044/dry_run.py` on a freshly rebuilt `paper_test`: exit 0. Results match: healthy startup; bar 09:21 blocked FEED_STALE; incident resolved; reconciled; one losing trade of -10.00 index points; FINAL report; idempotent repeat. Evidence: `L10_4_5_A1_A3_dry_run_output.txt`.

### 16.8 Frozen-file hashes and Git HEAD

- Frozen baseline (54 files in `baseline_frozen_hashes.txt`): 54 OK, 0 mismatched.
- `src/database/`: zero diff.
- Git HEAD: `17e3802` (unchanged). No commits, pushes, resets or cleans.
- Working tree: `config/nse_calendar.json` still shows its pre-existing modification. `src/monitoring/` and the test files are untracked in Git. The `src/monitoring/` directory is untracked as a whole, so Git diffs cannot verify it; the baseline hashes are the only check for its frozen components.

### 16.9 Background query disclosure (earlier in this stage)

Before this stage, a background read-only query (`b8v5g7o0o`) was started with `get_connection()` and default settings. That path reads the project's `.env` and can point at the production database, which was not approved. Its output file is empty and I could not confirm what it reached or whether it returned any rows. It was stopped with TaskStop. No writes were performed. Please treat this as an unapproved connection attempt, and check the production connection logs if that matters for your records.

### 16.10 Remaining limitations (A1-A3 scope)

1. The timeout bounds connection establishment only. A statement that stalls after a successful connection is not bounded by this change. A statement timeout or keepalive setting would need a further decision.
2. `get_connection` in the frozen `src/database` module still has no timeout. Only the paper path is bounded.
3. A hung Kite profile request remains bounded only by the L10.4.4 probe (section 15.4).
4. Recovery mid-session (a connection dropped during processing) is not covered by A3 and belongs to stage C2.
5. The calendar, collector lifecycle (B1-B3) and paper-session mode (C1-C4) are not started.

## 17. L10.4.5 B1-B3: collector lifecycle and supervision integration

Scope authorised: B1 (supervisor lock ownership and collector health check), B2 (crash detection, bounded recovery, stale status), B3 (graceful shutdown and restart). Not done: C1-C4 (paper-session loop), D1-D2 (calendar), any collector start, any production database connection, any migration, any commit or push.

### 17.1 Frozen-file manifest and required changes

- Baseline (`baseline_frozen_hashes.txt`, 54 files): 54 OK, 0 mismatched, checked before and after this stage.
- Frozen components reused, not modified: `src/monitoring/recovery.py` (`CollectorRecoverySupervisor`, `SubprocessCollectorRunner`, `RecoveryPolicy`), `src/monitoring/lock.py` (`SingleInstanceCollectorLock`), `src/monitoring/health.py` (`OperationalFeedMonitor`), `src/monitoring/supervisor_cli.py`, `src/integrations/kite/collector_cli.py`, `src/integrations/kite/live_feed.py`.
- No frozen-file modification was required. The verifier is new code that reads the lock file. It does not call the lock's `acquire` or `release`.
- Frozen-scope note from A1-A3 still stands: `src/database/` is named as frozen in the reports but absent from the baseline hash list. This stage did not touch it.

### 17.2 B1: supervisor ownership and startup integration

- NEW `src/monitoring/paper_collector_supervision.py`: `verify_supervisor_ownership(lock_path)` returns `SupervisionVerdict(supervised, reason_code, owner_pid)`. It is read-only and never raises.
- Accepted only if the lock is a readable JSON record, its role is `nifty_collector_supervisor` (the default of `SingleInstanceCollectorLock`), and its owner PID is alive on this host with a matching process start time.
- Refused (fail closed) with these reason codes: `NO_SUPERVISOR_LOCK`, `LOCK_UNREADABLE`, `LOCK_ROLE_MISMATCH`, `OWNER_NOT_LIVE` (stale lock; the verifier does not reclaim it), `OWNER_IDENTITY_MISMATCH` (PID reused), `OWNER_UNINSPECTABLE` (other host, or access failure).
- `build_paper_runner_session` now calls the verifier after the calendar check. A refusal is category HEALTH (exit 3), reason code only.
- `paper_runner_cli.py`: new option `--collector-lock-path` (default `logs/nifty_collector_supervisor.lock`, the same path as `supervisor_cli`).
- Collector health: the gate's existing status-freshness check remains the health test. The paper process cannot see the supervisor's in-memory `is_alive`.

### 17.3 Duplicate-start prevention

- Two supervisors cannot run: a second `SingleInstanceCollectorLock.acquire` raises `DuplicateCollectorError` while a live owner holds the lock. `CollectorRecoverySupervisor.start` then raises before the runner starts (test: zero starts).
- The paper runner never starts a collector, so it cannot create a duplicate.
- Limitation (not fixed; frozen): `collector_cli` does not check the lock. A collector started by hand, outside the supervisor, can still run. The paper startup refuses in that case (no supervisor lock), but it cannot stop the stray collector.

### 17.4 B2: crash detection, bounded recovery and stale status

- Crash: the runner reports not alive, and the supervisor schedules a restart after the backoff (5 s in the test). The supervisor, not the collector, holds the lock during this window, so ownership still verifies. The feed gate refuses because the feed is not healthy.
- Bounded recovery: with a collector that keeps crashing, the supervisor stops at `RECOVERY_FAILED` after `max_restart_attempts` (2 in the test). Further steps start nothing.
- Recovery is recorded on the first healthy evaluation after the restart, which is existing L10.3 behaviour.
- Stale status: a live supervisor with a status file older than the freshness limit refuses paper startup with exit 3 (HEALTH).

### 17.5 B3: graceful shutdown

- `CollectorRecoverySupervisor.stop()` stops the runner and releases the lock. The lock file is removed.
- The lock is released even if the runner's stop raises (the exception still propagates).
- `run_forever` releases the lock and stops the collector on exit.
- After a clean shutdown, a new supervisor can start and is verified as supervised again.
- After shutdown, paper startup refuses with `NO_SUPERVISOR_LOCK`.

### 17.6 Tests

- NEW `tests/test_paper_collector_supervision.py`: 20 tests.
  - Verifier, 9 tests: live owner (verifier writes nothing, checked by hash); missing lock; unreadable or malformed lock; wrong role; dead owner (not reclaimed); reused PID; other host; no host or lock contents in output; default role matches `SingleInstanceCollectorLock`.
  - Duplicate start, 2 tests: second supervisor refused with zero collector starts; wrong-role owner refused.
  - Crash and recovery, 3 tests: crash, backoff, restart, recovery; bounded attempts then `RECOVERY_FAILED`; stale status refuses paper startup (exit 3).
  - Startup gate, 1 test: fresh status without supervisor lock refuses (exit 3, `NO_SUPERVISOR_LOCK`).
  - Shutdown, 4 tests: stop releases lock; release despite stop failure; `run_forever` exit cleanup; restart after shutdown.
  - Default lock path, 1 test.
- Stand-in processes: the duplicate-start tests spawn a sleeping Python process that holds the lock. It is not a collector. It is killed in cleanup.
- UPDATED `tests/test_paper_runner_startup.py` (21 tests, unchanged in count): the harness acquires a real supervisor lock for the test process, and passes `--collector-lock-path`. The composition test passes `collector_lock_path` explicitly.
- UPDATED `tests/test_paper_db_connection.py` (12 tests): the A2 and A3 CLI tests now pass a live supervisor lock. Without it, they refused at the supervision step (exit 3) before reaching the database. This is the intended B1 ordering, and the tests were corrected to match it.

### 17.7 Results

- Focused: `tests.test_paper_collector_supervision`, `tests.test_paper_runner_startup`, `tests.test_paper_db_connection` together: 53 tests. Without the DSN: 51 pass and 2 DSN tests are skipped.
- Full regression on a freshly rebuilt disposable `paper_test`, with `PAPER_RUNNER_TEST_DSN` set: **Ran 788, OK, exit 0, 0 skipped**. Previous total 768, plus 20 new. Four ResourceWarning lines, the same pre-existing ones as before. Evidence: `docs/research/evidence/L10_4_5_B1_B3_full_regression_run.txt`.
- Simulated dry run on a freshly rebuilt `paper_test`: exit 0, same result as before (7 matching lines for the feed stale block and reconciliation). Evidence: `docs/research/evidence/L10_4_5_B1_B3_dry_run_output.txt`.
- Frozen hashes: 54 of 54 OK. Git HEAD: `17e3802`. `src/database/`: zero diff. `config/nse_calendar.json` still has its pre-existing modification (preserved).
- Git: `src/monitoring/` is untracked as a whole, so Git diffs cannot verify it; the baseline hashes are the only check for its frozen files.

### 17.8 Limitations

1. A collector started by hand, outside the supervisor, is not prevented from running (frozen `collector_cli` does not check the lock). Paper startup refuses in that case, but it cannot stop the stray collector. Closing this needs a change to a frozen file, which needs approval.
2. The real `SubprocessCollectorRunner.stop` path (terminate, then kill after timeout) is tested only through the fake runner. No collector was started, so the real child-process shutdown was not exercised.
3. The collector's own SIGTERM handling in `collector_cli` is not exercised by these tests.
4. Ownership checks use Windows process identity (`WindowsProcessInspector`). They are verified on this machine only.
5. Collector health reaches the paper process only through the status file. The supervisor's in-memory liveness is not visible.
6. The supervisor is not started by the paper runner. An operator must run `supervisor_cli` separately, as before. Nothing was started during this stage.
7. The duplicate-start tests use a sleeping stand-in process that holds the lock. It is a labelled test double, not a collector.
8. Frozen-scope gaps remain: `src/database/` is absent from the hash baseline, and `src/monitoring/` is untracked in Git.

## 18. L10.4.5 C1-C4: controlled NIFTY shadow paper-session execution

Scope authorised: monitor and reconcile only; NIFTY 1-minute observations from `market_bars`; live polling with the real clock; resumable lifecycle. Not done: any genuine market-hours session, any production database connection or write, any collector start, any migration, any signal generation, D1-D2, any commit or push.

### 18.1 Decisions implemented (as approved)

- Observation source: `market_bars` rows, symbol NIFTY, timeframe `1m`, written by the collector. Only `is_complete = TRUE` bars are passed on. Reading stops at the first incomplete bar, so a bar that completes later can never arrive behind a newer one (`read_completed_bars`).
- Timestamps: `MarketBar.timestamp` is the candle OPEN time, timezone-aware IST. Bars outside the verified calendar session `[open_at, close_at)` are never passed on.
- Order: `ORDER BY bar_time` on the primary key (symbol, timeframe, bar_time), so order is deterministic regardless of insert order.
- Restart cursor: `paper_runner_state.last_processed_bar_time` plus fingerprint (migration 009), committed in the same transaction as each observation. On restart the cursor bar itself is re-sent; the runner answers DUPLICATE when the fingerprint matches, and refuses with a conflict when it does not.
- Live polling: `PaperSession.run` polls with the real clock through the existing feed gate. Historical replay is used only by tests and the deterministic dry run. Replay is never used to bypass freshness checks.
- Gaps: a gap between processed bars (or between the session open and the first bar) is recorded once as a RESOLVED `DATA_QUALITY` incident, type `CANDLE_GAP`, keyed by session and gap start, with `ON CONFLICT DO NOTHING`. No bar is created or interpolated. A trailing gap (no later bar yet) is not recorded; it is the feed-staleness case handled by the gate.
- Database failure: the runner's transaction is aborted; the cursor is unchanged; `step` returns `HALTED_DATABASE`, and the process exits 6 with no further writes.
- Session date: must be today (IST) for a live run; the verified calendar must mark it a trading session. Unverified dates, weekends and holidays are refused before any connection is opened (exit 3).
- Finalisation: only when the clock is at or past the existing `DEFAULT_EOD_CUTOFF` (15:10, `src/paper_trading/models.py`, part of the accepted L10.4 design) AND at or past the calendar session close; after all committed bars are processed; using the last committed bar. Report: the existing `build_report` and `persist_final_report` (FINAL only).
- Shutdown: SIGINT or SIGTERM, or `--max-runtime-seconds`, stops the loop. The session stays ACTIVE, and a stop never finalises.
- Open positions from another session: start is refused with `OTHER_SESSION_POSITION_PRESERVED` (exit 3). Nothing is reset or closed. Cross-session reconciliation is not attempted (see 18.7).
- No new signals or positions are generated in monitor-only mode. Positions in tests come only from operator-style signals registered inside the test.

### 18.2 Files

- NEW `src/monitoring/paper_session.py`: window resolution, reader, gap detection and recording, `PaperSession` (preflight, step, finalise_if_due, run).
- NEW `src/monitoring/paper_session_cli.py`: `python -m src.monitoring.paper_session_cli --run --session-date YYYY-MM-DD`. Startup through the accepted composition (`build_paper_runner_session`), then the session. Exit codes: 0 finalised; 2 config or calendar; 3 startup health or session refusal; 4 startup database; 5 stopped, resumable; 6 halted on database; 7 halted on integrity; 1 unexpected (class name only).
- NEW `tests/test_paper_session.py`: 22 tests.
- Not changed: `src/database/*`, `migrations/*`, all frozen L4-L7 files, `config/nse_calendar.json` (pre-existing uncommitted change preserved).
- Disposable test infrastructure only: the `paper_test` database now also contains a `market_bars` table, created from the exact DDL in `src/database/schema.sql` (lines 14-35). This is test infrastructure, not a migration, and it is not applied to any other database. The rebuild procedure now includes it.

### 18.3 Preflight defect found and fixed

`PaperSession.preflight` called `runner.load_state`, which raises `RunnerHaltedError` when another session holds an open position. The exception escaped as an unexpected error rather than a clean refusal. Fixed: the other-session position check now runs first and returns `OTHER_SESSION_POSITION_PRESERVED`; any remaining runner refusal becomes `SESSION_HALTED_REVIEW`. `step` also catches these errors around the cursor read. Covered by `test_other_session_open_position_blocks_start_and_is_preserved` and `test_cli_runs_a_resumable_stop_and_exits_five`.

### 18.4 Lifecycle test coverage

- C1 (2 tests): reader returns only complete bars inside the session in ascending order; processing is chronological regardless of insert order.
- C2 (6 tests): gap recorded without creating a bar; gap recording is idempotent; stale feed waits without advancing, then resumes in order; database failure aborts the transaction and keeps the cursor (fault injected before commit); recovery after database failure resumes from the cursor, each bar processed once; no exit is invented during an outage (position goes RECONCILE_REQUIRED, then returns to OPEN from real bars).
- C3 (7 tests, incl. CLI refusals): calendar window and cutoff; date must be today; weekend, holiday and unverified dates refused; finalisation waits for cutoff and close; stop never finalises; finalisation after cutoff completes the session and writes one FINAL report; a second start is refused as already finalised; weekend and unverified dates refused by the CLI before any connection.
- C4 (4 tests): graceful stop is resumable (ACTIVE) and restart continues from the cursor; restart after a commit (simulated crash immediately after the last commit) processes nothing twice; a changed cursor bar is refused as an integrity halt; the CLI stop exits 5 with a report not yet written.

### 18.5 Results

- Focused: `tests.test_paper_session` 22 tests, OK on freshly rebuilt `paper_test`.
- Full regression on a freshly rebuilt disposable `paper_test`, `PAPER_RUNNER_TEST_DSN` set: **Ran 810, OK, exit 0, 0 skipped**. Previous total 788, plus 22 new. Three ResourceWarning lines, all pre-existing. Evidence: `docs/research/evidence/L10_4_5_C1_C4_full_regression_run.txt`.
- Simulated dry run on a freshly rebuilt `paper_test`: exit 0, same results as before. Evidence: `docs/research/evidence/L10_4_5_C1_C4_dry_run_output.txt`.
- Frozen hashes: 54 of 54 OK. `src/database/`: zero diff. Git HEAD: `17e3802`. `config/nse_calendar.json` still shows its pre-existing modification (preserved). `src/monitoring/` and the new test files are untracked.

### 18.6 Finalised-session behaviour verified

After finalisation the session is COMPLETED, one FINAL row exists in `paper_daily_reports`, a second start is refused, and the stored report is not rewritten.

### 18.7 Limitations and open points

1. No genuine market-hours session has been run. Live behaviour (real collector writes, real Kite session, real clock across the session) is unverified. The CLI has been exercised only on `paper_test`, with injected fakes for auth and config.
2. Cross-session reconciliation is not implemented. An OPEN or RECONCILE_REQUIRED position from another session blocks the new session until that session is finalised by a later, separately approved step. Reconciling it from its own persisted observations would need a design decision.
3. Without a signal source (monitor-only), positions can arise only from operator-registered signals. None are registered in production code.
4. Trailing gaps (missing candles after the last processed bar) are not recorded as incidents. They are visible as feed staleness through the gate.
5. Gap recording happens before the gate decides on the next bar. A gap recorded during an outage is retained (idempotent); it is not re-recorded after recovery.
6. The restart duplicate check depends on the cursor bar remaining in `market_bars`. If it were deleted, the runner would not re-verify its fingerprint; the session would continue from the next bar. Not guarded here; no deletion path exists in the code.
7. Database failure halts the process (exit 6). Recovery is manual: restart the CLI. There is no supervised automatic restart for the session, by design.
8. Finalisation uses the existing 15:10 cutoff and calendar close. For special sessions (for example Muhurat trading), the close comes from the calendar; the cutoff is the same 15:10 value and was not reviewed for those sessions.
9. `get_paper_connection` (A1) still has no statement timeout. A stalled query after a successful connection is not bounded (A3 limitation).
10. The daily report was generated and persisted only on `paper_test` in tests.

## 19. L10.4.5 D1-D2: NSE calendar validation and 2027 review

Scope: validation of `config/nse_calendar.json`; review of special and Muhurat timing; research into the official 2027 NSE holiday circular. No calendar entry was changed or added. No session engine change. No production access, no migration, no commit or push.

### 19.1 Calendar validation results (D1)

- 53 entries: 45 HOLIDAY, 4 SPECIAL, 3 MUHURAT, 1 REGULAR (2024-01-20, Saturday makeup). Coverage 2024 to 2026 (20, 15, 18 entries). `verified_date_ranges` is 2024-01-01 to 2026-12-31. No entry exists for 2027.
- No duplicate dates; entries are sorted.
- Weekend handling: all 45 HOLIDAY entries fall on weekdays, so no weekend holiday is stored redundantly. Weekends are resolved by the calendar's weekend rule (WEEKEND session type, not trading).
- Existing unit tests in `tests/test_nse_calendar.py`: 6 tests, OK.
- Fail-closed: dates outside the verified range, and unverified dates, are refused by `resolve_session_window` (C3). Tested in `test_paper_session.py`.

### 19.2 Provenance finding (not corrected)

- 23 of 53 entries (43%) have `direct URL unresolved` in their provenance text and no URL at all, yet all 53 are marked `VERIFIED`. The `VERIFIED` label therefore overstates the evidence for those 23 entries. This is a provenance defect in the data, not a holiday-date error that I could demonstrate. No entry was changed, because no primary source was available to confirm the correct value.
- The `default_source` text states verification on 2026-12-09 via nseindia.com circulars. For the entries that have no URL, that verification is not traceable from the file.

### 19.3 Special and Muhurat session timing findings (D1)

| Date | Type | Stored window | Finding |
|---|---|---|---|
| 2024-03-02 | SPECIAL (DR switchover) | 09:15-12:30 | Notes describe two sessions: 09:15-10:00 and 11:30-12:30, with a break. The model stores one window, so the 10:00-11:30 gap is not represented. |
| 2024-05-18 | SPECIAL (DR switchover) | 09:15-12:30 | Same as above. |
| 2024-11-01 | MUHURAT | 18:00-19:00 | Consistent with the usual evening slot. |
| 2025-02-01 | SPECIAL (Budget, Saturday) | 09:15-15:30 | Regular timing. |
| 2025-10-21 | MUHURAT | 13:45-14:45 | Afternoon slot. The 15:10 cutoff is after the close, so no entry or exit bar is affected. |
| 2026-02-01 | SPECIAL (Budget, Sunday) | 09:15-15:30 | Regular timing. |
| 2026-11-08 | MUHURAT | 14:20-15:30 | The fixed 15:10 cutoff falls inside this session. |

Consequences for the paper session:
- **15:10 cutoff is not session-relative.** The engine (`DEFAULT_EOD_CUTOFF`) applies 15:10 to entries and to end-of-day exit regardless of the session. For the 2026-11-08 Muhurat window (14:20-15:30), bars from 15:10 to 15:30 are treated as after the cutoff, so the engine would exit an open position at 15:10 inside a session that runs until 15:30. The C3 finalisation waits for max(cutoff, close), so finalisation itself is safe.
- The 15:10 value comes from the accepted L10.4 design (`src/paper_trading/models.py`). It is a fixed design value, not a per-session calendar value. Making it session-relative would change the engine, and that needs separate approval. Not changed.
- The DR switchover windows cannot be represented as a single window. The paper session would treat 10:00-11:30 as trading time. Not changed: the calendar schema has no multi-window field; a schema change is a separate decision.

### 19.4 2027 official circular research (D2)

- Searches of NSE and third-party sources (standard mode) found no published NSE circular for 2027 trading holidays. Sources state the list had not yet been published as of late November 2026; NSE published the 2026 list on 2025-12-12.
- Third-party lists (Choice India, Financecalendar, Calendarlabs) give tentative 2027 dates that disagree with each other. Per your instruction they were not used.
- A web-fetch attempt to the NSE holiday page and the NSE circulars page timed out on both URLs, so no official page could be read in this stage.
- Result: no 2027 entry was added. 2027 sessions remain blocked (`SESSION_UNVERIFIED`) until an official NSE circular is available and verified.

### 19.5 Muhurat 2026 timing (unresolved)

- Search results identify NSE capital market circular No. 149/2026 (2026-10-19) announcing a special live session on Sunday 2026-11-08 for Muhurat trading.
- The stored record cites `CMTR76941` with timing 14:20-15:30. Two press sources disagree on the end time: one gives 15:40, the other 15:30. The circular text itself was not readable, so the stored timing is neither confirmed nor corrected here.

### 19.6 Confirmed corrections

None. No primary source was readable that would confirm a different value for any stored entry.

### 19.7 Frozen-file and Git verification

- Frozen baseline (54 files): 54 OK, 0 mismatched.
- No code, test, migration or calendar file was changed in this stage; this section is the only edit to the research report.
- Git HEAD: `17e3802`.

### 19.8 Remaining limitations

1. No official 2027 NSE holiday circular is available to this review. 2027 sessions stay blocked.
2. 23 entries lack a traceable URL but are labelled VERIFIED. They need re-verification against NSE circulars before any use outside the current paper runs.
3. The 2026 Muhurat end time (15:30 versus 15:40) is unresolved.
4. The fixed 15:10 engine cutoff is not session-relative. Muhurat sessions that run past 15:10 (the 2026 session) are handled by finalisation timing only; the engine's EOD exit behaviour inside such a session is unreviewed and needs separate approval to change.
5. DR-switchover special sessions with a break are stored as one window.
