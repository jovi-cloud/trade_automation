# M14 — End-to-End NIFTY Options PAPER Trading Lifecycle

**Status:** PASS  
**Scope:** Simulated PAPER lifecycle only. No broker orders, no LIVE execution, no production Postgres, no live Kite during implementation/tests, no git commit/push.  
**Date:** 2026-04-16

---

## Architecture audit

### What already worked

| Area | Components | Notes |
|------|------------|-------|
| DeskRuntime | `src/desk_ops/runtime.py` | `start` / `evaluate` / `on_mark` / `recover` / `shutdown`; TRADING vs MONITOR_ONLY |
| Candidate evaluation | `src/options_engine/pipeline.py`, `engine.py`, `underlying.py` | Bias → chain → size → admit |
| Deterministic risk | `src/operational_risk/option_sizing.py` | Fail-closed sizing; LLM cannot approve |
| PAPER admission / marks / exits | `src/options_paper/service.py` | `admit`, `mark`, stop/target/EOD, P&L, journal events |
| SQLite durability | `src/options_paper/sqlite_repository.py` | Sessions, crash/resume, observations |
| Continuous controller | `src/desk_ops/continuous.py` | Mark-then-evaluate loop; crash vs graceful |
| Replay / fixtures | `src/desk_ops/replay.py` | Synthetic observation scenarios |
| Reporting | `daily_report`, `src/desk_ops/analytics.py`, dashboard | Gross / costs / net |
| M13 options gate | `options_market_gate.py`, `KiteOptionsFeed.assess` | Fail-closed before `run_workflow` |

**Persistence for M14:** SQLite paper journal (and in-memory for unit tests). Postgres options paper remains draft-only — not used.

### Partially implemented (pre-M14 gaps)

1. **Open-contract mark matching** — `KiteLiveObservationSource` / `latest_valid_observation` preferred ATM CE, not necessarily `ledger.open.symbol`.
2. **Coherent M14 lifecycle observability** — phases not named in one place.
3. **Consolidated failure matrix** — behaviors existed across modules; not one M14 proof suite covering cases 1–18 with M13 gate + SQLite.

### Missing for a complete lifecycle (pre-M14)

- Contract-scoped observation for open PAPER marks (fixed in M14).
- ContinuousSession guard rejecting symbol-mismatched marks (fixed in M14).
- Thin lifecycle snapshot helper for reports/tests (added).
- Focused M14 evidence suite (added).

### Integration boundaries (unchanged)

```
OptionsLiveFeed / Synthetic feeds
        → DeskRuntime.evaluate (M13 assess when present)
        → pipeline.run_workflow → OptionsPaperService.admit
        → ContinuousSession / on_mark → exit + P&L
        → SQLite journal → daily_report
```

**Existing paper execution consumes M13 validated output without bypassing health gates** when admission goes through `DeskRuntime.evaluate` (ContinuousSession already does). Direct `ledger.admit` / raw `run_workflow` outside runtime remains out of bounds for M14 wiring.

### Safety controls that must remain unchanged

- PAPER only; `orders_placed=0`; CLI live continuous remains refused.
- Deterministic risk / stop validation; no LLM override.
- Collector + reconciliation gates; incomplete owner config → MONITOR_ONLY.
- Options market gate blocks admission; does not force-close open positions.
- No production DB / migrations / secrets inspection.

**Blockers found:** None that require unsafe workarounds. Live CLI continuous wiring remains deferred (intentional).

---

## Existing component reuse

| Need | Reused as-is |
|------|----------------|
| Evaluate + admit | `DeskRuntime.evaluate` → pipeline |
| Risk / size | `option_sizing.size_option_trade` |
| Entry / mark / exit / P&L | `OptionsPaperService` |
| Durable journal | `SqliteOptionsPaperRepository` |
| Session loop | `ContinuousSession` |
| Options health | M13 `assess_live_options_market` |
| Fixtures | `target_scenario`, `stop_scenario`, synthetic desk config |

No second risk engine, journal, or ticker lifecycle was introduced.

---

## Implementation scope

Minimum vertical completion:

1. **Open-symbol marks** — `latest_valid_observation(..., tradingsymbol=)`; `KiteLiveObservationSource.bind_open_symbol_provider`; ContinuousSession binds open ledger symbol on `start`.
2. **Symbol mismatch fail-closed** — ContinuousSession rejects observation whose `symbol` ≠ open trade.
3. **Lifecycle helper** — `src/desk_ops/paper_lifecycle.py` (phases + snapshot + evaluate/mark order helper).
4. **M14 tests** — cases 1–18 + M13-gated path + contract matching + SQLite e2e / restart.

Not in scope: LIVE broker, CLI live continuous enablement, Postgres paper migration, changing risk settings or strategy rules.

---

## Data flow

```
Validated options snapshot (M13 assess PASS)
    → CandidateTrace (pipeline)
    → Risk sizing (approve | reject)
    → PAPER admit (ENTRY event, OPEN trade)
    → Observations / marks (contract-matched when symbol known)
    → Stop | Target | EOD exit
    → gross / costs / net persisted
    → daily_report / lifecycle_snapshot
```

Simulated fills are journal events (`ENTRY` / `MARK` / `EXIT`), never Kite order API results.

---

## Lifecycle state machine

```
FLAT
  → CANDIDATE_EVALUATED / BLOCKED / RISK_REJECTED / DUPLICATE
  → PAPER_ADMITTED → OPEN
  → MARKED (hold)
  → CLOSED (exit reason + P&L)
  → REPORTED (daily_report)

Controller: STARTING → RUNNING ↔ PAUSED / DEGRADED → STOPPING → STOPPED | FAILED
Crash path: leaves SQLite session OPEN for resume.
```

Phases are observational labels in `paper_lifecycle.py`; admission/exit authority remains in DeskRuntime + OptionsPaperService.

---

## Risk and safety controls

| Control | Behavior |
|---------|----------|
| M13 options gate | Unhealthy data → `OPTIONS_MARKET_GATE_BLOCKED`; no admit |
| Risk sizing | Rejects invalid size / exposure / limits |
| Manual stop | Required, fresh, contract-matched |
| Mark rules | Invalid / duplicate / out-of-order ignored |
| Open symbol | Wrong-contract premium rejected |
| Max open = 1 | Duplicate entry prevented |
| Persistence outage | Fail closed; no fabricated exit |
| Shutdown | Open positions kept; no invented close |

---

## Files changed

| File | Change |
|------|--------|
| `src/integrations/kite/options_live_feed.py` | `tradingsymbol` filter on `latest_valid_observation` |
| `src/desk_ops/kite_live_source.py` | `open_symbol_provider` / `bind_open_symbol_provider` |
| `src/desk_ops/continuous.py` | Bind open symbol; mismatch reject; evaluate comment |
| `src/desk_ops/paper_lifecycle.py` | **New** lifecycle snapshot helpers |
| `tests/test_m14_paper_lifecycle.py` | **New** cases 1–18 + gated e2e |
| `tests/test_m13_options_deskruntime.py` | Module unload cleanup for isolation |
| `M14_NIFTY_OPTIONS_PAPER_TRADING_LIFECYCLE.md` | This report |

---

## Test results

```text
.\.venv\Scripts\python.exe -B -m unittest ^
  tests.test_m14_paper_lifecycle ^
  tests.test_m13_options_deskruntime ^
  tests.test_continuous_session ^
  tests.test_paper_journal ^
  tests.test_desk_ops_replay ^
  tests.test_options_paper ^
  tests.test_desk_ops
```

**Result: 147 tests OK** (includes 21 M14 module tests).

| # | Case | Verdict |
|---|------|---------|
| 1 | Normal candidate→exit (SQLite) | **PASS** — TARGET_PREMIUM, net 1267.50, ENTRY+EXIT |
| 2 | Risk rejection (invalid stop) | **PASS** |
| 3 | Insufficient capital / exposure | **PASS** |
| 4 | Invalid market data before entry | **PASS** — M13 disconnected gate |
| 5 | Stale observation during monitoring | **PASS** — rejected; position remains OPEN |
| 6 | Stop-loss exit | **PASS** |
| 7 | Target exit | **PASS** |
| 8 | Missing quote during monitoring | **PASS** — WAITING; no fabricated exit |
| 9 | Crash after simulated entry | **PASS** |
| 10 | Restart with open PAPER position | **PASS** — resumed; then target exit |
| 11 | Restart after exit before report | **PASS** — daily_report consistent |
| 12 | Duplicate observation | **PASS** |
| 13 | Duplicate entry prevention | **PASS** |
| 14 | Duplicate exit prevention | **PASS** |
| 15 | Persistence failure | **PASS** — MONITOR_ONLY; OPEN retained |
| 16 | Invalid configuration | **PASS** — MONITOR_ONLY |
| 17 | Clean shutdown with open position | **PASS** |
| 18 | Recovery without losing final P&L | **PASS** |

Additional: M13-gated healthy assess path; open-symbol observation matching; continuous symbol-mismatch reject.

---

## End-to-end PAPER evidence

- **SQLite trade:** admit → target exit → `gross_pnl - costs = net_pnl` → journal events ENTRY/EXIT → reopen reads CLOSED trade (`test_01`).
- **M13 gate on path:** disconnected live feed cannot admit (`test_04`); healthy assess does not raise `OPTIONS_MARKET_GATE_BLOCKED` (`test_m13_gated_feed_admits_when_healthy`).

---

## Restart / recovery evidence

- **Crash after 2 observations:** session left open; reopen `resumed=true`, `open_positions=1`, no exit/PnL; later mark closes with TARGET_PREMIUM (`test_09_10`).
- **Post-exit reopen:** `daily_report` still shows closed trade and realised net (`test_11`, `test_18`).
- **Graceful stop with OPEN:** trade remains OPEN without fabricated exit (`test_17`).

---

## Acceptance criteria

| Criterion | Verdict |
|-----------|---------|
| Complete PAPER trade: candidate → risk → entry → monitor → exit → P&L → journal | **PASS** |
| Restart recovery with open position demonstrated | **PASS** |
| Health-gate failures block admission | **PASS** |
| No stale data triggers entry / fabricated exit | **PASS** |
| No duplicate entries or exits | **PASS** |
| Deterministic risk unchanged / no LLM override | **PASS** |
| No broker / LIVE / production DB | **PASS** |
| Isolated focused tests (not full suite) | **PASS** |

---

## Deferred work (not M14)

- Operator-approved live continuous CLI wiring (`--kite-live` remains refused).
- Auto stop/target strategies (manual premiums only by design).
- Postgres options paper migration apply.
- Live multi-session paper validation (later milestones).

**Do not begin M15 automatically.**

---

## Known limitations

- Continuous live mark path is proven with mocked `OptionsLiveFeed` + open-symbol binding; live network Kite was not used.
- Strategy admission on full live chain windows may still reject for non-gate reasons (spread/moneyness); gate non-block is proven separately from strategy filters.
- `paper_lifecycle` phases are observational; authority remains in existing service/runtime.

---

## Final verdict

**M14: PASS**

One complete NIFTY options PAPER trade progresses from validated candidate through risk approval, simulated entry, monitoring, simulated exit, final P&L, and durable SQLite journal persistence. Crash/restart recovery with an open position is demonstrated. M13 health gates remain on the admission path.
