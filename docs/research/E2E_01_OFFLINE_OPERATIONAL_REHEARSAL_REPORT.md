# E2E-01 Offline Operational Rehearsal Report

Status: offline rehearsal complete, including the targeted acceptance-gap closure (section 12). Evidence is unit-level and in-memory integration only. No live, database or broker verification was performed.

## 1. Scope and safety

Strictly offline. Not performed: Kite authentication or API calls, live market data, the production collector, broker orders, connections to `trading_desk` or `paper_test`, migrations, loading `.env`, production writes, commits, pushes.

Synthetic inputs only. Every synthetic configuration is labelled `SYNTHETIC_TEST` and is not an owner-approved limit. Production-like settings are not invented; the missing ones fail closed.

## 2. Architecture and integration paths exercised

| Stage | Real component used | Path |
|---|---|---|
| A Startup | `DeskConfig`, `DeskRuntime.start` | config validation, health and feed checks, mode selection |
| B Synthetic data | `SyntheticUnderlyingFeed`, `SyntheticOptionsFeed`, `_bars` (5m, complete), `_quote` (bid/ask/volume/quote time) | feeds to `DeskRuntime.evaluate` |
| C Intelligence | `options_engine.underlying.assess_underlying` (bias), via `pipeline.run_workflow` | bias to candidate |
| D Evaluation | `options_engine.engine.evaluate_chain`, `size_selected` | contract selection, quote freshness, OI ranking, rejection |
| E Risk and admission | `pipeline.run_workflow` to `OptionsPaperService.admit` | sizing, per-trade risk, daily trade count, stop validation, admission |
| F Paper lifecycle | `OptionsPaperService.mark` / `_close`, `InMemoryOptionsPaperRepository`, `daily_report` | stop, target, EOD exits; ENTRY and EXIT journal |
| G Health gates | `collector_view_for` (real `CollectorStatusSource`), `reconciliation_view`, real `NiftyHistoricalReconciler` with a calendar | `_health_gates` at admission time |
| G' Snapshot freshness | `DeskRuntime.evaluate` snapshot age check | whole-cycle block on stale snapshot |
| H Shutdown and recovery | `DeskRuntime.shutdown` / `start` / `recover`, `MemoryStore`, reconciler restart on a shared fake store | state save, restore, catch-up, re-evaluation |
| I Journal | `daily_report`, repository events | consistency checks |

The rehearsal calls the actual `DeskRuntime.evaluate` entry point and the actual reconciler methods. It does not reimplement component logic.

## 3. Initial rehearsal scenarios (20 tests)

All in `tests/test_offline_operational_rehearsal.py`. Unchanged by the completion work.

| Scenario | Test | Result |
|---|---|---|
| A synthetic config labelled and complete | `test_synthetic_config_is_labelled_and_complete` | OK |
| A production-like missing settings fail closed | `test_production_like_missing_owner_settings_fail_closed` | OK: MONITOR_ONLY, `DESK_NOT_TRADING`, no trade |
| C bullish context gives CE | `test_bullish_context_admits_a_ce_candidate` | OK |
| C bearish context gives PE | `test_bearish_context_admits_a_pe_candidate` | OK |
| C neutral context gives no candidate | `test_neutral_context_creates_no_candidate` | OK |
| D stale option quote rejected | `test_stale_option_quote_is_rejected_not_admitted` | OK |
| E quantity is whole lots of contract lot size | `test_admitted_quantity_is_whole_lots_of_the_contract_lot_size` | OK |
| F stop-loss exit, one EXIT event | `test_stop_loss_exit_writes_one_exit_event` | OK |
| F target exit | `test_target_exit` | OK |
| F end-of-day exit | `test_end_of_day_exit` | OK |
| F daily report agrees with closed trade | `test_daily_report_agrees_with_closed_trade` | OK |
| G collector UNKNOWN blocks admission | `test_collector_unknown_blocks_admission` | OK |
| G reconciliation UNKNOWN blocks admission | `test_reconciliation_unknown_blocks_admission` | OK |
| G calendar coverage UNKNOWN blocks (real reconciler) | `test_calendar_coverage_unknown_blocks_admission_from_real_reconciler` | OK |
| G stale underlying blocks | `test_stale_underlying_data_blocks_admission` | OK: `STALE_DATA` |
| G daily loss breach blocks | `test_daily_loss_limit_breach_blocks_admission` | OK |
| G open position keeps stop protection when collector goes UNKNOWN | `test_open_position_keeps_stop_protection_when_collector_goes_unknown` | OK |
| H restart restores position, never re-admits | `test_restart_restores_position_and_never_readmits` | OK |
| H recovery after health failure does not admit | `test_recovery_after_health_failure_does_not_admit` | OK |
| I one ENTRY and one EXIT per trade, no duplicate admission or exit | `test_full_session_journal_has_one_entry_and_one_exit_per_trade` | OK |

## 4. Targeted acceptance-gap scenarios (9 tests, section 12)

| Gap | Test | Result |
|---|---|---|
| 1 Per-trade risk limit | `GapA_PerTradeRiskLimit.test_trade_exceeding_synthetic_per_trade_risk_is_blocked_with_no_position_or_entry` | OK: synthetic per-trade risk 60 is below one lot (about 65.5); lots 0, no position, no ENTRY |
| 2 Maximum trades per day | `GapB_MaxTradesPerDay.test_permitted_trades_admitted_then_one_more_blocked_with_consistent_journal` | OK: 2 admitted and exited, the 3rd refused; 2 ENTRY, 2 EXIT, `journal_consistent` |
| 3a Open interest, valid | `GapC_OpenInterest.test_valid_open_interest_ranks_the_higher_oi_contract_first` | OK: higher-OI contract ranks first, no rejections |
| 3b Open interest, insufficient | `GapC_OpenInterest.test_insufficient_open_interest_is_ranked_lower_not_rejected` | OK: low OI stays an eligible candidate, no rejection |
| 3c Open interest, unavailable | `GapC_OpenInterest.test_unavailable_open_interest_is_renormalised_not_scored_as_zero` | OK: score above zero, rationale says weight redistributed, no rejection |
| 3d Open interest through runtime | `GapC_OpenInterest.test_runtime_admits_on_valid_open_interest_chain` | OK: admitted on the higher-OI contract |
| 4 Snapshot-level staleness | `GapD_SnapshotLevelStaleness.test_stale_snapshot_blocks_admission_and_open_position_stays_monitored` | OK: `STALE_DATA` block; position open; no second ENTRY; stop still exits |
| 5a Reconciliation gap, restart, catch-up | `GapE_ReconciliationCatchUpAfterRestart.test_gap_survives_restart_catch_up_restores_gate_and_nothing_is_admitted` | OK: run 1 unresolved and unhealthy; restarted reconciler catches up; `caught_up` and healthy; desk starts `TRADING` with no trade |
| 5b Reconciliation gap persists after restart | `GapE_ReconciliationCatchUpAfterRestart.test_unresolved_gap_after_restart_keeps_admission_blocked` | OK: unresolved gap after restart keeps desk out of `TRADING` |

### 4.1 Defect found and corrected (gap 3)

The open-interest tests exposed a real defect. `OptionQuote` (in `operational_risk/option_sizing.py`) defines `open_interest`, but the engine's candidate builder read only `ChainRow.open_interest`. Open interest set on a quote was silently dropped and scored as unavailable.

Correction, in `src/options_engine/engine.py`, the candidate-field builder:

```python
open_interest=row.open_interest if row.open_interest is not None else (q.open_interest if q else None),
```

The row-level value still takes precedence. The ranking weights, normalisation and rejection policy are unchanged. Regression coverage is `GapC_OpenInterest` (the valid-OI and runtime tests fail without the fix). No production code yet sets open interest on any quote or row, so this changes no live behaviour.

### 4.2 Existing open-interest policy (observed, not changed)

- Open interest is a ranking component with weight 0.15.
- Unavailable open interest is dropped and the remaining weights renormalised; it is never scored as zero.
- Low open interest lowers the score. It does not reject a contract. No open-interest rejection threshold exists, and none was invented.

## 5. Commands and results

```
./.venv/Scripts/python.exe -B -m unittest tests.test_offline_operational_rehearsal
  Ran 29 tests ... OK

./.venv/Scripts/python.exe -B -m unittest tests.test_options_engine tests.test_options_pipeline tests.test_options_paper tests.test_desk_ops tests.test_offline_operational_rehearsal tests.test_kite_reconciler tests.test_reconciliation_ledger tests.test_reconciliation_calendar_coverage tests.test_options_admission_atomicity tests.test_options_exit_atomicity
  Ran 244 tests ... OK

./.venv/Scripts/python.exe -B -m unittest discover -s tests -p "test_*.py" -t .
  Ran 1364 tests ... OK (skipped=82)
```

Counts across milestones: initial rehearsal baseline 1335 tests OK, plus 20 initial rehearsal tests = 1355 OK; plus 9 targeted tests = 1364 OK. Skipped remains 82 throughout.

## 6. Files changed in this milestone

- Modified: `src/options_engine/engine.py` (one line: quote-level open-interest fallback, section 4.1).
- Modified: `tests/test_offline_operational_rehearsal.py` (initial 20 tests plus 9 targeted tests).
- Modified: `docs/research/E2E_01_OFFLINE_OPERATIONAL_REHEARSAL_REPORT.md` (this report).

Earlier milestone changes remain uncommitted, as before. Nothing has been committed or pushed.

## 7. Defects discovered and corrections

1. **Open interest silently dropped (production, fixed):** section 4.1. Smallest correction: one fallback expression in the engine candidate builder, covered by regression tests.
2. **Test-harness footgun (not changed):** `_runtime` in `tests/test_desk_ops.py` replaces a `None` collector or reconciler with a healthy default. The UNKNOWN tests use explicit no-evidence inputs instead. The shared helper was left unchanged to avoid touching accepted tests.
3. **Own draft errors (initial rehearsal, corrected):** UNKNOWN inputs not actually applied, and a tightened daily ceiling that blocked the first trade.

## 8. Safety gate results

| Condition | Expected | Observed |
|---|---|---|
| Healthy synthetic feeds | evaluate normally | ADMITTED (CE and PE) |
| Stale underlying | admission blocked | `STALE_DATA` |
| Stale snapshot (whole cycle) | admission blocked, position monitored | `STALE_DATA`; position open; stop exits |
| Stale option quote | candidate rejected | not admitted, no position |
| Collector UNKNOWN | admission blocked | `HEALTH_GATE_BLOCKED` |
| Reconciliation UNKNOWN | admission blocked | `HEALTH_GATE_BLOCKED` |
| Calendar coverage UNKNOWN | admission blocked | `HEALTH_GATE_BLOCKED` (real reconciler) |
| Unresolved reconciliation gap after restart | admission blocked | desk not `TRADING` |
| Daily loss breached | admission blocked | refused; one ENTRY only |
| Per-trade risk exceeded | admission blocked | refused; no position, no ENTRY |
| Max trades per day reached | admission blocked | refused; no ENTRY; journal consistent |
| Missing risk configuration | admission blocked | `DESK_NOT_TRADING`, MONITOR_ONLY |
| Open position during health failure | keep monitoring | on_mark still active |
| Stop during health failure | exit operational | `STOP_PREMIUM` exit |

## 9. Journal consistency

- Each admitted trade has exactly one ENTRY event (tested, including the two-trade session).
- Each closed trade has exactly one EXIT event; repeated marks after exit add none (tested).
- A rejected, blocked or refused candidate never becomes an open position or writes ENTRY (tested: per-trade risk, max trades, daily loss, stale snapshot).
- Duplicate admission refused after a trade and after restart (tested).
- `daily_report` reports `journal_consistent=True`, `trades_closed` matching the closed records, and a realised net P&L (tested).

## 10. Verification tiers

| Tier | Evidence in this milestone |
|---|---|
| Unit tests | Pure component tests (full discovery, 1364 OK) |
| In-memory integration | Rehearsal: real `DeskRuntime`, options workflow, sizing, in-memory paper repository, real collector status reader, real reconciler |
| Fake PostgreSQL | Reconciler restart and catch-up on a shared fake store (`FakeRepo`, `FakeDbConnection`); atomicity suites (17 admission, 14 exit). Fake transactional behaviour, not a real server. |
| Real PostgreSQL | **Not performed.** No approved isolated target exists. |
| Live market | **Not performed.** |

Nothing in this report describes synthetic or fake verification as live or production verification.

## 11. Remaining unverified items and blockers

Unverified:
- **Open interest from any real source:** no production code sets open interest; the Kite options feed is not enabled. The OI scenarios use synthetic values only.
- **Open-interest policy itself:** no rejection threshold exists. Whether low OI should ever exclude a contract is an owner decision, not tested here.
- **Reconciliation restart on a real database:** the restart scenario uses fake database semantics. The recovery workflow against real PostgreSQL is unverified.
- **Reconciliation sweep against real Kite history:** not exercised.
- **Collector:** the collector is a status file written by the test, not a running process.
- **Real database writes and locking:** covered only by fake transactional tests.

Remaining blockers for live activation:
1. **Calendar coverage ends 2026-12-31.** From 2027-01-01 the reconciler reports coverage UNKNOWN and blocks new admissions until the owner extends the verified range.
2. Owner-approved values are still missing and are not invented: collector evidence age, stop freshness bound, risk ranges, cost per lot, contract specifications, and any open-interest policy.
3. Real PostgreSQL verification of migration 010 and the atomicity paths, against an approved isolated database target.
4. Kite authentication (planned for Monday) and an enabled options feed carrying open interest.
5. Owner approval to commit the accumulated uncommitted changes.
6. Deployment note: collector status records written before the calendar-coverage change lack the new key and read as UNKNOWN until the collector restarts on the new code.

## 12. Targeted acceptance-gap closure: summary

Gaps closed in `tests/test_offline_operational_rehearsal.py`: per-trade risk (1), max trades per day (1), open interest valid, insufficient and unavailable (4, including the runtime admission), snapshot-level staleness with open-position monitoring (1), reconciliation catch-up after restart with recovery not admitting (2). One real defect fixed (section 4.1). Full pure regression 1364 OK, skipped 82.
