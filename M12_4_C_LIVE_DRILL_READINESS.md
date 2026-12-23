# M12.4-C: Live Reconnect Drill Readiness Audit

**Date:** 16 December 2026  
**Mode:** Read-only engineering audit. **No live connection, no interrupt, no code changes, no commit.**  
**Inputs:** `M12_4_B_RECONNECT_INSTRUMENTATION.md`, `M12_4_LIVE_RECONNECT_DRILL_PREPARATION.md`, lifecycle/feed/smoke sources, focused reconnect/lifecycle/reliability/smoke tests.

---

## Final verdict

**READY** for one controlled live Kite options reconnect drill, subject to operator prerequisites and the procedure below.

Meaning of READY here:

- Acceptance requirements **1–11** are satisfied by **code + isolated mock tests**.
- Live SDK interrupt/reconnect behaviour remains **NOT PROVEN** until the drill runs.
- Induction remains an **operator-scoped outbound/WS block** (not `KiteTicker.close()`).

Do not treat READY as sustained reliability or as authorization already granted to execute; it means the observability and fail-closed machinery are adequate to run and score one short drill.

---

## Requirement-by-requirement

| # | Requirement | Verdict | Evidence |
|---|-------------|---------|----------|
| 1 | Reconnect attempts increment correctly and do not double-count | **PASS** | Lifecycle emits `RECONNECTING` / `RECONNECT_EXHAUSTED` with `attempt` + feed `reconnect_attempts`. Smoke sets `counters.reconnect_attempts = max(current, observed)` (`kite_options_smoke.record_lifecycle_event`). Same attempt re-delivered cannot increase the counter. Test: `test_reconnect_attempt_accounting`. |
| 2 | Lifecycle timestamps represent actual callback/state transitions | **PASS** | Events stamped with runner `clock()` at callback/transition handling time (`record_lifecycle_event`, `sample_health`). Ordering test: `test_lifecycle_event_ordering_and_timestamps`. Not exchange timestamps — wall/callback time is correct for drill sequencing. |
| 3 | Connected does not imply data healthy | **PASS** | `handle_ticker_connect` / `CONNECTED_SUBS_RESTORED` never set `data_healthy`. `health.data_healthy` requires connected + restored + fresh full CE+PE window (`options_live_feed.health`). Tests: `test_connected_versus_data_healthy_transitions`, lifecycle premature-health tests. |
| 4 | Health invalidated immediately on disconnect | **PASS** | `on_close` → `mark_disconnected` (clears connected/subs) → emit `DISCONNECTED` → forced `sample_health` → `DATA_UNHEALTHY` when previously healthy. `data_healthy` false while `CONN_RECONNECTING` / disconnected. Tests: disconnect + reconnecting lifecycle cases. |
| 5 | Subscriptions restored and verified after reconnect | **PASS** | Post-disconnect `on_connect` → `complete_reconnect` → `restore_subscriptions` + token-set match. Event detail includes `subscriptions_restored`, `subscription_generation`. Smoke flag `subscriptions_restored_after_reconnect`. Tests: lifecycle restore + instrumentation post-reconnect path. |
| 6 | Old-generation quotes cannot restore health | **PASS** | `restore_subscriptions` increments `_subscription_generation`; freshness treats mismatched `_quote_generation` as missing. Test: `test_subscription_generation_protections_retained`. |
| 7 | Fresh CE and PE independently demonstrated after reconnect | **PASS** | Separate counters `post_reconnect_ce_accepted` / `post_reconnect_pe_accepted` only after `_reconnect_phase` and restored subs. CE-only path leaves `data_healthy=false`. Test: `test_post_reconnect_ce_pe_acceptance_evidence`. |
| 8 | Recovery timestamps/flags accurately represent recovery | **PASS** | `initial_data_healthy_at`, `data_healthy_restored_at`, `saw_data_healthy_before_disconnect`, `saw_data_healthy_after_reconnect` updated only on true→healthy transitions with phase guards. Forced snapshots on transport events. |
| 9 | Reconnect exhaustion fail-closed | **PASS** | Over-budget `on_reconnect` / `on_noreconnect` → `EXHAUSTED`, `stop_retry`, no revive via later `on_connect`. Tests: exhaustion instrumentation + lifecycle exhaustion. |
| 10 | Shutdown prevents late callback revival | **PASS** | `request_shutdown` / `stopped`; lifecycle `_is_stopped` gates connect/ticks/reconnect; ingest returns `FEED_STOPPED`. Test: `test_exhaustion_and_shutdown_behaviour`, late-callback lifecycle tests. |
| 11 | Smoke evidence distinguishes the five recovery outcomes | **PASS** | Distinguishable from emitted fields (see matrix below). No automated scorer — operator/reviewer interprets JSON/stdout. |

### Requirement 11 — outcome discrimination matrix

| Outcome | How to read evidence |
|---------|----------------------|
| No reconnect occurred | `reconnect_attempts=0`, no `RECONNECTING` in `lifecycle_events`; typically `disconnect_events=0` during session (final `close()` after shutdown does not emit `DISCONNECTED` because `stopped` short-circuits) |
| Reconnect attempted but failed | `reconnect_attempts≥1` and (`reconnect_exhausted=true` **or** no successful post-phase `CONNECTED_SUBS_RESTORED` / `subscriptions_restored_after_reconnect=false`) and `saw_data_healthy_after_reconnect=false` |
| Reconnected but subscriptions not restored | Post-phase `CONNECTED_SUBS_RESTORED` with `detail.subscriptions_restored=false` (or absent success flag); `final_subscriptions_restored=false`; post-reconnect CE/PE stay 0 while unrestored |
| Subscriptions restored but fresh CE/PE missing | `subscriptions_restored_after_reconnect=true`, `post_reconnect_ce_accepted` and/or `post_reconnect_pe_accepted` incomplete relative to full window, `saw_data_healthy_after_reconnect=false`, timeline shows no post-phase `DATA_HEALTHY` |
| Full recovery achieved | Pre-phase healthy → `DISCONNECTED` → `RECONNECTING` → `CONNECTED_SUBS_RESTORED` (true) → post-reconnect CE **and** PE accepted → `DATA_HEALTHY` / `saw_data_healthy_after_reconnect=true` / `data_healthy_restored_at` set; `reconnect_exhausted=false` |

---

## Race conditions and observability gaps

| Item | Severity | Notes |
|------|----------|-------|
| Threaded `connect()` vs `on_connect` | **Mitigated** | B5: no premature `mark_connected` when lifecycle attached; `connection_ok` only from `on_connect`. Tested. |
| Shutdown `close()` vs disconnect counting | **Mitigated** | `on_close` returns early when `feed.stopped`, so end-of-run `close()` does not inflate `disconnect_events`. |
| Smoke vs feed attempt count on over-budget attempt | **Low** | Exhausting attempt may set smoke counter to SDK `attempt` (e.g. 3) while feed retained max in-bound count (e.g. 2). Not double-counting the same event; document when scoring. |
| Event timestamps | **Low** | Runner clock at callback time, not exchange time. Adequate for drill ordering. |
| Post-reconnect CE/PE counters | **Low** | Cumulative for the session reconnect phase, not per-cycle buckets. Fine for a single interrupt. |
| Explicit `subscription_generation_before/after` fields | **Low** | Generation appears in `CONNECTED_SUBS_RESTORED` detail, not as top-level pair. |
| Automated pass/fail scorer | **Gap** | Fields support discrimination; no dedicated drill-result classifier. Human scoring required. |
| Live SDK interrupt path | **NOT PROVEN** | Never exercised against real Kite transport in this programme. |
| Prep doc §5 “MISSING” list | **Stale** | Superseded by M12.4-B field set; use B report + this audit for current evidence. |

---

## Exact live drill procedure

### Prerequisites

1. Explicit operator approval to run the live drill (this audit is not that approval by itself).
2. NSE cash/F&O session open (or accept CONDITIONAL if CE/PE silent).
3. Valid daily Kite session (do not paste tokens into chat/logs).
4. Project venv; repo root.
5. Market-data only: `--kite-options-smoke --confirm-live-market-data` only — no PAPER, continuous, or order flags.
6. Ability to apply a **scoped** brief outbound block to the Kite WebSocket path (or equivalent NIC disable) without using `ticker.close()`.

### Command

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops --kite-options-smoke --confirm-live-market-data --duration-seconds 90
```

Prefer **90–120s**. Plan interrupt ~20–30s after start so backoff + recovery fit before shutdown.

### Steps

1. Start the command; confirm stdout shows connection progress and note `evidence_path` when printed.
2. Wait until pre-interrupt healthy is plausible (accepted CE+PE flowing; after run, confirm `saw_data_healthy_before_disconnect=true` / `initial_data_healthy_at`).
3. Induce transport loss **5–15s** via scoped outbound/WS block. **Do not** call `KiteTicker.close()` / `stop()` to induce reconnect (`close()` calls `stop_retry()`).
4. Restore connectivity; do not Ctrl+C unless aborting.
5. Let duration elapse for clean `lifecycle.shutdown` then `close_ticker`.
6. Collect `.kite/options_smoke/run_*/smoke_report.json`.
7. Score with the requirement-11 matrix and prep report Section 6 pass/fail list.

### Recovery / abort criteria

| Condition | Action |
|-----------|--------|
| Auth/session failure at start | Abort; fix auth offline; do not force interrupt |
| Interrupt affects unrelated critical systems | Restore network immediately; abort drill; treat as invalid evidence |
| Desire to place orders / enable PAPER | Abort |
| `reconnect_exhausted=true` before recovery | Fail closed — record as failed recovery, not PASS |
| Ctrl+C mid-run | Abort; evidence may be incomplete (`interrupted`) |
| Full recovery flags/timeline met | PASS for this single drill only — no sustained claim |

### Drill PASS (summary)

Live websocket observed; healthy before interrupt; `DISCONNECTED` then `RECONNECTING` with `reconnect_attempts≥1`; subscriptions restored after reconnect; post-reconnect CE **and** PE accepted; `saw_data_healthy_after_reconnect=true`; `reconnect_exhausted=false`; `clean_shutdown=true`; `orders_placed=0`.

---

## Summary

- **Engineering readiness:** READY.  
- **Live reconnect proof:** still outstanding.  
- **Next step:** explicitly approved single short live interrupt/reconnect drill using the procedure above; stop after scoring evidence. No broker execution expansion.
