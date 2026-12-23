# L10.4.5 E1-R1: Evidence and Implementation Readiness

Status: read-only review. No source, test, configuration, calendar or migration file was changed. No production database was accessed. The D8 query was written but not executed. No paper session was run, no broker order was placed, and nothing was committed or pushed.

Baseline at the time of writing:
- Git HEAD: `17e3802`.
- Frozen baseline: 54 of 54 hashes match.
- Uncommitted work preserved: `config/nse_calendar.json` (modified), plus the untracked `src/monitoring/`, `src/paper_trading/`, `src/backtest/` and `docs/research/` content, all unchanged by this stage.

Decision state (per your E1 review; none is implemented):

| ID | State | Consequence for this report |
|---|---|---|
| D1 | Conditional | Buffer 20 min retained; 15:14 ceiling on anomaly dates waits for D8 evidence |
| D2 | Accepted | 2026-11-08 keeps 15:10 |
| D3 | Accepted | Fail closed for special sessions unless allow-listed; no free-text notes detector |
| D4 | Design accepted | `config/paper_session.json`; no implicit buffer; missing or invalid config fails closed |
| D5 | Conditional | `paper_session_configs` preferred; verification below is a precondition |
| D6 | Deferred | Frozen calendar untouched |
| D7 | Conditional | Optional `eod_cutoff` interface preferred; not implemented |
| D8 | Required before finalising D1 and implementation | Evidence procedure in section 1 |

---

## 1. D8 evidence preparation

### 1.1 Purpose

Establish, per trading date, whether the zero-range `O = H = L = C` pattern on NIFTY 1-minute bars appears in the 15:15–15:29 IST window, stops, or starts, and whether the control window 15:00–15:14 is clean. Also report total and incomplete bars so that missing data can be distinguished from absent anomaly.

### 1.2 Scope facts from the schema

- `market_bars` (from `src/database/schema.sql`): `symbol`, `timeframe`, `bar_time` (TIMESTAMPTZ), `open`, `high`, `low`, `close` (all NOT NULL), `volume`, `volume_status`, `source` (nullable), `is_complete` (NOT NULL). Primary key `(symbol, timeframe, bar_time)`. OHLC cannot be NULL, so no NULL handling is needed.
- `bar_time` is converted to IST before grouping, so the day and minute boundaries are IST regardless of session timezone.

### 1.3 Exact SQL (not executed)

```sql
-- D8 aggregate evidence: NIFTY 1-minute zero-range bars, July 2026 to January 2027.
-- READ ONLY. Aggregates only; no bar-level rows are returned.
-- Run only through the guarded procedure in section 1.5. Do not run against production.

BEGIN READ ONLY;
SET LOCAL statement_timeout = '120s';

-- Guard: refuse unless connected to the disposable paper_test database on loopback port 55432.
DO $guard$
BEGIN
    IF current_database() <> 'paper_test'
       OR inet_server_port() <> 55432
       OR inet_server_addr() <> '127.0.0.1'::inet THEN
        RAISE EXCEPTION 'D8 refused: not paper_test on 127.0.0.1:55432 (db=%, port=%)',
            current_database(), inet_server_port();
    END IF;
END
$guard$;

WITH nifty AS (
    SELECT
        (bar_time AT TIME ZONE 'Asia/Kolkata')::date AS trade_date,
        (bar_time AT TIME ZONE 'Asia/Kolkata')::time AS bar_time_ist,
        open, high, low, close, is_complete, source
    FROM market_bars
    WHERE symbol = 'NIFTY'
      AND timeframe = '1m'
      AND bar_time >= TIMESTAMPTZ '2026-07-01 00:00:00+05:30'
      AND bar_time <  TIMESTAMPTZ '2027-02-01 00:00:00+05:30'
),
flat AS (
    SELECT n.*, (open = high AND high = low AND low = close) AS is_flat
    FROM nifty n
)
SELECT
    trade_date,
    to_char(trade_date, 'Dy')                                                        AS weekday,
    COUNT(*)                                                                         AS total_bars,
    COUNT(*) FILTER (WHERE NOT is_complete)                                          AS incomplete_bars,
    COUNT(*) FILTER (WHERE source IS DISTINCT FROM 'kite_historical')                AS non_kite_historical_bars,
    -- Anomaly window 15:15 to 15:29 IST
    COUNT(*) FILTER (WHERE bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00')
                                                                                     AS anomaly_window_bars,
    COUNT(DISTINCT bar_time_ist) FILTER (WHERE bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00')
                                                                                     AS anomaly_window_distinct_minutes,
    COUNT(*) FILTER (WHERE is_flat AND bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00')
                                                                                     AS anomaly_flat_bars,
    MIN(bar_time_ist) FILTER (WHERE is_flat AND bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00')
                                                                                     AS first_flat_time,
    MAX(bar_time_ist) FILTER (WHERE is_flat AND bar_time_ist >= TIME '15:15:00' AND bar_time_ist < TIME '15:30:00')
                                                                                     AS last_flat_time,
    -- Control window 15:00 to 15:14 IST
    COUNT(*) FILTER (WHERE bar_time_ist >= TIME '15:00:00' AND bar_time_ist < TIME '15:15:00')
                                                                                     AS control_window_bars,
    COUNT(*) FILTER (WHERE is_flat AND bar_time_ist >= TIME '15:00:00' AND bar_time_ist < TIME '15:15:00')
                                                                                     AS control_flat_bars
FROM flat
GROUP BY trade_date
ORDER BY trade_date;

COMMIT;
```

### 1.4 Expected output

One row per date that has at least one bar. Columns, in order:

| Column | Meaning |
|---|---|
| `trade_date` | IST trading date |
| `weekday` | three-letter day name |
| `total_bars` | all NIFTY 1m bars that date |
| `incomplete_bars` | bars with `is_complete = FALSE` |
| `non_kite_historical_bars` | bars whose source is not `kite_historical` (including NULL) |
| `anomaly_window_bars` | bars at 15:15–15:29 |
| `anomaly_window_distinct_minutes` | distinct minutes present in that window (expected 15 on a full session day) |
| `anomaly_flat_bars` | bars at 15:15–15:29 with O = H = L = C |
| `first_flat_time` / `last_flat_time` | earliest and latest flat bar in the window |
| `control_window_bars` | bars at 15:00–15:14 |
| `control_flat_bars` | flat bars at 15:00–15:14 (expected 0) |

Interpretation procedure (performed by the reviewer on the output, not by SQL):
1. Join with the verified calendar. Dates the calendar marks as non-trading (weekend, holiday) should have no bars. Any such row is a finding.
2. For each trading date, compare `anomaly_window_distinct_minutes` with 15 and `control_window_bars` with 15. A shortfall is missing data, not absence of anomaly.
3. Find the transition dates: the first date with `anomaly_flat_bars > 0` (expected 2026-08-03 if the research document is right) and the last such date (expected 2026-12-04). Confirm `anomaly_flat_bars` is zero on dates immediately outside the range, and note dates with zero flat bars inside it.
4. Dates after the data cut-off will be empty. Empty is not evidence of absence.

### 1.5 Explicit database guard and read-only execution

Three independent guards, all required:

1. **Database-side guard** (in the SQL above): refuses unless `current_database() = 'paper_test'`, port 55432, server address 127.0.0.1.
2. **Client-side guard** (before connecting; to be implemented in the procedure, not by this report):
   - Use an explicit DSN constant of the form `host=127.0.0.1 port=55432 dbname=paper_test user=<read-only role>`. Do not read `DB_*` environment variables. Do not call `get_connection()`, which falls back to the default environment and may point at production.
   - Parse the DSN and assert `dbname == 'paper_test'`, `host == '127.0.0.1'`, `port == 55432` before opening any connection.
3. **Read-only execution**:
   - Connect with `options="-c default_transaction_read_only=on -c statement_timeout=120000"`.
   - The SQL runs inside `BEGIN READ ONLY`.
   - Use a dedicated read-only role on the snapshot database if one is approved. Creating that role is a database change and needs approval; this report does not create it.

### 1.6 Procedure for loading an approved snapshot into paper_test (not executed)

Requires your explicit approval at each step that touches production data. Nothing here runs without it.

1. **Approval.** You approve one production read of `market_bars` for NIFTY 1m bars from 2026-07-01 to 2027-01-31.
2. **Export.** You, or a process you name, run a read-only export on the production system. Example shape:
   ```sql
   \copy (SELECT symbol, timeframe, bar_time, open, high, low, close, volume, volume_status, source, is_complete FROM market_bars WHERE symbol = 'NIFTY' AND timeframe = '1m' AND bar_time >= TIMESTAMPTZ '2026-07-01 00:00:00+05:30' AND bar_time < TIMESTAMPTZ '2027-02-01 00:00:00+05:30') TO 'nifty_1m_snapshot.csv' CSV HEADER
   ```
   Record the row count and a SHA-256 of the CSV at export time. Store the file outside the repository (scratchpad), since it is market data, not project source.
3. **Prepare paper_test.** Use the disposable rebuild procedure: drop and create `paper_test`, create the stub `instruments` table with NIFTY, and apply the `market_bars` DDL from `src/database/schema.sql` lines 14–35. Do not apply migrations 006–009 for this check; the D8 query does not need them.
4. **Load.** `\copy market_bars (symbol, timeframe, bar_time, open, high, low, close, volume, volume_status, source, is_complete) FROM 'nifty_1m_snapshot.csv' CSV HEADER`.
5. **Verify the load.** Row count and SHA-256 of the exported CSV must match the export record.
6. **Run the D8 query** (section 1.3) against paper_test only.
7. **Record and retain.** Save the aggregate output and the snapshot hash in `docs/research/evidence/`. Do not save bar-level data in the repository.
8. **Dispose.** Drop the snapshot data from paper_test when the evidence is accepted, or keep it only if you approve.

### 1.7 Limitations of the proposed evidence

- It shows where the pattern appears in stored data, not why. Zero-range bars may come from a data-source problem, a collector problem, or real market conditions. The research documents call it a data-quality issue; this query cannot distinguish those causes.
- `source` distinguishes historical from live bars only if the source labels are reliable. Only `kite_historical` is checked.
- The window is IST-based. Bars with an unexpected timezone would be misclassified; `bar_time` is TIMESTAMPTZ, so the conversion is exact, but it relies on the stored value being correct.
- Snapshot freshness: the data reflects the export time. Later backfills are not included.
- The query does not check the instruments table beyond the `'NIFTY'` symbol filter.
- No row-level output means the reviewer cannot inspect individual bars. A separate, approved, narrow query would be needed for that.
- Empty dates after the cut-off are ambiguous (no data versus no trading).

---

## 2. Calendar configuration audit (read-only)

### 2.1 Facts

- `git diff --stat`: 396 insertions and 3 deletions in `config/nse_calendar.json`.
- The three deleted lines are the template values at HEAD: `default_source` ("unverified template"), `verified_date_ranges: []`, and `entries: []`.
- The uncommitted working copy adds: a `default_source` stating verification from nseindia.com circulars with `verified_on=2026-12-09`; `verified_date_ranges` 2024-01-01 to 2026-12-31; and 53 entries, all `VERIFIED`.
- Unchanged keys: `schema_version`, `exchange`, `timezone`, `default_open` (09:15:00), `default_close` (15:30:00).
- Hashes: working copy SHA-256 `bb1e3b80dd9bc8bb145b561c8b21656a3e16386105518baea950805abc639690`; HEAD SHA-256 `b75cc21004e5ca55af782bf507ff70685288ec1b07bab4066382d57c4d03aa92`.

### 2.2 Effect of the uncommitted change

- **Session dates and times:** the change introduces every verified holiday, special and Muhurat entry. At HEAD, no date is verified, so the paper path refuses every session (fail closed). Accepting the working copy changes that for 2024–2026 only.
- **Verification:** every entry is marked `VERIFIED` by the file itself. The file records no verification method beyond text.
- **Provenance:** 23 of 53 entries have no traceable URL (D1 finding). The special-session notes include "direct URL unresolved" in their source fields.
- **Known conflict:** the 2026-11-08 Muhurat close is stored as 15:30. Press sources give 15:30 or 15:40; circular 149/2026 was not readable.

### 2.3 Would a fingerprint lock in unreviewed information?

Yes. A fingerprint of the working copy would bind any session's cutoff to content that:
- exists only as an uncommitted change;
- contains 23 entries labelled `VERIFIED` without a traceable source;
- can change silently, because Git does not track it until committed.

Fingerprinting the current file would therefore make an unreviewed state authoritative. A later correction would then refuse every restart, or, if the fingerprint is not checked, would change cutoffs without record.

### 2.4 What must be reviewed before a session configuration can be persisted

1. Each of the 23 entries without a URL: confirm the source, or mark it unverified and exclude it from paper sessions.
2. The 2026-11-08 Muhurat close time (15:30 versus 15:40) against the official circular text.
3. The DR-switchover notes for 2024-03-02 and 2024-05-18 (refused by D3 in any case).
4. Your decision whether and when the working copy is committed. Until then, the calendar identity used by the paper session should be a recorded hash of a named content version, not a Git-free state.
5. Canonicalisation: the fingerprint should be computed over a sorted-key JSON serialisation of the calendar content, so that whitespace changes do not alter it but content changes do.

No calendar entry, configuration value, or line of the file was changed in this stage.

---

## 3. Migration 010 readiness (source-level)

### 3.1 Triggers and constraints in migrations 007 and 008

- `paper_signals`, `paper_signal_decisions`, `paper_trade_events`: append-only triggers (UPDATE/DELETE) and TRUNCATE guards, all calling `paper_append_only_guard()`.
- `paper_positions`: terminal-row UPDATE/DELETE guard, TRUNCATE guard, and two deferred constraint triggers (`paper_abandonment_consistency`, `paper_position_transition_check`). Migration 008 adds `paper_record_transition` as an immediate row trigger and replaces the body of `paper_event_transition_check`.
- `paper_runner_state`: **no triggers** (migration 009 asserts this). It has a primary key on `session_date`, a foreign key to `instruments(symbol)`, and CHECK constraints on symbol, reconciliation state and run status. Migration 009 added two columns and an identity CHECK.
- `paper_append_only_guard()` (migration 007) raises `insufficient_privilege` for any UPDATE, DELETE or TRUNCATE. It is reusable for an immutable configuration table.

### 3.2 Repository and runner query patterns

- All runner and report queries against `paper_runner_state` name their columns explicitly (`runner.py` `_LOCK_SESSION`, `load_state`, `_ADVANCE_RUNNER`, `_RUNNER_STATE_BLOCKED`, `_RUNNER_STATE_HEALTHY`; `daily_report.py` `_RUNNER`). I found no `SELECT *` against it. Adding columns to `paper_runner_state` would therefore not break these queries.
- Writes to `paper_runner_state` are `INSERT ... ON CONFLICT (session_date) DO NOTHING` (first observation only), and `UPDATE` by `session_date`.
- The state row is created **lazily** at the first observation (`_LOCK_SESSION_INSERT` inside `process_observation`), not at session start. This matters for the design: a configuration row cannot be safely tied to the state row by foreign key unless the state row exists first.

### 3.3 Session restoration and restart paths

- `PaperSession.preflight` → `runner.load_state(session_date)` (read-only, no lock) → `_load_state` checks other-session positions, run status, and reconciliation state.
- `process_observation` locks the state row `FOR UPDATE` in each transaction.
- Nothing on the restart path reads or compares any session configuration today. A restart after a change of buffer or calendar would therefore resume silently with the constructor's cutoff. This is the gap that D5 closes.

### 3.4 Idempotency and conflicting configuration

Current behaviour: none. A second start for the same date with a different constructor cutoff would run without any check. The design must add:
- At session start, in one transaction: insert the configuration row with `ON CONFLICT (session_date) DO NOTHING`, then read it back and compare every persisted field with the values derived now. Any mismatch refuses the start.
- At restart: the same comparison, performed before the first observation is processed.

### 3.5 Recommended design for migration 010

Table `paper_session_configs` (additive; no existing table altered):

| Column | Type | Constraint |
|---|---|---|
| `session_date` | DATE | PRIMARY KEY |
| `symbol` | VARCHAR(30) | NOT NULL, CHECK `symbol = 'NIFTY'` |
| `session_open_at` | TIMESTAMPTZ | NOT NULL |
| `session_close_at` | TIMESTAMPTZ | NOT NULL, CHECK `session_close_at > session_open_at` |
| `eod_buffer_minutes` | INTEGER | NOT NULL, CHECK `eod_buffer_minutes > 0` |
| `eod_cutoff_at` | TIMESTAMPTZ | NOT NULL, CHECK `eod_cutoff_at = session_close_at - (eod_buffer_minutes * INTERVAL '1 minute')` and `eod_cutoff_at > session_open_at` |
| `calendar_content_sha256` | CHAR(64) | NOT NULL, CHECK lowercase hex |
| `calendar_entry_sha256` | CHAR(64) | NOT NULL, CHECK lowercase hex |
| `config_sha256` | CHAR(64) | NOT NULL, CHECK lowercase hex |
| `rule_version` | VARCHAR(32) | NOT NULL |
| `created_at` | TIMESTAMPTZ | NOT NULL DEFAULT NOW() |

Design choices:
- **No foreign key to `paper_runner_state`.** The state row is created lazily, so a foreign key would force the start step into a fixed order. The application checks that the configuration row exists before any state is used; the primary key prevents duplicates.
- **Immutability.** Attach the existing `paper_append_only_guard()` as an UPDATE/DELETE trigger and a TRUNCATE trigger, following the 007 pattern. A configuration must never change once written.
- **Database-side arithmetic check.** The CHECK on `eod_cutoff_at` lets the database verify the derivation independently of the application.
- **Migration precheck.** As migration 009 does, refuse to apply if `paper_runner_state` contains any row with `run_status = 'ACTIVE'`, because such rows would have no configuration and must not resume silently. On a clean paper_test rebuild the precheck passes.
- **Rollback file.** `DROP TABLE paper_session_configs` only. The guard function was created by 007 and must not be dropped by 010.

### 3.6 Verification scripts that may be affected

- `scripts/paper_007/verify_009.py` asserts that migration 009 adds exactly two columns to `paper_runner_state`. A new table does not change that count.
- `scripts/paper_007/catalog_check.py` asserts exact column, constraint and index sets for the named tables. A new table outside those names does not alter them. I did not verify whether any check scans the whole schema; this must be confirmed before implementation.
- A `verify_010` script following the 007 and 009 pattern is needed for the new table. This is part of the implementation stage.

---

## 4. Startup integration readiness (D7)

### 4.1 Current call graph

- `build_paper_runner_session` (`src/monitoring/paper_runner_startup.py`, line 109) takes no session date. It assembles the calendar, feed gate, and supervisor check, then constructs the runner at line 177:
  `PostgresPaperRunner(connection, cost_model=PointCostModel(), feed_gate=gate, clock=now_fn)`.
  It therefore does not pass `eod_cutoff`, and the runner uses `DEFAULT_EOD_CUTOFF` (15:10).
- Callers:
  - `src/monitoring/paper_runner_cli.py` (line 92): the accepted `--check` CLI. It does not run sessions, so the cutoff is irrelevant here.
  - `src/monitoring/paper_session_cli.py` (line 146): the C-stage session CLI. It resolves the session window before any database connection (C3), so the session date and calendar are known before startup.
  - `tests/test_paper_runner_startup.py` (line 129, and the `_run` harness): 21 tests.
- Other direct constructions of `PostgresPaperRunner` (not through startup) are in `scripts/paper_l1044/dry_run.py` (line 129) and many tests. Those keep their own cutoff and are not affected by a startup change.

### 4.2 The smallest safe additive change

1. **`paper_runner_startup.py`:** add one keyword-only parameter, `eod_cutoff: time | None = None`, and pass it to `PostgresPaperRunner` only when it is not None. When the argument is omitted, the call is byte-for-byte equivalent to the current behaviour.
2. **`paper_session_cli.py`:** after the window is resolved and the paper session configuration is validated (D4), pass the derived cutoff explicitly. Do not rely on the default on the session path.
3. **`paper_runner_cli.py`:** no change.
4. **Restart check:** not in startup. It belongs in `PaperSession.preflight`, reading `paper_session_configs` (D5), so that startup stays generic.

### 4.3 The fail-open risk and how to close it

With `None` as the default, any future caller that omits the argument silently gets 15:10. To close that, the session path should either:
- make the argument required by having `paper_session_cli` call a separate function, or
- have `paper_session_cli` assert after construction that the runner's cutoff equals the derived cutoff.

Recommendation: keep the optional default for the accepted `--check` path, and have the session CLI call a small wrapper that always passes the cutoff. This needs your decision (section 6).

### 4.4 Restart and recovery

- The runner's cutoff is per instance and is not persisted by the runner itself.
- A restart re-derives the cutoff from the same inputs and must match the stored configuration (D5). If it does not match, the session refuses before any observation.
- The runner's per-observation transaction is unchanged, so an interrupted run still resumes from the committed cursor.

### 4.5 Tests affected

- `tests/test_paper_runner_startup.py` (CRLF file, 21 tests, 2 DSN-gated): must pass unchanged, since the default preserves behaviour.
- `tests/test_paper_session.py` (22 tests): constructs the runner directly and asserts `eod_cutoff_at` is 15:10 (lines 196–198). Those assertions remain true for regular sessions under a 20-minute buffer.
- A new test is needed: a session with a non-default cutoff must refuse or exit at that cutoff, proven through observable behaviour (an EOD exit at the bar at the derived cutoff), not through a private attribute.

### 4.6 Line endings and hash capture

- `src/monitoring/paper_runner_startup.py` is CRLF (confirmed with `file`). Edits must preserve CRLF.
- Pre-change SHA-256 values, recorded now:

| File | SHA-256 |
|---|---|
| `src/monitoring/paper_runner_startup.py` | `eda14af3cf0cd41eb03f8090cbb3e003919d790e7e388b1e22b9d739b6b04e85` |
| `src/monitoring/paper_runner_cli.py` | `54ebc5fc1378ec52f591836ec5627a453c68f30e0fb785fc8e866ae3e0d43093` |
| `src/monitoring/paper_session_cli.py` | `661c823e08ca2c131b8e7ce420a2ec682301ee7cde633748cbcdb933704e2779` |
| `src/monitoring/paper_session.py` | `34b27604141a83e95debdfbd322d8a55672141ce9d9fba23ce17b9efb66faa4f` |
| `src/paper_trading/runner.py` | `e03279ff187b66404bf3c3046a652204a48d5fa87c96ebe17e89684ee6c75e73` |
| `tests/test_paper_runner_startup.py` | `9fb5eac04801af603fc41d5ee8f2538b038616dca1ae676b6995a8f87355b2e4` |

`src/monitoring/` is untracked in Git, so these hashes are the only record of the pre-change state.

---

## 5. Frozen-file and Git verification

- Frozen baseline: 54 of 54 hashes match (`scratchpad/baseline_frozen_hashes.txt`).
- Git HEAD: `17e3802`.
- No file was modified by this stage. Only read-only commands were run, plus creation of this report.
- Files touched by this stage: `docs/research/L10_4_5_E1R1_EVIDENCE_AND_IMPLEMENTATION_READINESS.md` (new).

---

## 6. Remaining decisions

1. **D8 execution:** approve, or decline, a single production read to produce the snapshot in section 1.6, and name who runs the export.
2. **Calendar commit:** decide whether the working copy of `config/nse_calendar.json` is committed, reviewed further, or reverted, before any fingerprint is taken. The 23 unresolved provenance entries and the 2026-11-08 close time must be addressed first.
3. **Calendar identity:** choose the canonical fingerprint basis (content JSON hash, plus the committed blob when committed).
4. **D5 table design:** confirm `paper_session_configs` with no foreign key, immutability via the existing guard, the ACTIVE-row precheck, and a `verify_010` script.
5. **D7 default:** keep the optional `None` default with a wrapper on the session path (recommended), or make the argument required everywhere.
6. **Special-session allow-list:** confirm the initial allow-list (currently none beyond the regular and Muhurat rule) and where it lives. It belongs in `config/paper_session.json` under D4.
7. **Ceiling value:** the 15:14 ceiling on anomaly dates is conditional on section 1 results.

---

## 7. Implementation dependencies and recommended order

Dependencies:
- The D8 result sets the anomaly ceiling used in D1 and the anomaly guard in the cutoff derivation.
- The calendar decision (section 6.2) must precede any fingerprint (D5).
- D4 config must exist before the cutoff can be derived.
- D5 must exist before the restart check, and before the session path passes a cutoff.
- D7 is needed before the session CLI can pass a cutoff to the runner.
- D6 remains deferred and is not a dependency.

Recommended order, to start only after your approval of each step:

1. Decide the calendar commit or review state (section 6.2) and the D8 snapshot approval (section 6.1).
2. Run the D8 procedure and record the evidence; finalise the anomaly ceiling (D1).
3. Build the pure paper-side module: config loader (D4), buffer validation, cutoff derivation with the anomaly ceiling, and the special-session allow-list. Unit tests only, with no database and no change to accepted or frozen files.
4. Add migration 010 (`paper_session_configs`) with its rollback and `verify_010`. Apply it to a freshly rebuilt `paper_test` only.
5. Add the session start and restart checks to `PaperSession` (insert-or-compare, refuse on mismatch).
6. Add the additive `eod_cutoff` parameter to `paper_runner_startup.py` (D7), with the L10.4.4 suite re-run.
7. Wire the derived cutoff through `paper_session_cli.py`, and run the matrix T01–T24 from the E1 report, plus the new startup test.
8. Run the full regression on a freshly rebuilt `paper_test`, re-check frozen hashes and HEAD, and append the results to the research report.
9. Defer D6 to a separate stage with a caller audit (including `session_integrity.py`, which checks `is_trading_day` before verification).

---

## 8. Recommendations

- Do not run the D8 query or any production read until you approve the snapshot procedure in section 1.6.
- Do not fingerprint the calendar until the working copy is reviewed and a commit decision is made (section 2.4).
- Implement D5 as a new immutable table rather than new columns on `paper_runner_state`. It avoids touching the lazy state-row lifecycle and every update path.
- Implement D7 as an optional parameter with the session path always passing a value explicitly.
- Keep migration 010 and all paper_test work strictly on the disposable rebuild.
