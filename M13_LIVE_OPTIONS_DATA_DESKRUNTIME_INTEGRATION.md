# M13 — Live NIFTY Options Data Integration into DeskRuntime

**Status:** PASS  
**Scope:** PAPER-infrastructure preparation only — market-data health gate into DeskRuntime. No broker orders, no paper execution changes, no live Kite during implementation/tests, no production DB writes, no git commit/push.  
**Date:** 2026-04-16

---

## Architecture before integration

DeskRuntime already evaluated candidates via injected `UnderlyingFeed` + `OptionsFeed`:

1. `underlying.status` / `latest_bars` for NIFTY candles.
2. `options.snapshot(now)` for chain rows.
3. Collector + reconciliation health gates.
4. Deterministic pipeline (`options_engine.pipeline.run_workflow`) with risk settings.

Live NIFTY options existed as a parallel stack (M12):

- `OptionsLiveFeed` — buffer, freshness, CE/PE coverage, subscription generation.
- `OptionsTickerLifecycle` — KiteTicker callbacks, reconnect mirroring, shutdown gating.
- `build_options_chain_snapshot` — fail-closed chain assembly.
- `KiteOptionsFeed` — desk adapter; previously unbound / snapshot-only without an explicit market-data gate on the evaluate path.

**Gaps:**

- DeskRuntime treated empty/stale snapshots generically (`FEED_UNAVAILABLE` / `STALE_DATA`) without options-specific reason codes.
- No single session object owning live feed + lifecycle for desk injection.
- Transport connectivity could be confused with decision-ready data in operators’ mental model; DeskRuntime did not call a dedicated assess API.
- CLI continuous desk path still used synthetic/historical options; live options were smoke/lifecycle only.

---

## Architecture after integration

```
OptionsLiveFeed  (+ optional OptionsTickerLifecycle)
        │
        ▼
OptionsFeedSession          ← owns feed/lifecycle shutdown; builds KiteOptionsFeed
        │
        ▼
KiteOptionsFeed.assess()    ← assess_live_options_market(...)
        │
        ▼
DeskRuntime.evaluate()      ← BLOCK_OPTIONS_MARKET + explicit reason_code
        │
        ▼
pipeline / blocked CandidateTrace + last_options_market_status()
        │
        ▼
build_dashboard(...).options_market
```

**Principles preserved:**

- DeskRuntime still does not open Kite or own the WebSocket.
- One live feed buffer; no second ticker lifecycle.
- Synthetic `OptionsFeed` without `assess()` keeps the legacy emptiness/stale path (offline tests unchanged).
- Risk / sentiment / collector / reconciliation gates remain independent and fail closed.

---

## Files changed

| File | Role |
|------|------|
| `src/desk_ops/options_market_gate.py` | **New.** Fail-closed assessment + status dict. |
| `src/desk_ops/options_feed_session.py` | **New.** Session ownership of live feed + lifecycle + desk adapter. |
| `src/desk_ops/feeds.py` | `KiteOptionsFeed.assess` / gated `snapshot` / `status`. |
| `src/desk_ops/runtime.py` | Evaluate uses `assess()` when present; `BLOCK_OPTIONS_MARKET`; `last_options_market_status()`. |
| `src/desk_ops/monitoring.py` | Dashboard `options_market` + gate-block alerts. |
| `src/integrations/kite/options_live_feed.py` | Public `subscription_generation`, `has_buffered_quote` (prior M13 increment). |
| `tests/test_m13_options_deskruntime.py` | **New.** Scenarios A–O + observability fields. |
| `M13_LIVE_OPTIONS_DATA_DESKRUNTIME_INTEGRATION.md` | This report. |

No new third-party dependencies. No production migrations. No `.env` / session inspection.

---

## Data flow

1. Session constructs / receives `OptionsLiveFeed`, optionally attaches `OptionsTickerLifecycle` + fake/real ticker.
2. Ticks restore subscriptions (new `subscription_generation`) and fill the buffer with current-generation quotes.
3. `DeskRuntime.evaluate` calls `options.assess(now, max_quote_age_seconds=config.max_quote_age_seconds)`.
4. Gate requires: not shutdown; not reconnecting/exhausted; connected; subscriptions restored; selection has CE and PE; no invalid/crossed books; no prior-generation buffered quotes masquerading as fresh; full fresh CE and PE windows; `data_healthy`; buildable fresh snapshot within `max_quote_age_seconds`.
5. On PASS: validated `OptionsChainSnapshot` enters `run_workflow`.
6. On FAIL: blocked `CandidateTrace` with `OPTIONS_MARKET_GATE_BLOCKED` and `reason_code: reason_detail`; no stale substitution.

---

## Feed lifecycle ownership

| Owner | Responsibility |
|-------|----------------|
| `OptionsFeedSession` | One live feed; optional lifecycle; `shutdown()` → lifecycle then `request_shutdown`; exposes `desk_options_feed()`. |
| `OptionsTickerLifecycle` | Callback attach; reconnect mirroring; refuse late revival after shutdown. |
| `OptionsLiveFeed` | Buffer, generation, health, ingest. |
| `KiteOptionsFeed` | Desk `OptionsFeed` adapter; does **not** own transport. |
| `DeskRuntime` | Inject-only consumer; records last assessment; does not start Kite. |

Duplicate WebSocket ownership is refused by construction: session holds one feed; lifecycle attaches to that feed’s ticker.

---

## Health-gate design

Module: `src/desk_ops/options_market_gate.py`  
Entry: `assess_live_options_market(live_feed, now, max_quote_age_seconds=...)`.

Stable reason codes (non-exhaustive):

| Code | Meaning |
|------|---------|
| `OPTIONS_MARKET_OK` | Validated fresh CE/PE snapshot |
| `OPTIONS_FEED_NOT_BOUND` | No live feed |
| `OPTIONS_FEED_CONFIG_MISSING` | Age bound / clock missing |
| `OPTIONS_FEED_SHUTDOWN` | Shutdown started — no late revival |
| `OPTIONS_FEED_DISCONNECTED` | Transport down |
| `OPTIONS_FEED_RECONNECTING` | Lifecycle reconnecting |
| `OPTIONS_FEED_RECONNECT_EXHAUSTED` | Reconnect budget exhausted |
| `OPTIONS_SUBSCRIPTIONS_NOT_RESTORED` | Selection not restored |
| `OPTIONS_SUBSCRIPTION_GENERATION_INVALID` | Buffered quotes not current generation |
| `OPTIONS_SNAPSHOT_STALE` | Present quotes aged out / snapshot as_of stale |
| `OPTIONS_CE_COVERAGE_INSUFFICIENT` | Fresh CE &lt; selected CE |
| `OPTIONS_PE_COVERAGE_INSUFFICIENT` | Fresh PE &lt; selected PE |
| `OPTIONS_QUOTE_INVALID_OR_CROSSED` | Invalid book |
| `OPTIONS_DATA_UNHEALTHY` | Residual `data_healthy=false` |
| `OPTIONS_SNAPSHOT_UNAVAILABLE` | Builder failed / empty after checks |
| `OPTIONS_SELECTION_FAILED` | Selection missing CE/PE |

Transport connected alone never yields `allowed=True`.

---

## Snapshot validation rules

Reuse existing project contracts (no new freshness thresholds invented):

- `SelectionConfig.max_quote_age_seconds` / desk `DeskConfig.max_quote_age_seconds` (synthetic test config uses **10s**; assessments honor the desk-provided bound).
- Full selected CE and PE windows must be `CONTRACT_FRESH` for `data_healthy`.
- `book_verdict` rejects crossed/invalid books.
- Quotes tagged with prior `subscription_generation` count as missing for health; if still buffered → generation gate.
- Snapshot `as_of` must be timezone-aware and ≤ max age; empty/unavailable snapshots are rejected.
- Shutdown (`stopped`) blocks assessment before any health revival.

---

## Failure and recovery behavior

| Condition | Gate | Decision path |
|-----------|------|---------------|
| Disconnect mid-session | `OPTIONS_FEED_DISCONNECTED` | Blocked; no old snapshot |
| Reconnecting | `OPTIONS_FEED_RECONNECTING` | Blocked |
| Reconnect without subs | subscriptions / disconnected | Blocked |
| Only CE or only PE fresh | CE/PE coverage | Blocked |
| Quotes stale | `OPTIONS_SNAPSHOT_STALE` | Blocked |
| Crossed book | invalid book | Blocked |
| Old generation quotes after restore | generation invalid | Blocked |
| Fresh CE+PE after reconnect | `OPTIONS_MARKET_OK` | Snapshot may enter pipeline |
| Shutdown / late ticks | `OPTIONS_FEED_SHUTDOWN` | Blocked; lifecycle ignores late callbacks |
| Unbound feed / missing age | not bound / config | Blocked |

Recovery is re-admission only when a **new** current-generation, fully covered, fresh snapshot passes the gate. Open positions are not closed by this gate (existing desk policy).

---

## Test cases and results

Command (venv, isolated, no live Kite):

```text
.\.venv\Scripts\python.exe -B -m unittest ^
  tests.test_m13_options_deskruntime ^
  tests.test_desk_ops ^
  tests.test_options_live_feed_reliability ^
  tests.test_kite_options_snapshot ^
  tests.test_options_ticker_lifecycle ^
  tests.test_desk_health -v
```

**Result: 135 tests OK** (includes 16 M13 A–O + observability).

| ID | Scenario | Result |
|----|----------|--------|
| A | Healthy initial feed + valid snapshot | PASS |
| B | Disconnected before consumption | PASS — `BLOCK_OPTIONS_MARKET` / `DISCONNECTED` |
| C | Reconnecting lifecycle | PASS — `RECONNECTING` |
| D | Reconnect without restored subscriptions | PASS — blocked |
| E | Insufficient fresh CE | PASS — `CE_COVERAGE` |
| F | Insufficient fresh PE | PASS — `PE_COVERAGE` |
| G | Stale snapshot | PASS — `STALE` |
| H | Invalid / crossed book | PASS — `INVALID_BOOK` |
| I | Older subscription generation | PASS — `GENERATION` |
| J | Healthy recovery after reconnect | PASS — gate PASS; not market-blocked |
| K | Shutdown while connected | PASS — `SHUTDOWN` |
| L | Late tick after shutdown | PASS — remains `SHUTDOWN` |
| M | Runtime restart / clean ownership | PASS — distinct feeds; stopped prior session |
| N | Missing config / unbound feed | PASS — `NOT_BOUND` / `CONFIG` |
| O | Normal desk op with valid options data | PASS — status + dashboard fields; no secrets |

---

## Acceptance-criteria matrix

| # | Criterion | Verdict |
|---|-----------|---------|
| 1 | DeskRuntime consumes existing options market-data pipeline | **PASS** — `assess` → snapshot → workflow |
| 2 | Feed and ticker lifecycle ownership unambiguous | **PASS** — `OptionsFeedSession` |
| 3 | Reconnect state propagates to runtime | **PASS** — tests C, D |
| 4 | Current-generation subscription restoration respected | **PASS** — test I |
| 5 | Fresh CE and PE required before healthy consumption | **PASS** — tests E, F, J |
| 6 | Invalid or stale snapshots rejected | **PASS** — tests G, H |
| 7 | Data-health failures fail closed | **PASS** — A–N |
| 8 | Shutdown prevents late health revival | **PASS** — tests K, L |
| 9 | Decision/reporting exposes status and rejection reasons | **PASS** — traces + `last_options_market_status` + dashboard |
| 10 | Deterministic risk controls unchanged | **PASS** — no risk module edits; pipeline still downstream of gate |
| 11 | Isolated tests cover critical failure/recovery paths | **PASS** — A–O |
| 12 | Relevant isolated regressions pass | **PASS** — 135 OK |

---

## Known limitations

- Continuous desk CLI is **not** auto-wired to open a live Kite session; injection remains explicit (safe for PAPER prep).
- `Dashboard.options_market` may call `assess()` when no prior evaluate status exists (read-only; no network).
- Unhealthy options at `start()` still yield `MONITOR_ONLY` via feed status; mid-session disconnect while mode remains `TRADING` is blocked at evaluate by the options gate (proven in B/C).
- Full suite and live market-data validation were **not** run (milestone safety boundary).

---

## Deferred work (not M13)

- Operator wiring of `OptionsFeedSession` into continuous desk CLI with approved live auth.
- Paper order execution / position management / trade journaling changes.
- Multi-session paper validation (later milestones).
- Live reconnect drill against DeskRuntime evaluate loop (requires separate approval).

**Do not start M14 automatically.**

---

## Final verdict

**M13: PASS**

DeskRuntime can consume a validated, fresh NIFTY options snapshot through the existing live-feed pipeline and demonstrably refuses unhealthy data with explicit reason codes. Correctness and fail-closed safety take priority over execution features; this milestone does not authorize trading.
