# QORVEX M4.3 — Risk and Safety Verification Report

Status: **IMPLEMENTED AND TESTED. Not activated.** The risk configuration
(`config/operator/desk_config.json`) and its hash are unchanged. No gate was changed, nothing was
restarted, and no broker call was made.

## 1. Investigation findings and resolutions

| # | Area | Finding (evidence) | Resolution | Test |
|---|---|---|---|---|
| 1 | `ExecutionGateway` bypass | No production module constructs a gateway or adapter; the order path was test-only. In the legacy gateway the emergency stop, governance and static IP were **optional** unless `for_future_live` was used; with an in-memory ledger the emergency stop was `None` | The new order route is OMS + **`ExecutionSafetyGate`**: every dependency is mandatory (`None` → `ValueError`, wrong type → `TypeError`). The OMS refuses any non-mock broker unless `order_mutation_enabled()` **and** the admission policy is an `ExecutionSafetyGate`. A source scan proves only the OMS package builds broker payloads. The legacy gateway is left as-is: it refuses real execution in its constructor and is superseded by the OMS route (documented) | `OmsEnforcementTests`, `GateHappyPathAndDependencies.test_all_dependencies_mandatory` |
| 2 | Fail-open `owner_approved` | `trade_decision_engine.evaluate_risk_constraints`: `getattr(cfg, "owner_approved", True)`. `DeskConfig` had no such field, so any config object passed **approved**. The path branch used `bool(raw.get(...))`, so the JSON string `"false"` passed. `real_runtime.prerequisites_from_mapping` and the UI snapshot used the same truthy coercion | Added `DeskConfig.owner_approved: bool = False`. Only `load_desk_config_json` (which already verifies `owner_approved is True`) sets it. All four readers now require strict `is True` | `OwnerApprovalFailClosedTests` |
| 3 | Risk-profile identity and hash | The fingerprint existed (`fingerprint_profile`) but nothing pinned it or re-verified it during a session | `PinnedRiskProfile`: pins `risk_profile_id`, fingerprint and file SHA-256 at construction, with an optional owner-supplied `expected_fingerprint`. It re-hashes on **every** admission, reloads on change, and refuses any change to the governing values, a removed approval, or a missing or unreadable file. Formatting-only edits are accepted | `PinnedProfileTests`, `test_risk_profile_tampering_mid_session_refuses` |
| 4 | Unsigned owner approvals | Approval was a JSON boolean any process could flip | `OwnerApprovalAttestation`: HMAC-SHA256 over purpose, `risk_profile_id`, fingerprint, `approved_at` and approver (key of at least 32 bytes, constant-time compare). Required by `PinnedRiskProfile`; refused when missing, forged, signed with the wrong key, or bound to a different profile id or fingerprint | `AttestationTests` |
| 5 | Pre-trade margin | Not implemented for orders | Entry requires a fresh (≤ 60 s) available-margin snapshot and a known required margin, with required ≤ available. Missing data refuses | `test_margin_validation` |
| 6 | Quote and stale-data rejection | Not enforced on an order path | Quote present, positive, `ask ≥ bid`, not in the future (5 s tolerance). For entries additionally: age ≤ `max_quote_age_seconds`, spread ≤ `max_spread_pct`, volume ≥ `min_volume`, underlying age ≤ `max_underlying_age_seconds`. Fat-finger guard (limit price more than 10 % from LTP) for entries and exits | `test_quote_validation`, `test_underlying_staleness`, `test_fat_finger…` |
| 7 | Instrument validation | Not enforced | Known, active, unexpired (IST date), exchange and symbol match, lot size matches and quantity is a lot multiple, quantity ≤ freeze quantity, price and trigger are tick multiples | `test_instrument_validation` |
| 8 | Exposure and position limits | Only in the decision engine, from counters supplied by the caller | Computed from the OMS store (confirmed fills plus open entries): `per_trade_risk` (mandatory stop-loss), `daily_loss_ceiling` (unknown P&L refuses), `max_trades_per_day`, `max_open_positions`, `max_exposure` (positions marked at LTP, else cost) | `LimitTests` |
| 9 | Duplicate execution | OMS idempotency (M4.2) only covered the same client id | `decision_id` is mandatory for entries and persisted once admitted, so the same decision cannot execute under a different client order id | `test_duplicate_decision_blocked_across_client_ids` |
| 10 | Emergency-stop persistence and integrity | `_init_db` did `INSERT OR IGNORE stopped=0`: deleting or replacing the DB **silently reset** the stop. A restored old backup was accepted | Generation counter plus integrity anchor `<db>.anchor.json` (SHA-256 digest), written inside the DB transaction. A lost DB is restored as stopped from the anchor, else from the audit trail; it is clear only on first provisioning with no evidence. Admission is refused if either copy says stopped, the anchor is missing or corrupt, or the anchor generation is newer than the DB (rollback). `verify_integrity()` cross-checks DB, anchor and audit | `EmergencyStopIntegrityTests` (9 tests) |
| 11 | Emergency-stop audit atomicity | `authorize_recovery` audited the clear **before** the DB update; an activation audit failure surfaced as an unrelated exception | The approval is recorded before the clear (unchanged and required). The DB and anchor are updated atomically. If the CLEAR audit fails, the stop is **re-activated** (`RECOVERY_AUDIT_FAILED_RESTOPPED`). An activation audit failure raises `EmergencyStopAuditError` with the stop still in force | `test_clear_without_audit_record_is_restopped`, `test_activation_audit_failure_keeps_stop` |
| 12 | Kite clients outside the OMS | Three non-collector builders returned raw `KiteConnect` objects with order methods reachable: `settlement/kite_fetcher.py`, `execution/kite_read_provider.py`, `desk_ops/kite_options_smoke.py` | `src/operations/read_only_kite.py` `ReadOnlyKiteClient`: refuses `place_*`, `modify_*`, `cancel_*`, `exit_*`, `delete_*`, `convert_*`, `invalidate_*`, `generate_session`, `renew_access_token` and the low-level `_post`/`_put`/`_delete`; attribute assignment is also refused. All three builders wrap their client | `ReadOnlyKiteTests` |
| 13 | Execution records vs audit events | Ledger events were not tamper-evident | OMS events (M4.2, same transaction as the state change) are now **hash-chained**; `verify_event_chain()` detects tampering. Safety-gate decisions go to the hash-chained compliance audit trail, and an audit failure refuses entries | `test_event_chain_is_tamper_evident`, `test_audit_failure_refuses_entries_but_not_cancels` |

**Risk-reducing actions** (cancellations and exits) are never blocked by the emergency stop or by
entry limits. Exits still require profile integrity, a valid instrument and a valid quote, and are
size-limited to the confirmed position (M4.2).

## 2. Files

**New files:**
- `src/execution/execution_safety.py`
- `src/operations/read_only_kite.py`
- `tests/test_m4_3_risk_safety.py` (38 tests)

**Modified files:**
- `src/compliance/emergency_stop.py`: generation, anchor, restore, rollback detection, audit ordering, `verify_integrity`.
- `src/desk_ops/config.py`: `owner_approved` field, defaulting to `False`.
- `src/desk_ops/owner_inputs.py`: sets `owner_approved=True` after verification.
- `src/desk_ops/trade_decision_engine.py`: fail-closed approval, strict `is True`.
- `src/execution/real_runtime.py`: strict `is True` for prerequisites.
- `src/desktop_app/boundary.py`: strict `is True` for the risk snapshot display.
- `src/execution/oms/service.py`: a non-mock broker requires `ExecutionSafetyGate`.
- `src/execution/oms/store.py`: hash-chained events, `verify_event_chain`.
- `src/execution/kite_read_provider.py`, `src/settlement/kite_fetcher.py`, `src/desk_ops/kite_options_smoke.py`: read-only wrapper.
- `src/operations/auth_probe.py`: error classification by class name. Several existing test modules purge `src.integrations.*` from `sys.modules`, which broke `isinstance` classification in combined runs; a name match can only classify as INVALID (fail closed).
- `tests/test_r1_4_real_runtime_foundation.py`: asserts the provider returns the read-only wrapper around the injected client, instead of the raw client identity.

**Schema notes:**
- The emergency-stop SQLite table gains a `generation` column, added idempotently with `ALTER TABLE` on first open. There is no production emergency-stop database in use today; only tests construct the controller.
- The OMS schema is new in M4.2.
- No production database migration was performed.

**Collector import closure:** all 98 modules are unmodified (re-verified with `git status`).

## 3. Tests

| Suite | Result |
|---|---|
| `tests.test_m4_3_risk_safety` and `tests.test_m4_2_oms` | **82/82 OK** |
| Related regression: 39 modules (F1, P3–P7, R1.1–R1.7, M16.x, trade decision, desktop, Kite smoke, M4.1–M4.3) | 657 tests. After the two fixes above, the only failures are M4.0-baseline: `test_07_unified_decision_state…`, `test_no_paper_service_or_journal_or_orders`, `test_required_historical_evidence_must_be_validated`, `test_settled_inputs_and_gates_qualify`, `test_11_page04…`. Polluting-order rerun (Kite smoke, M16.3, reconnect, then M4.1, R1.4, M4.3): 138 tests, 1 error (baseline) |
| Protected-path guard | 3 blocks: two `data/paper_session.sqlite` connects and one `.kite/options_smoke` mkdir. All three appear in the M4.0 baseline log |

## 4. Safety verification

- Risk hash `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged).
- `REAL_EXECUTION_AVAILABLE=False`, `order_mutation_enabled()=False`, `LIVE_BROKER_AUTH_ENABLED=False`.
- PIDs and start times unchanged (engine 24140/29916, supervisor 28120/30912, UI 5820/22580).
- `.kite` tmp count is 8.

## 5. Activation requirements and open items

1. **Attestation key provisioning (owner).** A ≥ 32-byte key must be generated and stored with
   OS protection (for example a DPAPI-protected file outside the repository), and the owner must
   sign the current profile. Until then `PinnedRiskProfile` cannot be constructed, so the safety
   gate, and therefore any real-broker OMS, cannot exist. This is fail-closed by design.
2. **Production providers.** `MarketDataPort` (instrument master with tick, lot and freeze
   quantity; live quotes; underlying freshness), `MarginPort` (Kite margins and order-margin
   calculation) and `PnlPort` (realised P&L from OMS fills) need real read-only implementations.
   The synthetic test fakes are not production inputs.
3. **The running engine and UI still load the pre-M4.3 code.** The `owner_approved`
   fail-closed fix and the UI snapshot change take effect only after an owner-approved restart.
   Production callers already passed the file path, so the live behaviour of the running engine
   was not fail-open.
4. **Collector-closure Kite clients.** `integrations/kite/auth.py`, `historical.py` and
   `instruments.py` construct `KiteConnect` inside the collector closure and were not wrapped,
   because that needs a separate scope review plus a collector restart. Existing source-scan tests
   already prove they never call order methods.
5. **Anchor and audit limits.** An attacker with filesystem access who deletes the anchor **and**
   restores an old database will pass admission. `verify_integrity()` reports
   `audit_state_mismatch` in that case, so it should run at engine start and on a schedule (M4.4).
   Off-host backup of the anchor and audit trail is covered by the existing P7 backup module.
6. The legacy `ExecutionGateway` keeps optional controls for its R1.x tests. It must not be used
   for a real-broker path; the OMS route is the only one that accepts a non-mock broker.
