# M16.2 — Live PAPER Composition Report

**Verdict: PASS (composition layer + mocked verification)**  
**Date:** 2026-12-16  
**Scope:** Concrete dependency provider / operator composition for continuous live-data PAPER  
**Not proven:** Live Kite connect, live-data PAPER session, six-hour operation

---

## 1. Investigation result

| Question | Finding |
|----------|---------|
| Did a concrete production provider already exist? | **No** — only tests constructed `LivePaperComponentBundle` / `LivePaperDeps` |
| M16.1 role | Validates/preflights **already-built** bundles; does not compose them |
| Plain CLI path | Refused without injection (`live_paper_deps_not_injected` → now `live_paper_provider_required`) |

Gap closed: composition root that builds the existing bundle from project integrations, plus an operator entry that does not require manually assembling `LivePaperDeps` in ad-hoc scripts.

---

## 2. Exact operator startup command

Flags entry:

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops.live_paper_operator ^
  --continuous --kite-live --confirm-live-market-data-paper ^
  --paper-journal C:\path\to\paper_session.sqlite ^
  --collector-status-log C:\path\to\nifty_collector_status.jsonl
```

Recommended invoke (no manual `LivePaperDeps`; still supplies non-secret owner inputs):

```text
from src.desk_ops.live_paper_operator import run_operator
run_operator(
    argv=[...flags above...],
    config=<complete PAPER_LIVE_DATA DeskConfig>,
    stop=<contract-matched ManualStop>,
    completed_bars=<completed MarketBar sequence>,
)
```

Or CLI `main(..., live_paper_factories=..., live_paper_compose_context=...)`.

Plain `python -m src.desk_ops --continuous --kite-live --confirm-…` without factories still **REFUSES** and does not load secrets.

**This milestone did not execute the live operator command.**

---

## 3. How dependencies are constructed

```text
LivePaperProviderFactories
  ├─ load_config        → DeskConfig (PAPER_LIVE_DATA, complete)
  ├─ build_options      → OptionsLiveFeed (+ lifecycle/ticker/connect hook)
  ├─ build_underlying   → BufferedUnderlyingFeed(completed bars only)
  ├─ build_collector    → CollectorStatusSource(JSONL)
  ├─ build_reconciliation → status() adapter / approved reconciler
  └─ build_stop         → ManualStop
        ↓
compose_live_paper_bundle()
        ↓
LivePaperComponentBundle
        ↓
M16.1 LivePaperOperatorHarness (preflight + ownership + start)
        ↓
assemble_live_continuous_paper / ContinuousSession
```

Production options factory reuses `kite_options_smoke.build_live_kite_session`, `fetch_masters_and_anchor`, `build_feed_from_masters`, and `OptionsTickerLifecycle`. Connect remains a deferred callable (CLI keeps `start_connect=False`).

---

## 4. Exact startup sequence

1. Require `--confirm-live-market-data-paper`.  
2. Validate owner configuration.  
3. Run composition (`composition=running` → `bundle_constructed=true`) or refuse with explicit reason.  
4. M16.1 fail-closed preflight.  
5. Establish runtime / feed ownership.  
6. Start existing continuous PAPER runtime only if HARD preflight passes.  
7. Emit health/status lines (`orders_placed=0`, `execution_mode=PAPER`).  
8. Shutdown releases ownership.

---

## 5. Failure and recovery behaviour

| Condition | Result |
|-----------|--------|
| Missing Kite/options factory result | Compose REFUSED |
| Missing/empty underlying bars | Compose REFUSED |
| Invalid / non-`PAPER_LIVE_DATA` config | Compose REFUSED |
| Missing collector or reconciliation | Compose REFUSED |
| Synthetic options feed | Compose REFUSED |
| HARD preflight failure | Runtime not started |
| Soft options/subscription failure | Start OK; `admissions_ready=false`; MONITOR_ONLY blocks admits |
| Reconnect without fresh CE+PE | Admissions remain blocked (M13) |
| Contract-specific marks | Unchanged M14 path on open symbol |

---

## 6. Files changed

| File | Change |
|------|--------|
| `src/desk_ops/live_paper_provider.py` | **New** composition layer + helpers + production/mocked factories |
| `src/desk_ops/live_paper_operator.py` | **New** operator entry binding production factories |
| `src/desk_ops/cli.py` | Compose from `live_paper_factories` before harness; updated refusal text |
| `tests/test_m16_2_live_paper_composition.py` | **New** focused mocked tests |
| `tests/test_m16_1_live_paper_harness.py` | Refusal reason accepts M16.2 message |
| `tests/test_m16_live_paper_runtime.py` | Same refusal compatibility |
| `M16_2_LIVE_PAPER_COMPOSITION_REPORT.md` | This report |
| `M16_CONTINUOUS_LIVE_DATA_PAPER_RUNBOOK.md` | Operator command + composition sequence |

---

## 7. Focused test results

```text
.\.venv\Scripts\python.exe -B -m unittest tests.test_m16_2_live_paper_composition -v
```

**15/15 passed** (mocked adapters only).

Coverage includes: bundle construction, missing kite/underlying/config/collector/recon, failed vs successful preflight, no synthetic fallback, subscription/health enforcement, reconnect freshness, ownership/shutdown, PAPER-only, no broker orders, CLI compose via mocked factories.

**Evidence class:** mocked. **Not** live-market evidence.

Also re-checked M16/M16.1 CLI refusal / mocked-deps tests — pass.

---

## 8. Acceptance mapping

| Criterion | Status |
|-----------|--------|
| Concrete entry constructs existing live dependency bundle | Met (`compose_live_paper_bundle` + operator entry) |
| Manual `LivePaperDeps` not required for documented workflow | Met (factories → bundle) |
| M16.1 preflight/ownership authoritative | Met |
| Live dependencies validated fail-closed | Met |
| M13 / M14 intact | Met (no risk/strategy changes) |
| PAPER-only | Met |
| Focused tests pass | Met |
| No prohibited live/secret/git operations in M16.2 | Met |
| Six-hour live operation | **Not claimed** |

---

## 9. Remaining blockers (before a real live session)

1. **Written owner approval** for the calendar session.  
2. **Stored Kite session** available to production options factory (not exercised here).  
3. **Complete owner `DeskConfig`** must still be supplied to the operator entry (no non-secret config-file loader yet).  
4. **Completed underlying bars** must be supplied on compose context (no silent candle invention; no live bar poller wired in this milestone).  
5. **Collector JSONL** path must exist and be healthy.  
6. **Contract-matched `ManualStop`** when admissions are intended.  
7. **Transport connect** remains deferred (`start_connect=False` on CLI); enabling connect is a separate approved step.  
8. Market open + fresh CE/PE after any reconnect (M13).

---

## 10. Stop

M16.2 complete. Do not connect to Kite, do not run a live-data PAPER session, do not start M17 from this report alone.
