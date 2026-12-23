# M15 — Controlled Live-Data PAPER Session: Readiness Audit

**Date:** 2026-04-16  
**Mode:** Offline engineering audit only. NSE market CLOSED at time of audit.  
**No live Kite connection, no PAPER live session, no broker orders, no production DB, no secrets inspection, no Git operations, no M15 implementation, no M16.**

**Inputs:** Current repository code; M13/M14 reports; M12.4-C/D reconnect readiness; focused isolated tests (including new `tests/test_m15_readiness_audit.py`).

---

## Final recommendation

**NOT READY** for the first controlled **live-data PAPER continuous** session.

Meaning:

- Core PAPER lifecycle, M13 health gate, M14 contract marks, SQLite recovery, and reconnect fail-closed behaviour are **engineering-ready under mocks/synthetic evidence**.
- The **approved operator path that starts genuine Kite quotes into ContinuousSession + DeskRuntime PAPER** is intentionally **unwired and REFUSED** by CLI.
- Until P1 blockers below are closed under a separate implementation milestone + explicit operator approval + open market, do **not** run a live-data PAPER session.

This audit does **not** authorize a live session.

---

## 1. Architecture and component map

```
[KiteTicker] ──callbacks──► OptionsTickerLifecycle
                               │
                               ▼
                         OptionsLiveFeed  (buffer, generation, CE/PE health)
                               │
              ┌────────────────┼────────────────┐
              ▼                ▼                ▼
     KiteOptionsFeed    KiteLiveObservation   kite-options-smoke
     .assess() (M13)    Source (M14 symbol)   (market-data only)
              │                │
              ▼                ▼
         DeskRuntime.evaluate / on_mark
              │
              ▼
         ContinuousSession ──► SqliteOptionsPaperRepository
              │
              ▼
         OptionsPaperService (admit / mark / exit / P&L / journal)
```

| Layer | Role | Live-data PAPER status |
|-------|------|------------------------|
| `OptionsLiveFeed` + lifecycle | Transport, subs, freshness | Ready (smoke + mocks); not auto-started from continuous CLI |
| M13 `assess_live_options_market` | Fail-closed decision input | Ready on evaluate when `KiteOptionsFeed` injected |
| M14 open-symbol marks | Contract-specific monitoring | Ready when `KiteLiveObservationSource` bound |
| `ContinuousSession` | PAPER loop | Ready for synthetic; live source injectable in tests only |
| `prepare_runtime` / CLI continuous | Operator startup | **Synthetic only**; kite-live CLI **REFUSES** |
| Risk + admit | Deterministic PAPER | Ready; no broker |
| SQLite journal | Durability / restart | Ready |

**Reuse rule:** Do not create another feed, risk, journal, or execution engine. Wire existing pieces under an approved flag.

---

## 2. Current readiness assessment (A–E)

### A. Live-data startup

| Question | Verdict | Evidence |
|----------|---------|----------|
| Can approved PAPER path start Kite options feed safely? | **FAIL** (operator path) | `_run_continuous_kite_live` always REFUSES; `live_quotes_reached_paper=false`; no WebSocket start. Smoke path is separate and market-data-only. |
| Subscriptions verified before healthy? | **PASS** (component) | `restore_subscriptions` + token-set match; `data_healthy` requires restored subs. |
| CE and PE freshness required? | **PASS** (component) | Full CE/PE windows required for `data_healthy` and M13 gate. |
| Unhealthy/incomplete data fail closed? | **PASS** (component) | Gate codes + empty snapshot; ContinuousSession degrades on source failure. |

### B. Contract-specific position monitoring

| Question | Verdict | Evidence |
|----------|---------|----------|
| Open position determines mark contract? | **PASS** | `latest_valid_observation(tradingsymbol=…)`; source `bind_open_symbol_provider`; ContinuousSession binds on `start`. |
| Different contract can mark open position? | **PASS** (prevented) | ContinuousSession raises `ObservationRejected` on symbol mismatch (M14 tests). |
| Stale / duplicate / OOO / missing handled? | **PASS** | Mark rules + observation lag + feed freshness + WAITING on missing (M14/M12 tests). |

### C. PAPER execution

| Question | Verdict | Evidence |
|----------|---------|----------|
| Admission through M13 gate? | **PASS** when `KiteOptionsFeed` injected | `DeskRuntime.evaluate` → `assess()` → `BLOCK_OPTIONS_MARKET`. Continuous `_apply` uses evaluate only. |
| Deterministic risk mandatory? | **PASS** | `size_option_trade` / stop validation; pipeline only admits after approval. |
| Fills separate from broker? | **PASS** | Journal ENTRY/EXIT; `orders_placed=0`; no place_order on feed path. |
| Can operate without forcing a trade? | **PASS** | MONITOR_ONLY / blocked traces / degraded / pause; graceful stop leaves OPEN. |

**Gap:** Default continuous CLI never injects `KiteOptionsFeed`, so M13 gate is **not** on the synthetic continuous path (synthetic uses emptiness/stale checks). Live-data PAPER requires explicit injection.

### D. Recovery and persistence

| Question | Verdict | Evidence |
|----------|---------|----------|
| Feed interrupt preserves open position? | **PASS** | Health gates do not force-close; mark waits/degrades. |
| Recovery needs fresh valid observations? | **PASS** (component) | Generation + freshness; WAITING until valid observation. |
| Duplicate entry/exit prevented? | **PASS** | Trace/open checks; mark after flat is no-op. |
| Restart without losing state/P&L? | **PASS** (SQLite) | Crash resume + closed-trade P&L (M14 tests). |

### E. Operational controls

| Question | Verdict | Evidence |
|----------|---------|----------|
| Single approved live-data PAPER startup/shutdown? | **FAIL** | Smoke ≠ continuous PAPER. Continuous kite-live is a refuse gate, not a procedure. |
| Distinguish RUNNING / DEGRADED / MONITOR_ONLY / STOPPED? | **PASS** (partial) | Continuous states + runtime modes exist; live continuous status lines unused in refused CLI. |
| Failures visible/recorded? | **PASS** (partial) | Traces, journal events, smoke evidence; no live-PAPER runbook scorer. |
| Stop without fabricating exit? | **PASS** | Graceful shutdown keeps OPEN (M14/continuous tests). |

---

## 3. Evidence-backed matrix (PASS / FAIL / NOT PROVEN)

| # | Capability | Verdict | Evidence class |
|---|------------|---------|----------------|
| 1 | M13 gate blocks unhealthy options before admit | **PASS** | Isolated mock (`test_m13_*`, `test_m14_*`) |
| 2 | Full CE+PE + generation for data_healthy | **PASS** | Mock feed/lifecycle/reliability |
| 3 | Contract-specific PAPER marks | **PASS** | Mock (`test_m14_*`) |
| 4 | Synthetic continuous PAPER e2e + SQLite | **PASS** | Synthetic fixture / temp SQLite |
| 5 | Crash/restart open position | **PASS** | Temp SQLite |
| 6 | CLI `--continuous --kite-live` runs live PAPER | **FAIL** | Intentionally REFUSED (`test_m15_*`, `test_kite_live_*`) |
| 7 | `prepare_runtime` wires live options | **FAIL** | Always `SyntheticOptionsFeed` (`test_m15_*`) |
| 8 | Live underlying bars for evaluate in continuous | **NOT PROVEN** / **missing** | No desk live underlying feed adapter for continuous |
| 9 | Owner-approved live DeskConfig continuous path | **NOT PROVEN** | Synthetic config used in tests/CLI synthetic |
| 10 | Live market quotes → PAPER admit (real transport) | **NOT PROVEN** | No live PAPER session; market closed |
| 11 | Live reconnect during open PAPER position | **NOT PROVEN** | M12.4-D drill was smoke/reconnect, not PAPER continuous |
| 12 | No broker orders on all paths | **PASS** | Code + tests assert `orders_placed=0` / no place_order |

**Legend:** PASS = demonstrated in code + isolated tests. FAIL = current operator path blocks or lacks wiring. NOT PROVEN = requires live market / not yet run.

---

## 4. Exact files and functions relevant to M15

| Path | Symbols |
|------|---------|
| `src/integrations/kite/options_live_feed.py` | `OptionsLiveFeed.health`, `restore_subscriptions`, `latest_valid_observation` |
| `src/integrations/kite/options_ticker_lifecycle.py` | `OptionsTickerLifecycle.attach`, `shutdown` |
| `src/desk_ops/options_market_gate.py` | `assess_live_options_market` |
| `src/desk_ops/feeds.py` | `KiteOptionsFeed.assess` |
| `src/desk_ops/options_feed_session.py` | `OptionsFeedSession` |
| `src/desk_ops/kite_live_source.py` | `KiteLiveObservationSource` |
| `src/desk_ops/runtime.py` | `DeskRuntime.evaluate`, `on_mark`, `_evaluate_mode` |
| `src/desk_ops/continuous.py` | `ContinuousSession.start`, `_apply`, `run`, `shutdown` |
| `src/desk_ops/replay.py` | `prepare_runtime` (synthetic options today) |
| `src/desk_ops/cli.py` | `_run_continuous`, `_run_continuous_kite_live`, smoke entry |
| `src/desk_ops/kite_options_smoke.py` | Bounded live market-data smoke (not PAPER) |
| `src/options_paper/service.py` | `admit`, `mark`, P&L |
| `src/options_paper/sqlite_repository.py` | session open/resume |
| `src/operational_risk/option_sizing.py` | deterministic risk |
| `src/desk_ops/paper_lifecycle.py` | observational phases |

---

## 5. Identified blockers

### P0 — Safety or functional blockers

**None that force unsafe behaviour.** The system fail-closes and refuses auto live continuous PAPER. That is correct, not a defect.

### P1 — Required before controlled live-data PAPER session

1. **Approved continuous live-data PAPER wiring**  
   Explicit operator-confirmed CLI/path that: builds `OptionsFeedSession` + `OptionsTickerLifecycle`, injects `KiteOptionsFeed` into `DeskRuntime`, uses `KiteLiveObservationSource` with open-symbol binding, starts WebSocket only after confirm flag(s), never calls order APIs.

2. **`prepare_runtime` / continuous factory must accept live injections**  
   Today `prepare_runtime` hard-wires `SyntheticOptionsFeed` — proven by `test_m15_readiness_audit`.

3. **Live underlying candle source for `evaluate`**  
   Continuous evaluate needs fresh NIFTY bars; no dedicated live underlying desk feed is wired into continuous. Index ticks alone are not a completed-bar feed.

4. **Owner-approved `DeskConfig`**  
   Operational risk/cost/freshness must not use `synthetic_test_config()` for a real PAPER session.

5. **Collector + reconciliation health sources**  
   TRADING mode requires HEALTHY collector and HEALTHY/DEGRADED reconciliation; live continuous must supply real (or explicitly approved stub) sources — not silently omit gates.

6. **Operator runbook for live-data PAPER continuous**  
   Distinct from kite-options-smoke and from M12.4 reconnect drill: startup, confirmations, stop, crash recovery, evidence checklist, abort rules.

7. **Manual stop/target procedure**  
   Admit still requires `ManualStop` / optional `TargetInput`; operator must supply contract-matched premiums for any intended admit (or accept MONITOR_ONLY / no-trade session).

8. **NSE session open + separate live approval**  
   Market was CLOSED for this audit. Live quotes and CE/PE coverage remain **NOT PROVEN** until an approved open-market run.

### P2 — Deferred enhancements

- Postgres options paper journal.
- Automated live-PAPER session scorer.
- Auto stop/target strategies.
- Enabling LIVE/AUTONOMOUS broker execution (**must remain out of scope**).

---

## 6. Existing tests and new isolated tests

### Existing (reuse; offline)

- M13: `tests/test_m13_options_deskruntime.py`
- M14: `tests/test_m14_paper_lifecycle.py` (cases 1–18, SQLite, restart)
- Continuous / journal / replay: `test_continuous_session`, `test_paper_journal`, `test_desk_ops_replay`
- Feed / lifecycle / smoke isolation: `test_options_live_feed_reliability`, `test_options_ticker_lifecycle`, `test_kite_options_smoke`, `test_kite_live_market_data`
- CLI refuse: `test_kite_live_cli_gate_does_not_claim_live_success`

### New (M15 audit only)

`tests/test_m15_readiness_audit.py` (2 tests, **OK**):

1. `--continuous --kite-live` still REFUSES; `live_quotes_reached_paper=false`; `orders_placed=0`.
2. `prepare_runtime` still injects `SyntheticOptionsFeed` (no `assess`).

**Evidence class:** offline CLI/runtime inspection — **not** live-market evidence.

Full suite not run (milestone restriction).

---

## 7. Proposed controlled PAPER session procedure (future; not authorized now)

*Do not execute. Requires P1 closure + explicit approval + open market.*

1. **Approvals:** Written operator approval for live-data PAPER continuous (market data + simulated execution only).  
2. **Prerequisites:** NSE F&O open; valid Kite session (do not paste tokens); owner DeskConfig; SQLite journal path; venv.  
3. **Preflight:** Journal inspect; no dirty open session unless intentional resume; confirm flags present.  
4. **Start (future command shape):** continuous live-data PAPER entry that wires feed session + runtime (not today’s refuse gate).  
5. **Observe:** Wait until M13 gate PASS (connected, restored, fresh CE+PE). Prefer MONITOR_ONLY / no-admit until stop/target supplied.  
6. **Optional admit:** Only via DeskRuntime.evaluate after gate + risk.  
7. **Monitor:** Contract-matched marks only; degrade on interrupt; no fabricated exits.  
8. **Stop:** `--continuous-stop` or graceful shutdown; open positions remain OPEN.  
9. **Evidence pack:** stdout status lines, journal trades/events, options_market status, `orders_placed=0`.  
10. **Abort:** Any order API attempt, secrets in logs, or gate bypass → stop immediately.

Until P1#1–#6 exist, step 4 is unavailable.

---

## 8. Explicit operator actions and approval gates

| Gate | Required before |
|------|-----------------|
| M15 implementation approval | Any wiring of live continuous PAPER CLI |
| Owner DeskConfig approval | TRADING mode with real limits/costs |
| Live market-data confirmation flag(s) | Opening Kite WebSocket from desk continuous |
| Stop/target supply (or accept no-trade) | Any PAPER admit |
| Separate approval for reconnect drill vs PAPER session | Mixing smoke interrupt with PAPER journal |
| This audit alone | **Does not** authorize live session |

---

## 9. Conditions required before first live-data PAPER session

1. All **P1** blockers closed and regression-tested offline.  
2. NSE cash/F&O session open (or documented conditional CE/PE silence policy).  
3. Explicit operator approval for that calendar session.  
4. Confirmed `orders_placed=0` / broker APIs not invoked in the approved command path.  
5. SQLite journal path dedicated to PAPER (no production Postgres).  
6. Startup/shutdown/status procedure rehearsed on synthetic continuous first.  
7. Market-data smoke health known good the same day (optional but recommended).  

---

## 10. Final recommendation

| Scope | Recommendation |
|-------|----------------|
| Component readiness (mock/synthetic) | **CONDITIONALLY READY** — M13/M14/SQLite/reconnect fail-closed adequate |
| First controlled **live-data PAPER continuous** session | **NOT READY** — operator path REFUSED; live options/underlying not wired into continuous; owner config/runbook missing; live quotes **NOT PROVEN** (market closed) |

**Overall M15 audit verdict: NOT READY.**

Do not start M15 implementation automatically.  
Do not run a live session.  
Do not begin M16.

---

## Appendix — What this audit did / did not do

| Did | Did not |
|-----|---------|
| Inspect current code paths | Modify working components except adding audit tests |
| Classify P0/P1/P2 | Enable LIVE/AUTONOMOUS |
| Add 2 offline readiness tests | Connect Kite / read `.env` / session JSON |
| Propose future procedure | Execute live PAPER or reconnect drill |
| Reuse M12–M14 evidence | Claim live-market PASS |
