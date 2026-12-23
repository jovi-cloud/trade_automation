"""P6: Central fail-closed future LIVE readiness policy.

Distinguishes clearly between:
1. PAPER_OR_RESEARCH: Current active mode (REAL_EXECUTION_AVAILABLE=False).
2. FUTURE_LIVE_READINESS: Readiness verification of all engineering + external controls.
3. BROKER_AUTHORISED_LIVE: Requires both readiness AND explicit code/operator gates.

A passing readiness check NEVER grants live execution permission on its own.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    broker_execution_status,
    order_mutation_enabled,
)

MODE_PAPER_OR_RESEARCH = "PAPER_OR_RESEARCH"
MODE_FUTURE_LIVE_READINESS = "FUTURE_LIVE_READINESS"
MODE_BROKER_AUTHORISED_LIVE = "BROKER_AUTHORISED_LIVE"


class LiveReadinessError(RuntimeError):
    """Raised when future LIVE readiness requirements are missing or unverified."""


@dataclass(frozen=True)
class LiveReadinessConfig:
    """Explicit configuration & external-approval evidence for future LIVE mode.

    All fields default to unconfigured/False so missing or unknown items fail closed.
    """

    broker_exchange_approval_verified: bool = False
    broker_account_and_segments_verified: bool = False
    static_ip_whitelisted_with_broker: bool = False
    static_ip_verifier_ready: bool = False
    kite_session_valid: bool = False
    algo_id_mode_confirmed_with_broker: bool = False
    strategy_version_approved: bool = False
    persistent_audit_trail_ready: bool = False
    backup_and_recovery_policy_ready: bool = False
    rate_limits_configured: bool = False
    emergency_stop_ready: bool = False
    deterministic_risk_controls_ready: bool = False
    broker_rms_and_order_validation_verified: bool = False
    reconciliation_ready: bool = False


@dataclass(frozen=True)
class LiveReadinessReport:
    """Fail-closed evaluation of future LIVE readiness."""

    mode: str
    readiness_passed: bool
    live_execution_authorised: bool
    missing_or_failed: tuple[str, ...]
    safety_gates: dict[str, Any]


def evaluate_live_readiness(config: LiveReadinessConfig | None) -> LiveReadinessReport:
    """Evaluate all 14 required LIVE readiness controls; fail closed on any gap."""
    gates = {
        "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
        "order_mutation_enabled": bool(order_mutation_enabled()),
        "broker_execution_status": broker_execution_status(),
    }
    if config is None:
        return LiveReadinessReport(
            mode=MODE_FUTURE_LIVE_READINESS,
            readiness_passed=False,
            live_execution_authorised=False,
            missing_or_failed=("live_readiness_config_missing",),
            safety_gates=gates,
        )

    checks: list[tuple[str, bool]] = [
        ("broker_exchange_approval_verified", config.broker_exchange_approval_verified),
        ("broker_account_and_segments_verified", config.broker_account_and_segments_verified),
        ("static_ip_whitelisted_with_broker", config.static_ip_whitelisted_with_broker),
        ("static_ip_verifier_ready", config.static_ip_verifier_ready),
        ("kite_session_valid", config.kite_session_valid),
        ("algo_id_mode_confirmed_with_broker", config.algo_id_mode_confirmed_with_broker),
        ("strategy_version_approved", config.strategy_version_approved),
        ("persistent_audit_trail_ready", config.persistent_audit_trail_ready),
        ("backup_and_recovery_policy_ready", config.backup_and_recovery_policy_ready),
        ("rate_limits_configured", config.rate_limits_configured),
        ("emergency_stop_ready", config.emergency_stop_ready),
        ("deterministic_risk_controls_ready", config.deterministic_risk_controls_ready),
        ("broker_rms_and_order_validation_verified", config.broker_rms_and_order_validation_verified),
        ("reconciliation_ready", config.reconciliation_ready),
    ]
    failures = tuple(name for name, ok in checks if not bool(ok))
    readiness_ok = len(failures) == 0
    # A readiness checklist NEVER enables live execution by itself.
    live_authorised = (
        readiness_ok
        and bool(REAL_EXECUTION_AVAILABLE)
        and bool(order_mutation_enabled())
        and broker_execution_status() != "disabled"
    )
    mode = MODE_BROKER_AUTHORISED_LIVE if live_authorised else MODE_FUTURE_LIVE_READINESS
    return LiveReadinessReport(
        mode=mode,
        readiness_passed=readiness_ok,
        live_execution_authorised=live_authorised,
        missing_or_failed=failures,
        safety_gates=gates,
    )


def assert_live_readiness(config: LiveReadinessConfig | None) -> LiveReadinessReport:
    """Fail-closed assertion for future LIVE readiness configuration."""
    report = evaluate_live_readiness(config)
    if not report.readiness_passed:
        raise LiveReadinessError(
            "live_readiness_failed:" + ",".join(report.missing_or_failed)
        )
    return report
