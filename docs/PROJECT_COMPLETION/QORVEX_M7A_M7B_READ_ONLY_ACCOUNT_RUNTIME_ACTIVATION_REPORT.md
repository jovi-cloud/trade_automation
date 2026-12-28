# QORVEX M7A + M7B — Read-Only Account Runtime Activation Report

**Date:** 26 Dec 2026  
**Scope:** Narrow read-only Zerodha account access, genuine session verification, controlled engine/UI restart, API/UI/safety verification.  
**Verdict:** **NOT ACCEPTED as complete.** Runtime activation of the completed M7+M8 observational path succeeded, and the read-only boundary remained fail-closed. Genuine read-only Zerodha authentication did **not** succeed because the stored Kite session is expired. Documented interactive re-login was not started: it writes the shared session file, the supervisor is already `RECOVERY_WAITING_FOR_AUTH`, and a valid session would force a collector restart, which this assignment forbids. No account figures were fabricated.

Approved risk-profile SHA-256 after verification:

`config/operator/desk_config.json` = `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

Runtime fingerprint (distinct from the file hash):

`4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This is **not** authorization to execute real trades. M9 was not started.

---

## 1. Executive summary

M7A added a narrow `READ_ONLY_ACCOUNT_ACCESS_ENABLED` gate so the production engine can compose the existing read-only Kite account provider without enabling desktop login, order mutation, or PAPER OMS. The engine and desktop UI were restarted under owner authorization. Live APIs and the visible UI agree: market evidence is weekend **STALE**, account evidence is **UNAVAILABLE** with reason `broker_session_expired`, intelligence remains **NON_EXECUTABLE**, and execution remains blocked.

Genuine funds, margin, positions, orders, and P&L were **not** retrieved. `--verify-only` contacted Zerodha and failed with an invalid/expired access token. The shared session file was not rewritten.

## 2. Owner authorization scope

The owner authorized:

1. Genuine read-only Zerodha account authentication.
2. Retrieval and verification of genuine account information.
3. Activation of completed M7+M8 in the running engine.
4. Controlled engine and desktop UI restarts.
5. Verification of APIs, UI state, safety boundaries, and runtime health.

The owner did **not** authorize live trading, order mutation, supervisor restart, collector restart, production PAPER OMS activation, risk-config changes, or M9.

## 3. Authentication result

| Check | Result |
|---|---|
| Stored session file present | Yes (metadata only; contents not printed) |
| Session file last write | `2026-12-25T23:47:50.7361234+05:30` |
| Expected daily expiry | `2026-12-26T06:00:00+05:30` (passed) |
| `python -m src.integrations.kite --verify-only` | Exit `1`: Kite access token is invalid or expired |
| Interactive documented login | **Not started** |
| Session file rewritten | No |
| Desktop Connect / Verify / Disconnect | Disabled (`LIVE_BROKER_AUTH_ENABLED = False`) |

Documented login (`python -m src.integrations.kite`) writes `.kite/session.json`. The supervisor probes that file every poll. Current supervisor state is `RECOVERY_WAITING_FOR_AUTH` with collector PID 26224 still running. `src/monitoring/recovery.py` executes a forced collector restart when auth becomes valid again. Starting login would therefore create a collector restart, which this assignment prohibits. The P8 runbook also requires the operator to complete Zerodha 2FA personally.

## 4. Read-only boundary verification

`LIVE_BROKER_AUTH_ENABLED` remains `False`. Desktop helper login/verify/disconnect stay gated.

A separate M7A gate was added:

- `READ_ONLY_ACCOUNT_ACCESS_ENABLED = True`
- Engine composition uses `src/execution/read_only_account_runtime.py`
- Isolated tests (`QORVEX_ISOLATED_TEST_RUN=1`) keep the account service unwired and never open `.kite/`
- Provider construction wraps `KiteBrokerReadClient` in `ReadOnlyKiteClient`
- Mutation methods `place_order` / `modify_order` / `cancel_order` are refused
- `DisabledOrderExecutionProvider` remains in place
- Authentication of a stored session does not activate an execution provider
- Missing/expired session fail-closes; public figures stay `UNAVAILABLE`

Runtime evidence from `/api/account`:

- `read_only_account_access_enabled`: `true`
- `live_broker_auth_enabled`: `false`
- `genuine`: `false`
- `figures_display`: `UNAVAILABLE`
- `reason`: `broker_session_expired`

## 5. Account fields successfully retrieved

None of the genuine broker figures were retrieved in this runtime. The engine contacted the existing read-only provider path, Zerodha rejected the expired token, and the public API withheld all figures.

| Field | Runtime value |
|---|---|
| Account identity | UNAVAILABLE |
| Available funds | null / UNAVAILABLE |
| Used margin | null / UNAVAILABLE |
| Available margin | null / UNAVAILABLE |
| Positions | empty public list because snapshot is not genuine/fresh |
| Open orders | empty public list because snapshot is not genuine/fresh |
| Realised P&L | null / UNAVAILABLE |
| Unrealised P&L | null / UNAVAILABLE |
| Connection state | UNAVAILABLE |
| Observation timestamp | null |
| Source provenance | UNAVAILABLE |

## 6. Unavailable account fields and reasons

Every requested account field is unavailable for the same fail-closed reason: `broker_session_expired`. The stored access token is invalid or expired, so profile, margins, positions, and orders cannot be treated as current genuine evidence.

No synthetic, mock, or PAPER values were substituted.

## 7. Account provenance and freshness evidence

- Public `/api/account` reports `source=UNAVAILABLE`, `freshness=UNAVAILABLE`, `provider_health=ERROR`.
- `observed_at` is null because no current genuine snapshot exists.
- `last_successful_present=false`; a stale cache is not being presented as current.
- Reconciliation status is `UNAVAILABLE` with detail `broker_session_expired`.
- Timezone-aware freshness enforcement remains in `AccountSnapshotService` (`DEFAULT_MARGIN_MAX_AGE_SECONDS=60`); it was not exercised against a live genuine snapshot because none was obtained.
- Public identity masking remains in force; the public API currently shows `identity_masked=UNAVAILABLE`.

## 8. Market-data freshness and provenance

Live `/api/unified` evidence:

- Market status: `STALE`
- Source: `TRANSIENT_KITE_MEMORY`
- Bar source: `kite_historical`
- Last 1m: `2026-12-24T15:29:00+05:30`
- Last 5m: `2026-12-24T15:25:00+05:30`
- Session: `WEEKEND`
- Persistence: `TRANSIENT_KITE_MEMORY_UNPERSISTED`
- Intelligence: `non_executable=true`, candidate `REJECTED`
- Fault isolation: account independent of market = true; market independent of account = true

Account failure did not invent market unavailability. Market STALE did not invent account availability. Historical research remains licensing-blocked and is not merged into live intelligence. No Kite market-data persistence was introduced. The prohibited Kite-to-paper path was not reactivated.

## 9. Engine restart evidence and new PID

Authorized engine restarts only:

| Stage | Health PID | Parent PID | Notes |
|---|---|---|---|
| Pre-M7A engine | 5248 | 14512 | Stopped via `POST /api/shutdown` |
| First M7A activation | 5636 | 22596 | Loaded M7+M8 + read-only account gate |
| Classification-fix reload | **516** | **30824** | Current engine after expired-token classification fix |

Current health: `GET /api/health` → `status=OK`, `service=qorvex_paper_engine`, `pid=516`, `real_execution_available=false`, `order_mutation_enabled=false`.

Supervisor and collector were not restarted during these engine stops/starts.

## 10. Desktop UI restart evidence and new PID

| Stage | Window PID | Parent PID |
|---|---|---|
| Previous UI | 24284 | 13564 |
| Current UI | **24040** | **20052** |

The previous UI was closed with `CloseMainWindow`. The application was relaunched through `scripts/launch_nifty_desktop.ps1` with offscreen Qt cleared. The visible window title is `QORVEX — Autonomous Trading System`. Header evidence: `PAPER MODE`, `REAL EXEC: DISABLED`, `ENG: CONNECTED`, `SUP: WAITING_FOR_AUTH`, `COL: RUNNING`.

## 11. Actual visual verification evidence

Desktop interaction was used. Source-only inspection was not treated as visual proof.

Observed on the visible application after relaunch:

- Dashboard chart labelled `STALE`, source `kite_historical`, last bar `15:29:00 IST`.
- Dashboard health: `A MARKET DATA NOT READY – WEEKEND`; `B ACCOUNT DATA NOT READY – broker_session_expired`; `EXEC READY NOT_READY`; `REAL EXEC DISABLED`.
- System & Monitoring → Safety: `REAL=False | MUT=False`; seven readiness pillars; `GENUINE ACCOUNT UNAVAILABLE`; account identity/funds/margin/positions/orders/P&L `UNAVAILABLE`; freshness `UNAVAILABLE — broker_session_expired`.
- System & Monitoring → Market Data: `TRANSIENT_KITE_MEMORY (kite_historical)`, engine freshness `STALE`, session `WEEKEND (CLOSED)`, Kite persistence disabled.
- Broker Connection: session `EXPIRED`; expected expiry passed; genuine account `UNAVAILABLE — broker_session_expired`; Connect / Verify / Disconnect disabled; market data `MARKET CLOSED`; collector `RUNNING`.

API and visible UI agree on the expired-session, unavailable-account, stale-market, and execution-disabled state.

## 12. API endpoint results

Current engine PID 516:

| Endpoint | Result |
|---|---|
| `GET /api/health` | OK; readiness `NOT_READY`; execution blocked |
| `GET /api/account` | UNAVAILABLE / `broker_session_expired` / figures UNAVAILABLE |
| `GET /api/unified` | Account UNAVAILABLE independently of market STALE; intelligence NON_EXECUTABLE |

## 13. Seven readiness pillar results

| Pillar | Status | Reason |
|---|---|---|
| market_data | NOT_READY | WEEKEND |
| account_data | NOT_READY | broker_session_expired |
| risk_profile | NOT_READY | risk_profile_unverified |
| broker_authentication | NOT_READY | live_broker_auth_disabled |
| order_execution | BLOCKED | order_execution_disabled |
| emergency_stop | NOT_READY | emergency_stop_unverified |
| compliance | NOT_READY | compliance_unverified |

Overall readiness is `NOT_READY`. Observational analysis remains available. Runtime risk confirmation on the Safety page is `NOT CONFIRMED`; this does not change the approved file hash or runtime fingerprint.

## 14. Focused test results

Synthetic isolated tests only: `scripts\run_isolated_tests.py`. `NIFTY_OPS_DSN` withheld. Protected paths and PostgreSQL blocked.

After the expired-token classification fix:

```
tests.test_m7a_readonly_account_boundary
tests.test_m7_m8_unified_observation
tests.test_m6_risk_and_broker_readiness
Ran 57 tests
OK
```

Covered: read-only gate isolation, isolated unwired runtime, mutation refusal, missing-session fail-closed, wrapped `TokenException` → `broker_session_expired`, account/market independence, M7 snapshot freshness/provenance, M6 readiness/safety.

## 15. Regression test results and baseline limitations

Broader isolated regression after the classification fix:

```
Ran 510 tests in 178.678s
OK (skipped=5)
```

The extra test versus the earlier 509-test M7A run is `test_wrapped_token_exception_is_session_expired`.

Environment-dependent skips (5):

- 4 `test_m2_admission_safety` LivePaperApp cases skipped because M3 compliance refuses Kite live data in PAPER.
- 1 `test_nifty_intelligence_pipeline` live PostgreSQL case skipped because `NIFTY_OPS_DSN` is withheld.

Existing baseline limitation, executed separately and **not claimed as passed**:

- `tests.test_candle_quality_validation`: 19 passed; `test_20_no_database_writes_during_validation` ERROR because isolated tests block PostgreSQL.

No existing test or safety check was weakened to obtain a green result. New failures caused by this milestone: none remaining.

## 16. Risk profile hash verification

`config/operator/desk_config.json` SHA-256:

`7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`

Approved profile ID: `risk-048a296946848830`

Observed approved values:

- Per-trade risk: ₹100
- Daily loss ceiling: ₹400
- Maximum trades/day: 3
- Maximum open positions: 1
- Maximum exposure: ₹10,000
- Operational starting capital remains ₹10,000

The approved file was not modified.

## 17. Runtime fingerprint verification

Runtime fingerprint:

`4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This fingerprint is distinct from the approved file SHA-256. Both matched the expected values after engine/UI restart.

## 18. All four safety switch values

| Switch | Value |
|---|---|
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` |
| `LIVE_BROKER_AUTH_ENABLED` | `False` |
| `broker_cancel_all_enabled()` | `False` |

Additional M7A gate: `READ_ONLY_ACCOUNT_ACCESS_ENABLED = True`. This gate does not enable execution.

No live order placement, modification, or cancellation occurred. Production PAPER OMS was not activated. Options remain deferred.

## 19. Supervisor and collector process preservation

Preserved throughout engine and UI restarts:

| Process | PID |
|---|---|
| Supervisor launcher | 19096 |
| Supervisor | 18020 |
| Collector launcher | 26224 |
| Collector | 29908 |

Supervisor state after verification: `RECOVERY_WAITING_FOR_AUTH`, `auth_state=INVALID`, `auth_detail=KiteSessionExpiredError`, `collector_pid=26224`, `collector_running=true`, `restart_attempts=0`.

## 20. Unresolved defects and operational limitations

1. **Genuine authentication blocked.** Stored session expired at 06:00 IST. `--verify-only` failed. Genuine account retrieval cannot succeed until a valid session exists.
2. **Documented re-login conflicts with collector preservation.** Successful login writes the shared session and would cause the waiting supervisor to restart the collector. That restart is outside this assignment.
3. **Operator 2FA.** The P8 runbook requires the operator to complete Zerodha browser login and 2FA personally. Login was not automated.
4. **Desktop live auth remains disabled.** Connect/Verify/Disconnect stay unavailable while `LIVE_BROKER_AUTH_ENABLED` is False.
5. **Weekend market evidence.** Live bars remain STALE from 24 Dec 2026. Fresh in-session market evidence is unavailable until a trading session.
6. **PostgreSQL candle-quality test.** Isolated runner cannot execute `test_20_no_database_writes_during_validation`.
7. **Broker Connection contrast.** Session detail labels are present in the accessibility tree and were verified there; the dark theme makes some of those labels hard to read in screenshots.

Expired-token classification was corrected during this milestone: wrapped `TokenException` now maps to `broker_session_expired` instead of `broker_account_unavailable:BrokerReadError`.

## 21. M9 dependency assessment

M9 remains blocked. Genuine read-only account evidence is still unverified, and fresh live market evidence is unavailable on this weekend runtime. M9 was not implemented. No execution adapter was added. No execution switch was enabled.

Recommended next milestone, **not started**:

**M7C — Owner-authorized session renewal and genuine account-field verification**, in a window where the owner separately accepts the documented collector restart side-effect, with operator 2FA, followed by `/api/account` and UI verification of genuine masked funds/margin/positions/orders/P&L. Do not begin M9 from this state.

---

## Files changed in M7A + M7B

- `src/broker_auth/gates.py`
- `src/execution/read_only_account_runtime.py` (new)
- `src/desk_ops/engine_observation.py`
- `src/execution/account_snapshot_service.py`
- `src/execution/broker_account.py`
- `tests/test_m7_m8_unified_observation.py`
- `tests/test_m7a_readonly_account_boundary.py` (new)
- `docs/PROJECT_COMPLETION/QORVEX_M7A_M7B_READ_ONLY_ACCOUNT_RUNTIME_ACTIVATION_REPORT.md` (this report)

Git: dirty working tree preserved. Nothing staged, committed, reset, cleaned, stashed, or pushed.

## Safety verification after completion

- Risk hash unchanged.
- Runtime fingerprint unchanged.
- Four execution/auth switches remain False except the narrow read-only account observation gate.
- Engine PID 516 healthy.
- UI PID 24040 visible and connected.
- Supervisor/collector PIDs unchanged.
- Session file not rewritten.
- No production database migration.
- No M9 work.
