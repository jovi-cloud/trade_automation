"""M10B complete deterministic pre-trade safety gate.

Every required evidence item must be present and verified. Passing evidence
still cannot authorize live execution while mutation gates remain closed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9.contracts import SafetyGateResult, require_aware
from src.execution.m9.pretrade_gate import PretradeEvidence, evaluate_pretrade_gate

REQUIRED_EVIDENCE = (
    "approved_risk_profile",
    "runtime_risk_confirmed",
    "genuine_account_identity",
    "fresh_available_funds",
    "fresh_available_margin",
    "verified_open_positions",
    "verified_open_orders",
    "fresh_underlying_and_quote",
    "valid_instrument_metadata",
    "fresh_stop_loss",
    "position_sizing",
    "daily_loss_limit",
    "trade_count_limit",
    "exposure_limit",
    "spread_and_volume",
    "rate_limit_availability",
    "valid_broker_session",
    "compliance_readiness",
    "static_ip_readiness",
    "emergency_stop_clear",
)


@dataclass(frozen=True)
class M10PretradeEvidence:
    flags: Mapping[str, Any] = field(default_factory=dict)
    risk_limits: Mapping[str, Any] = field(default_factory=dict)
    risk_profile_id: str = ""
    provenance: str = "UNAVAILABLE"


def passing_synthetic_flags() -> dict[str, Any]:
    flags = {key: True for key in REQUIRED_EVIDENCE}
    flags["account_source"] = "KITE_READ_ONLY"
    return flags


def evaluate_m10_pretrade_gate(evidence: M10PretradeEvidence, *, now: datetime) -> SafetyGateResult:
    require_aware(now, "now")
    reasons: list[str] = []
    flags = dict(evidence.flags or {})
    for key in REQUIRED_EVIDENCE:
        value = flags.get(key)
        if value is True:
            continue
        if value is False or value is None or value == "":
            reasons.append(f"missing_or_unverified:{key}")
        else:
            reasons.append(f"malformed_evidence:{key}")

    if flags.get("genuine_account_identity") is True and flags.get("account_source") not in {None, "KITE_READ_ONLY"}:
        if flags.get("account_source") != "KITE_READ_ONLY":
            reasons.append("account_not_genuine")

    m9 = evaluate_pretrade_gate(
        PretradeEvidence(
            flags={
                "approved_risk_profile": flags.get("approved_risk_profile"),
                "runtime_risk_confirmed": flags.get("runtime_risk_confirmed"),
                "genuine_account_snapshot": flags.get("genuine_account_identity"),
                "fresh_funds_and_margin": bool(flags.get("fresh_available_funds") and flags.get("fresh_available_margin")),
                "verified_positions_and_orders": bool(
                    flags.get("verified_open_positions") and flags.get("verified_open_orders")
                ),
                "fresh_underlying_and_quote": flags.get("fresh_underlying_and_quote"),
                "valid_instrument_metadata": flags.get("valid_instrument_metadata"),
                "valid_stop_loss": flags.get("fresh_stop_loss"),
                "position_sizing": flags.get("position_sizing"),
                "exposure_limits": flags.get("exposure_limit"),
                "daily_loss_limits": flags.get("daily_loss_limit"),
                "trade_count_limits": flags.get("trade_count_limit"),
                "spread_and_volume": flags.get("spread_and_volume"),
                "rate_limits": flags.get("rate_limit_availability"),
                "valid_broker_session": flags.get("valid_broker_session"),
                "compliance_readiness": flags.get("compliance_readiness"),
                "emergency_stop_clear": flags.get("emergency_stop_clear"),
                "account_source": flags.get("account_source"),
            },
            risk_limits=evidence.risk_limits,
            risk_profile_id=evidence.risk_profile_id,
            provenance=evidence.provenance,
        ),
        now=now,
    )
    for reason in m9.reasons:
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
        provenance=evidence.provenance if evidence.provenance else "UNAVAILABLE",
        evidence={"required": list(REQUIRED_EVIDENCE), "profile_id": evidence.risk_profile_id},
    ).validate()
