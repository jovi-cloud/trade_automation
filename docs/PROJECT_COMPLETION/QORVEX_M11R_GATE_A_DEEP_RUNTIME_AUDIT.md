# QORVEX M11R Gate A — Deep Implementation and Runtime Audit

**Date:** 27 Dec 2026  
**Scope:** Inspect on-disk M11 execution infrastructure, live M9R/M10 runtime, and the running QORVEX desktop before any implementation change.  
**Verdict:** M11 code and on-disk UI wiring exist. The running engine and UI still serve the older M9R/M10 view. Several engine-view integration defects would remain even after a later restart. Production processes were not restarted.

Risk SHA-256: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`  
Runtime fingerprint: `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46`

This is not authorization to restart production processes or enable live execution.

---

## 1. Repository baseline

| Item | Value |
|---|---|
| HEAD | `31d672f88e27f21b57c8c3362cdbfd997231abe8` |
| Dirty path count | 244, matching the post-M11 baseline |
| Risk profile | `risk-048a296946848830` |
| Risk file SHA-256 | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` |
| Runtime fingerprint | `4c8a49d0af5b45b090bd951131bf3360b9be890b291c78750829ad85500caa46` |
| Runtime risk confirmation | `false` |

Safety switches on disk:

| Switch | Value |
|---|---|
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` |
| `LIVE_BROKER_AUTH_ENABLED` | `False` |
| `broker_cancel_all_enabled()` | `False` |
| `READ_ONLY_ACCOUNT_ACCESS_ENABLED` | `True` |

No Gate A source edits were made.

---

## 2. Implementation inventory

M11 package on disk:

- `src/execution/m11/auth.py`
- `src/execution/m11/static_ip.py`
- `src/execution/m11/adapter.py`
- `src/execution/m11/lifecycle.py`
- `src/execution/m11/reconciliation.py`
- `src/execution/m11/monitoring.py`
- `src/execution/m11/risk_gate.py`
- `src/execution/m11/emergency.py`
- `src/execution/m11/recovery.py`
- `src/execution/m11/readiness.py`

On-disk wiring already present:

- `src/desk_ops/engine_observation.py` publishes `m11_execution`
- `src/desk_ops/live_paper_app_server.py` `/api/health` includes `m11_execution`
- `src/desktop_app/models.py` and `remote_boundary.py` carry `m11_execution`
- `src/qorvex_ui/screens.py` renders dashboard, positions, workspace and system M11 rows

Preserved architecture:

- M4 OMS remains the order authority
- M9 disabled adapter remains the mutation boundary
- M11 lifecycle refuses a non-mock broker while mutation is disabled
- Collector import closure does not import M11 or `engine_observation`

---

## 3. Runtime versus on-disk differences

Live `/api/health` on `127.0.0.1:8765`:

- `status=OK`
- PID `27476`
- `app_state=IDLE`
- `real_execution_available=false`
- `order_mutation_enabled=false`
- keys include `m9_execution` and `m10_readiness`
- **`m11_execution` is absent**

On-disk engine code would publish `m11_execution`. The running engine started `2026-12-26T11:34:46+05:30` and therefore still holds the pre-M11 process image.

Running UI PIDs `4476` / `11220` started `2026-12-26T11:35:42+05:30`. Accessibility search of the live window found M10 rows and **zero M11 labels**.

---

## 4. Process identities

Inspected live, not historical:

| Role | PIDs | Evidence |
|---|---|---|
| Supervisor | `19096` / `18020` | `src.monitoring.supervisor_cli`, started 25 Dec 2026 23:48:54 |
| Collector | absent | no collector process; last status `final_status`, `exit_code=13`, `exit_reasons=["reconnect_exhausted"]` |
| Engine | `16620` / `27476` | `--host 127.0.0.1 --port 8765`; port 8765 owned by `27476` |
| UI | `4476` / `11220` | `pythonw -m src.qorvex_ui`; window title `QORVEX — Autonomous Trading System` |

Supervisor remains running. Collector is stopped after reconnect exhaustion. This assignment does not restart supervisor or collector.

---

## 5. Desktop findings

Actual QORVEX window inspected. The window was minimized and was restored without restarting the process.

Dashboard:

- PAPER MODE, REAL EXEC DISABLED, MKT CLOSED, FEED MARKET CLOSED, COL STOPPED, DB AVAILABLE, SUP WAITING_FOR_AUTH, ENG CONNECTED
- Engine `IDLE (REMOTE PID 27476)`
- `B ACCOUNT DATA` `NOT_READY — broker_session_expired`
- `EXEC READY` `NOT_READY`
- No M11 dashboard rows

Trading Workspace:

- Decision `DATA UNAVAILABLE`
- Risk budget `PASSED`, runtime `NOT CONFIRMED`, `Exec NOT_READY`
- PAPER controls present; no live-order buttons
- No M11 intent/status rows

Positions & Orders:

- `REAL EXEC: DISABLED`, `ORDER MUTATION: DISABLED`, `OPTIONS ACCESS: NOT ENABLED`
- 0 PAPER positions, 0 pending/completed orders, broker orders `NONE`
- Zone F shows engine PID 27476 and mutation disabled
- No M11 order/reconciliation rows

System & Monitoring:

- Collector `STOPPED`
- Supervisor `WAITING_FOR_AUTH`
- Engine API / Paper Engine PID 27476
- Safety tab shows M10 rows through `M10 LIVE PILOT`
- Blockers include `REAL_EXECUTION_AVAILABLE=False`, `static_ip_not_configured`
- No M11 auth/static-IP/adapter/emergency rows

Running UI matches the M9R/M10 process image, not the on-disk M11 screens.

---

## 6. Account, market, static IP, authentication

Live `/api/account`:

- `connection_state=UNAVAILABLE`
- `freshness=UNAVAILABLE`
- `genuine=false`
- `reason=broker_session_expired`
- funds/identity unavailable

This is overnight/daily Kite session expiry. Read-only observation failed closed. Execution authentication was not performed.

Market:

- weekend / closed
- live bars unavailable
- collector disconnected

Static IP:

- `config/operator/static_ip.json` is absent
- live M10 state `NOT_CONFIGURED`
- current DHCP address was not treated as static

Authentication architecture on disk:

- execution auth is independent of the read-only session
- live login remains gated off
- owner 2FA is not automated
- public payload uses `app_credential_configured`
- production engine view currently instantiates a fresh controller, so no persistent execution session exists while `LIVE_BROKER_AUTH_ENABLED=False`

---

## 7. Adapter, OMS, reconciliation, risk, emergency-stop

Adapter:

- documented Kite v3 routes
- mutations refused locally before transport
- reads require an injected read-only client
- timeout/rate-limit mapping present
- OMS refuses the production adapter while mutation is disabled

OMS / lifecycle:

- M11 wraps existing M4 OMS
- duplicate identities, partial fills, rejections and unknown outcomes are covered by isolated tests
- unknown outcomes block further submission until reconciliation

Reconciliation module exists, but the engine view does not feed genuine order/trade/position books into monitoring or reconciliation.

Risk:

- approved profile identity is hardcoded in the M11 gate
- runtime confirmation remains false
- engine view lists required evidence but does not evaluate `evaluate_m11_risk_gate`

Emergency-stop:

- M11 persistent JSON store is isolated-test capable
- production P5 controller uses `emergency_stop.sqlite` and must not be constructed during observation because construction can create files
- no `emergency_stop.sqlite` was found
- engine view never supplies `emergency_stop_active`, so UI would remain `UNVERIFIED` after restart

---

## 8. Verified defects and root causes

1. **Running engine/UI omit M11 fields.**  
   Root cause: protected processes were started before M11 wiring and were not restarted.

2. **Engine M11 view does not propagate genuine account books.**  
   Root cause: `build_m11_execution_view()` passes only the account mapping into monitoring. `open_orders` / `positions` lists are ignored. If the account later becomes genuine, monitoring would count empty lists as `0`.

3. **PnL field-name mismatch.**  
   Root cause: account payload uses `realised_pnl` / `unrealised_pnl`; monitoring reads `realized_pnl` / `unrealized_pnl`.

4. **Positions UI treats genuine zero as missing.**  
   Root cause: `str(monitoring.get("open_orders") or "UNAVAILABLE")` converts `0` to `UNAVAILABLE`.

5. **Reconciliation stays `UNVERIFIED` even when a genuine account reconciliation report exists.**  
   Root cause: readiness never forwards `account.reconciliation`.

6. **Risk gate is not evaluated in the engine view.**  
   Root cause: readiness publishes only the required-evidence list.

7. **Emergency-stop observation is not connected.**  
   Root cause: `collect_engine_observation()` never passes stop state, and constructing the P5 controller would be a write.

8. **Execution-auth credential presence is always false in the engine view.**  
   Root cause: `assess_execution_authentication()` builds a controller with no credential probe.

9. **Static-IP production view does not use the default config path explicitly and never observes egress.**  
   Root cause: readiness hardcodes `addressing="UNVERIFIED"` and `dhcp_enabled=True`. Missing config still correctly maps to `NOT_CONFIGURED`. DHCP must not be treated as static.

10. **Isolated engine cannot start beside the production engine.**  
    Root cause: `PaperEngineService` supports custom lock/endpoint paths, but the CLI does not expose them. A second process would collide with `logs/nifty_paper_engine.lock` and could overwrite the production endpoint file.

These are integration defects. They are not a reason to create a second OMS or enable mutation.

---

## 9. Test results

Isolated M11 focused suite, Gate A baseline:

```text
tests.test_m11a_execution_authentication     8 OK
tests.test_m11b_static_ip_whitelist          6 OK
tests.test_m11c_order_adapter                6 OK
tests.test_m11d_oms_reconciliation           7 OK
tests.test_m11e_monitoring_emergency_ui      7 OK
M11 focused total                           34 OK
```

Command: `scripts\run_isolated_tests.py` with protected-path guard ON. Withheld: `NIFTY_OPS_DSN`.

---

## 10. Restart dependencies

| Process | Restart required for M11 operator-visible runtime? | Evidence |
|---|---|---|
| Engine | Yes | live `/api/health` lacks `m11_execution`; on-disk server publishes it |
| UI | Yes | live window has no M11 labels; on-disk screens render them |
| Supervisor | No | collector supervisor does not import M11 or engine observation |
| Collector | No for M11 fields | collector closure does not import M11; collector is currently stopped for an independent operational reason |

Engine and UI restart remain unauthorized in this assignment.

---

## 11. Recommended Gate B corrections

- Wire genuine account orders, positions, PnL aliases and reconciliation into the M11 engine view
- Keep missing books `UNAVAILABLE`; do not fabricate genuine zeros
- Evaluate the deterministic M11 risk gate fail-closed
- Observe existing emergency-stop state read-only; missing evidence stays `UNVERIFIED`
- Probe credential presence as booleans only
- Keep static IP `NOT_CONFIGURED` until genuine allocation evidence exists
- Expose isolated engine lock/endpoint CLI flags without changing production defaults
- Preserve all safety switches and the approved risk profile

Continue immediately to Gate B.
