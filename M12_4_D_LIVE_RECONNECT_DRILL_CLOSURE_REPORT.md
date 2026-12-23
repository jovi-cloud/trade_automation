# M12.4-D: Controlled Live Reconnect Drill — Closure Report

**Date:** 16 December 2026  
**Milestone:** M12.4-D Controlled Live Options WebSocket Reconnect Drill  
**Audit mode:** Evidence review and documentation only. **No live re-drill. No firewall/Task Scheduler/DNS/Kite/broker operations by the auditor.**

---

## 1. Executive verdict

**PASS — CONTROLLED LIVE RECONNECT DRILL** (with explicit causality limit)

During one approved 90-second live Kite options smoke session the operator **successfully executed** the scoped Step B firewall interruption procedure (register failsafe → pre-block guard → apply/remove block → zero-rule verify → unregister failsafe). Independently, the smoke JSON shows a full **observed** recovery sequence: disconnect (1006) → SDK reconnect attempts → subscription restoration (generation 2) → fresh post-reconnect CE and PE → data health restored → clean duration-elapsed shutdown with zero orders.

**What this does *not* prove:** that the WebSocket disconnect was **caused by** the firewall block. Disconnect at `15:25:15.924` precedes logged `block_applied_at` (`15:25:16.967`). Step B creates rules sequentially and stamps `block_applied_at` only after all rules exist and are counted, so the first rule *may* have been active earlier — but evidence lacks per-rule creation timestamps and does not identify which resolved IP the live socket used. Causal attribution is therefore **NOT PROVEN**.

**This is evidence of one successful recovery observation under a controlled interrupt procedure, not proof of firewall causation or of sustained operational reliability.**

---

## 2. Scope and safety boundaries

| In scope | Out of scope / not claimed |
|----------|----------------------------|
| Live market-data WebSocket only (`--kite-options-smoke --confirm-live-market-data`) | Broker orders, PAPER, production DB |
| Scoped outbound TCP block of Step A–resolved IPs | Broad NIC/Wi‑Fi kill; `KiteTicker.close()` induction |
| Primary 10s unblock + scheduled failsafe registration | Proof that the 60s failsafe **executed** |
| Single 90s session scoring | Multi-day / sustained reconnect reliability |
| Operator Step B screenshot + durable smoke JSON | Auditor re-execution of PowerShell or live smoke |

---

## 3. Evidence inventory and provenance

| # | Artifact | Provenance | Role |
|---|----------|------------|------|
| 1 | `M12_4_D_LIVE_RECONNECT_DRILL_RUNBOOK.md` | Repo documentation | Approved procedure |
| 2 | `M12_4_C_LIVE_DRILL_READINESS.md` | Repo documentation | Pre-drill READY (code + mock tests) |
| 3 | `M12_4_B_RECONNECT_INSTRUMENTATION.md` | Repo documentation | B1–B5 instrumentation design |
| 4 | `.kite/options_smoke/run_20261216T152556+0530_options_smoke/smoke_report.json` | **Machine-generated** smoke evidence | Lifecycle, counters, health, shutdown |
| 5 | Operator Administrator PowerShell screenshot (Step B stdout) | **Operator-provided screenshot** — not a separately persisted machine log; **not** re-executed by Cursor | Failsafe register, B2/B2b, block/unblock, cleanup |
| 6 | Implementation under `options_ticker_lifecycle.py`, `options_live_feed.py`, `kite_options_smoke.py` | Source (read for field meaning) | Interpreting JSON semantics |

**Provenance discipline**

- Cursor did **not** independently execute Step B, create firewall rules, register tasks, or run the smoke command for this audit.
- Step B results below are transcribed from the operator-supplied screenshot and labelled as such.
- Smoke JSON fields are taken verbatim from the durable artifact.

---

## 4. Combined chronological timeline

All times **+05:30**. Smoke machine JSON vs operator Step B screenshot noted.

| Time | Source | Event |
|------|--------|--------|
| 15:24:26.088 | Smoke JSON | `started_at` — smoke begins |
| 15:24:26.292 | Smoke JSON | `CONNECTED_SUBS_RESTORED` (subscription_generation **1**) |
| 15:24:26.632 | Smoke JSON | First `DATA_HEALTHY`; `initial_data_healthy_at` |
| 15:25:12.495 | **Operator screenshot** | Failsafe registered; expected 60s; `NextRunTime` → 15:26:12 |
| 15:25:15.643 | **Operator screenshot** | B2b pre-block guard VERIFIED (remaining **56.4s** ≥ 30s) |
| 15:25:15.924 | Smoke JSON | `CONNECTION_ERROR` code **1006**; `DISCONNECTED`; `DATA_UNHEALTHY` |
| 15:25:16.758 | Smoke JSON | `RECONNECTING` attempt **1** |
| 15:25:16.967 | **Operator screenshot** | `block_applied_at`; IPs `13.206.129.83`, `15.207.182.61`; `rule_count=2` |
| 15:25:19.436 | Smoke JSON | `RECONNECTING` attempt **2** |
| 15:25:27.017 | Smoke JSON | `RECONNECTING` attempt **3** |
| 15:25:28.228 | **Operator screenshot** | `block_removed_at` (primary ~10s unblock) |
| 15:25:49.254 | Smoke JSON | `CONNECTED_SUBS_RESTORED` (subscription_generation **2**, restored=true) |
| 15:25:49.511 | Smoke JSON | Post-recovery `DATA_HEALTHY`; `data_healthy_restored_at` |
| 15:25:56.005 | Smoke JSON | `last_packet_at` |
| 15:25:56.112 | Smoke JSON | `SHUTDOWN` reason `smoke_shutdown`; final `DATA_UNHEALTHY` |
| 15:25:56.113 | Smoke JSON | `ended_at`; `status_reason=duration_elapsed` |

### What the timestamps establish vs do not establish

**Step B implementation fact (runbook B3):** rules are created in a `foreach` over `$ips`; then rules are re-enumerated and counted; only then is `block_applied_at` logged. Therefore:

| Established | Not established |
|-------------|-----------------|
| Operator completed scoped interrupt procedure with `step_b_status=VERIFIED` | That firewall activity **caused** the 1006 disconnect |
| `block_applied_at=15:25:16.9676776` = time when **both** rules existed and count verified (`rule_count=2`) | Exact creation time of rule 1 vs rule 2 |
| `block_removed_at=15:25:28.2284709` = primary unblock after ~10s sleep | Which of `13.206.129.83` / `15.207.182.61` the live WebSocket peer used |
| Disconnect `15:25:15.924` is ~1.04s **before** `block_applied_at` | Whether the first rule was already active at disconnect (plausible, **unproven**) |
| Reconnect attempts 1–3 fall between pre-block guard and `block_removed_at` (temporal overlap with the intended interrupt window) | That overlap equals causation |
| Recovery (`CONNECTED_SUBS_RESTORED` gen 2, `DATA_HEALTHY`) occurs **after** `block_removed_at` | That unblock uniquely enabled recovery (temporally consistent, not causally proven) |

**Inference (not evidence):** first-rule-before-stamp could explain disconnect-before-`block_applied_at`. That remains a hypothesis. Report treats disconnect/reconnect as **observed concurrent with** the interrupt procedure, not as **firewall-proven**.

---

## 5. Step B execution evidence

**Provenance:** operator Administrator PowerShell screenshot (not auditor-executed).

| Checkpoint | Screenshot value | Assessment |
|------------|------------------|------------|
| Failsafe registration | `failsafe_registered=true` task=`M124D-KiteWS-Unblock-Failsafe` state=`Ready` | Present |
| Trigger schedule | `failsafe_trigger_verified=true` next_run=`2026-12-16T15:26:12+05:30` (~60s after 15:25:12.495) | Present |
| Pre-block guard | `pre_block_guard_status=VERIFIED` remaining_seconds=`56.4` min_required=`30` | Present |
| Block apply | `block_applied_at=…15:25:16.967` ips=`13.206.129.83,15.207.182.61` rule_count=`2` | Present |
| Primary unblock | `block_removed_at=…15:25:28.228` | Present (~11.3s after apply) |
| Zero rules | `firewall_rules_remaining=0` | Present |
| Failsafe unregister | `failsafe_unregistered=true` reason=`b5_success` | Present |
| Step B status | `step_b_status=VERIFIED` | Present |

**Not demonstrated by this Step B run:** execution of the scheduled failsafe action at `NextRunTime` (task was unregistered after successful primary cleanup before 15:26:12).

---

## 6. Live smoke evidence

**Artifact:** `.kite/options_smoke/run_20261216T152556+0530_options_smoke/smoke_report.json`  
**Command (operator-reported):**  
`.\.venv\Scripts\python.exe -B -m src.desk_ops --kite-options-smoke --confirm-live-market-data --duration-seconds 90`

| Field | Value |
|-------|------:|
| Window | 15:24:26.088 → 15:25:56.113 (+05:30) |
| Selected CE / PE / contracts | 21 / 21 / 42 |
| Packets total / accepted / rejected | 3145 / 2240 / 905 |
| Reject class | Exact duplicates 905; out-of-order 0; stale 0 |
| CE / PE accepted | 1058 / 1123 |
| Contracts with accepted packets | 42/42 |
| Connection errors / disconnect events | 1 / 1 |
| Reconnect attempts (smoke counters) | 3 |
| Post-reconnect CE / PE accepted | 143 / 147 |
| `saw_data_healthy_before_disconnect` | true |
| `saw_data_healthy_after_reconnect` | true |
| `subscriptions_restored_after_reconnect` | true |
| `reconnect_exhausted` | false |
| `clean_shutdown` | true |
| `interrupted` | false |
| `orders_placed` | 0 |
| `paper_trades` / `paper_journal` | false / `not_used` |
| `market_data_only` | true |
| `live_websocket_observed` / `live_options_data_validated` | true / true |

**Authoritative recovery sequence (from `lifecycle_events`):**

`DATA_HEALTHY` → `DISCONNECTED` (1006) → `RECONNECTING` (1,2,3) → `CONNECTED_SUBS_RESTORED` (generation **2**) → `DATA_HEALTHY` → `SHUTDOWN` (`smoke_shutdown`).

**Final state interpretation:**  
`final_connection_state=DISCONNECTED`, `final_data_healthy=false`, `final_subscriptions_restored=false` with `final_reliability.reason=smoke_shutdown` and `status_reason=duration_elapsed` reflect **normal end-of-duration shutdown**, not failed mid-session recovery. Recovery is established by `data_healthy_restored_at`, post-reconnect CE/PE counters, and the pre-shutdown `DATA_HEALTHY` event at 15:25:49.511.

**Smoke vs feed attempt counts:** both report `reconnect_attempts=3`; `reconnect_exhausted=false`. Consistent with three SDK retry attempts before successful reconnect (no exhaustion divergence).

---

## 7. Acceptance-criteria matrix

| # | Criterion | Verdict | Basis |
|---|-----------|---------|--------|
| 1 | Controlled, scoped firewall interruption **procedure** executed | **PASS** | Operator screenshot only: B2/B2b, `block_applied_at` / `block_removed_at`, `rule_count=2`, `step_b_status=VERIFIED` — **procedure success, not causal proof of disconnect** |
| 2 | Failsafe task registered and trigger schedule verified | **PASS** | Screenshot: registered Ready; `failsafe_trigger_verified=true` |
| 3 | Final pre-block timing guard passed | **PASS** | Screenshot: `pre_block_guard_status=VERIFIED`, remaining 56.4s ≥ 30s |
| 4 | Intended destination IPs blocked per Step A/B procedure | **PASS** | Screenshot lists two `$ips` values under runbook targeting `ws.kite.trade`; auditor did **not** re-resolve DNS |
| 5 | SDK reconnect lifecycle observed | **PASS** | JSON: 1006, DISCONNECTED, RECONNECTING×3 |
| 6 | Subscription restoration observed | **PASS** | `CONNECTED_SUBS_RESTORED` gen 2; `subscriptions_restored_after_reconnect=true` |
| 7 | Fresh CE after reconnect | **PASS** | `post_reconnect_ce_accepted=143` |
| 8 | Fresh PE after reconnect | **PASS** | `post_reconnect_pe_accepted=147` |
| 9 | Data health restored only after required recovery | **PASS** | Post-phase `DATA_HEALTHY` **after** gen-2 restore; unhealthy while RECONNECTING |
| 10 | Primary firewall unblock succeeded | **PASS** | Screenshot `block_removed_at` (operator procedure) |
| 11 | Zero remaining firewall rules verified | **PASS** | Screenshot `firewall_rules_remaining=0` (operator session; not auditor re-check) |
| 12 | Failsafe task safely unregistered | **PASS** | Screenshot `failsafe_unregistered=true` reason=`b5_success` |
| 13 | Smoke completed and shut down cleanly | **PASS** | `clean_shutdown=true`, `interrupted=false`, `status_reason=duration_elapsed` |
| 14 | No broker orders or paper trades | **PASS** | `orders_placed=0`, `paper_trades=false`, `market_data_only=true` |
| 15 | Firewall block **caused** the WebSocket disconnect | **NOT PROVEN** | Disconnect precedes `block_applied_at`; no per-rule timestamps; peer IP unknown — temporal overlap only |
| 16 | Scheduled failsafe **executed** | **NOT PROVEN** | Primary unblock succeeded; task unregistered before `NextRunTime` (see §9) |

**FAIL:** none.

---

## 8. Reconnect and recovery analysis

| Topic | Finding |
|-------|---------|
| Transport vs data health | Connected ≠ healthy: post-reconnect connect/restore at 15:25:49.254 with `data_healthy=false` until CE+PE fresh at 15:25:49.511 |
| Generation / stale quotes | Generation advanced 1→2 on restore; contracts moved through STALE during reconnect then MISSING then FRESH — consistent with generation gating |
| Post-reconnect CE/PE | Both sides accepted after restore; full 21/21 fresh at recovery healthy snapshot |
| Shutdown safety | Final disconnect reason `smoke_shutdown`; no late healthy revival after shutdown |
| Evidence quality | Durable JSON is strong; Step B is screenshot-grade (operator attestation) — adequate for procedure + recovery scoring if provenance and causality limits are stated |
| Firewall ↔ disconnect link | **NOT PROVEN** — see §4 timestamp analysis |

No silent reinterpretation: final unhealthy/disconnected flags are shutdown artifacts, not recovery failure. Temporal co-occurrence with Step B is not upgraded to causation.

---

## 9. Failsafe limitations

1. **Scheduled failsafe did not need to fire.** Primary unblock succeeded; task unregistered at B5 before `NextRunTime` (15:26:12).
2. Therefore this drill proves **primary cleanup path + registration/scheduling/pre-block guard**, **not** automatic failsafe execution under primary-cleanup failure.
3. Phase 0 earlier proved Highest-task cleanup on a **test** rule only; live failsafe **action** under a stuck `M124D-KiteWS-Block*` remains a residual operational risk until deliberately exercised (separate, explicit approval).

---

## 10. Remaining engineering limitations

- Single 90s session ≠ sustained reliability, multi-interrupt endurance, or production SLOs.
- **Firewall-caused disconnect is NOT PROVEN** (no per-rule create timestamps; no WebSocket peer IP in evidence).
- Step B evidence is operator screenshot, not an independently archived transcript file in-repo.
- Auditor did not re-verify zero firewall rules or DNS→IP binding after the fact.
- Three SDK reconnect attempts during the interrupt window are consistent with unclean close (1006); exhaustion budget (max 5) was not approached.
- Exact-duplicate rejects (905) are session noise, not a reconnect failure signal.
- No automated drill scorer — human scoring of JSON + Step B attestation remains required.
- Scheduled failsafe **execution** remains unproven (primary path succeeded).

---

## 11. Explicit final milestone verdict

### **M12.4-D: PASS — CONTROLLED LIVE RECONNECT DRILL**

Close the milestone for: (a) successful operator execution of the scoped interrupt **procedure**, and (b) one observed full reconnect/CE–PE/health recovery in live smoke evidence.

Do **not** claim: firewall-proven causation of the disconnect; scheduled failsafe execution; production reconnect hardening; or sustained reliability.

---

## 12. Recommended next milestone (do not start here)

Suggested direction (planning only):

1. Optional **failsafe-execution drill** (primary unblock intentionally skipped or delayed past failsafe) under separate approval — or document accept residual risk.
2. Else proceed to the next desk milestone that assumes **market-data reconnect observability is adequate for one observed recovery path**, while keeping sustained soak / multi-failure reconnect — and optionally stronger interrupt causality instrumentation — as a later reliability track.

**Stop.** Do not begin the next milestone in this audit.

---

## Auditor confirmations

- No live Kite, firewall, Task Scheduler, DNS, DB, broker, or PAPER operations performed for this correction.
- No secrets/`.env`/session inspection.
- No application code changes.
- No Git stage/commit/push.
- Updated: `M12_4_D_LIVE_RECONNECT_DRILL_CLOSURE_REPORT.md` (causality / acceptance corrections only).
