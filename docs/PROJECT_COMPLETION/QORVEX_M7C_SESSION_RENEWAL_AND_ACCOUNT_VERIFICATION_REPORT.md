# QORVEX M7C — Zerodha Session Renewal, Collector Recovery and Genuine Account Verification

**Date:** 26 Dec 2026  
**Scope:** Documented read-only Kite session renewal, operator 2FA, controlled collector recovery, genuine account verification, market-data provenance, safety and regression checks.  
**Verdict:** Genuine Zerodha authentication, session verification, automatic collector recovery, and genuine read-only account retrieval on `/api/account` and `/api/unified` succeeded. Weekend market evidence remains **STALE** and is not presented as live. Execution remains disabled. Visible desktop UI still reports `ENG: DISCONNECTED` because the running UI health probe (2s) is shorter than live `/api/health` latency (~2.7–3.7s). A freshness-reuse and probe-timeout fix is on disk and tested, but the running engine and UI were **not** restarted. Full operator-visible M7A+M7B+M7C acceptance therefore remains **pending separate owner authorization** to restart the engine and UI.

Approved risk-profile SHA-256 after verification:

`config/operator/desk_config.json` = `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

Runtime fingerprint (distinct from the file hash):

`4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This is **not** authorization to execute real trades. M9 was not started.

---

## 1. Owner authorization scope

The owner authorized:

1. Documented Zerodha Kite read-only session renewal.
2. Interactive operator participation in 2FA.
3. Updating the existing session through the documented authentication workflow.
4. A controlled collector restart required for recovery.
5. Verification of genuine Zerodha account information.
6. Necessary runtime checks following collector recovery.

The owner did **not** authorize live trading, order placement/modification/cancellation, broker cancel-all, production PAPER OMS activation, M9 implementation, or any change to the approved risk profile.

Engine and UI restarts were not authorized. Supervisor restart was not authorized.

## 2. Pre-recovery process snapshot

Recorded before login and collector recovery. Expected safety state matched.

| Item | Pre-recovery value |
|---|---|
| Engine | Parent PID 30824 / health PID 516; `GET /api/health` OK |
| UI | Parent PID 20052 / window PID 24040; visible; `REAL EXEC: DISABLED`; `ENG: CONNECTED`; `SUP: WAITING_FOR_AUTH` |
| Supervisor | Launcher PID 19096 / supervisor PID 18020 |
| Collector | Launcher PID 26224 / child PID 29908 |
| Supervisor state | `RECOVERY_WAITING_FOR_AUTH` |
| Collector state | Running, session expired |
| Auth | Invalid / expired stored session |
| Session file last write | `2026-12-25T23:47:50+05:30` |
| `/api/account` | `UNAVAILABLE`; reason `broker_session_expired` |
| `/api/unified` | Account unavailable independently of market `STALE` / `WEEKEND` |
| Market-data service | Transient in-memory path; last completed bars from 24 Dec 2026 |
| `READ_ONLY_ACCOUNT_ACCESS_ENABLED` | `True` |
| `LIVE_BROKER_AUTH_ENABLED` | `False` |
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` |
| `broker_cancel_all_enabled()` | `False` |
| Risk SHA-256 | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` |
| Runtime fingerprint | `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46` |

Git at M7C start remained a preserved dirty tree. Nothing was staged, committed, stashed, reset, or cleaned.

## 3. Authentication workflow and result

Documented workflow from `docs/operations/P8_KITE_AUTHENTICATION_RUNBOOK.md`:

```text
.\.venv\Scripts\python.exe -m src.integrations.kite --timeout-seconds 300
```

The existing CLI login path was used. `LIVE_BROKER_AUTH_ENABLED` remained `False`. Desktop Connect / Verify / Disconnect stayed disabled. The session file was not rewritten by hand. No token was invented or substituted.

Login CLI completed with exit code 0 after operator 2FA:

- Authentication succeeded
- Broker: ZERODHA
- Expected expiry: `2026-12-27T06:00:00+05:30`
- File protection: PROTECTED
- Session file last write updated to `2026-12-26T06:25:36.8690887+05:30`

The login success line identifies the account only in masked form. That identifier is omitted here.

## 4. Whether operator 2FA was completed

Yes. The documented login command opened the legitimate Kite authentication interface. The owner completed credentials and 2FA directly in that interface. Credentials, OTPs, and tokens were not requested in chat and are not recorded here.

## 5. Session verification result

`.\.venv\Scripts\python.exe -m src.integrations.kite --verify-only`

- Exit code: `0`
- Result: Kite Connect session is valid
- Broker: ZERODHA
- Exchanges: BSE, NSE, MF
- Identity: present; redacted from this report
- Session contents, access token, and API secrets: not printed

Verification was performed after login and again after collector recovery. Both checks confirmed a valid session.

## 6. Collector restart details and old/new PIDs

Documented recovery: once the stored session became valid, the existing supervisor left `RECOVERY_WAITING_FOR_AUTH` and restarted the collector for a clean WebSocket and reconciliation. No manual session-file edit was used. Collector-closure modules were not modified.

| Stage | Collector launcher PID | Child PID |
|---|---|---|
| Pre-recovery | 26224 | 29908 |
| Post-recovery | **32412** | **32008** |

New collector start time: `2026-12-26T06:26:09+05:30`. Parent of the new launcher is supervisor PID 18020.

Launch command remains the approved collector path:

`python -m src.operations.collector_launcher --reconcile ...`

`--persist` was not used. `--persist` remains refused because permanent Kite market-data storage is prohibited. `--reconcile` fills the in-memory bar store only.

The supervisor itself was not restarted. Engine and UI were not restarted.

## 7. Supervisor recovery state

Post-recovery `logs/nifty_collector_supervisor_state.json`:

| Field | Value |
|---|---|
| `supervisor_pid` | 18020 |
| `supervisor_state` | `RECOVERY_MONITORING` |
| `auth_state` | `VALID` |
| `auth_detail` | `verified` |
| `collector_pid` | 32412 |
| `collector_running` | `true` |
| `restart_attempts` | 0 |
| `last_reason` | Dependency restored (auth/DB); restarting collector for clean WebSocket + reconciliation |
| `db_available` | `true` |
| Supervisor PIDs | 19096 / 18020 unchanged |

Visible UI header after recovery: `SUP: ACTIVE`, `COL: RUNNING`.

## 8. In-memory market-data service health

Collector status after recovery:

- `connected=true`
- `session_expired=false`
- `calendar_session_type=WEEKEND`
- `reconcile_healthy=true`
- `caught_up=true`
- `accepted_ticks=1`
- `last_tick_at=2026-12-26T06:26:11.528978+05:30`
- `latest_1m_timestamp` / `latest_5m_timestamp`: null in the live collector status (weekend; no new completed live bars)
- Status log continued to update after recovery
- Reconciliation sweeps skipped with `market_closed`

Unified engine market path:

- Source: `TRANSIENT_KITE_MEMORY`
- Persistence: `TRANSIENT_KITE_MEMORY_UNPERSISTED`
- No `data/` files were written after recovery

Collector recovery succeeded. Fresh live-market observation did **not** occur, because the session is a weekend close.

Status field `persistence_enabled=true` refers to the existing in-memory persistence worker attached to `TransientBarStore`. It is not PostgreSQL/CSV/SQLite Kite persistence. Unified observation continues to report `TRANSIENT_KITE_MEMORY_UNPERSISTED`.

## 9. Genuine account fields retrieved

Retrieved from the live read-only engine path after `--verify-only` succeeded. Public identity is masked by the API; the masked value is omitted here.

| Field | Genuine broker result |
|---|---|
| Account identity | Present; public API masked |
| Available funds | `0` |
| Used margin | `0` |
| Available margin | `0` |
| Positions | Empty genuine list (count 0) |
| Open orders | Empty genuine list (count 0) |
| Realised P&L | `0` |
| Unrealised P&L | `0` |
| Connection status | `CONNECTED` |
| Observation timestamp | Timezone-aware UTC, example `2026-12-26T01:12:19.426993+00:00` |
| Source provenance | `KITE_READ_ONLY` |
| Reconciliation | `CLEAN`; positions verified; orders reconciled |

Zero values were accepted only because the provider fail-closes when a required figure is missing. Missing data was not silently converted to zero. No synthetic PAPER or mock account figures were substituted.

Mutation methods on the wrapped read-only client remain refused.

## 10. Unavailable fields and reasons

On the live APIs, the requested genuine account fields were available.

On the **visible UI**, genuine account fields remain unavailable:

- Header: `ENG: DISCONNECTED`
- Broker panel: session stored from local metadata; genuine account `UNAVAILABLE — broker_account_unavailable`
- Safety page: genuine account, identity, funds, margin, positions, orders, P&L, and freshness `UNAVAILABLE`
- Safety page still displays last cached pre-login engine evidence `broker_session_expired` because current engine telemetry is not reaching the UI

Reason: running UI PID 24040 started at `2026-12-26T06:09:19+05:30` and still uses the old 2s health probe. Live `/api/health` currently takes about 2.7–3.7s because the running engine PID 516, started at `2026-12-26T06:07:03+05:30`, still performs a live account round-trip on each observation. The on-disk freshness-reuse and 8s probe changes were written at `2026-12-26T06:30:50+05:30` and are not loaded by those processes.

## 11. Account freshness and provenance

Live `/api/account` and `/api/unified` account block:

- `source=KITE_READ_ONLY`
- `genuine=true`
- `freshness=FRESH`
- `reason=ok`
- `provider_health=OK`
- `age_seconds=0.0` on each successful live read
- `observed_at` timezone-aware; naive timestamps rejected by `AccountSnapshotService`
- Freshness gate: 60 seconds
- Public figures display: `GENUINE`
- Isolated tests never open `.kite/`

A later poll after first success briefly returned unavailable/`BrokerReadError`, then recovered. Subsequent consecutive reads were genuine and fresh. Repeated live reads remain relatively slow on the running engine because the freshness-reuse change is not loaded.

## 12. Market-data freshness and provenance

- Market status: `STALE`
- Session: `WEEKEND`
- Source: `TRANSIENT_KITE_MEMORY`
- Bar source: `kite_historical`
- Last 1m: `2026-12-24T15:29:00+05:30`
- Last 5m: `2026-12-24T15:25:00+05:30`
- Persistence: `TRANSIENT_KITE_MEMORY_UNPERSISTED`
- Candle/session quality: intelligence quality path remains active; candidate `REJECTED` because 5m data is STALE
- Intelligence: `non_executable=true`
- Weekend/closed-market data is labelled `WEEKEND` / `STALE` / `MARKET CLOSED`, not live
- Kite-to-paper trading was not reactivated
- Historical research remains unavailable and is not relabelled as live

A valid account connection did not make stale market data appear fresh.

## 13. `/api/account` results

Engine PID 516, `GET /api/account` HTTP 200. Representative post-recovery read:

| Field | Value |
|---|---|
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
| `positions` | `[]` |
| `open_orders` | `[]` |
| `observed_at` | timezone-aware UTC |
| `reconciliation.status` | `CLEAN` |
| `read_only_account_access_enabled` | `true` |
| `live_broker_auth_enabled` | `false` |
| Identity | masked and present; omitted here |

Three consecutive reads after recovery were genuine and FRESH. Observed timestamps advanced, confirming the running engine is still taking a live broker snapshot on each request.

## 14. `/api/unified` results

`GET /api/unified` HTTP 200.

| Block | Result |
|---|---|
| Account | `AVAILABLE` / `FRESH` / `KITE_READ_ONLY` / genuine figures as in section 13 |
| Market | `STALE` / `WEEKEND` / `TRANSIENT_KITE_MEMORY` / last 5m `2026-12-24T15:25:00+05:30` |
| Persistence | `TRANSIENT_KITE_MEMORY_UNPERSISTED` |
| Intelligence | `NON_EXECUTABLE`; candidate `REJECTED`; stale 5m evidence |
| Fault isolation | `account_independent_of_market=true`; `market_independent_of_account=true`; `historical_not_relabelled_as_live=true` |
| Execution ready | `false` |
| Observational analysis | available |

Account READY/`ok` coexists with market `NOT_READY`/`WEEKEND`. Overall readiness remains `NOT_READY`. Order execution remains `BLOCKED`.

Health pillars after recovery:

| Pillar | Status | Reason |
|---|---|---|
| market_data | NOT_READY | WEEKEND |
| account_data | READY | ok |
| risk_profile | NOT_READY | risk_profile_unverified |
| broker_authentication | NOT_READY | live_broker_auth_disabled |
| order_execution | BLOCKED | order_execution_disabled |
| emergency_stop | NOT_READY | emergency_stop_unverified |
| compliance | NOT_READY | compliance_unverified |

## 15. Focused and regression test results

Synthetic isolated tests only: `scripts\run_isolated_tests.py`. `NIFTY_OPS_DSN` withheld. Protected paths and PostgreSQL blocked.

Focused M7C suite:

```text
tests.test_m7a_readonly_account_boundary
tests.test_m7_m8_unified_observation
tests.test_m6_risk_and_broker_readiness
tests.test_m4_0_broker_auth
tests.test_rw_auth_security
tests.test_m3_kite_data_compliance
tests.test_kite_live_collector
tests.test_collector_supervision_tick_evidence
tests.test_desk_health
tests.test_system_monitoring_telemetry
tests.test_dashboard_chart_and_feed_status
tests.test_m4b_security_and_provenance
Ran 253 tests
OK
```

Covered: session/auth boundary, read-only gate isolation, account provider fail-closed behaviour, freshness reuse, provenance, account/market independence, transient collector/feed mapping, API-facing safety switches.

Broader isolated regression:

```text
Ran 511 tests in 224.131s
OK (skipped=5)
```

Baseline was 510 passed, 5 skipped. The additional passing test is `test_fresh_observation_is_reused_without_a_second_broker_read`.

Environment-dependent skips (5), unchanged from baseline:

- 4 `test_m2_admission_safety` LivePaperApp cases skipped because M3 compliance refuses Kite live data in PAPER.
- 1 `test_nifty_intelligence_pipeline` live PostgreSQL case skipped because `NIFTY_OPS_DSN` is withheld.

Disclosed limitations, not claimed as isolated-suite passes:

- `tests.test_candle_quality_validation`: 19 passed; `test_20_no_database_writes_during_validation` ERROR because isolated tests block PostgreSQL. Same baseline limitation as M7A+M7B.
- `tests.test_recovery_runtime_integration` and `tests.test_restart_and_recovery` cannot complete under the isolated runner (PostgreSQL blocked; one protected `logs/` write). Collector recovery was verified operationally against the live supervisor, not claimed as an isolated-suite pass.
- `tests.test_desktop_live_telemetry.Stage2TelemetryMappingTests.test_genuine_telemetry_snapshot_mapping` failed: expected `CONNECTED`, got `DISCONNECTED`. The test uses `LocalDeskEngineBoundary` and a temporary status log without a collector lock. `boundary.py` maps `market_data_connection` to `DISCONNECTED` when `collector_live` is false. This module is outside the 510-test baseline. M7C did not modify `boundary.py` or that test. The test was not weakened.

No M7C-related regression failure remains in the baseline suite.

## 16. Risk profile hash verification

`config/operator/desk_config.json` SHA-256:

`7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

Approved profile ID: `risk-048a296946848830`

Observed approved values remain:

- Per-trade risk: ₹100
- Daily loss ceiling: ₹400
- Maximum trades/day: 3
- Maximum open positions: 1
- Maximum exposure: ₹10,000

The approved file was not modified.

## 17. Runtime fingerprint verification

Runtime fingerprint:

`4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This fingerprint is distinct from the approved file SHA-256. Both matched the expected values after authentication and collector recovery.

Visible Safety page still shows `Runtime Risk Confirmation: NOT CONFIRMED` because engine telemetry is not reaching the UI. That display gap does not change the file hash or fingerprint.

## 18. All safety switch values

| Switch | Value |
|---|---|
| `READ_ONLY_ACCOUNT_ACCESS_ENABLED` | `True` |
| `LIVE_BROKER_AUTH_ENABLED` | `False` |
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` |
| `broker_cancel_all_enabled()` | `False` |

The narrow read-only gate remains isolated from desktop login and execution. No order placement, modification, or cancellation occurred. Production PAPER OMS was not activated. No permanent Kite market-data persistence was introduced.

## 19. Process restarts beyond the collector

None separately authorized, and none performed.

| Process | PID after M7C | Restarted? |
|---|---|---|
| Supervisor launcher / supervisor | 19096 / 18020 | No |
| Engine parent / health | 30824 / 516 | No |
| UI parent / window | 20052 / 24040 | No |
| Collector launcher / child | 32412 / 32008 | Yes, by documented supervisor recovery after valid auth |

## 20. Remaining defects and operational limitations

1. **Visible UI/API disagreement.** APIs return genuine FRESH account evidence. The running UI shows `ENG: DISCONNECTED` and genuine account `UNAVAILABLE` because `/api/health` exceeds the running 2s probe.
2. **On-disk latency fix is not loaded.** `AccountSnapshotService` now reuses a still-fresh observation, and the UI health probe timeout is 8s. Engine and UI restarts require separate owner authorization.
3. **Weekend market.** Collector recovery is healthy; live bars are not arriving. Last completed historical bars remain 24 Dec 2026. This is correctly labelled STALE/WEEKEND.
4. **Runtime risk confirmation** remains unverified on the UI.
5. **Readiness** remains `NOT_READY` because market, risk confirmation, live broker auth gate, emergency stop, and compliance pillars are not execution-ready. Account data is READY on the API.
6. **Candle-quality `test_20`** remains blocked by isolated-runner PostgreSQL restrictions.
7. **Broker panel contrast** is low; accessibility text was used together with screenshots for visual verification.
8. Session expected expiry is `2026-12-27T06:00:00+05:30`. Daily renewal will be required again after that window.

## 21. M7A+M7B+M7C acceptance recommendation

**Recommend: M7C backend and broker-runtime objectives accepted; full M7A+M7B+M7C operator-visible acceptance pending authorized engine and UI restart.**

Accepted evidence:

- Genuine Zerodha authentication succeeded after operator 2FA.
- `--verify-only` confirmed a valid session.
- Collector recovery succeeded; supervisor is `RECOVERY_MONITORING`.
- Genuine account fields were retrieved and validated on `/api/account` and `/api/unified`.
- Account and market observations remain independent.
- Read-only boundaries and execution switches remain intact.
- Baseline isolated regression passed 511 / skipped 5, with limitations disclosed.
- Risk hash and runtime fingerprint are unchanged.

Not yet accepted for operator-visible closure:

- The running UI cannot display the genuine account that the APIs already return.
- Completing that agreement requires owner authorization to restart the engine (to load freshness reuse) and the desktop UI (to load the longer health probe), followed by visual confirmation that genuine account fields appear while market data remains STALE/WEEKEND and execution remains disabled.

M9 was not started. No execution functionality was built or enabled.

---

## Files changed during M7C

- `src/execution/account_snapshot_service.py` — reuse a still-fresh genuine observation; never reuse stale/unavailable caches
- `src/desktop_app/remote_boundary.py` — health probe timeout 8s
- `tests/test_m7a_readonly_account_boundary.py` — freshness-reuse regression test
- `docs/PROJECT_COMPLETION/QORVEX_M7C_SESSION_RENEWAL_AND_ACCOUNT_VERIFICATION_REPORT.md` — this report

The shared session file was updated only by the documented login workflow.

## Git safety

Dirty working tree preserved. Nothing staged or committed. No reset, clean, stash, or push.

## Next recommended action

Owner decision: authorize engine and UI restart so the tested latency fix can load, then visually confirm UI/API agreement. Do not begin M9. Do not enable execution.
