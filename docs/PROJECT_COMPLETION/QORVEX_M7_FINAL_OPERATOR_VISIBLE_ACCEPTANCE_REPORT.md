# QORVEX M7 — Final Runtime Activation and Operator-Visible Acceptance

**Date:** 26 Dec 2026  
**Scope:** Controlled engine restart, controlled desktop UI restart, activation of the already-tested health-probe and freshness-reuse fixes, runtime API verification, and visible UI verification for final M7 acceptance.  
**Verdict:** Engine and UI restarted successfully. The running desktop UI displays `ENG: CONNECTED`. Genuine read-only account figures are visible and agree with `/api/account` and `/api/unified`. Weekend market evidence remains **STALE** / **WEEKEND** and is not presented as live. Supervisor and collector were not restarted. Execution remains disabled. Approved risk configuration is unchanged.

Approved risk-profile SHA-256 after verification:

`config/operator/desk_config.json` = `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

Runtime fingerprint (distinct from the file hash):

`4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This is **not** authorization to execute real trades. M9 was not started.

---

## 1. Owner authorization scope

The owner authorized:

1. Controlled QORVEX engine restart.
2. Controlled QORVEX desktop UI restart, after engine verification.
3. Activation of the already-tested health-probe and freshness-reuse fixes.
4. Runtime API and visible UI verification for final M7 acceptance.

The owner prohibited:

- Supervisor restart
- Collector restart
- New Zerodha authentication
- Live order placement, modification, or cancellation
- Broker cancel-all
- Production PAPER OMS activation
- M9 implementation

No source changes were required or made during this assignment. The tested fixes were already on disk from M7C and were activated only by the authorized engine and UI restarts.

## 2. Before/after process identities

Expected identities were treated as references. Actual processes were verified before any restart.

| Process | Before restart | After restart | Restarted? |
|---|---|---|---|
| Supervisor launcher / supervisor | 19096 / 18020 | 19096 / 18020 | No |
| Collector launcher / child | 32412 / 32008 | 32412 / 32008 | No |
| Engine parent / health PID | 30824 / 516 | 7204 / 14800 | Yes, authorized |
| UI parent / window PID | 20052 / 24040 | 22704 / 11916 | Yes, authorized |

Pre-restart process start times:

- Engine 30824 / 516 started `2026-12-26T06:07:03+05:30`
- UI 20052 / 24040 started `2026-12-26T06:09:19+05:30`
- Collector 32412 / 32008 started `2026-12-26T06:26:09+05:30`
- Supervisor 19096 / 18020 started `2026-12-25T23:48:54+05:30`

The engine and UI start times predated the on-disk fix timestamps (`account_snapshot_service.py` `06:30:50`, `remote_boundary.py` `06:30:51`), so those running processes were still on the pre-fix code.

Supervisor state throughout: `RECOVERY_MONITORING`, auth `VALID`, `collector_pid` 32412, `collector_running` true.

Pre-restart UI visible state: window title `QORVEX — Autonomous Trading System`; header `ENG: DISCONNECTED`; Paper Engine `DISCONNECTED`; genuine account shown `UNAVAILABLE` from cached `broker_session_expired` despite live APIs already returning genuine FRESH account evidence.

## 3. Engine restart evidence

Pre-restart `GET /api/health` returned HTTP 200, `status=OK`, PID 516, latency about 5306 ms.

Graceful stop:

```text
POST /api/shutdown
{"status":"SHUTTING_DOWN","pid":516}
```

After termination, PIDs 30824 and 516 were gone. Port 8765 was not listening. Supervisor 19096/18020, collector 32412/32008, and UI 20052/24040 remained running.

Approved start command:

```text
.venv\Scripts\python.exe -m src.desk_ops.paper_engine_service --paths-file config/operator/launch_paths.json --host 127.0.0.1 --port 8765
```

New engine:

- Parent PID 7204
- Health / endpoint PID 14800
- Process start `2026-12-26T06:59:07+05:30`
- Endpoint `started_at` `2026-12-26T06:59:10.009622+05:30`
- `logs/nifty_paper_engine_endpoint.json` pid 14800, `real_execution_available=false`, `order_mutation_enabled=false`

Post-restart health samples after the freshness-reuse cache was loaded: 62–243 ms, then later 51–250 ms. Health remained `status=OK`, `service=qorvex_paper_engine`, PID 14800, `app_state=IDLE`.

## 4. UI restart evidence

After engine health and account API verification, the existing UI window PID 24040 was closed with `CloseMainWindow`. PIDs 20052 and 24040 exited. Engine 7204/14800, supervisor 19096/18020, and collector 32412/32008 were preserved.

The desktop UI was relaunched in the visible Windows session through `scripts/launch_nifty_desktop.ps1` with offscreen Qt cleared. `/api/health` was warmed first because the launch script still uses a 2-second local health check.

New UI:

- Parent PID 22704
- Window PID 11916
- Start `2026-12-26T06:59:44+05:30`
- Visible title `QORVEX — Autonomous Trading System`

Desktop inspection confirmed header `ENG: CONNECTED`. Process existence alone was not treated as connectivity evidence.

## 5. Health probe verification

On-disk probe, loaded by UI PID 11916:

- `RemoteDeskEngineBoundary._probe_health` uses `timeout_override=min(self._timeout_seconds, 8.0)`
- Probe still requires HTTP 200, `status=OK`, `service=qorvex_paper_engine`, and PID match
- The 8-second value is a connection-health timeout only

Visible result after UI restart: `ENG: CONNECTED`, Engine API `RUNNING`, Paper Engine `IDLE`, telemetry `Engine: IDLE (REMOTE PID 14800)`.

The probe does not accept stale account or market evidence. Market remains `STALE` / `WEEKEND`. Account freshness remains independently gated at 60 seconds.

## 6. Freshness-reuse verification

On-disk engine change, loaded by engine PID 14800:

- `AccountSnapshotService._reuse_fresh()` reuses only a still-`FRESH` genuine observation
- Stale or unavailable caches are not reused
- Age is recomputed against the current stamp
- `DEFAULT_MARGIN_MAX_AGE_SECONDS` remains 60
- The engine server holds one shared `AccountSnapshotService`, so `/api/health`, `/api/account`, and `/api/unified` share the cache

Runtime evidence:

- Consecutive `/api/account` reads while still inside the 60-second window reused the same `observed_at` and recomputed age
- After the cached observation aged past 60 seconds, `observed_at` advanced from `2026-12-26T01:35:14.403860+00:00` to `2026-12-26T01:36:14.428295+00:00`, proving a new genuine broker read
- Immediate subsequent reads reused that new observation, remained `FRESH`, and `/api/health` stayed fast

Freshness meaning was not weakened. Reuse does not extend the 60-second gate and does not relabel stale market data as current.

Focused regression `test_fresh_observation_is_reused_without_a_second_broker_read` passed before restart, after restart, and in the broader suite.

## 7. `/api/health`, `/api/account`, `/api/unified` results

Final revalidation against engine PID 14800:

### `/api/health`

| Field | Value |
|---|---|
| HTTP | 200 |
| `status` | `OK` |
| `service` | `qorvex_paper_engine` |
| `pid` | 14800 |
| `app_state` | `IDLE` |
| Latency | 123.7 ms |
| `real_execution_available` | `false` |
| `order_mutation_enabled` | `false` |
| Overall readiness | `NOT_READY` |
| `execution_ready` | `false` |
| Observational analysis | available |

### `/api/account`

| Field | Value |
|---|---|
| HTTP | 200 |
| Latency | 50.9 ms |
| `connection_state` | `CONNECTED` |
| `source` | `KITE_READ_ONLY` |
| `genuine` | `true` |
| `freshness` | `FRESH` |
| `reason` | `ok` |
| `figures_display` | `GENUINE` |
| `available_funds` | `0` |
| `available_margin` | `0` |
| `used_margin` | `0` |
| `realised_pnl` | `0` |
| `unrealised_pnl` | `0` |
| Positions | 0 |
| Open orders | 0 |
| Reconciliation | `CLEAN` |
| `observed_at` | `2026-12-26T01:39:19.297461+00:00` |
| Age | about 30.7 s |
| Identity | present and masked on the public API; omitted here |
| `read_only_account_access_enabled` | `true` |
| `live_broker_auth_enabled` | `false` |

These figures were revalidated from the running API. They match the previously verified zeros and `CLEAN` reconciliation; they were not assumed.

### `/api/unified`

| Block | Result |
|---|---|
| Account | `AVAILABLE` / `FRESH` / `KITE_READ_ONLY` / genuine / funds 0 / independent of market |
| Market | `STALE` / `WEEKEND` / `TRANSIENT_KITE_MEMORY` / last 5m `2026-12-24T15:25:00+05:30` / last 1m `2026-12-24T15:29:00+05:30` |
| Persistence | `TRANSIENT_KITE_MEMORY_UNPERSISTED` |
| Intelligence | candidate `REJECTED`; reason stale 5m evidence; freshness `STALE` |
| Fault isolation | `account_independent_of_market=true`; `market_independent_of_account=true`; `historical_not_relabelled_as_live=true` |
| `execution_ready` | `false` |
| Observational analysis | available |

Account READY/`ok` coexists with market `NOT_READY`/`WEEKEND`. Weekend stale market data is not an account-authentication failure.

## 8. Seven readiness pillars

From live `/api/health` after restart:

| Pillar | Status | Reason |
|---|---|---|
| market_data | NOT_READY | WEEKEND |
| account_data | READY | ok |
| risk_profile | NOT_READY | risk_profile_unverified |
| broker_authentication | NOT_READY | live_broker_auth_disabled |
| order_execution | BLOCKED | order_execution_disabled |
| emergency_stop | NOT_READY | emergency_stop_unverified |
| compliance | NOT_READY | compliance_unverified |

Overall readiness remains `NOT_READY`. That is the expected safe observational state, not an M7 account-path failure.

Visible Safety tab shows the same seven pillars, plus `B ACCOUNT DATA READY`, `A MARKET DATA NOT_READY — WEEKEND`, `E ORDER EXEC BLOCKED — order_execution_disabled`, and `EXEC READY NOT_READY`.

## 9. Genuine account fields and provenance

Genuine read-only provenance:

- Source `KITE_READ_ONLY`
- Connection `CONNECTED`
- Figures `GENUINE`
- Freshness `FRESH` while age is within 60 seconds
- Reconciliation `CLEAN`
- Positions and orders verified
- Public identity present and masked; omitted from this report
- Session was not re-authenticated during this assignment
- Desktop Connect / Verify / Disconnect remained disabled because `LIVE_BROKER_AUTH_ENABLED` is `False`

Unavailable market fields were not fabricated. VWAP and sentiment remain `UNAVAILABLE` on the intelligence path. Historical research remains `HISTORICAL_RESEARCH` with `live_merge=False`.

No `data/` files were written after the engine restart. Collector command line remains `--reconcile` without `--persist`. Unified persistence remains `TRANSIENT_KITE_MEMORY_UNPERSISTED`.

## 10. Actual visible UI evidence

Desktop screenshots and accessibility inspection of the running window PID 11916:

Header, all inspected pages:

- `PAPER MODE`
- `REAL EXEC: DISABLED`
- `MKT: CLOSED`
- `FEED: MARKET_CLOSED`
- `COL: RUNNING`
- `SUP: ACTIVE`
- `ENG: CONNECTED`

System & Monitoring / Safety tab:

- Paper Engine `IDLE`; Engine API `RUNNING`; Collector `RUNNING`; Supervisor `ACTIVE`
- `B ACCOUNT DATA` `READY`
- `FUNDS/MARGIN` `READY`
- Genuine account present and masked
- Account funds `0`
- Account margin `avail=0 used=0`
- Account positions `0`
- Account orders `0`
- Account P&L `R=0 U=0`
- Account freshness `FRESH`
- Account recon `CLEAN`
- Unified account `AVAILABLE | ok`
- Unified market `TRANSIENT_KITE_MEMORY | STALE | WEEKEND`
- Execution gates `REAL=False | MUT=False`
- Runtime risk confirmation `NOT CONFIRMED`

Broker Connection:

- `SESSION STORED`
- Genuine account Funds 0, Margin 0 / used 0, P&L R 0 U 0, `FRESH`
- Market data `MARKET CLOSED`
- Collector `RUNNING`
- Connect Zerodha, Verify session, and Disconnect disabled
- Broker panel contrast is low; accessibility text was used with the screenshot

Dashboard:

- Chart `kite_historical` / `STALE`
- Last 1m bar `15:29:00 IST`
- `1m:STALE • 5m:STALE`
- Intelligence `REJECTED` because 5m candle data is STALE
- Session P&L `0.00` from `LIVE_ENGINE`
- `B ACCOUNT DATA` `READY`
- `DATA QUALITY` `STALE`

Market Intelligence:

- Session `WEEKEND (CLOSED)`
- Last candle `2026-12-24T15:25:00+05:30`
- Chart marked `STALE`
- `NON_EXECUTABLE`
- Decision `REJECTED (STALE_NEUTRAL) (not an order)`
- `REAL EXEC: DISABLED`

Positions & Orders:

- Open positions 0, pending orders 0, realised 0, unrealised 0.00 FLAT
- `REAL EXEC: DISABLED`
- `ORDER MUTATION: DISABLED`
- Page is labelled PAPER / Simulated; genuine broker figures are on Safety and Broker Connection

Risk & Configuration:

- Owner-approved profile `risk-048a296946848830`
- Environment `PAPER_LIVE_DATA`
- Runtime confirm `UNCONFIRMED` / `False`
- `REAL EXEC: DISABLED`

## 11. Collector and supervisor preservation evidence

Supervisor and collector PIDs, start times, and command lines were unchanged before restart, after engine restart, after UI restart, and at final verification.

| Item | Final value |
|---|---|
| Supervisor launcher / supervisor | 19096 / 18020, started `2025-12-25T23:48:54+05:30` |
| Collector launcher / child | 32412 / 32008, started `2026-12-26T06:26:09+05:30` |
| Supervisor state | `RECOVERY_MONITORING` |
| Auth | `VALID` / verified |
| Collector running | true |
| Collector flags | `--reconcile`; no `--persist` |

No supervisor or collector restart, configuration edit, or process-state change was performed.

## 12. Regression results

Synthetic isolated tests only: `scripts\run_isolated_tests.py`. `NIFTY_OPS_DSN` withheld. Protected paths and PostgreSQL blocked.

Focused suite, before restart, after a transient loopback flake:

```text
Ran 253 tests
OK
```

The first pre-restart focused run recorded 1 error in `test_loopback_server_round_trip_and_read_only` (`ConnectionAbortedError` WinError 10053). Immediate single-test rerun passed. Full focused rerun passed 253. Classified as a transient environment flake, not an M7 regression. The test was not weakened.

Focused suite after engine and UI restart:

```text
Ran 253 tests in 43.344s
OK
```

Broader isolated regression:

```text
Ran 511 tests in 254.366s
OK (skipped=5)
```

This matches the M7C baseline of 511 passed, 5 skipped.

Environment-dependent skips (5), unchanged:

- 4 `test_m2_admission_safety` LivePaperApp cases skipped because M3 compliance refuses Kite live data in PAPER
- 1 `test_nifty_intelligence_pipeline` live PostgreSQL case skipped because `NIFTY_OPS_DSN` is withheld

Disclosed baseline limitation:

- `tests.test_candle_quality_validation`: 19 passed; `test_20_no_database_writes_during_validation` ERROR because isolated tests block PostgreSQL

No new M7-related regression failure remains in the baseline suite.

## 13. Risk SHA-256 and runtime fingerprint

`config/operator/desk_config.json` SHA-256 before and after:

`7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

`GET /api/risk` fingerprint:

`4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

Approved profile ID: `risk-048a296946848830`  
`owner_approved`: true  
Runtime confirmation: false / `NOT CONFIRMED`

The approved file was not modified. Observed approved values remain per-trade risk ₹100, daily loss ceiling ₹400, maximum trades/day 3, maximum open positions 1, maximum exposure ₹10,000.

## 14. All safety switch values

| Switch | Value |
|---|---|
| `READ_ONLY_ACCOUNT_ACCESS_ENABLED` | `True` |
| `LIVE_BROKER_AUTH_ENABLED` | `False` |
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` |
| `broker_cancel_all_enabled()` | `False` |

No order placement, modification, cancellation, or broker cancel-all occurred. Production PAPER OMS was not activated. Kite-to-paper functionality was not reactivated. Permanent Kite market-data persistence was not introduced.

## 15. Remaining limitations

1. Weekend market evidence remains `STALE` / `WEEKEND`. Last completed bars are from 24 Dec 2026. Collector recovery does not create live bars.
2. Overall readiness remains `NOT_READY`. Account data is READY; market, risk confirmation, live broker-auth gate, emergency stop, and compliance are not execution-ready.
3. Runtime risk confirmation remains `NOT CONFIRMED` on the UI. File hash and fingerprint are unchanged.
4. Paper Engine `IDLE` is the expected observational state.
5. Candle-quality `test_20` remains blocked by isolated-runner PostgreSQL restrictions.
6. Broker panel contrast is low; accessibility text was used together with screenshots.
7. The desktop launch script still uses a 2-second local health check. After engine restart the engine was warmed before UI launch. The running UI probe itself is 8 seconds.
8. Session expected expiry is `2026-12-27T06:00:00+05:30`. Daily renewal will be required again after that window. This assignment did not re-authenticate.
9. Historical CSV research remains licensing-blocked and is not merged into live intelligence.

## 16. M7 acceptance recommendation

**Recommend: M7 operator-visible acceptance.**

Acceptance criteria:

| Criterion | Result |
|---|---|
| Engine restarted successfully | Met. New PID 14800, health OK |
| UI restarted successfully | Met. New window PID 11916, visible |
| UI displays `ENG: CONNECTED` | Met by desktop inspection |
| Genuine account information visible and agrees with the API | Met. Funds/margin/P&L 0, positions 0, orders 0, recon CLEAN, FRESH |
| Freshness and provenance correct | Met. `KITE_READ_ONLY`, 60s gate preserved, reuse does not extend freshness |
| Stale market data still clearly identified | Met. `STALE` / `WEEKEND` on API and UI |
| Supervisor and collector untouched | Met. 19096/18020 and 32412/32008 preserved |
| Execution safety switches disabled | Met |
| Approved risk configuration unchanged | Met |
| Relevant tests pass with limitations disclosed | Met. Focused 253 OK; broader 511 OK, skipped 5; candle `test_20` disclosed |
| Completion report saved | Met. This file |

M9 was not started. No execution functionality was built or enabled.

---

## Files changed during this assignment

- `docs/PROJECT_COMPLETION/QORVEX_M7_FINAL_OPERATOR_VISIBLE_ACCEPTANCE_REPORT.md` — this report

No source, test, risk-profile, session, supervisor, or collector files were modified.

## Git safety

HEAD `31d672f88e27f21b57c8c3362cdbfd997231abe8`. Dirty working tree preserved. Nothing staged or committed. No reset, clean, stash, or push.

## Next recommended action

Stop. Do not restart supervisor or collector. Do not begin M9. Do not enable execution. Session renewal will be required after the current expected expiry window.
