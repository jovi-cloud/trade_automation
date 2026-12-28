"""Live-pilot authorization package builder.

The package never recommends live activation while any critical requirement
remains unverified. Live execution remains disabled.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled
from src.execution.m10.broker_risk import broker_risk_assessment
from src.execution.m10.compliance import matrix_payload
from src.execution.m10.ops_monitor import empty_production_ops_snapshot
from src.execution.m10.owner_decisions import owner_decision_register
from src.execution.m10.recovery import recovery_procedures
from src.execution.m10.session_policy import assess_session_policy
from src.execution.m10.static_ip import assess_static_ip_readiness
from src.execution.m10.tagging import assess_tagging_readiness
from src.execution.m10.whitelist import prepare_whitelist_package


def build_live_pilot_package(
    *,
    static_ip: dict[str, Any] | None = None,
    test_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ip = static_ip or assess_static_ip_readiness().to_dict()
    stamp = datetime.now(timezone.utc)
    blockers = [
        "REAL_EXECUTION_AVAILABLE=False",
        "order_mutation_enabled=False",
        "static_ip_not_configured" if not ip.get("configured") else "static_ip_unverified",
        "compliance_not_ready",
        "runtime_risk_unconfirmed",
        "broker_rms_unverified",
        "algo_id_unconfirmed",
        "live_pilot_not_authorized",
    ]
    return {
        "live_execution_disabled": True,
        "recommend_live_activation": False,
        "separate_owner_authorization_required": True,
        "production_readiness_scorecard": {
            "execution_infrastructure": "IMPLEMENTED_DISABLED",
            "static_ip": ip.get("classification"),
            "compliance": "NOT_READY",
            "runtime_activation": "M9R_RUNTIME_ACTIVATED",
            "broker_rms": "UNVERIFIED",
            "authentication": "READ_ONLY_ONLY",
            "overall": "NOT_READY",
        },
        "blockers": blockers,
        "static_ip_evidence": ip,
        "compliance": matrix_payload(),
        "proposed_controlled_pilot_scope": {
            "authorized": False,
            "instruments": "NFO index options only after later approval",
            "order_types": ["LIMIT", "SL"],
            "validity": "DAY",
            "max_open_positions": 1,
            "max_trades_per_day": 3,
        },
        "proposed_operational_limits": {
            "capital": "10000",
            "per_trade_risk": "100",
            "daily_loss_ceiling": "400",
            "max_exposure": "10000",
        },
        "rollback_and_stop_conditions": [
            "any mutation network request",
            "unknown order outcome",
            "reconciliation discrepancy",
            "stale evidence",
            "emergency stop",
            "risk-profile hash change",
        ],
        "recovery_procedures": [item["id"] for item in recovery_procedures()],
        "authentication_evidence": assess_session_policy(now=stamp, account={}),
        "ops_evidence": empty_production_ops_snapshot(stamp),
        "order_tagging_evidence": assess_tagging_readiness(),
        "broker_rms_evidence": broker_risk_assessment(),
        "whitelist_package": prepare_whitelist_package(assessment=ip if isinstance(ip, dict) else None),
        "owner_decisions": owner_decision_register(),
        "external_approvals_required": [
            "static_ip_provisioning",
            "zerodha_ip_whitelist_submission",
            "broker_algo_id_and_tag_confirmation",
            "broker_rms_confirmation",
            "owner_declarations_and_undertakings",
            "runtime_risk_confirmation",
            "separate_live_execution_authorization",
        ],
        "risk_controls": {
            "profile": "risk-048a296946848830",
            "internal_controls_replace_broker_rms": False,
        },
        "emergency_stop_evidence": {
            "local_admission_block": True,
            "live_cancel_all": "DISABLED",
            "local_flag_is_not_broker_cancel_proof": True,
        },
        "reconciliation_evidence": "read-only account reconciliation remains fail-closed on discrepancy",
        "security_evidence": {
            "tokens_not_exposed": True,
            "execution_auth_disabled": True,
        },
        "test_results": dict(test_results or {}),
        "safety_gates": {
            "REAL_EXECUTION_AVAILABLE": bool(REAL_EXECUTION_AVAILABLE),
            "order_mutation_enabled": bool(order_mutation_enabled()),
            "broker_cancel_all_enabled": bool(broker_cancel_all_enabled()),
        },
    }
