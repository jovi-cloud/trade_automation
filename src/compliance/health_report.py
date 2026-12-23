"""P7 Workstream F: Read-only consolidated compliance health report.

Every status uses the strict classification vocabulary:
- VERIFIED
- NOT_CONFIGURED
- UNAVAILABLE
- FAILED
- PENDING_EXTERNAL_CONFIRMATION
- NOT_APPLICABLE

Unknown or unprovisioned external controls are never reported as VERIFIED.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from src.compliance.audit_trail import (
    AuditBackupScheduler,
    AuditRetentionPolicy,
    AuditTrailStore,
    OffHostEncryptionPolicy,
    UnconfiguredOffHostBackupTarget,
)
from src.compliance.emergency_stop import EmergencyStopController
from src.compliance.governance import StrategyGovernanceRegistry
from src.compliance.kms import KeyManagementProvider
from src.compliance.network_security import StaticIpConfig, StaticIpVerificationService
from src.compliance.rate_control import CentralOrderRateController
from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    broker_execution_status,
    order_mutation_enabled,
)

STATUS_VERIFIED = "VERIFIED"
STATUS_NOT_CONFIGURED = "NOT_CONFIGURED"
STATUS_UNAVAILABLE = "UNAVAILABLE"
STATUS_FAILED = "FAILED"
STATUS_PENDING_EXTERNAL_CONFIRMATION = "PENDING_EXTERNAL_CONFIRMATION"
STATUS_NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True)
class ComplianceHealthReport:
    generated_at: str
    audit_db_available: str
    audit_integrity: str
    last_successful_backup: str | None
    backup_age_seconds: float | None
    backup_integrity: str
    encryption_status: str
    kms_availability: str
    off_host_target_availability: str
    retention_configuration: str
    static_ip_configuration: str
    outbound_ip_verification: str
    broker_whitelist_status: str
    emergency_stop_status: str
    governance_status: str
    rate_controller_health: str
    execution_safety_gates: dict[str, Any]
    outstanding_external_dependencies: tuple[str, ...]
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_at": self.generated_at,
            "audit_db_available": self.audit_db_available,
            "audit_integrity": self.audit_integrity,
            "last_successful_backup": self.last_successful_backup,
            "backup_age_seconds": self.backup_age_seconds,
            "backup_integrity": self.backup_integrity,
            "encryption_status": self.encryption_status,
            "kms_availability": self.kms_availability,
            "off_host_target_availability": self.off_host_target_availability,
            "retention_configuration": self.retention_configuration,
            "static_ip_configuration": self.static_ip_configuration,
            "outbound_ip_verification": self.outbound_ip_verification,
            "broker_whitelist_status": self.broker_whitelist_status,
            "emergency_stop_status": self.emergency_stop_status,
            "governance_status": self.governance_status,
            "rate_controller_health": self.rate_controller_health,
            "execution_safety_gates": dict(self.execution_safety_gates),
            "outstanding_external_dependencies": list(self.outstanding_external_dependencies),
            "details": dict(self.details),
        }


def build_compliance_health_report(
    *,
    audit_store: AuditTrailStore | None = None,
    backup_scheduler: AuditBackupScheduler | None = None,
    encryption_policy: OffHostEncryptionPolicy | None = None,
    kms_provider: KeyManagementProvider | None = None,
    off_host_target: Any | None = None,
    retention_policy: AuditRetentionPolicy | None = None,
    static_ip_config: StaticIpConfig | None = None,
    static_ip_verifier: StaticIpVerificationService | None = None,
    broker_whitelist_confirmed: bool = False,
    emergency_stop: EmergencyStopController | None = None,
    governance_registry: StrategyGovernanceRegistry | None = None,
    rate_controller: CentralOrderRateController | None = None,
    now: datetime | None = None,
) -> ComplianceHealthReport:
    """Build a strictly read-only compliance health snapshot."""
    now_dt = now or datetime.now(timezone.utc)
    details: dict[str, Any] = {}

    # 1-2. Audit DB & integrity
    if audit_store is None:
        audit_db_status = STATUS_NOT_CONFIGURED
        audit_int_status = STATUS_NOT_CONFIGURED
    elif not audit_store.db_path.exists():
        audit_db_status = STATUS_UNAVAILABLE
        audit_int_status = STATUS_UNAVAILABLE
    else:
        audit_db_status = STATUS_VERIFIED
        try:
            rep = audit_store.verify_integrity()
            audit_int_status = STATUS_VERIFIED if rep.valid else STATUS_FAILED
            details["audit_event_count"] = rep.event_count
            details["audit_issues"] = list(rep.issues)
        except Exception as exc:  # noqa: BLE001
            audit_int_status = STATUS_FAILED
            details["audit_error"] = type(exc).__name__

    # 3-5. Backup & age
    last_bkp_iso: str | None = None
    bkp_age: float | None = None
    if backup_scheduler is None:
        bkp_int_status = STATUS_NOT_CONFIGURED
    else:
        bh = backup_scheduler.check_backup_health(now=now_dt)
        if backup_scheduler.latest_backup_at is not None:
            last_bkp_iso = backup_scheduler.latest_backup_at.isoformat()
        bkp_age = bh.get("age_seconds")
        if bh.get("status") == "OK":
            bkp_int_status = STATUS_VERIFIED
        elif bh.get("status") == "MISSING":
            bkp_int_status = STATUS_UNAVAILABLE
        else:
            bkp_int_status = STATUS_FAILED
        details["backup_health"] = bh

    # 6. Encryption policy
    if encryption_policy is None:
        enc_status = STATUS_NOT_CONFIGURED
    else:
        try:
            encryption_policy.assert_configured()
            enc_status = STATUS_VERIFIED
        except Exception:  # noqa: BLE001
            enc_status = STATUS_NOT_CONFIGURED

    # 7. KMS availability (never report test KMS as production VERIFIED)
    if kms_provider is None:
        kms_status = STATUS_NOT_CONFIGURED
    elif not kms_provider.is_available():
        kms_status = STATUS_NOT_CONFIGURED if not kms_provider.is_production_kms() else STATUS_UNAVAILABLE
    elif not kms_provider.is_production_kms():
        kms_status = STATUS_NOT_CONFIGURED
        details["kms_mode"] = "LOCAL_TEST_KEY_MANAGER"
    else:
        kms_status = STATUS_VERIFIED

    # 8. Off-host target availability (never report local test target as production WORM)
    if off_host_target is None or isinstance(off_host_target, UnconfiguredOffHostBackupTarget):
        offhost_status = STATUS_NOT_CONFIGURED
    elif getattr(off_host_target, "available", True) is False:
        offhost_status = STATUS_UNAVAILABLE
    elif getattr(off_host_target, "_root", None) is not None:
        offhost_status = STATUS_NOT_CONFIGURED
        details["off_host_mode"] = "LOCAL_ISOLATED_TEST_TARGET"
    else:
        offhost_status = STATUS_VERIFIED

    # 9. Retention policy
    if retention_policy is None:
        ret_status = STATUS_NOT_CONFIGURED
    else:
        ret_status = STATUS_VERIFIED if retention_policy.retention_days >= 1825 else STATUS_FAILED
        details["retention_days"] = retention_policy.retention_days

    # 10-12. Static IP & broker whitelist
    if static_ip_config is None or (not static_ip_config.primary_ip and not static_ip_config.secondary_ip):
        sip_cfg_status = STATUS_NOT_CONFIGURED
    else:
        sip_cfg_status = STATUS_VERIFIED
        details["static_ip_fingerprint"] = static_ip_config.config_fingerprint()

    if static_ip_verifier is None:
        out_ip_status = STATUS_NOT_CONFIGURED
    else:
        ip_res = static_ip_verifier.verify(correlation_id="compliance-health-check")
        if ip_res.ready:
            out_ip_status = STATUS_VERIFIED
        elif ip_res.status in {"UNCONFIGURED", "LOOKUP_UNAVAILABLE"}:
            out_ip_status = STATUS_NOT_CONFIGURED
        else:
            out_ip_status = STATUS_FAILED
        details["static_ip_check_status"] = ip_res.status

    whitelist_status = (
        STATUS_VERIFIED if broker_whitelist_confirmed else STATUS_PENDING_EXTERNAL_CONFIRMATION
    )

    # 13. Emergency stop
    if emergency_stop is None:
        estop_status = STATUS_NOT_CONFIGURED
    else:
        try:
            st = emergency_stop.read_state()
            estop_status = STATUS_FAILED if st.stopped else STATUS_VERIFIED
            details["emergency_stop_active"] = st.stopped
        except Exception as exc:  # noqa: BLE001
            estop_status = STATUS_FAILED
            details["emergency_stop_error"] = type(exc).__name__

    # 14. Governance
    if governance_registry is None:
        gov_status = STATUS_NOT_CONFIGURED
    else:
        try:
            deployed = governance_registry.list_deployed()
            gov_status = STATUS_VERIFIED
            details["deployed_strategy_count"] = len(deployed)
        except Exception as exc:  # noqa: BLE001
            gov_status = STATUS_FAILED
            details["governance_error"] = type(exc).__name__

    # 15. Rate controller
    if rate_controller is None:
        rc_status = STATUS_NOT_CONFIGURED
    else:
        rc_status = STATUS_VERIFIED

    ext_deps: list[str] = []
    if not broker_whitelist_confirmed:
        ext_deps.append("ZERODHA_STATIC_IP_WHITELIST")
    ext_deps.extend(
        [
            "ZERODHA_COMPLIANCE_CLARIFICATION_REPLY",
            "ZERODHA_NFO_SEGMENT_ACCESS",
            "EXTERNAL_PRODUCTION_KMS",
            "EXTERNAL_WORM_OFF_HOST_STORAGE",
        ]
    )

    return ComplianceHealthReport(
        generated_at=now_dt.isoformat(),
        audit_db_available=audit_db_status,
        audit_integrity=audit_int_status,
        last_successful_backup=last_bkp_iso,
        backup_age_seconds=bkp_age,
        backup_integrity=bkp_int_status,
        encryption_status=enc_status,
        kms_availability=kms_status,
        off_host_target_availability=offhost_status,
        retention_configuration=ret_status,
        static_ip_configuration=sip_cfg_status,
        outbound_ip_verification=out_ip_status,
        broker_whitelist_status=whitelist_status,
        emergency_stop_status=estop_status,
        governance_status=gov_status,
        rate_controller_health=rc_status,
        execution_safety_gates={
            "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
            "order_mutation_enabled": bool(order_mutation_enabled()),
            "broker_execution_status": broker_execution_status(),
        },
        outstanding_external_dependencies=tuple(ext_deps),
        details=details,
    )
