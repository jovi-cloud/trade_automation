# QORVEX M4.5 — End-to-End Verification Plan

Status: **PLAN.** Levels L0–L2 can be run today with existing synthetic tests. L3 needs the
scenario harness described in §4, which is not built yet. L4–L6 need owner authorisation and
external confirmations and **must not be run without explicit approval**. No broker responses,
prices, fills or market data are fabricated: L0–L3 use the deterministic mock and synthetic
fixtures, labelled as such, and L4+ use only real read-only evidence captured under owner
supervision.

## 1. Verification levels

| Level | Scope | Environment | Gate to run |
|---|---|---|---|
| L0 | Unit and focused: OMS, safety gate, emergency stop, operations | Isolated runner, synthetic | None |
| L1 | Cross-component: OMS + `ExecutionSafetyGate` + emergency stop + audit + rate control | Isolated runner, mock broker | None |
| L2 | Regression: full suite against the M4.0 baseline | Isolated runner | None |
| L3 | Deterministic scenario soak plus crash injection | Isolated runner, seeded mock | Harness built (§4) |
| L4 | Read-only broker verification: payload mapping, auth expiry, rate-limit headroom | Real Kite **read-only**, owner present | Owner approval; M4.6 items 1–4 confirmed |
| L5 | PAPER session with the OMS in shadow mode (decisions → OMS → mock; no broker writes) | Running engine after an owner-approved restart | Owner approval for restart |
| L6 | Real-execution pilot | Out of scope for M4 | All M4.6 EXTERNAL items resolved; gates changed only by the owner |

## 2. Exact commands (L0–L2, runnable now)

Run these from the repository root in PowerShell. Each line is a separate command.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'; $env:QT_QPA_PLATFORM='offscreen'

# L0 focused
.\.venv\Scripts\python.exe scripts\run_isolated_tests.py tests.test_m4_1_operational_reliability
.\.venv\Scripts\python.exe scripts\run_isolated_tests.py tests.test_m4_2_oms
.\.venv\Scripts\python.exe scripts\run_isolated_tests.py tests.test_m4_3_risk_safety

# L1 cross-component (execution, compliance, emergency stop, reconciliation, R1.x)
.\.venv\Scripts\python.exe scripts\run_isolated_tests.py tests.test_m4_2_oms tests.test_m4_3_risk_safety tests.test_p5_broker_access_and_emergency tests.test_p5_1_safety_assurance tests.test_p6_operational_readiness tests.test_p7_compliance_infrastructure tests.test_p3_p4_rate_control_and_algo_id tests.test_compliance_integration tests.test_compliance_audit_and_governance tests.test_r1_1_execution_port_and_authorisation tests.test_r1_2_pipeline_execution_gateway tests.test_r1_3_broker_read_and_reconciliation tests.test_r1_4_real_runtime_foundation tests.test_r1_5_real_operator_integration tests.test_r1_6_real_readonly_desk_host tests.test_r1_7_read_only_validation

# L2 full regression (about 15 minutes); compare against the M4.0 baseline list
$mods = Get-ChildItem tests -Filter "test_*.py" | % { "tests." + $_.BaseName }
.\.venv\Scripts\python.exe scripts\run_isolated_tests.py @mods *> "$env:TEMP\m4_full_regression.log"
Select-String -Path "$env:TEMP\m4_full_regression.log" -Pattern '^(ERROR|FAIL):' | ForEach-Object { $_.Line } | Sort-Object > "$env:TEMP\m4_full_failures.txt"
Compare-Object (Get-Content "$env:TEMP\m4p_baseline_failures.txt" | Sort-Object) (Get-Content "$env:TEMP\m4_full_failures.txt")

# Safety evidence (run separately)
.\.venv\Scripts\python.exe "$env:TEMP\m36_safety.py"
.\.venv\Scripts\python.exe -c "from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED; print(LIVE_BROKER_AUTH_ENABLED)"
```

## 3. Measurable acceptance criteria

| ID | Criterion | Measure | Pass |
|---|---|---|---|
| A1 | Focused suites | Test count / failures | M4.1 34/0, M4.2 44/0, M4.3 38/0 |
| A2 | No regression | `Compare-Object` against the baseline | No line present only in the new run, except items reclassified with evidence (for example the p5_1 timing fix removing a failure) |
| A3 | No broker writes outside the OMS | Source scan in `test_only_oms_constructs_broker_payloads` plus existing forbidden-name scans | 0 offenders |
| A4 | Idempotency | Concurrent identical submits (`test_concurrent_identical_submissions_reach_broker_once`) | Exactly 1 broker submit |
| A5 | Timeout bound | `test_wall_clock_deadline…` | Outcome UNCERTAIN within timeout + 2.7 s; late response changes no state |
| A6 | Fills-only positions | L3 invariant I1 | `net_qty == Σ signed trade qty` for every instrument after every step |
| A7 | Terminal immutability | L3 invariant I2 | 0 transitions out of FILLED / CANCELLED / REJECTED / EXPIRED |
| A8 | No resubmission | L3 invariant I3 | Broker submit count == number of distinct accepted client ids |
| A9 | Crash recovery | L3 crash matrix | After a crash at each injection point, `recover_stranded` yields no AUTHORISED orders, no SUBMITTED orders older than one run, and I1–I3 hold |
| A10 | Emergency-stop persistence | `EmergencyStopIntegrityTests` | Stop survives restart, DB deletion and old-backup restore; clears only by human recovery with an audit record |
| A11 | Fail-closed inputs | `PreTradeValidationTests`, `LimitTests` | Each missing, stale or invalid input refuses with its specific reason |
| A12 | Event integrity | `verify_event_chain()` after L3 | Empty issue list; a tamper test detects modification |
| A13 | Operational truthfulness (L5) | Dashboard badges against ground truth during a supervised session | COL / SUP / DB match the process table, state file and DB reachability at 10 sampled times; 0 mismatches |
| A14 | Alert volume (L5) | Alert log lines per hour while auth is expired | ≤ 1 per condition per 15 min (dedup), compared with about 600/hour before M4.1 |
| A15 | Auth probe load (L5) | `verify_calls` per hour | ≤ 12 per hour when valid (5-min cache), compared with 720 before |
| A16 | Graceful stop (L5) | Collector stop method recorded in `last_stop` | `GRACEFUL` with `final_status` written; no TERMINATED / KILLED in normal stops |
| A17 | Safety evidence | Risk hash, gates, PIDs | Hash `7e8211f7…a6fa16` unchanged; all three gates False; PIDs unchanged unless the owner approved a restart |

## 4. L3 scenario harness (to build; not yet implemented)

- **Module:** `tests/test_m4_5_oms_scenarios.py`, using `DeterministicMockBroker` and `ExecutionSafetyGate` with synthetic providers.
- **Generator:** a seeded pseudo-random action sequence over {submit entry, submit exit, modify, cancel, fill partial, fill full, exchange reject, expire, timeout before/after accept, hang, transport error, rate limit, emergency stop on/off, restart}, 200 steps per seed and 500 seeds by default. The seed is printed on failure so it can be replayed.
- **Invariants checked after every step:** I1–I3 (A6–A8), plus:
  - I4: every state change has exactly one event, and the chain is intact;
  - I5: admissions blocked iff UNRESOLVED orders exist;
  - I6: exit quantity never exceeds the confirmed position.
- **Crash injection:** a wrapper raises `SystemExit` at points P1–P5. After each crash the test re-opens `OmsStore`, constructs a new OMS, runs `recover_stranded`, then checks invariants.
  - P1: after the AUTHORISED insert;
  - P2: after the SUBMITTED write-ahead;
  - P3: inside the broker call;
  - P4: after the broker ack, before the state update;
  - P5: mid-sync, before trade insert.
- **Command:** `.\.venv\Scripts\python.exe scripts\run_isolated_tests.py tests.test_m4_5_oms_scenarios`
- **Pass:** 500/500 seeds and 5/5 crash points with zero invariant violations; runtime under 120 s.

## 5. L4–L5 procedures (owner-gated; do not run without approval)

**L4, read-only broker verification.** Prerequisites: owner present, M4.6 items 1–4 confirmed,
token renewal performed by the owner.

1. Capture `orders()`, `trades()`, `positions()` and `margins()` responses through
   `ReadOnlyKiteClient`.
2. Redact account identifiers before storing them under `research/` (untracked).
3. Verify the parser mapping (R9 in M4.4).
4. Measure response latency and rate headroom.
5. Confirm the `TokenException` → `AUTH_INVALID` classification at 06:00 IST expiry.

Pass: mapping tests pass on the real captures, and no order endpoint is touched (verified by the
proxy).

**L5, PAPER shadow session.** Prerequisites: owner-approved restart of the engine, supervisor and
UI onto the M4.1–M4.3 code. For a full market session:

- Paper decisions are mirrored into the OMS against the mock broker (no broker writes).
- Record A13–A16.
- Run M4.4 reconciliation in mock mode.

Pass: A13–A17 all met, and no unexplained discrepancy.

## 6. Exit criteria for M4 verification

- L0–L2 green against the baseline.
- L3 green (after the harness is built).
- L4 and L5 executed under owner supervision with evidence archived in `docs/m4/evidence/`, redacted.

Only then may the owner consider any change to execution gates, which remain outside the M4 scope.
