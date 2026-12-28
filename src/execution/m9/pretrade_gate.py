"""Deterministic M9 pre-trade safety gate.

Any missing, stale, malformed, inconsistent or unverified evidence fails closed.
Risk limits are consumed from the approved profile evidence; they are never
replaced with hardcoded substitutes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9.contracts import SafetyGateResult, require_aware

REQUIRED_EVIDENCE = (
    "approved_risk_profile",
    "runtime_risk_confirmed",
    "genuine_account_snapshot",
    "fresh_funds_and_margin",
    "verified_positions_and_orders",
    "fresh_underlying_and_quote",
    "valid_instrument_metadata",
    "valid_stop_loss",
    "position_sizing",
    "exposure_limits",
    "daily_loss_limits",
    "trade_count_limits",
    "spread_and_volume",
    "rate_limits",
    "valid_broker_session",
    "compliance_readiness",
    "emergency_stop_clear",
)


@dataclass(frozen=True)
class PretradeEvidence:
    flags: Mapping[str, Any] = field(default_factory=dict)
    risk_limits: Mapping[str, Any] = field(default_factory=dict)
    risk_profile_id: str = ""
    provenance: str = "UNAVAILABLE"


def evaluate_pretrade_gate(evidence: PretradeEvidence, *, now: datetime) -> SafetyGateResult:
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

    limits = dict(evidence.risk_limits or {})
    required_limits = (
        "per_trade_risk",
        "daily_loss_ceiling",
        "max_trades_per_day",
        "max_open_positions",
        "max_exposure",
        "max_spread_pct",
        "min_volume",
        "max_quote_age_seconds",
    )
    if not evidence.risk_profile_id:
        reasons.append("approved_risk_profile_id_missing")
    for key in required_limits:
        if key not in limits or limits.get(key) in (None, ""):
            reasons.append(f"risk_limit_missing:{key}")

    if flags.get("genuine_account_snapshot") is True and flags.get("account_source") not in {None, "KITE_READ_ONLY"}:
        if flags.get("account_source") != "KITE_READ_ONLY":
            reasons.append("account_not_genuine")

    # Passing every evidence check still does not authorize live execution.
    if not REAL_EXECUTION_AVAILABLE or not order_mutation_enabled():
        reasons.append("order_execution_disabled")

    allowed = not reasons
    return SafetyGateResult(
        allowed=allowed,
        reasons=tuple(reasons),
        assessed_at=now,
        provenance=evidence.provenance if evidence.provenance else "UNAVAILABLE",
        evidence={"required": list(REQUIRED_EVIDENCE), "profile_id": evidence.risk_profile_id},
    ).validate()


def passing_synthetic_flags() -> dict[str, Any]:
    flags = {key: True for key in REQUIRED_EVIDENCE}
    flags["account_source"] = "KITE_READ_ONLY"
    return flags
