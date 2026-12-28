"""Engine-owned M10 production-readiness view.

Never enables execution. Missing evidence fails closed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9.readiness import build_m9_execution_view
from src.execution.m10.broker_risk import broker_risk_assessment
from src.execution.m10.compliance import matrix_payload
from src.execution.m10.egress_monitor import inspect_static_ip_infrastructure
from src.execution.m10.infrastructure import assess_infrastructure, sample_local_resources
from src.execution.m10.ops_monitor import empty_production_ops_snapshot
from src.execution.m10.owner_decisions import owner_decision_register
from src.execution.m10.pilot import build_live_pilot_package
from src.execution.m10.pretrade import REQUIRED_EVIDENCE
from src.execution.m10.production_readiness import build_production_readiness
from src.execution.m10.recovery import procedure_ids
from src.execution.m10.session import assess_execution_auth_lifecycle
from src.execution.m10.session_policy import assess_session_policy
from src.execution.m10.tagging import assess_tagging_readiness
from src.execution.m10.whitelist import prepare_whitelist_package


def build_m10_readiness_view(
    *,
    now: datetime | None = None,
    readiness: dict[str, Any] | None = None,
    account: dict[str, Any] | None = None,
    infrastructure: dict[str, Any] | None = None,
) -> dict[str, Any]:
    stamp = now or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    readiness = readiness if isinstance(readiness, dict) else {}
    account = account if isinstance(account, dict) else {}
    m9 = build_m9_execution_view(now=stamp, readiness=readiness, account=account)
    static_ip = inspect_static_ip_infrastructure(now=stamp, addressing="UNVERIFIED")
    session = assess_execution_auth_lifecycle(
        now=stamp,
        account_connection_state=str(account.get("connection_state") or ""),
        account_freshness=str(account.get("freshness") or ""),
    ).to_dict()
    session_policy = assess_session_policy(now=stamp, account=account)
    session.update(
        {
            "session_creation_date": session_policy.get("session_creation_date"),
            "session_age_seconds": session_policy.get("session_age_seconds"),
            "session_expired": session_policy.get("session_expired"),
            "execution_authentication_state": "DISABLED",
            "authentication_provenance": session_policy.get("authentication_provenance"),
        }
    )
    local = sample_local_resources()
    infra_obs = {
        "network_availability": "UNVERIFIED",
        "static_ip_identity": static_ip.get("classification"),
        "broker_session_health": session.get("session_observation"),
        "account_freshness": account.get("freshness") or "UNAVAILABLE",
        "market_feed_freshness": (readiness.get("ui_status") or {}).get("quote_freshness")
        if isinstance(readiness.get("ui_status"), dict)
        else "NOT_READY",
        "engine_health": "READY",
        "collector_health": "UNVERIFIED",
        "clock_synchronization": "UNVERIFIED",
        "process_supervision": "UNVERIFIED",
        "audit_persistence": "UNVERIFIED",
        "database_availability": "UNVERIFIED",
        "disk_health": local.get("disk_health"),
        "memory_health": local.get("memory_health"),
        "emergency_stop_availability": "UNVERIFIED",
        "recovery_after_interruption": "DOCUMENTED",
    }
    if infrastructure:
        infra_obs.update(infrastructure)
    infra = assess_infrastructure(infra_obs, now=stamp).to_dict()
    ui = readiness.get("ui_status") if isinstance(readiness.get("ui_status"), dict) else {}
    blockers = list(m9.get("blockers") or [])
    for extra in (
        "static_ip_not_ready",
        "m10_compliance_not_ready",
        "live_pilot_not_authorized",
        "execution_auth_disabled",
    ):
        if extra not in blockers:
            blockers.append(extra)

    return {
        "as_of": stamp.astimezone(timezone.utc).isoformat(),
        "analysis_available": True,
        "account_available": account.get("genuine") is True,
        "execution_infrastructure_implemented": True,
        "execution_readiness_incomplete": True,
        "execution_disabled": True,
        "execution_ready": False,
        "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
        "order_mutation_enabled": bool(order_mutation_enabled()),
        "adapter": "DISABLED_ZERODHA",
        "states": {
            "broker_connection": account.get("connection_state") or "UNAVAILABLE",
            "account_freshness": account.get("freshness") or "UNAVAILABLE",
            "market_data_freshness": ui.get("quote_freshness") or "NOT_READY",
            "static_ip_readiness": static_ip.get("classification"),
            "session_validity": session.get("session_observation"),
            "risk_profile": ui.get("risk_profile_validity") or "NOT_READY",
            "runtime_risk_confirmation": "NOT_CONFIRMED",
            "compliance": "NOT_READY",
            "ops_monitoring": "CLIENT_LIMIT_5_OPS",
            "broker_rms": "UNVERIFIED",
            "static_ip_verified": False,
            "compliance_ready": False,
            "live_execution": "UNAVAILABLE",
            "execution_adapter_state": "DISABLED",
            "order_reconciliation": (account.get("reconciliation") or {}).get("status")
            if isinstance(account.get("reconciliation"), dict)
            else "UNVERIFIED",
            "emergency_stop": ui.get("emergency_stop") or "ACTIVE_OR_UNVERIFIED",
            "overall_execution_readiness": "NOT_READY",
        },
        "pretrade_required_evidence": list(REQUIRED_EVIDENCE),
        "static_ip": static_ip,
        "session": session,
        "infrastructure": infra,
        "broker_risk": broker_risk_assessment(),
        "compliance": matrix_payload(),
        "recovery_procedure_ids": list(procedure_ids()),
        "ops": empty_production_ops_snapshot(stamp),
        "tagging": assess_tagging_readiness(),
        "whitelist": prepare_whitelist_package(assessment=static_ip),
        "owner_decisions": owner_decision_register(),
        "production_readiness": build_production_readiness(
            now=stamp,
            account=account,
            market={
                "status": ui.get("quote_freshness") or "NOT_READY",
                "freshness_5m": ui.get("quote_freshness") or "NOT_READY",
                "session_state": "UNKNOWN",
                "provenance": "ENGINE_READINESS",
            },
            risk={"owner_approved": True, "risk_profile_id": "risk-048a296946848830", "confirmation": {"confirmed": False}},
            static_ip=static_ip,
        ),
        "pilot_package_summary": {
            "recommend_live_activation": False,
            "live_execution_disabled": True,
        },
        "blockers": blockers,
        "m9_execution": m9,
        "live_pilot": build_live_pilot_package(static_ip=static_ip),
        "assessment_does_not_authorize_execution": True,
    }
