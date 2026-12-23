# M16.1 — Live PAPER Operator Harness Report

**Verdict: PASS (implementation + mocked verification only)**  
**Date:** 2026-12-16  
**Scope:** Operator dependency assembly for continuous live-data PAPER  
**Not proven:** Live Kite connect, live-data PAPER session, six-hour operation

---

## 1. Summary

M16 left the continuous live-data PAPER path wired but refused by the plain CLI unless `LivePaperDeps` were injected. M16.1 adds `LivePaperOperatorHarness`: it validates a `LivePaperComponentBundle`, runs fail-closed preflight, builds genuine `LivePaperDeps`, establishes feed-session ownership, and starts/stops the existing `assemble_live_continuous_paper` runtime.

No second trading engine, feed system, collector, reconciler, or config stack was added. No Kite connection, live session, broker order, production Postgres, secret inspection, or git operation was performed in this milestone.

---

## 2. Changed files

| File | Role |
|------|------|
| `src/desk_ops/live_paper_harness.py` | Operator harness, bundle, preflight, ownership, start/shutdown |
| `src/desk_ops/cli.py` | Wire harness/bundle into `--continuous --kite-live`; preserve confirm + no-auto-connect |
| `tests/test_m16_1_live_paper_harness.py` | Focused mocked harness tests (1–12 + CLI paths) |
| `M16_1_LIVE_PAPER_OPERATOR_HARNESS_REPORT.md` | This report |
| `M16_CONTINUOUS_LIVE_DATA_PAPER_RUNBOOK.md` | Updated operator startup procedure (M16.1 harness) |

Unchanged by design: `live_paper_runtime.py` assembly core, risk/strategy rules, Kite transport internals.

---

## 3. Dependency flow

```text
Approved connect path (outside plain CLI)
  → OptionsLiveFeed (+ optional lifecycle/ticker)
  → BufferedUnderlyingFeed (completed bars only)
  → collector source + reconciliation source
  → owner DeskConfig(environment=PAPER_LIVE_DATA)
  → LivePaperComponentBundle
  → LivePaperOperatorHarness
       ├─ validate config / refuse SyntheticOptionsFeed
       ├─ preflight (HARD refuse / SOFT → admissions_ready=false)
       ├─ build_deps() → LivePaperDeps
       ├─ establish_ownership() → OptionsFeedSession
       └─ start() → assemble_live_continuous_paper → ContinuousSession
CLI: main(..., live_paper_bundle=|live_paper_harness=|live_paper_deps=)
  + --confirm-live-market-data-paper
```

Plain CLI still never loads tokens or opens KiteConnect. Without injection it refuses with `live_paper_deps_not_injected`.

---

## 4. Preflight policy

| Check | Severity | On failure |
|-------|----------|------------|
| Owner `PAPER_LIVE_DATA` config complete | HARD | Refuse startup |
| Kite/live options feed present | HARD | Refuse |
| Underlying source present + fresh completed bars | HARD | Refuse |
| Collector HEALTHY | HARD | Refuse |
| Reconciliation not CRITICAL/UNKNOWN | HARD | Refuse |
| Options adapter exposes `assess()`; not synthetic | HARD | Refuse |
| Feed not shutdown | HARD | Refuse |
| Subscriptions restored / transport connected | SOFT | Start allowed; `admissions_ready=false` (MONITOR_ONLY expected) |
| M13 options market gate (fresh CE+PE) | SOFT | Same — no PAPER admissions until healthy |

Synthetic options adapters cannot enter the harness (`SyntheticOptionsFeed` type name refused at construction).

---

## 5. Operator experience (stdout signals)

Documented lines include:

- `mode=LIVE_MARKET_DATA_PAPER` / `execution_mode=PAPER`
- `dependencies=kite_options,underlying_bars,collector,reconciliation,owner_config`
- `confirm_live_market_data_paper=true|false`
- `preflight_ok` / `admissions_ready` / per-check lines
- `ownership=established` / `engine_ready`
- `status=REFUSED reason=…` with explicit failure
- `orders_placed=0` / `broker_order_apis=not_invoked` / `shutdown=complete`

No credentials or token material are printed (`redacted_runtime_config` only).

---

## 6. Tests

**Command:**

```text
.\.venv\Scripts\python.exe -B -m unittest tests.test_m16_1_live_paper_harness -v
```

**Result:** 14/14 passed (mocked adapters + temp SQLite).

| # | Case | Evidence class |
|---|------|----------------|
| 1 | Successful dependency assembly | Mocked |
| 2 | Missing Kite feed refusal | Mocked |
| 3 | Missing underlying bars refusal | Mocked |
| 4 | Invalid owner configuration refusal | Mocked |
| 5 | Unhealthy collector refusal | Mocked |
| 6 | Failed reconciliation refusal | Mocked |
| 7 | Stale options → admissions not ready / not TRADING | Mocked |
| 8 | Successful preflight | Mocked |
| 9 | No synthetic fallback | Mocked |
| 10 | Startup/shutdown ownership | Mocked |
| 11 | PAPER-only execution | Mocked |
| 12 | No broker order calls | Mocked |
| 13 | CLI bundle path | Mocked |
| 14 | CLI confirm without injection refuses | Mocked |

Also re-checked M16 CLI tests 18–20 (confirm / missing deps / mocked deps) — pass.

**Not run:** Full suite, live Kite, live PAPER session.

---

## 7. Acceptance mapping

| Criterion | Status |
|-----------|--------|
| Harness assembles genuine live dependency interfaces | Met (`LivePaperDeps` from bundle) |
| Mandatory preflight enforced | Met (HARD refuse; SOFT blocks admissions) |
| Existing continuous runtime receives deps | Met (`assemble_live_continuous_paper`) |
| Startup/shutdown safe | Met (ownership + idempotent shutdown) |
| Synthetic fallback impossible in live mode | Met |
| PAPER-only boundaries intact | Met |
| Focused tests pass | Met |
| No Kite connect / live session in M16.1 | Met |
| Six-hour operation proven | **Not claimed** |

---

## 8. Limitations

1. Approved live connect (token load, WebSocket, subscribe) remains **outside** the plain CLI; the harness consumes already-built components.
2. Soft options/subscription failures allow engine start without admissions — operator must wait for M13 PASS before expecting TRADING.
3. Mocked tests are **not** live-market evidence.
4. Six-hour continuous live-data PAPER is **not** proven.
5. Broker LIVE / AUTONOMOUS remain unavailable.

---

## 9. Future approved startup procedure

See updated `M16_CONTINUOUS_LIVE_DATA_PAPER_RUNBOOK.md` §4.

Requires: owner written approval → approved connect builds bundle → inject via `main(..., config=paper_live_data_config(), live_paper_bundle=…)` or harness → `--confirm-live-market-data-paper` → verify preflight + `orders_placed=0` → stop via continuous-stop / harness shutdown.

**M16.1 does not authorize executing that live procedure.**

---

## 10. Stop

M16.1 complete. Do not start M17 or a live session from this report alone.
