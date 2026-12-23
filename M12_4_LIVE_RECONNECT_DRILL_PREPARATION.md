# M12.4: Live Options Interrupt/Reconnect Drill Preparation

**Status:** Preparation only. **No live drill executed. No code modified.**  
**Date:** 16 December 2026  
**Depends on:** M12.3 ticker lifecycle (`OptionsTickerLifecycle` + feed state machine); M12.1/M12.2 smoke evidence path.

---

## 1. Existing capabilities confirmed from code

### What is already wired (live smoke path)

| Capability | Status | Where |
|------------|--------|--------|
| Operator CLI gate | Present | `src/desk_ops/cli.py` → `--kite-options-smoke` + mandatory `--confirm-live-market-data`; duration **5–120s** |
| Market-data only | Present | Smoke never opens PAPER journal, never calls order APIs; report forces `orders_placed=0` |
| Lifecycle attach | Present | `attach_ticker_to_runner` → `OptionsTickerLifecycle.attach` |
| Initial connect → subscribe/verify | Present | `on_connect` → `feed.handle_ticker_connect` → `restore_subscriptions` / `complete_reconnect` |
| Disconnect invalidates health | Present | `on_close` → `mark_disconnected` (does **not** call `ws.stop()`) |
| Reconnect attempt mirroring | Present | `on_reconnect` → `note_sdk_reconnect_attempt` |
| Exhaustion fail-closed | Present | Over-budget attempt → `stop_retry`; `on_noreconnect` → `note_reconnect_exhausted` |
| Post-restore freshness generation | Present | Subscription generation increments on restore; pre-disconnect quotes ineligible for `data_healthy` |
| CE+PE required for `data_healthy` | Present | `OptionsLiveFeed.health` + snapshot gate |
| Packet CE/PE / coverage / quality counters | Present | `SmokeCounters` + JSON under `.kite/options_smoke/` |
| Clean end-of-run shutdown | Present | `lifecycle.shutdown` then `close_ticker` |
| Isolated lifecycle tests | Present | `tests/test_options_ticker_lifecycle.py` (mocked; 82 focused tests passed in M12.3) |

### What the current smoke CLI **cannot** safely claim today

| Desired drill evidence | Current smoke capture | Gap |
|------------------------|----------------------|-----|
| Actual disconnect callback observed | Not timestamped / not counted as an event | No lifecycle event log |
| Reconnect callback + attempt number | `counters.reconnect_attempts` **exists but is never incremented** from `on_reconnect` | Field stays `0` even if SDK reconnects |
| Subscription restoration verified | Feed state holds it; **not exported** into `SmokeReport` / evidence JSON | Missing |
| Fresh CE/PE **after** reconnect (generation-aware) | Aggregate CE/PE counters only (session totals) | Cannot distinguish pre- vs post-reconnect packets |
| Transition back to `data_healthy` | `reliability_report` / health snapshots **not sampled** during smoke | Missing |
| Controlled mid-run interrupt | No CLI flag / no mid-duration interrupt hook | Missing |
| End-state `data_healthy` | Not in report | Missing |

**Verdict:** Lifecycle logic exists and is unit-tested. The **live smoke evidence surface is still connectivity/packet smoke**, not a reconnect drill recorder. Running today’s CLI live would exercise the callbacks in-process but would **not** produce pass/fail reconnect evidence of the quality M12.4 needs.

---

## 2. SDK reconnect behaviour (installed package evidence)

Inspected: `.venv/Lib/site-packages/kiteconnect/ticker.py` (project venv).

| Fact | Evidence |
|------|----------|
| Auto-reconnect default | `KiteTicker(..., reconnect=True, reconnect_max_tries=50, reconnect_max_delay=60)` |
| Callbacks | `on_reconnect(ws, attempts_count)`, `on_noreconnect(ws)`, plus `on_connect` / `on_close` / `on_error` / `on_ticks` |
| When `on_reconnect` fires | Factory `clientConnectionLost` / `clientConnectionFailed` when `retries > 0` |
| Backoff | Twisted `ReconnectingClientFactory` exponential backoff; max delay from `reconnect_max_delay` (min 5s in SDK) |
| `stop()` | Stops reactor; **prevents** further reconnect |
| `stop_retry()` | `factory.stopTrying()` — stops retry in progress |
| **`close(code, reason)`** | Calls **`stop_retry()` then `_close()`** — **disables reconnect** |

Implications for the drill:

1. **Do not use `KiteTicker.close()` to induce a reconnect.** Smoke’s end-of-run `close_ticker` correctly shuts down; it is the wrong tool for interruption.
2. There is **no public SDK “simulate disconnect for reconnect test” API**. Do not invent one.
3. A reconnect can be exercised by a **real transport loss** that triggers `clientConnectionLost` without prior `stop_retry`/`stop`.
4. Smoke already calls `configure_ticker_reconnect_bounds(ticker, feed.max_reconnect_attempts)` **before** `connect()`. At connect time the factory copies `self.reconnect_max_tries` → `factory.maxRetries`, so the feed bound (default **5**) is applied. That is intentional and appropriate for a short drill.

---

## 3. Proposed safe interruption method

### Preferred (operator-controlled, no invented SDK trigger)

**Brief outbound block of the Kite WebSocket endpoint only**, while the smoke process is running:

1. Start the live options smoke (market-data CLI only).
2. After initial packets are flowing, temporarily block **outbound TCP/TLS to the Kite ticker host** (or disable the single NIC used by that process) for **~5–15 seconds**.
3. Restore connectivity and leave the process running long enough for SDK reconnect + subscribe + fresh CE/PE.
4. Allow the smoke duration to end so lifecycle shutdown + `close_ticker` run normally.

**Why this is the recommended induction method**

- Uses the **real** SDK loss/reconnect path (`clientConnectionLost` → `on_reconnect` → later `on_connect`).
- Does not call `close()` / `stop()` / `stop_retry()` mid-run (those would suppress reconnect).
- Does not place orders, open PAPER, or touch production DB.
- Does not require fabricating callback events.

**Rejected / unsafe induction methods**

| Method | Why rejected |
|--------|----------------|
| `ticker.close()` mid-run | SDK `close()` calls `stop_retry()` → reconnect will not occur |
| `ticker.stop()` mid-run | Stops reactor; kills reconnect |
| Injecting fake `on_reconnect` from a test harness during a “live” run | Not live SDK evidence |
| Killing unrelated network routes / whole-machine reboot | Excess blast radius |
| Any broker order / PAPER / continuous desk flags | Out of smoke scope |

**Acceptable fallback (weaker)**

- Wait for a **natural** disconnect during a longer observation window. Not controlled; may fail the drill for “no interrupt occurred” without proving lifecycle failure.

**Not recommended without a dedicated instrumented drill path**

- Calling private `ticker._close(...)` to drop the socket without `stop_retry`. It may trigger reconnect but depends on private SDK internals and is easy to misuse. Prefer OS/firewall induction until an explicit, reviewed drill helper exists.

---

## 4. Exact operator procedure (for after blockers are cleared)

> Do **not** run this until Section 7 blockers are resolved and an explicit go-ahead is given. This section is the planned procedure, not authorization to execute.

### Prerequisites

1. NSE cash/F&O session open (or accept that closed market may prevent post-reconnect CE/PE → fail).
2. Valid daily Kite session already authenticated (do not paste tokens into chat/logs).
3. Project venv; repo root working directory.
4. Instrumentation blockers from Section 7 addressed and re-validated with **isolated** tests only.
5. No `--continuous`, `--paper-journal`, or order-related flags.

### Planned command shape

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops --kite-options-smoke --confirm-live-market-data --duration-seconds 90
```

- Prefer **90–120s** (max allowed today is 120) so there is time for: settle → interrupt → SDK backoff → restore → fresh CE/PE → clean end.
- If a dedicated reconnect-drill flag is added later, use that instead of relying on aggregate smoke counters alone.

### Step-by-step

1. Confirm market open and auth ready (no secret inspection in chat).
2. Start the smoke command above; note stdout `connection_ok` / first packet lines and the evidence path when printed.
3. Wait until initial CE and PE accepted packets are clearly flowing (or until pre-interrupt health evidence says `data_healthy=true` if instrumented).
4. Induce transport loss for ~5–15s via **scoped outbound block** (Section 3); do not use `close()`.
5. Restore network; do not Ctrl+C unless aborting the drill.
6. Leave the process running until duration elapses (clean shutdown path).
7. Collect `.kite/options_smoke/run_*/smoke_report.json` (and any new lifecycle timeline artifact if added).
8. Score against Section 6 pass/fail. Do not claim sustained reliability beyond this single short drill.

### Abort criteria (operator)

- Any temptation to place orders or enable PAPER → abort.
- Auth/session errors → abort; re-auth offline from drill procedure.
- Interrupt method starts affecting unrelated critical systems → restore network and abort drill.

---

## 5. Required evidence fields

Minimum fields the drill artifact must contain (stdout and/or JSON). Items marked **MISSING** are not currently emitted by smoke and are blockers.

### A. Session identity (mostly present)

- `command=kite-options-smoke`
- `evidence_mode=live_websocket`
- `confirm_live_market_data=true`
- `market_data_only=true`, `orders_placed=0`, `paper_trades=disabled`, `paper_journal=not_used`
- `duration_seconds`, `started_at`, `ended_at`
- `selected_expiry`, `selected_contracts`, `selected_ce`, `selected_pe`
- `evidence_path`

### B. Initial connection (partially present)

- `connection_attempted`, `connection_ok`
- `subscriptions_restored` after first connect — **MISSING as explicit evidence**
- `initial_data_healthy_at` (timestamp when first `data_healthy=true`) — **MISSING**
- Initial CE/PE accepted counts before interrupt — **MISSING as phased counters** (only session totals exist)

### C. Interrupt / reconnect lifecycle (mostly missing)

- `disconnect_observed` / `disconnect_at` / `disconnect_reason` — **MISSING**
- `reconnect_attempts` (must reflect SDK `on_reconnect` attempts) — **field present, not wired**
- `reconnect_attempt_timestamps` or event log — **MISSING**
- `subscriptions_restored_after_reconnect` — **MISSING**
- `subscription_generation_before` / `after` — **MISSING**
- `data_healthy_false_during_reconnect` — **MISSING**
- `post_reconnect_ce_accepted` / `post_reconnect_pe_accepted` — **MISSING**
- `data_healthy_restored_at` — **MISSING**
- Final `reliability_report` snapshot (connection_state, data_healthy, ce_fresh, pe_fresh, reconnect_exhausted, stopped) — **MISSING from smoke evidence**

### D. Shutdown (present)

- `clean_shutdown`
- `interrupted` (should be false for a completed duration-based drill)
- End reason (`duration_elapsed` expected)

### Suggested event-log shape (recommended instrumentation)

Append-only, no secrets:

```text
ts, event, detail
... CONNECTED_SUBS_RESTORED generation=N
... DATA_HEALTHY true
... DISCONNECTED reason=websocket_close
... RECONNECTING attempt=1
... CONNECTED_SUBS_RESTORED generation=N+1
... DATA_HEALTHY true
... SHUTDOWN reason=smoke_shutdown
```

---

## 6. Explicit pass / fail criteria

### PASS (all required)

1. Live WebSocket session established (`connection_ok=true`, `live_websocket_observed=true`).
2. Before interrupt: feed reached `data_healthy=true` at least once (fresh index + full selected CE and PE on current generation), **or** documented equivalent phased evidence.
3. Disconnect callback path observed (`DISCONNECTED` / `websocket_close` or equivalent) **after** healthy period.
4. At least one SDK `on_reconnect` observed with attempt number ≥ 1; smoke/feed reconnect attempt counter > 0.
5. After reconnect: `subscriptions_restored=true` and subscribed token set matches selection (index + options).
6. After reconnect: **new** accepted CE packets and **new** accepted PE packets on the **post-reconnect subscription generation**.
7. After those packets: `data_healthy=true` again (not merely `connected=true`).
8. At no point after disconnect, before post-reconnect fresh CE+PE, is `data_healthy` claimed true.
9. `reconnect_exhausted=false` for a successful drill.
10. `clean_shutdown=true`; `orders_placed=0`; no PAPER journal usage.
11. Durable JSON evidence written under `.kite/options_smoke/` without secrets.

### FAIL (any)

- No disconnect observed (drill not actually interrupted).
- Disconnect observed but no `on_reconnect` / attempt count stays 0 when transport was cut.
- Reconnect connects but subscriptions not restored/verified.
- `data_healthy=true` while reconnecting or before post-reconnect CE+PE.
- Only CE or only PE after reconnect.
- Reconnect exhaustion / `on_noreconnect` before recovery (for a “recovery success” drill).
- Orders, PAPER, or DB writes detected.
- Evidence missing required fields in Section 5 after instrumentation is supposed to be in place.

### CONDITIONAL PASS (document only)

- Disconnect + reconnect + subscription restore proven, but market quiet so full-window `data_healthy` never returns — treat as **transport/subscription PASS**, **data-health incomplete**, not full M12.4 PASS.

---

## 7. Blockers that must be resolved first

These are **code/instrumentation gaps**, not operator preference. Preparation task does not implement them.

| # | Blocker | Why it blocks the drill |
|---|---------|-------------------------|
| B1 | **Smoke never increments `counters.reconnect_attempts` from `on_reconnect`** | Even a real SDK reconnect leaves evidence at `0` → cannot pass criterion 4 |
| B2 | **No lifecycle event timeline / health sampling in smoke evidence** | Cannot prove disconnect → reconnecting → restored → `data_healthy` sequence |
| B3 | **No post-reconnect CE/PE counters (generation-aware)** | Session totals cannot prove fresh CE+PE after reconnect |
| B4 | **No mid-run interrupt hook; `close()` cannot induce reconnect** | Current CLI has no safe in-process interrupt; operator must use OS/firewall **and** still needs B1–B3 to record it |
| B5 | **`run_bounded` calls `feed.mark_connected(subscribed=...)` immediately after `connect()` returns** | Threaded connect returns before `on_connect`; premature `mark_connected` can muddy subscription-generation / health evidence during a live drill |
| B6 | **Duration ceiling 120s** | Usually enough for one backoff cycle, but tight if interrupt is late or delay approaches `reconnect_max_delay`; plan interrupt early (~20–30s in) |
| B7 | **Auth / market-open / NFO permissions** | Same as M12.3 preflight: daily token, open session, full-mode quotes — operator prerequisites, not code |

**Minimum instrumentation before authorizing the live drill**

1. Wire lifecycle callbacks to append a redacted event log + bump smoke `reconnect_attempts`.
2. Periodically (or on state transition) record `reliability_report(now)` snapshots.
3. Track CE/PE accepted counts since current subscription generation (or since last reconnect).
4. Fix or remove the premature `mark_connected` after live `connect()` so only `handle_ticker_connect` owns connected/restored state.
5. Re-run **isolated** tests only (`test_options_ticker_lifecycle`, smoke, reliability) — not full suite, not live.

Optional (nice-to-have, not strictly required if OS interrupt is used):

- Explicit `--reconnect-drill` mode with longer settle windows and required-field validation in the report scorer.

---

## 8. Risks and limitations

| Risk / limitation | Detail |
|-------------------|--------|
| OS/firewall interrupt blast radius | Must be scoped; avoid dropping all network if other critical work shares the host |
| SDK backoff timing | First retry ~2s class delay, can grow toward `reconnect_max_delay` (≥5s floor in SDK); short smoke may end before recovery if interrupt is late |
| Feed max attempts = 5 | Aligned at connect; repeated flaps could exhaust and fail-closed (valid failure mode, not a PASS) |
| Market data silence | Reconnect may succeed transport-wise while `data_healthy` stays false without CE/PE — CONDITIONAL only |
| No sustained reliability claim | One short drill ≠ multi-hour reconnect resilience |
| Private `_close` temptation | Undocumented; prefer firewall induction |
| Secrets | Do not log tokens, api_secret, or session file contents in evidence |
| Scope creep | Drill must stay market-data smoke; no DeskRuntime continuous PAPER, no broker execution |

---

## 9. Safety confirmation (this preparation)

- No live Kite connection opened for this task.
- No code modified.
- No full test suite run.
- No credentials/session contents inspected or printed.
- No git stage/commit/push.
- No broker orders / PAPER / production DB actions.

---

## 10. Recommendation

**Do not execute the live reconnect drill yet.**

Next implementation milestone (still bounded): **M12.4a instrumentation** — close blockers B1–B5, add isolated tests for evidence fields, then request explicit approval for a single short live interrupt/reconnect drill under Section 4–6.

Until then, M12.3 remains “lifecycle implemented + mocked”; live reconnect recovery is **unproven**.
