# M12.3: Kite Ticker Reconnect Lifecycle Integration

**Date:** 16 December 2026  
**Scope:** Wire existing M12.2 reconnect state machine into KiteTicker callbacks.  
**Live reconnect drill:** Not run (stop condition).

---

## Investigation summary

| Question | Finding |
|----------|---------|
| Who owns transport reconnect? | **KiteTicker** (pykiteconnect). Auto-reconnect is on by default with exponential backoff (`reconnect_max_tries`, `reconnect_max_delay`). |
| Competing loop? | **No.** Do not call `ws.stop()` in `on_close` if SDK reconnect should continue. Use `stop_retry()` only when feed budget is exhausted or operator shuts down. |
| Callback surface | `on_connect`, `on_close`, `on_error`, `on_reconnect(ws, attempts_count)`, `on_noreconnect(ws)`, `on_ticks` |
| Prior pattern in repo | `NiftyLiveCollector._wire_callbacks` in `live_feed.py` already uses `on_reconnect` / `on_noreconnect` for index collector. |
| Pre-M12.3 options smoke | Only wired `on_connect` → `restore_subscriptions`, `on_close` → `mark_disconnected`. Did not drive `begin_reconnect` / exhaustion / post-reconnect freshness generation. |

---

## Callback flow

```
KiteTicker (transport owner)
  │
  ├─ on_connect ──────────► feed.handle_ticker_connect(ws)
  │                           ├─ initial: restore_subscriptions (verify token set)
  │                           └─ after reconnect: complete_reconnect (verify token set)
  │                         Never claims data_healthy.
  │
  ├─ on_close ────────────► feed.mark_disconnected  (data_healthy=False immediately)
  │                         Does NOT call ws.stop() (preserves SDK reconnect).
  │
  ├─ on_reconnect(n) ─────► feed.note_sdk_reconnect_attempt(n)
  │                           ├─ within bound → CONN_RECONNECTING
  │                           └─ over bound → EXHAUSTED + ticker.stop_retry()
  │
  ├─ on_noreconnect ──────► feed.note_reconnect_exhausted  (fail-closed)
  │
  ├─ on_error ────────────► feed.note_connection_failure + optional runner hook
  │
  └─ on_ticks ────────────► ingest (gated if stopped)
                            data_healthy only after fresh CE+PE for current
                            subscription generation
```

### State transitions

| Event | Connection state | `data_healthy` |
|-------|------------------|----------------|
| Initial `on_connect` + restore OK | `CONNECTED` | false until full fresh CE+PE window |
| Full fresh CE+PE accepted | `CONNECTED` | **true** |
| `on_close` | `DISCONNECTED` | false |
| `on_reconnect` | `RECONNECTING` | false |
| Post-reconnect `on_connect` + restore OK | `CONNECTED` | false until **new** CE+PE packets |
| Attempt > feed max / `on_noreconnect` | `EXHAUSTED` | false |
| `shutdown` / late callbacks | `DISCONNECTED` + `stopped` | false; revive blocked |

**Subscription generation:** each successful `restore_subscriptions` increments a generation. Quotes accepted before that generation are treated as missing for health/eligibility so retained pre-disconnect quotes cannot silently restore `data_healthy`.

---

## Files changed

| Path | Change |
|------|--------|
| `src/integrations/kite/options_ticker_lifecycle.py` | **New** — `OptionsTickerLifecycle`, attach helpers, reconnect bound aligner |
| `src/integrations/kite/options_live_feed.py` | `handle_ticker_connect`, `note_sdk_reconnect_attempt`, `note_reconnect_exhausted`, `request_shutdown`/`stopped`, subscription generation gate |
| `src/desk_ops/kite_options_smoke.py` | Smoke attach uses lifecycle; shutdown stops retries |
| `tests/test_options_ticker_lifecycle.py` | **New** lifecycle matrix |
| `M12_3_TICKER_RECONNECT_LIFECYCLE.md` | This report |

Unchanged intentionally: full-window snapshot gate, O4 multiplier, selection, risk engine, no broker orders.

---

## Tests run and results

```text
.\.venv\Scripts\python.exe -m unittest \
  tests.test_options_ticker_lifecycle \
  tests.test_options_live_feed_reliability \
  tests.test_kite_live_market_data \
  tests.test_kite_options_snapshot \
  tests.test_kite_options_smoke -v
```

**Result: 82 passed, 0 failed.** Mocked transport only. No live Kite. No full suite.

Lifecycle coverage includes: disconnect, reconnect, subscription restore, reconnect without fresh packets, CE-only, PE-only, CE+PE restore, exhaustion, noreconnect, shutdown during reconnect, late callbacks after shutdown, repeated cycles, premature-health guard.

---

## Acceptance checklist

1. Actual ticker callbacks drive existing reconnect state machine — **PASS**
2. Subscription restoration verified — **PASS**
3. Fresh CE and PE required before health restoration — **PASS** (generation + full-window)
4. Reconnect exhaustion fails closed — **PASS**
5. Shutdown prevents late callback revival — **PASS**
6. Deterministic isolated tests pass — **PASS**
7. Existing M12.2 tests continue passing — **PASS**
8. Structured report documents implementation and limitations — **PASS**

---

## Remaining limitations

1. **No live interrupt/reconnect evidence** under real Kite network conditions.
2. **SDK vs feed attempt budgets** must stay aligned (`configure_ticker_reconnect_bounds`); misconfigured live ticker factories could still use a higher SDK default until attach runs.
3. **Backoff timing** remains SDK-owned; feed only mirrors attempt counts.
4. **DeskRuntime continuous live paper loop** still not wired as a long-lived session consumer of this lifecycle.
5. Sustained multi-hour reconnect resilience is not claimed.

---

## Recommended next validation step (not executed)

Run an **explicitly approved**, short live interrupt/reconnect drill using the options smoke path with lifecycle wired: force a disconnect (or wait for a natural drop), confirm `on_reconnect` → subscription restore → fresh CE+PE before `data_healthy`, and capture evidence under `.kite/options_smoke/`. Do not expand into broker execution or unsupervised continuous paper trading.
