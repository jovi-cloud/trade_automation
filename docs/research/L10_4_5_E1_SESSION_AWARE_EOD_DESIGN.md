# L10.4.5 E1: Session-Aware EOD Exit Design

Status: design only. Nothing was implemented, no calendar entry or configuration was changed, no frozen file was modified, no database was touched, no paper session was run, and nothing was committed or pushed. Implementation needs separate approval after review.

Baseline: Git HEAD `17e3802`. The only file written in this stage is this report. `config/nse_calendar.json` keeps its pre-existing uncommitted modification.

---

## 1. Current behaviour (verified by reading code)

- `src/paper_trading/models.py`: `DEFAULT_EOD_CUTOFF = time(15, 10)`, with the comment "Same EOD cutoff used by the L9 backtest engine (avoids the 15:15-15:29 zero-range anomaly)".
- The paper engine uses one fixed cutoff for every date and every session type. Its three effects are:
  1. **Entry rejection:** an entry bar with time ≥ cutoff is rejected as `AFTER_EOD_CUTOFF` (`engine.py` ~L126; `incremental.py` ~L291).
  2. **EOD exit:** an open trade exits at the open of the first bar with time ≥ cutoff, reason `EOD` (`engine.py` ~L150; `incremental.py` `_exit_on_bar` ~L197).
  3. **Session finalisation:** `paper_session.py` sets `eod_cutoff_at = 15:10 IST` and `finalise_not_before = max(eod_cutoff_at, close_at)`. Finalisation waits for the later of the two, so it is already safe for sessions that close after 15:10.
- The runner receives the cutoff as a constructor argument with default `DEFAULT_EOD_CUTOFF` (`runner.py` ~L244, ~L256, passed to `observe_bar` ~L336). The engine already takes `eod_cutoff` as a parameter, so the engine logic does not need to change; only the value supplied at composition does.
- The calendar's session close (`NseMarketCalendar.get_session(...).close_at`) is not used by any EOD rule today.

## 2. Dependency map

### 2.1 Paper trading (affected by the design)

| Location | Use | Affected by session-aware cutoff |
|---|---|---|
| `src/paper_trading/models.py` L36 | `DEFAULT_EOD_CUTOFF` definition | Kept as the library default; not changed |
| `src/paper_trading/engine.py` ~L31, L110, L126, L150, L202 | parameter default; entry rejection; EOD exit loop; `simulate_paper_session` parameter | Value supplied by caller only |
| `src/paper_trading/incremental.py` ~L48, L194-198, L243, L291-300, L381-395 | `_exit_on_bar`; `observe_bar` parameter and default; entry rejection; EOD exit on entry bar | Value supplied by caller only |
| `src/paper_trading/runner.py` ~L79, L244, L256, L336 | constructor default; stored value; passed to `observe_bar` | Must receive the session cutoff |
| `src/paper_trading/__init__.py` L10, L25 | export of `DEFAULT_EOD_CUTOFF` | No change |
| `src/monitoring/paper_session.py` L22, L46, L98-102, L122 | finalisation window (`eod_cutoff_at`, `finalise_not_before`) | Must use the session cutoff; `finalise_not_before` should use close |
| `src/monitoring/paper_runner_startup.py` (accepted L10.4.4) | builds the runner; does not pass a cutoff today | Must pass the derived cutoff. **Accepted module: needs your approval to modify.** |
| `src/monitoring/paper_runner_cli.py` / `paper_session_cli.py` | CLI entry points | Possibly a buffer argument; needs your approval if added |

### 2.2 Backtest (must not change)

| Location | Use |
|---|---|
| `src/backtest/models.py` L42, L80 | `BacktestConfig.eod_cutoff = time(15, 10)`, serialised |
| `src/backtest/data_loader.py` L78, L131-139 | excludes sessions missing 1m bars through the cutoff |
| `src/backtest/engine.py` L71, L105 | passes cutoff to risk and execution |
| `src/backtest/execution.py` L161-163 | EOD liquidation |
| `src/backtest/risk.py` L18, L27 | `can_enter` rejects at or after cutoff |
| `tests/test_backtest_engine.py` ~L131-452 | many fixed 15:10 assertions |

The L9 backtest is a research result. A paper-only change must not alter it. Any change that touches `src/backtest` is out of scope for E1.

### 2.3 Tests and documentation

- Tests that assert 15:10 for regular sessions and stay valid under the design: `tests/test_paper_trading_engine.py` (L131-153), `tests/test_paper_incremental.py` (L52, L164-167), `tests/test_paper_daily_report_integration.py` (L13, L49, `LAST_MINUTE = 355`), `tests/test_paper_session.py` (L196-198).
- Documentation that states 15:10 as a fixed rule: `docs/research/L10_4_PAPER_TRADING_SHADOW_ENGINE.md` L37, L44; `docs/research/L10_4_PERSISTENT_WORKFLOW_ARCHITECTURE.md` L297, L320; `docs/research/L10_4_1_INCREMENTAL_NIFTY_PAPER_RUNNER_REPORT.md` sections 15, 18, 19. Each needs an update note if the design is approved.
- `docs/research/L10_4_REMEDIATION_PLAN.md` L166 and `docs/research/L8_13_*` record the 15:15–15:28/29 zero-range anomaly. This is the reason the 15:10 value was chosen.

## 3. Findings that drive the design

### 3.1 Stored sessions that the fixed cutoff handles badly

| Date | Type | Window (IST) | Behaviour under fixed 15:10 |
|---|---|---|---|
| 2024-11-01 | MUHURAT | 18:00–19:00 | Every bar is after the cutoff, so every entry is rejected (`AFTER_EOD_CUTOFF`). The session can never trade. |
| 2025-10-21 | MUHURAT | 13:45–14:45 | Entries after 15:10 are impossible, but no bar reaches 15:10, so no `EOD` exit fires before the session closes at 14:45. An open trade is left to the data-end path. I did not trace that path in this stage. |
| 2026-11-08 | MUHURAT | 14:20–15:30 | The cutoff falls inside the session. Entries and exits from 15:10 to 15:30 are treated as post-cutoff. |
| 2024-03-02, 2024-05-18 | SPECIAL (DR switchover) | 09:15–12:30 with a break 10:00–11:30 | Stored as one window. The break is not representable. |
| 2025-02-01, 2026-02-01 | SPECIAL (Budget) | 09:15–15:30 | Unchanged by a 15:10 cutoff. |

### 3.2 The zero-range anomaly covers the 2026 Muhurat date

- L8.13 records `O = H = L = C` bars at 15:15–15:28/29 IST from 2026-08-03 through 2026-12-04.
- **2026-11-08 (the Muhurat session) is inside that window.** So for that date, a cutoff later than 15:14 would let anomaly bars through as trade bars. This applies regardless of how the cutoff is derived.
- The anomaly end date is taken from the research documents and was not checked against the database in this stage. Dates after 2026-12-04 are unknown.

### 3.3 The gap recorder would misreport a split session

C2 records any missing interval between processed bars as `CANDLE_GAP`. For a session with a break (10:00–11:30), the break would be recorded as a data gap. That is incorrect. Split sessions must be refused, or the break must be modelled, before the gap recorder is used on them.

### 3.4 The calendar returns trading hours for unverified dates

- `get_session(2027-01-04)` returns `session_type=UNKNOWN`, `is_verified=False`, `is_trading_day=True`, with default hours 09:15–15:30.
- The paper path is fail-closed because `resolve_session_window` checks verification first (`SESSION_UNVERIFIED`, covered by tests). Any other caller that trusts `is_trading_day` alone would treat 2027 weekdays as trading days.
- `src/market_data/calendar.py` is a frozen file (L6). Fixing this needs your approval.

### 3.5 The calendar default close must not be used as a cutoff fallback

`default_close = 15:30` exists in the calendar. If a session entry lacks `close_time`, a fallback to the default would make a cutoff look valid when the session is actually undefined. The design forbids that fallback (see section 5.3).

### 3.6 The calendar schema has no multiple windows

Each entry has one `open_time` and one `close_time`. Split sessions cannot be stored.

## 4. Proposed architecture

### 4.1 Derivation

```
eod_cutoff = session.close_at - EOD_BUFFER
```

- `session` is a verified calendar session for the requested date.
- `EOD_BUFFER` is an explicit, approved configuration value (decision D1). It is not hard-coded and has no silent default.
- The derived cutoff is passed to the runner through the existing `eod_cutoff` parameter. Engine logic is unchanged.
- Pure function (proposed location: `src/monitoring/paper_session.py`, new function `session_eod_cutoff`). It has no I/O.
- The paper trading package keeps `DEFAULT_EOD_CUTOFF` for library callers and existing tests. Its value does not change.

### 4.2 Buffer evaluation (not chosen arbitrarily)

| Buffer | Derived cutoff, regular session (close 15:30) | Assessment |
|---|---|---|
| 0 min | 15:30 | Rejected. Anomaly bars at 15:15–15:29 would be trade bars. |
| 10 min | 15:20 | Rejected. Anomaly bars at 15:15–15:19 would be trade bars. |
| 15 min | 15:15 | Rejected. The first post-cutoff bar is the first anomaly bar; the EOD exit would fill on an anomaly bar. |
| **20 min** | **15:10** | **Recommended.** Reproduces the accepted 15:10 value exactly for regular sessions, and keeps the exit bar before the 15:15 anomaly start. |
| 30 min | 15:00 | Valid, but changes every regular session without evidence that it is needed. |

Why 20 minutes: 20 minutes is the gap between the close (15:30) and the accepted cutoff (15:10). It is the smallest buffer that keeps the EOD exit bar strictly before the documented anomaly start at 15:15. Any buffer from 16 to 20 minutes gives the same regular-session cutoff at minute resolution, so the choice is a rounding decision, not a data-driven one.

**Limit:** the anomaly start is the only data-derived constraint. The buffer is a design choice that reproduces the accepted value; it is not independently validated against exchange practice.

### 4.3 Muhurat and special sessions

With a 20-minute buffer:

| Session | Window | Derived cutoff | Consequence |
|---|---|---|---|
| 2024-11-01 MUHURAT | 18:00–19:00 | 18:40 | Entries become possible in the session. Fixes the all-rejected defect. |
| 2025-10-21 MUHURAT | 13:45–14:45 | 14:25 | EOD exit fires before the 14:45 close. Fixes the no-EOD-exit defect. |
| 2026-11-08 MUHURAT | 14:20–15:30 | **15:10** | Same as today. The cutoff is still before the close, and the buffer keeps it clear of the anomaly. |
| Budget specials | 09:15–15:30 | 15:10 | Unchanged. |

**The 2026-11-08 result needs your decision (D2).** The design fulfils your concern on the other sessions, but on 2026-11-08 the session still ends 20 minutes after the cutoff. Options for that date:

- **A (recommended): keep the buffer.** Cutoff 15:10. The session is effectively 14:20–15:10 for trades. The last 20 minutes are not used.
- **B: shorter buffer for Muhurat.** Any value still must keep the cutoff at or before 15:14 on that date, because the anomaly covers it. So the cutoff can be at most 15:14 unless anomaly bars are excluded.
- **C: exclude anomaly bars on 2026-08-03..2026-12-04.** Requires a new data-quality rule. Larger change; not recommended for E1.

### 4.4 Split sessions and intraday breaks

- Calendar windows must be a list: `windows = [(open, close), ...]`, sorted, non-overlapping, all inside the session.
- Cutoff = last window close − buffer.
- Entries are allowed only inside windows. Exits follow the same cutoff.
- A break between windows is not a gap. The gap recorder must use windows, not a continuous interval.
- A position that is open across a break keeps its state. There are no bars during the break, so no exit occurs there.

**Recommendation for E1:** refuse split sessions fail-closed for now. No future split session is in the calendar. Implementing windows requires a calendar schema change (section 6) and a change to a frozen module. Refusal is safe and needs no schema change.

## 5. Safety rules (fail-closed)

### 5.1 Refuse to start the session when:

1. The date is not verified, or falls on a weekend or holiday (existing C3 rules).
2. The session has no `close_time`, or the close is not after the open.
3. The buffer is missing, not a positive whole number of minutes, or is too large for the session. The minimum derived cutoff must be after the open.
4. The derived cutoff is later than 15:14 IST on any date inside the anomaly window (2026-08-03..2026-12-04), unless the anomaly-exclusion option (C) is approved. This is the anomaly-start guard.
5. The session is a split session (until windows are supported).
6. The calendar file fails validation at load time.

### 5.2 Running session

- The calendar is loaded once at startup. It is not re-read during the run.
- The cutoff is fixed for the session. It is not recomputed per bar.
- If the cutoff cannot be derived, the session does not start. There is no mid-session fallback.

### 5.3 Forbidden fallbacks

- Never use `default_close` (15:30) when `close_time` is missing.
- Never use `DEFAULT_EOD_CUTOFF` for a session whose derived cutoff exists. The fixed value is used only for library callers that do not pass a session.
- Never treat `is_trading_day=True` for an unverified date as trading.

## 6. Schema implications

### 6.1 Calendar schema (multiple windows)

- Current: `schema_version = 1`; one `open_time` and `close_time` per entry.
- Multiple windows need `schema_version = 2` with an optional `windows` list per entry. Version 1 entries keep working through their single open and close.
- This touches `src/market_data/calendar.py` (frozen, L6) and `config/nse_calendar.json`. **Both need your approval.** E1 recommends deferring windows (section 4.4).

### 6.2 Persisted session cutoff

- The cutoff used at start should be stored with the session, so a restart can prove it used the same value.
- The current `paper_runner_state` has no such column. Adding one needs a new migration (proposed `010_...`). **Needs your approval.**
- Without a migration: the cutoff is recomputed at restart from the calendar and the buffer config. A changed buffer or calendar between stop and restart would then change the cutoff silently. This is a real weakness; I recommend the migration.

### 6.3 Buffer configuration

- Proposed location: a single explicit key in a paper-session configuration. Its exact location is a decision (D4).
- No migration is required for the configuration itself.

## 7. Backward compatibility

- **Production:** none. No live paper session has run, and nothing is in production. The paper database is disposable.
- **Regular sessions:** with a 20-minute buffer, the derived cutoff is 15:10 for every regular session. The behaviour, the tests, and the evidence are unchanged.
- **Engine and library callers:** `DEFAULT_EOD_CUTOFF` and the engine defaults are kept. Existing engine tests pass without change.
- **Backtest (L9):** unchanged. Its own 15:10 config stays. E1 does not touch `src/backtest`.
- **Existing paper_test data:** test rows created by C1–C4 use dates that resolve to regular sessions, so their results are unchanged. This must be confirmed by the regression run at implementation time.

## 8. Restart and recovery

- At restart the cutoff is derived again. It must equal the cutoff used at start. With the persisted cutoff (6.2) this is checked. Without it, the check is only on unchanged inputs.
- A restart after the cutoff bar was processed: the EOD exit is already committed, and the runner's duplicate check prevents a second exit.
- A restart before the cutoff: the runner resumes from the cursor and reaches the same EOD exit at the same bar.
- Crash during the EOD exit: the exit runs in one transaction (existing runner behaviour). Either the exit commits with its cursor, or neither does.
- Changed calendar or buffer between stop and restart: refuse to start with a clear reason. Requires the persisted cutoff (6.2).

## 9. Deterministic test matrix

All scenarios use fixed dates and fixed bars. Expected values are derived from the rules above.

| ID | Scenario | Expected |
|---|---|---|
| T01 | Regular 2026-12-07, close 15:30, buffer 20 | cutoff 15:10 |
| T02 | Buffer 0 on a date in the anomaly window | refused (anomaly guard) |
| T03 | Buffer 15 on a date in the anomaly window (cutoff 15:15) | refused (anomaly guard) |
| T04 | Buffer 20 on 2026-11-08 MUHURAT 14:20–15:30 | cutoff 15:10; entry at 15:09 accepted; entry at 15:10 rejected |
| T05 | 2025-10-21 MUHURAT 13:45–14:45, buffer 20 | cutoff 14:25; open trade exits at the 14:25 bar open with `EOD` |
| T06 | 2024-11-01 MUHURAT 18:00–19:00, buffer 20 | cutoff 18:40; entry at 18:00 accepted |
| T07 | 2025-02-01 SPECIAL 09:15–15:30 | cutoff 15:10 (unchanged) |
| T08 | 2024-03-02 DR split 09:15–12:30 with break | refused (split not supported) |
| T09 | Break 10:00→11:30 in a bar stream | no `CANDLE_GAP` recorded (only once split is supported) |
| T10 | 2026-01-26 holiday | refused before any cutoff is derived |
| T11 | Saturday/Sunday non-special date | refused |
| T12 | 2027-01-04 (unverified) | refused `SESSION_UNVERIFIED`; calendar `is_trading_day=True` documented as not a gate |
| T13 | Entry with `close_time` missing | refused; `default_close` not used |
| T14 | Close not after open | refused |
| T15 | Buffer missing, zero-negative, non-integer, or larger than the session | refused |
| T16 | Restart before cutoff, same inputs | identical cutoff; resumes; one `EOD` exit |
| T17 | Restart after cutoff bar was committed | no second exit; no duplicate event |
| T18 | Bar at cutoff−1 min vs cutoff | entry at cutoff−1 accepted; at cutoff rejected; exit at cutoff bar open |
| T19 | Restart with changed buffer or calendar (with persisted cutoff) | refused |
| T20 | Regression: regular sessions, existing seeds in `test_paper_incremental` | results identical to `DEFAULT_EOD_CUTOFF` |
| T21 | Backtest suite (`tests/test_backtest_engine.py`) | unchanged, all pass |
| T22 | Finalisation | `finalise_not_before` = close (not cutoff) |
| T23 | Cutoff is timezone-aware IST | `utcoffset` = +05:30 |
| T24 | Muhurat 2026-11-08 with buffer 15 | refused (anomaly guard) |

Each implementation step must run the focused suite and the full regression on a freshly rebuilt disposable `paper_test`. Frozen hashes and the Git HEAD are verified before and after.

## 10. Decisions that still require your approval

- **D1. Buffer value.** Recommended: 20 minutes, as an explicit configuration key with no default. Alternatives are rejected in section 4.2 except 30 minutes, which changes regular sessions without evidence.
- **D2. The 2026-11-08 Muhurat session.** Recommended: option A (cutoff 15:10; the last 20 minutes unused). Options B and C are in section 4.3.
- **D3. Split sessions.** Recommended: refuse fail-closed for now; defer calendar windows. Implementing windows needs a calendar schema change and a frozen-file change.
- **D4. Where the buffer lives.** A paper-session configuration key is proposed. Confirm the file or argument.
- **D5. Persisted session cutoff (migration 010).** Recommended: yes, to make restart checks robust. Needs your approval for the migration.
- **D6. Calendar fail-open in `get_session`.** The frozen calendar returns `is_trading_day=True` for unverified dates. Recommended: a separate, approved fix in the frozen calendar, or a documented rule that all callers check `is_verified`.
- **D7. Accepted module change.** `paper_runner_startup.py` must pass the derived cutoff. It is an accepted L10.4.4 module. Confirm that a change there is acceptable.
- **D8. Anomaly end date.** The anomaly window ends 2026-12-04 in the research documents. Confirm whether it should be checked against the database before implementation.

## 11. Recommendation

1. Approve a session-relative cutoff: `close − 20 minutes`, configured explicitly, with a fail-closed refusal on every condition in section 5.1.
2. Keep the 2026-11-08 Muhurat session at cutoff 15:10 (option A), because the anomaly makes any later cutoff unsafe for that date.
3. Refuse split sessions until windows are approved; defer the calendar schema change.
4. Approve migration 010 to persist the session cutoff, so restarts can prove consistency.
5. Keep the backtest and the frozen calendar unchanged in this stage. Raise the calendar fail-open (D6) as its own item.

Expected effect on regular sessions: none. The derived value equals the accepted 15:10. The change matters for the 2024-11-01 and 2025-10-21 Muhurat sessions, which the fixed cutoff handles incorrectly.

## 12. Limitations of this design

- Exchange practice for Muhurat cutoffs is not verified against an official NSE document. The 20-minute buffer is a design choice that reproduces the accepted value.
- The anomaly window is taken from research documents. It was not checked against the database in this stage.
- The data-end exit path for trades open at session close was not traced in this stage.
- No live paper session or real data run was performed. The design is tested only on fixed fixtures.
