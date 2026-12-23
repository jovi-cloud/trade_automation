# M16 — Continuous Live-Data PAPER Runtime Integration

**Engineering verdict: CONDITIONAL PASS**  
**Date:** 2026-04-16  
**Scope:** Implementation + offline/mocked verification only.  
**Did not:** connect to Kite, run a live-data PAPER session, place broker orders, touch production Postgres, inspect secrets, git commit/push, or claim six-hour endurance.

---

## Summary

M16 wires the missing continuous **LIVE-MARKET-DATA / PAPER-EXECUTION** path on top of M12–M14 components:

- `assemble_live_continuous_paper` builds DeskRuntime + ContinuousSession from injected live deps.
- `prepare_runtime` can inject live options/underlying/collector/recon and **refuses silent synthetic options** when `allow_synthetic_options=False`.
- CLI `--continuous --kite-live` requires `--confirm-live-market-data-paper`.
- Without confirm → REFUSE.
- With confirm but without injected `LivePaperDeps` → REFUSE (no secret load, no auto WebSocket).
- With confirm + injected mocked deps → assembled continuous PAPER path runs offline.

**Remaining for a separately approved live session:** operator harness that supplies real `LivePaperDeps` (feed + ticker connect + completed underlying bars + owner config + collector/recon) without this CLI reading credentials; open NSE session; explicit approval.

---

## Architecture before → after

### Before (M15)

```
--continuous --kite-live  → always REFUSE (live_quotes_reached_paper=false)
prepare_runtime           → always SyntheticOptionsFeed
Live components           → exist but not assembled into continuous PAPER CLI
```

### After (M16)

```
Kite live feed (injected) + BufferedUnderlyingFeed / completed bars
        → OptionsFeedSession → KiteOptionsFeed.assess (M13)
        → KiteLiveObservationSource (M14 open-symbol)
        → DeskRuntime + ContinuousSession
        → SQLite journal

CLI:
  no confirm                         → REFUSE
  confirm, no LivePaperDeps          → REFUSE (wired but not connected)
  confirm + injected deps (tests)    → run continuous PAPER (mocked)
```

No second engine, risk module, journal, or ticker lifecycle.

---

## Changed files and functions

| File | Change |
|------|--------|
| `src/desk_ops/live_paper_runtime.py` | **New.** Assembly, `BufferedUnderlyingFeed`, config validation, redacted config, step runner |
| `src/desk_ops/replay.py` | `prepare_runtime` accepts `options`/`underlying`/`collector`/`reconciliation`; `allow_synthetic_options` |
| `src/desk_ops/continuous.py` | `live_quotes_reached_paper` when `KITE_LIVE` observation applied |
| `src/desk_ops/cli.py` | Confirm flag; `_run_continuous_kite_live` assembly path; usage text |
| `src/desk_ops/config.py` | `paper_live_data_config()` → `environment=PAPER_LIVE_DATA` |
| `tests/test_m16_live_paper_runtime.py` | **New.** Gap coverage 1–20 (mocked) |
| `tests/test_m15_readiness_audit.py` | Updated refuse-reason assertions |
| `tests/test_kite_live_market_data.py` | Updated CLI refuse assertion |
| `M16_CONTINUOUS_LIVE_DATA_PAPER_REPORT.md` | This report |
| `M16_CONTINUOUS_LIVE_DATA_PAPER_RUNBOOK.md` | Operator runbook (do not execute live) |

---

## Runtime data flow

1. Injected `OptionsLiveFeed` (+ optional lifecycle/ticker outside CLI).
2. `BufferedUnderlyingFeed` (or other UnderlyingFeed) supplies completed NIFTY bars.
3. Collector + reconciliation health sources required for TRADING.
4. `DeskConfig` must be complete and `environment=PAPER_LIVE_DATA` (not broker `LIVE`).
5. ContinuousSession polls `KiteLiveObservationSource` (contract-matched when open).
6. Mark → evaluate via DeskRuntime (M13 assess mandatory on `KiteOptionsFeed`).
7. Deterministic risk + PAPER admit/exit via `OptionsPaperService`.
8. SQLite journal + crash/resume unchanged.

**Fail closed:** missing deps, incomplete config, synthetic options in live mode, unhealthy options gate, collector CRITICAL/UNKNOWN, reconciliation CRITICAL/UNKNOWN, disconnected feed.

**No silent live→synthetic fallback.**

---

## Configuration and dependency wiring

| Dependency | Wired how | Status |
|------------|-----------|--------|
| Owner DeskConfig | Required `PAPER_LIVE_DATA` + `is_complete()` | Implemented (inject / `paper_live_data_config` for tests) |
| Live options feed | `LivePaperDeps.live_feed` → `OptionsFeedSession` | Implemented (inject) |
| Live underlying bars | `LivePaperDeps.underlying` (`BufferedUnderlyingFeed`) | Implemented (inject; bars pushed by harness) |
| Collector health | Required non-None collector | Implemented (inject) |
| Reconciliation | Required non-None recon | Implemented (inject); CRITICAL blocks TRADING |
| Manual stop/target | Required stop on deps | Implemented |
| Kite connect / secrets | **Not** loaded by CLI | Documented blocker for unattended CLI-only live run |
| Production Postgres | Not used | SQLite PAPER journal only |

---

## Test commands and results

```text
.\.venv\Scripts\python.exe -B -m unittest ^
  tests.test_m16_live_paper_runtime ^
  tests.test_m15_readiness_audit ^
  tests.test_desk_ops ^
  tests.test_continuous_session -v
```

**Result: 70 OK** (focused; full suite not run).

### Evidence classification

| Class | What passed |
|-------|-------------|
| Unit / integration (mocked live-source) | Assembly, gates, CLI confirm matrix, contract marks, restart |
| Mocked live-source reaching PAPER path | `live_quotes_reached_paper=true` after KITE_LIVE observation step |
| Genuine live-market session | **NOT PROVEN** — not executed |

Passing mocked tests ≠ proof of a genuine live-data session.

---

## Safety checks preserved

- PAPER only; `orders_placed=0`; broker LIVE execution disabled.
- M13 options health gate on `KiteOptionsFeed.assess`.
- M14 open-symbol marking + mismatch reject.
- Confirm flag required; no silent mode switch.
- CLI never auto-starts WebSocket or reads session JSON contents (path existence only).
- Risk parameters / strategy rules not modified to pass tests.

---

## Remaining limitations / blockers (for approved live session)

| ID | Item | Severity |
|----|------|----------|
| L1 | CLI does not construct real KiteTicker/session (by design — no secret load) | P1 operator harness |
| L2 | Completed underlying bars must be supplied/pushed by harness (index ticks ≠ bar feed) | P1 |
| L3 | Owner production DeskConfig values must replace test `paper_live_data_config` | P1 |
| L4 | Real collector JSONL + reconciler process linkage for TRADING | P1 |
| L5 | Six-hour / full-session endurance | **NOT PROVEN** (out of M16) |
| L6 | Live CE/PE coverage on open market | **NOT PROVEN** |

---

## Exact operator command (future approved session)

```text
# Do NOT run until owner approval + open market + LivePaperDeps harness ready.
.\.venv\Scripts\python.exe -B -m src.desk_ops ^
  --continuous --kite-live --confirm-live-market-data-paper ^
  --paper-journal <path\to\paper.sqlite>
```

Without injected deps this still REFUSES with `live_paper_deps_not_injected` (safe).  
Approved harness must call `assemble_live_continuous_paper` / `main(..., live_paper_deps=..., config=...)` after connect, without placing broker orders.

Synthetic offline continuous (unchanged):

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops ^
  --continuous --synthetic-test --paper-journal <path>
```

---

## Acceptance criteria

| Criterion | Verdict |
|-----------|---------|
| Live continuous PAPER path wired in code | **PASS** |
| Synthetic cannot silently enter live mode | **PASS** |
| Live underlying + options sources connectable | **PASS** (inject); live transport **NOT PROVEN** |
| Owner configuration validated | **PASS** |
| Collector + reconciliation enforced | **PASS** |
| M13 / M14 intact | **PASS** |
| Continuous autonomous PAPER lifecycle supported | **PASS** (mocked) |
| Isolated tests pass | **PASS** |
| No prohibited operations | **PASS** |
| Runbook complete | **PASS** |
| Six-hour live operation proven | **NOT PROVEN** (not claimed) |

---

## Final recommendation

**CONDITIONAL PASS** — engine integration is ready for a **separately approved** controlled live-data PAPER session once P1 harness items (L1–L4) are satisfied and the market is open.

**Not ready to claim** six-hour live operation or unattended CLI-only live connect.

Do not start M17 automatically. Do not connect to Kite from this milestone.
