"""M11G deterministic risk integration.

Every execution intent must pass the existing deterministic engines. The AI
agent cannot bypass these controls. Runtime risk confirmation stays false in
production. Passing synthetic flags still cannot enable live mutation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9.contracts import SafetyGateResult, require_aware
from src.execution.m10.pretrade import M10PretradeEvidence, evaluate_m10_pretrade_gate, passing_synthetic_flags

APPROVED_PROFILE_ID = "risk-048a296946848830"

M11_REQUIRED_EVIDENCE = (
    "risk_profile_confirmed",
    "account_fresh",
    "market_data_fresh",
    "static_ip_verified",
    "execution_auth_valid",
    "compliance_complete",
    "broker_rms_verified",
    "order_type_supported",
    "exposure_within_limits",
    "daily_loss_ceiling_clear",
    "trade_count_within_limit",
    "reconciliation_resolved",
    "emergency_stop_clear",
)


def evaluate_m11_risk_gate(
    *,
    now: datetime,
    flags: Mapping[str, Any] | None = None,
    risk_profile_id: str = APPROVED_PROFILE_ID,
    provenance: str = "UNAVAILABLE",
    ai_override_requested: bool = False,
) -> SafetyGateResult:
    require_aware(now, "now")
    supplied = dict(flags or {})
    reasons: list[str] = []
    if ai_override_requested:
        reasons.append("ai_cannot_bypass_deterministic_risk")
    mapping = {
        "risk_profile_confirmed": "runtime_risk_confirmed",
        "account_fresh": "genuine_account_identity",
        "market_data_fresh": "fresh_underlying_and_quote",
        "static_ip_verified": "static_ip_readiness",
        "execution_auth_valid": "valid_broker_session",
        "compliance_complete": "compliance_readiness",
        "broker_rms_verified": None,
        "order_type_supported": None,
        "exposure_within_limits": "exposure_limit",
        "daily_loss_ceiling_clear": "daily_loss_limit",
        "trade_count_within_limit": "trade_count_limit",
        "reconciliation_resolved": None,
        "emergency_stop_clear": "emergency_stop_clear",
    }
    for key in M11_REQUIRED_EVIDENCE:
        if supplied.get(key) is not True:
            reasons.append(f"rejected:{key}")
    if risk_profile_id != APPROVED_PROFILE_ID:
        reasons.append("unapproved_risk_profile")

    m10_flags = passing_synthetic_flags()
    for m11_key, m10_key in mapping.items():
        if m10_key:
            m10_flags[m10_key] = supplied.get(m11_key) is True
    if supplied.get("account_fresh") is True:
        m10_flags["fresh_available_funds"] = True
        m10_flags["fresh_available_margin"] = True
        m10_flags["account_source"] = supplied.get("account_source") or "KITE_READ_ONLY"
    m10 = evaluate_m10_pretrade_gate(
        M10PretradeEvidence(
            flags=m10_flags,
            risk_profile_id=risk_profile_id,
            provenance=provenance,
        ),
        now=now,
    )
    for reason in m10.reasons:
        if reason not in reasons:
            reasons.append(reason)
    if not REAL_EXECUTION_AVAILABLE or not order_mutation_enabled():
        if "order_execution_disabled" not in reasons:
            reasons.append("order_execution_disabled")
    allowed = not reasons
    return SafetyGateResult(
        allowed=allowed,
        reasons=tuple(reasons),
        assessed_at=now,
        provenance=provenance or "UNAVAILABLE",
        evidence={
            "required": list(M11_REQUIRED_EVIDENCE),
            "profile_id": risk_profile_id,
            "ai_override_requested": bool(ai_override_requested),
            "runtime_risk_confirmation_enabled": False,
        },
    ).validate()
