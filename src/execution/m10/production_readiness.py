"""M10E authoritative production-readiness model.

Each critical pillar fails closed when evidence is missing or unverified.
Readiness assessment never authorizes execution.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled
from src.execution.m10.broker_risk import broker_risk_assessment
from src.execution.m10.compliance import matrix_payload
from src.execution.m10.ops_monitor import empty_production_ops_snapshot
from src.execution.m10.owner_decisions import owner_decision_register
from src.execution.m10.session_policy import assess_session_policy
from src.execution.m10.tagging import assess_tagging_readiness
from src.execution.m10.whitelist import prepare_whitelist_package

PILLARS = (
    "market_data",
    "account_data",
    "risk_configuration",
    "authentication",
    "static_ip",
    "compliance",
    "order_execution",
    "broker_rms",
    "reconciliation",
    "emergency_stop",
    "audit_recordkeeping",
    "operational_recovery",
)


def _pillar(
    name: str,
    *,
    status: str,
    evidence: str,
    timestamp: str,
    provenance: str,
    missing: list[str],
    required_action: str,
    dependency: str,
    critical: bool = True,
) -> dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "evidence": evidence,
        "timestamp": timestamp,
        "provenance": provenance,
        "missing_requirements": missing,
        "required_action": required_action,
        "owner_or_external_dependency": dependency,
        "critical": critical,
    }


def build_production_readiness(
    *,
    now: datetime | None = None,
    account: dict[str, Any] | None = None,
    market: dict[str, Any] | None = None,
    risk: dict[str, Any] | None = None,
    static_ip: dict[str, Any] | None = None,
) -> dict[str, Any]:
    stamp = now or datetime.now(timezone.utc)
    iso = stamp.astimezone(timezone.utc).isoformat()
    account = account if isinstance(account, dict) else {}
    market = market if isinstance(market, dict) else {}
    risk = risk if isinstance(risk, dict) else {}
    static_ip = static_ip if isinstance(static_ip, dict) else {}
    session = assess_session_policy(now=stamp, account=account)
    rms = broker_risk_assessment()
    compliance = matrix_payload()
    tagging = assess_tagging_readiness()
    ops = empty_production_ops_snapshot(stamp)
    whitelist = prepare_whitelist_package(assessment=static_ip or None)
    decisions = owner_decision_register()

    market_fresh = str(market.get("freshness_5m") or market.get("status") or "") == "FRESH"
    account_ok = account.get("genuine") is True and str(account.get("freshness") or "") == "FRESH"
    risk_ok = bool(risk.get("owner_approved")) and bool((risk.get("confirmation") or {}).get("confirmed"))
    static_ok = bool(static_ip.get("verified"))
    recon = "UNVERIFIED"
    if isinstance(account.get("reconciliation"), dict):
        recon = str(account["reconciliation"].get("status") or "UNVERIFIED")

    pillars = [
        _pillar(
            "market_data",
            status="READY" if market_fresh else "NOT_READY",
            evidence=f"status={market.get('status')}; session={market.get('session_state')}; freshness_5m={market.get('freshness_5m')}",
            timestamp=iso,
            provenance=str(market.get("provenance") or "UNAVAILABLE"),
            missing=[] if market_fresh else ["fresh_live_market_evidence"],
            required_action="Wait for fresh in-session market evidence",
            dependency="market session and collector feed",
        ),
        _pillar(
            "account_data",
            status="READY" if account_ok else "NOT_READY",
            evidence=f"source={account.get('source')}; genuine={account.get('genuine')}; freshness={account.get('freshness')}",
            timestamp=iso,
            provenance="KITE_READ_ONLY" if account.get("genuine") is True else "UNAVAILABLE",
            missing=[] if account_ok else ["fresh_genuine_account_snapshot"],
            required_action="Keep read-only account observation; do not enable execution auth",
            dependency="read-only Kite session",
        ),
        _pillar(
            "risk_configuration",
            status="READY" if risk_ok else "NOT_READY",
            evidence=f"profile={risk.get('risk_profile_id')}; owner_approved={risk.get('owner_approved')}; confirmed={(risk.get('confirmation') or {}).get('confirmed')}",
            timestamp=iso,
            provenance="approved_risk_profile",
            missing=[] if risk_ok else ["runtime_risk_confirmation"],
            required_action="Owner confirms the approved runtime risk profile",
            dependency="owner runtime confirmation",
        ),
        _pillar(
            "authentication",
            status="NOT_READY",
            evidence=session.get("session_observation"),
            timestamp=iso,
            provenance="read_only_session_observation",
            missing=["execution_authentication", "daily_logout_owner_acceptance"],
            required_action="Keep execution authentication disabled",
            dependency="owner session policy and later execution-auth authorization",
        ),
        _pillar(
            "static_ip",
            status="NOT_READY",
            evidence=str(static_ip.get("classification") or "NOT_CONFIGURED"),
            timestamp=iso,
            provenance="egress_assessment",
            missing=list(static_ip.get("missing_evidence") or ["static_ip_configuration"]),
            required_action="Owner authorizes static-IP provisioning and later whitelist submission",
            dependency="ISP static allocation and Zerodha whitelist",
        ),
        _pillar(
            "compliance",
            status="NOT_READY",
            evidence="15-control matrix; compliance_ready=false; software is not a legal opinion",
            timestamp=iso,
            provenance="m10_compliance_matrix",
            missing=["owner_declarations", "broker_confirmations", "static_ip"],
            required_action="Close owner and broker items without treating code as verification",
            dependency="owner, broker and exchange",
        ),
        _pillar(
            "order_execution",
            status="BLOCKED",
            evidence="DISABLED_ZERODHA; REAL_EXECUTION_AVAILABLE=False; order_mutation_enabled=False",
            timestamp=iso,
            provenance="execution_gates",
            missing=["execution_authorization"],
            required_action="Keep execution disabled",
            dependency="later explicit owner authorization",
        ),
        _pillar(
            "broker_rms",
            status="NOT_READY",
            evidence="internal controls recorded separately; broker RMS unverified",
            timestamp=iso,
            provenance="broker_risk_assessment",
            missing=["broker_rms_confirmation"],
            required_action="Obtain broker-side RMS evidence; do not treat client checks as RMS",
            dependency="Zerodha RMS",
        ),
        _pillar(
            "reconciliation",
            status="READY" if recon == "CLEAN" else "NOT_READY",
            evidence=f"account_reconciliation={recon}",
            timestamp=iso,
            provenance="read_only_account_reconciliation",
            missing=[] if recon == "CLEAN" else ["clean_reconciliation"],
            required_action="Keep CLEAN reconciliation; fail closed on discrepancy",
            dependency="genuine account orders and positions",
        ),
        _pillar(
            "emergency_stop",
            status="NOT_READY",
            evidence="local admission block implemented; live cancel-all disabled; local flag is not broker-cancel proof",
            timestamp=iso,
            provenance="m10_emergency",
            missing=["broker_side_cancel_verification"],
            required_action="Keep live cancel-all disabled",
            dependency="later authorized execution mode",
        ),
        _pillar(
            "audit_recordkeeping",
            status="IMPLEMENTED_NOT_PRODUCTION_MIGRATED",
            evidence="OMS hash chain, compliance audit trail, M9 lifecycle audit",
            timestamp=iso,
            provenance="software_audit",
            missing=["production_audit_persistence_confirmation"],
            required_action="Preserve audit path; no unapproved migration",
            dependency="database availability",
            critical=True,
        ),
        _pillar(
            "operational_recovery",
            status="DOCUMENTED",
            evidence="M10 recovery procedures including unexpected egress IP change",
            timestamp=iso,
            provenance="m10_recovery",
            missing=["live_incident_authorization"],
            required_action="Use documented recovery; do not restart processes without authorization",
            dependency="owner authorization for restarts",
        ),
    ]
    critical_unready = [
        item["name"]
        for item in pillars
        if item["critical"] and item["status"] not in {"READY"}
    ]
    overall = "NOT_READY" if critical_unready else "NOT_READY"
    return {
        "as_of": iso,
        "overall": overall,
        "execution_ready": False,
        "recommend_live_activation": False,
        "live_execution_disabled": True,
        "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
        "order_mutation_enabled": bool(order_mutation_enabled()),
        "broker_cancel_all_enabled": bool(broker_cancel_all_enabled()),
        "pillars": pillars,
        "critical_unready": critical_unready,
        "session": session,
        "broker_rms": rms,
        "compliance": compliance,
        "tagging": tagging,
        "ops": ops,
        "whitelist": whitelist,
        "owner_decisions": decisions,
        "assessment_does_not_authorize_execution": True,
    }
