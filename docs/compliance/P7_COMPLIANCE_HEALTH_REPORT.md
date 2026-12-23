# QORVEX P7 Compliance Health Report Specification

**Module:** `src/compliance/health_report.py` (`build_compliance_health_report()`, `ComplianceHealthReport`)  
**Mode:** Strictly read-only; never enables execution or mutates risk settings.

## Status Vocabulary
`VERIFIED` | `NOT_CONFIGURED` | `UNAVAILABLE` | `FAILED` | `PENDING_EXTERNAL_CONFIRMATION` | `NOT_APPLICABLE`

## Honesty Guarantees
- `LocalTestKeyManager` reports `kms_availability = NOT_CONFIGURED` for production KMS (`details["kms_mode"] = "LOCAL_TEST_KEY_MANAGER"`).
- `LocalIsolatedOffHostTarget` reports `off_host_target_availability = NOT_CONFIGURED` for production WORM (`details["off_host_mode"] = "LOCAL_ISOLATED_TEST_TARGET"`).
- `broker_whitelist_status` defaults to `PENDING_EXTERNAL_CONFIRMATION` unless explicitly confirmed.
- Active `EmergencyStopController` halt or corrupt state reports `emergency_stop_status = FAILED`.
- `execution_safety_gates` always reports live `REAL_EXECUTION_AVAILABLE` and `order_mutation_enabled()`.
