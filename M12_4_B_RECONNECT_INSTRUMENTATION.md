# M12.4-B: Bounded Live Reconnect Instrumentation

**Date:** 16 December 2026  
**Status:** Instrumentation complete. Isolated tests passed. **No live Kite connection or interrupt drill executed.**  
**Authority:** `M12_4_LIVE_RECONNECT_DRILL_PREPARATION.md` blockers B1–B5.

---

## Files changed

| Path | Role |
|------|------|
| `src/integrations/kite/options_ticker_lifecycle.py` | Emit redacted lifecycle events via `on_event` |
| `src/desk_ops/kite_options_smoke.py` | Reconnect counters, timeline, post-reconnect CE/PE, B5 fix, evidence fields |
| `tests/test_reconnect_instrumentation.py` | **New** focused instrumentation matrix |
| `M12_4_B_RECONNECT_INSTRUMENTATION.md` | This report |

Unchanged by design: feed/snapshot/desk fail-closed gates, risk engine, no broker/PAPER/DB paths, no reconnect induction helper that calls `close()`.

---

## B1–B5 implementation

### B1 — Reconnect counter incremented correctly

- `OptionsTickerLifecycle.on_reconnect` emits `RECONNECTING` / `RECONNECT_EXHAUSTED` with `attempt` and `reconnect_attempts`.
- Smoke `note_lifecycle_callback` / `record_lifecycle_event` updates `SmokeCounters.reconnect_attempts` from those details (max of observed attempt counts).
- `disconnect_events` increments on `DISCONNECTED`.

### B2 — Timestamped lifecycle and `data_healthy` timeline

- Lifecycle events: `CONNECTED_SUBS_RESTORED`, `DISCONNECTED`, `RECONNECTING`, `RECONNECT_EXHAUSTED`, `CONNECTION_ERROR`, `SHUTDOWN` (each with `ts`).
- Runner emits `DATA_HEALTHY` / `DATA_UNHEALTHY` on transitions and appends `HEALTH_SNAPSHOT` reliability payloads on transitions and forced samples.
- End-of-run forces a final health sample into `health_snapshots` and `final_reliability`.

### B3 — Post-reconnect CE/PE acceptance evidence

- After disconnect/reconnect phase begins (`_reconnect_phase`), accepted option packets increment:
  - `post_reconnect_ce_accepted`
  - `post_reconnect_pe_accepted`
- Only while subscriptions are restored (fail-closed if unrestored).
- Flags: `saw_data_healthy_before_disconnect`, `saw_data_healthy_after_reconnect`, `subscriptions_restored_after_reconnect`, timestamps `initial_data_healthy_at` / `data_healthy_restored_at`.

### B4 — Mid-run interrupt hook (prep report)

- **Not inventing** a reconnect trigger and **not** using `KiteTicker.close()` to induce reconnect (SDK `close()` calls `stop_retry()`).
- Operator induction remains the preparation-report method: scoped outbound/WS block during a live smoke run.
- Instrumentation now records the resulting SDK callbacks when that happens.
- Remaining operational gap: no in-process interrupt flag (still OS/firewall). Documented as remaining limitation, not a silent claim of induction.

### B5 — Premature `mark_connected` after threaded `connect()` removed

- `run_bounded` **no longer** calls `feed.mark_connected(...)` immediately after `connect()` returns when a lifecycle is attached.
- Live path: `connection_ok` is set only from the SDK `on_connect` wrapper; subscription restore remains `handle_ticker_connect` only.
- Non-ticker mock path (no lifecycle): still `mark_connected` after successful mock `connect` so packet_source tests keep working.

---

## Test commands and results

```text
.\.venv\Scripts\python.exe -m unittest \
  tests.test_reconnect_instrumentation \
  tests.test_options_ticker_lifecycle \
  tests.test_options_live_feed_reliability \
  tests.test_kite_options_smoke \
  tests.test_kite_live_market_data \
  tests.test_kite_options_snapshot -v
```

**Result: 92 passed, 0 failed.**  
Mocked transport only. No live connection. No full suite.

New coverage includes: reconnect accounting, event order/timestamps, connected vs data-healthy, post-reconnect CE/PE, premature-connect prevention, exhaustion/shutdown, subscription-generation retention, evidence field presence.

---

## Evidence fields available for the future live drill

Stdout / JSON (`.kite/options_smoke/.../smoke_report.json`) now include:

| Field | Purpose |
|-------|---------|
| `reconnect_attempts` | SDK reconnect attempts observed |
| `disconnect_events` | Disconnect callback count |
| `post_reconnect_ce_accepted` / `post_reconnect_pe_accepted` | Fresh CE/PE after reconnect phase |
| `lifecycle_events[]` | Timestamped event timeline |
| `health_snapshots[]` | Reliability snapshots on transitions |
| `initial_data_healthy_at` / `data_healthy_restored_at` | Healthy before interrupt / after recovery |
| `saw_data_healthy_before_disconnect` | Pre-interrupt healthy achieved |
| `saw_data_healthy_after_reconnect` | Post-recovery healthy achieved |
| `subscriptions_restored_after_reconnect` | Subs verified after reconnect |
| `reconnect_exhausted` | Fail-closed exhaustion |
| `final_connection_state` / `final_data_healthy` / `final_subscriptions_restored` | End state |
| `final_reliability` | Full `reliability_report` dict (no secrets) |

Existing safety lines retained: `orders_placed=0`, `paper_trades=disabled`, `market_data_only=true`.

---

## Remaining limitations and blockers

| Item | Status |
|------|--------|
| Live interrupt/reconnect drill | **Not run** (stop condition) |
| In-process interrupt induction | Still not provided; use scoped OS/firewall block per prep report |
| Duration ceiling 120s | Unchanged (B6) — plan interrupt early in a 90–120s run |
| Auth / market open / NFO permissions | Operator prerequisites (B7) |
| Sustained multi-hour reliability | Not claimed |
| DeskRuntime continuous live paper | Not wired |

**Next validation step (not executed):** After explicit approval, run one short live smoke with a scoped transport interrupt and score against `M12_4_LIVE_RECONNECT_DRILL_PREPARATION.md` Section 6 using the new evidence fields.

---

## Safety

- No live Kite connection.
- No network/firewall changes.
- No orders / PAPER / DB writes.
- No git stage/commit/push.
