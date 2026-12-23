# M12.2: Live Options Feed Reliability and Recovery

**Date:** 16 December 2026  
**Scope:** Bounded reliability for `OptionsLiveFeed` — reconnect, subscription restore, freshness/coverage fail-closed.  
**Live market test:** Not run (stop condition). Prior 30s smoke remains connectivity evidence only.

---

## Files inspected

| Area | Path |
|------|------|
| Live feed | `src/integrations/kite/options_live_feed.py` |
| Quotes / freshness | `src/integrations/kite/option_quotes.py` |
| Chain snapshot | `src/integrations/kite/options_chain_snapshot.py` |
| Desk adapter | `src/desk_ops/feeds.py` (`KiteOptionsFeed`) |
| Continuous source | `src/desk_ops/kite_live_source.py` |
| Smoke runner | `src/desk_ops/kite_options_smoke.py` |
| Existing live tests | `tests/test_kite_live_market_data.py` |
| Snapshot tests | `tests/test_kite_options_snapshot.py` |
| Smoke tests | `tests/test_kite_options_smoke.py` |
| Supervisor / recovery patterns (reuse ideas only) | `src/monitoring/recovery.py`, `src/integrations/kite/feed_health.py`, `src/integrations/kite/live_quality.py` |

---

## Files changed

| Path | Change |
|------|--------|
| `src/integrations/kite/options_live_feed.py` | Bounded reconnect states; `data_healthy` vs connected; subscription restore verification; per-contract freshness; `reliability_report`; split `EXACT_DUPLICATE` / `OUT_OF_ORDER` |
| `src/integrations/kite/options_chain_snapshot.py` | Fail closed unless `subscriptions_restored` and `data_healthy` |
| `src/desk_ops/feeds.py` | Desk `FEED_CONNECTED` only when `data_healthy` and snapshot complete |
| `src/desk_ops/kite_live_source.py` | Poll waits when subscriptions unrestored or reconnect exhausted |
| `src/desk_ops/kite_options_smoke.py` | Count exact-duplicate / out-of-order from new reject codes |
| `tests/test_options_live_feed_reliability.py` | **New** reliability matrix (mocked transport) |
| `tests/test_kite_live_market_data.py` | Expect split reject codes |
| `M12_2_OPTIONS_FEED_RELIABILITY.md` | This report |

---

## Existing protections reused

- `freshness_verdict` / `book_verdict` from `option_quotes.py`
- Packet ingest timestamp monotonicity (now classified)
- Snapshot full-window fail-closed (missing/stale/invalid lots/multiplier)
- Smoke CE/PE coverage and evidence counters
- Selection / O4 multiplier / instrument master rules (unchanged)
- Deterministic risk engine (untouched)
- No broker order APIs

---

## New protections implemented

| Protection | Behaviour |
|------------|-----------|
| Transport states | `DISCONNECTED` → `RECONNECTING` → `CONNECTED` / `EXHAUSTED` |
| Bounded reconnect | `begin_reconnect` / `complete_reconnect`; default max 5 attempts |
| Subscription gate | Reconnect success requires restored token set matching selection |
| Connected ≠ data-healthy | `FEED_CONNECTED` + fresh index ≠ trading-ready chain |
| `data_healthy` | Connected + restored subs + fresh index + all selected contracts fresh/valid books |
| Per-contract visibility | `contract_freshness()` / CE·PE fresh counts in health |
| Fail-closed downstream | Snapshot empty; desk status not `CONNECTED`; continuous poll `WAITING` when unhealthy |
| Stale eligibility | Expired quotes never emit observations or snapshots |
| Packet rejects | `EXACT_DUPLICATE`, `OUT_OF_ORDER`, `EXCHANGE_TIMESTAMP_MISSING` |
| Reliability report | `reliability_report(now)` structured dict (no secrets) |
| Shutdown mid-reconnect | `shutdown_during_reconnect()` clears connected/subs flags |

---

## Reliability report schema (`reliability_report`)

| Field | Meaning |
|-------|---------|
| `connection_state` | Transport lifecycle |
| `feed_state` | `CONNECTED` / `DEGRADED` / `DISCONNECTED` |
| `connected` | Transport connected flag |
| `subscriptions_restored` | Subscribed set matches expected tokens |
| `data_healthy` | Safe for chain trading decisions |
| `reconnect_attempts` / `reconnect_exhausted` / `max_reconnect_attempts` | Bounded recovery |
| `contracts_*` / `ce_fresh` / `pe_fresh` | Coverage and freshness |
| `coverage[]` | Per-symbol status |
| `reason` | Last failure / degradation reason |

Rejected packet classifications (ingest): `EXACT_DUPLICATE`, `OUT_OF_ORDER`, `EXCHANGE_TIMESTAMP_MISSING`, `UNKNOWN_OR_UNSUBSCRIBED_TOKEN`, plus extract errors.

---

## Tests run and results

```text
.\.venv\Scripts\python.exe -m unittest \
  tests.test_options_live_feed_reliability \
  tests.test_kite_live_market_data \
  tests.test_kite_options_snapshot \
  tests.test_kite_options_smoke -v
```

**Result: 68 passed, 0 failed.**  
No live Kite connection. No full suite. No production DB.

### Matrix coverage

| Scenario | Test |
|----------|------|
| Initial connection failure | `test_initial_connection_failure` |
| Connection loss after subscription | `test_connection_loss_after_subscription` |
| Reconnection success | `test_reconnection_success_restores_subscriptions` |
| Reconnection exhaustion | `test_reconnection_exhaustion` |
| Subscription restoration after reconnect | same + restore failure tests |
| Duplicate packets | `test_duplicate_packet_handling` |
| Out-of-order packets | `test_out_of_order_packet_handling` |
| Stale quote detection | `test_stale_quote_detection` |
| Missing contract coverage | `test_missing_contract_coverage` |
| Partial CE/PE coverage | `test_partial_ce_pe_coverage` |
| Recovery after temporary gap | `test_recovery_after_temporarily_missing_packets` |
| Shutdown during reconnect | `test_shutdown_during_reconnect` |
| No valid data after freshness expires | `test_no_data_valid_after_freshness_expires` |
| Connected vs data-healthy | `test_connected_vs_data_healthy_distinction` |

---

## Acceptance checklist

1. Deterministic tests cover required recovery/failure scenarios — **PASS**
2. Reconnection cannot silently claim healthy without restored subscriptions — **PASS**
3. Incomplete/stale data cannot pass downstream as healthy — **PASS** (snapshot + desk status + continuous gate)
4. Feed-health distinguishes connectivity from data quality — **PASS** (`connected` / `FEED_CONNECTED` vs `data_healthy`)
5. Existing isolated regressions pass — **PASS** (68/68)
6. Structured reliability report produced — **PASS** (this doc + `reliability_report()`)
7. Known limitations identified — **PASS** (below)

---

## Known limitations

1. **No live reconnect evidence.** Prior smoke had 0 reconnects over 30s; live recovery under real disconnects is unproven.
2. **No automatic WebSocket reconnect loop in the ticker adapter.** Callers must invoke `begin_reconnect` / `complete_reconnect` (smoke/runtime wiring still separate).
3. **Backoff timing not implemented.** Attempts are counted; sleep/jitter policy left to the caller.
4. **Single-observation continuous path** can admit one fresh ATM-preferring option when index+subs are ok even if the full window is incomplete; **chain snapshot / desk FEED_CONNECTED** remain fail-closed on incomplete coverage.
5. **Quote buffer retained across disconnect** (by design); eligibility is gated by freshness + health, not cleared.
6. **Sustained multi-hour reliability** not claimed.

---

## Recommended next milestone

**M12.3 / M13 (approved scope only):** Wire a long-lived live session that drives `begin_reconnect` / `complete_reconnect` on ticker callbacks, then run an **explicitly approved** interrupt/reconnect live drill (short, evidenced) before any DeskRuntime continuous live paper loop. Do not expand into broker order execution.
