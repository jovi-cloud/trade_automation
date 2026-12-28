"""M11B static-IP and whitelist integration.

Synthetic configuration can be validated. Production readiness stays blocked
until genuine static-allocation and broker-whitelist evidence exists. The
current DHCP observation is never treated as a static allocation. VERIFIED is
never set without genuine matching evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from src.compliance.egress_ip import mask_ip
from src.execution.m10.egress_monitor import inspect_static_ip_infrastructure
from src.execution.m10.whitelist import prepare_whitelist_package

NOT_CONFIGURED = "NOT_CONFIGURED"
CONFIGURED_UNVERIFIED = "CONFIGURED_UNVERIFIED"
VERIFIED = "VERIFIED"
IP_MISMATCH = "IP_MISMATCH"
WHITELIST_PENDING = "WHITELIST_PENDING"


@dataclass
class IpChangeHistory:
    events: list[dict[str, Any]] = field(default_factory=list)

    def record(self, event: dict[str, Any]) -> None:
        self.events.append(
            {
                "as_of": event.get("as_of"),
                "previous_masked": event.get("previous_masked"),
                "observed_masked": event.get("observed_masked"),
                "state": event.get("state"),
                "unexpected_change": bool(event.get("unexpected_change")),
            }
        )


def map_static_ip_state(assessment: dict[str, Any]) -> str:
    if not assessment.get("configured"):
        return NOT_CONFIGURED
    detail = str(assessment.get("detail") or "")
    classification = str(assessment.get("classification") or "")
    if (
        classification in {"UNEXPECTED_IP_CHANGE", "REQUIRES_OWNER_DECISION"}
        and assessment.get("observed_masked")
        and "not a registered" in detail
    ) or "MISMATCH" in detail.upper() or "not a registered" in detail:
        return IP_MISMATCH
    if assessment.get("unexpected_ip_change") and assessment.get("configured"):
        return IP_MISMATCH
    if (
        assessment.get("verified")
        and assessment.get("isp_static_allocation_evidence")
        and assessment.get("broker_whitelist_confirmed")
    ):
        return VERIFIED
    if (
        assessment.get("configured")
        and assessment.get("isp_static_allocation_evidence")
        and not assessment.get("broker_whitelist_confirmed")
        and assessment.get("observed_masked")
        and "not a registered" not in detail
        and "MISMATCH" not in detail.upper()
    ):
        # Allocation claimed but whitelist missing. Matching observation is still
        # not VERIFIED. If the observer matches the configured address, whitelist
        # remains the outstanding step.
        if assessment.get("classification") in {"REQUIRES_EXTERNAL_VERIFICATION", "VERIFIED"} or assessment.get(
            "whitelist_match"
        ) is False:
            if assessment.get("detail") and "registered" in str(assessment.get("detail")).lower():
                return WHITELIST_PENDING if "MISMATCH" not in str(assessment.get("detail")).upper() else IP_MISMATCH
            return WHITELIST_PENDING
        return CONFIGURED_UNVERIFIED
    return CONFIGURED_UNVERIFIED


def assess_m11_static_ip(
    *,
    now: datetime | None = None,
    observer: Callable[[], str] | None = None,
    config_path: str | None = None,
    addressing: str = "UNVERIFIED",
    dhcp_enabled: bool | None = None,
    isp_static_allocation_evidence: bool = False,
    broker_whitelist_confirmed: bool = False,
    previous_observed: str | None = None,
    history: IpChangeHistory | None = None,
    primary_ip_masked: str | None = None,
    secondary_ip_masked: str | None = None,
) -> dict[str, Any]:
    stamp = now or datetime.now(timezone.utc)
    assessment = inspect_static_ip_infrastructure(
        now=stamp,
        observer=observer,
        config_path=config_path,
        addressing=addressing,
        dhcp_enabled=dhcp_enabled,
        isp_static_allocation_evidence=isp_static_allocation_evidence,
        broker_whitelist_confirmed=broker_whitelist_confirmed,
        previous_observed=previous_observed,
    )
    state = map_static_ip_state(assessment)
    if not assessment.get("configured"):
        state = NOT_CONFIGURED
    elif assessment.get("unexpected_ip_change"):
        state = IP_MISMATCH
    elif (
        assessment.get("configured")
        and assessment.get("observed_masked")
        and (
            "not a registered" in str(assessment.get("detail") or "")
            or "MISMATCH" in str(assessment.get("detail") or "").upper()
        )
    ):
        state = IP_MISMATCH
    elif (
        assessment.get("verified")
        and isp_static_allocation_evidence
        and broker_whitelist_confirmed
    ):
        state = VERIFIED
    elif (
        assessment.get("configured")
        and isp_static_allocation_evidence
        and not broker_whitelist_confirmed
        and assessment.get("classification") == "REQUIRES_EXTERNAL_VERIFICATION"
    ):
        state = WHITELIST_PENDING
    elif assessment.get("configured"):
        state = CONFIGURED_UNVERIFIED

    verified = state == VERIFIED
    if verified and not (
        isp_static_allocation_evidence
        and broker_whitelist_confirmed
        and assessment.get("verified")
        and assessment.get("configured")
    ):
        state = CONFIGURED_UNVERIFIED
        verified = False

    record = history or IpChangeHistory()
    record.record(
        {
            "as_of": stamp.astimezone(timezone.utc).isoformat(),
            "previous_masked": None if not previous_observed else mask_ip(previous_observed),
            "observed_masked": assessment.get("observed_masked"),
            "state": state,
            "unexpected_change": assessment.get("unexpected_ip_change"),
        }
    )
    whitelist = prepare_whitelist_package(
        assessment=assessment,
        proposed_primary_masked=primary_ip_masked,
        proposed_secondary_masked=secondary_ip_masked,
    )
    return {
        "as_of": stamp.astimezone(timezone.utc).isoformat(),
        "state": state,
        "ui_state": state,
        "verified": verified,
        "configured": bool(assessment.get("configured")),
        "primary_required": True,
        "secondary_supported": True,
        "primary_ip_masked": primary_ip_masked or (assessment.get("observed_masked") if assessment.get("configured") else None),
        "secondary_ip_masked": secondary_ip_masked,
        "observed_masked": assessment.get("observed_masked"),
        "addressing": assessment.get("addressing"),
        "dhcp_enabled": assessment.get("dhcp_enabled"),
        "isp_static_allocation_evidence": bool(isp_static_allocation_evidence),
        "broker_whitelist_confirmed": bool(broker_whitelist_confirmed),
        "whitelist_pending": state == WHITELIST_PENDING,
        "unexpected_ip_change": bool(assessment.get("unexpected_ip_change")),
        "provenance": "SYNTHETIC" if config_path else "UNAVAILABLE",
        "current_dhcp_treated_as_static": False,
        "purchase_executed": False,
        "network_configuration_changed": False,
        "whitelist_submitted": False,
        "change_history": list(record.events),
        "whitelist": whitelist,
        "missing_evidence": list(assessment.get("missing_evidence") or []),
        "ready": False,
        "detail": assessment.get("detail"),
        "owner_authorization_required": True,
        "classification": assessment.get("classification"),
    }
