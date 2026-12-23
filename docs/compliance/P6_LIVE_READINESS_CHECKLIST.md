# QORVEX P6 Operational & Live Readiness Checklist

Every item requires an objective verification method. Do not mark any item complete without recorded evidence.

---

## A. Engineering Readiness

| Item | Objective Verification Method | Status |
|---|---|---|
| **A1. Live safety gates disabled** | Run `python -c "from src.execution import REAL_EXECUTION_AVAILABLE, order_mutation_enabled"` -> both `False`. | **VERIFIED** |
| **A2. Gateway enforcement** | `ExecutionGateway.for_future_live(...)` & `test_p6_operational_readiness.py` (`test_05`) enforce audit, governance, algo ID, rate control, emergency stop, and static IP. | **VERIFIED** |
| **A3. Audit trail & hash chain** | `AuditTrailStore.verify_integrity()` + `test_compliance_audit_and_governance.py` pass. | **VERIFIED** |
| **A4. Backup encryption & restore** | `Aes256GcmBackupEncryptor` round-trip & tamper tests pass (`test_p5_1_safety_assurance.py` `test_05`). | **VERIFIED** (synthetic key) |
| **A5. Strategy governance** | `StrategyGovernanceRegistry` lifecycle & anti-self-approval tests pass. | **VERIFIED** |
| **A6. Algo identification** | `OrderIdentification` & `ExecutionGateway` propagation pass (`test_p3_p4_rate_control_and_algo_id.py`). | **VERIFIED** |
| **A7. Rate limiting** | Multiprocess rolling 1s + OPM/daily + exchange TOPS pass (`test_p5_1_safety_assurance.py` `test_01`). | **VERIFIED** |
| **A8. Emergency stop (Tier 1)** | Cross-process halt, race-guard, audit-before-clear recovery pass (`test_p5_1_safety_assurance.py`, `test_p6_operational_readiness.py`). | **VERIFIED** |
| **A9. Reconciliation & UNCERTAIN** | `STATE_UNCERTAIN` blocking & `OrderReconciliationEngine.reconcile_snapshot()` pass (`test_p6_operational_readiness.py` `test_03`). | **VERIFIED** |
| **A10. Monitoring & recovery** | Collector supervision & feed health tests pass. | **VERIFIED** |
| **A11. Off-host WORM & KMS** | Concrete `OffHostBackupTarget` upload & KMS key retrieval verified in target environment. | **PENDING_INFRASTRUCTURE** |

## B. Broker & Exchange Readiness

| Item | Objective Verification Method | Status |
|---|---|---|
| **B1. Written broker clarification** | Saved email/ticket response from `kiteconnect@zerodha.com` / `compliance@zerodha.com`. | **PENDING_ZERODHA** |
| **B2. Retail algo eligibility** | Written confirmation of SEBI/NSE retail algo rules & thresholds for owner's account. | **PENDING_ZERODHA** |
| **B3. Static IP whitelist** | Kite developer console screenshot/API confirmation + `StaticIpVerificationService.verify().ready == True`. | **PENDING_OPERATOR** |
| **B4. API & NFO segment permissions** | Kite `profile()` confirms NFO segment and required order/product permissions. | **PENDING_ZERODHA** |
| **B5. Algo tagging confirmation** | Written confirmation of `algo_id` / `tag` format matching `OrderIdentification`. | **PENDING_ZERODHA** |
| **B6. Broker RMS confirmation** | Confirmed Zerodha margin/RMS/NRML/MIS rules align with `desk_config.json`. | **PENDING_ZERODHA** |

## C. Operator Readiness

| Item | Objective Verification Method | Status |
|---|---|---|
| **C1. Daily Kite 2FA renewal** | Operator completes interactive 2FA login before market open (`09:00 IST`). | **OPERATOR_DAILY** |
| **C2. Session verification** | `KiteAuthService.session_status()["valid"] == True` (no secrets logged). | **OPERATOR_DAILY** |
| **C3. Pre-market health checks** | PostgreSQL reachable, collector healthy, `PaperEngineService` healthy. | **OPERATOR_DAILY** |
| **C4. Risk confirmation** | Owner verifies `config/operator/desk_config.json` (`per_trade_risk=100`, `daily_loss_ceiling=400`). | **VERIFIED** (`7e8211f7...`) |
| **C5. Emergency-stop awareness** | Operator knows how to trigger `EmergencyStopController.activate_stop()` and `authorize_recovery()`. | **OPERATOR_PROCEDURE** |
| **C6. Post-session reconciliation** | Run `OrderReconciliationEngine` after market close; zero unresolved discrepancies. | **OPERATOR_DAILY** |
| **C7. Backup health verification** | `AuditBackupScheduler.check_backup_health()["status"] == "OK"`. | **OPERATOR_DAILY** |
