"""M10C egress observation, change detection and fail-closed static-IP evidence.

Observed addresses are masked in every public payload. A currently observed
address is never treated as static merely because it did not change during a
short inspection window. VERIFIED requires configured static allocation
evidence, a matching observation and broker whitelist confirmation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import ipaddress
from typing import Any, Callable
from urllib.request import Request, urlopen

from src.compliance.egress_ip import mask_ip
from src.execution.m10.static_ip import (
    NOT_CONFIGURED,
    assess_static_ip_readiness,
)

HTTPS_EGRESS_URL = "https://api.ipify.org"
CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


def observe_https_egress(*, timeout_seconds: float = 5.0, url: str = HTTPS_EGRESS_URL) -> str:
    """Return the current public egress IP. Fail closed by raising on any error."""
    request = Request(url, headers={"User-Agent": "QORVEX-egress-observer"})
    with urlopen(request, timeout=timeout_seconds) as response:  # noqa: S310 - owner-chosen HTTPS echo
        text = response.read().decode("utf-8", errors="replace").strip()
    return str(ipaddress.ip_address(text))


def classify_observed_address(value: str | None) -> dict[str, Any]:
    if not value:
        return {
            "present": False,
            "global": False,
            "cgnat": False,
            "version": None,
            "masked": None,
            "suitable_public_egress": False,
        }
    try:
        ip = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return {
            "present": True,
            "global": False,
            "cgnat": False,
            "version": None,
            "masked": "invalid",
            "suitable_public_egress": False,
        }
    cgnat = ip.version == 4 and ip in CGNAT_NETWORK
    return {
        "present": True,
        "global": bool(ip.is_global),
        "cgnat": bool(cgnat),
        "version": ip.version,
        "masked": mask_ip(str(ip)),
        "suitable_public_egress": bool(ip.is_global) and not cgnat,
    }


@dataclass
class EgressChangeDetector:
    """Detect unexpected public-IP changes. History stores masked values only."""

    last_masked: str | None = None
    last_fingerprint: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)

    def observe(
        self,
        observed: str | None,
        *,
        now: datetime,
        expected_fingerprint: str | None = None,
    ) -> dict[str, Any]:
        classified = classify_observed_address(observed)
        fingerprint = None if not observed else str(observed).strip()
        changed = self.last_fingerprint is not None and fingerprint != self.last_fingerprint
        unexpected = bool(changed)
        if expected_fingerprint and fingerprint and fingerprint != expected_fingerprint:
            unexpected = True
        event = {
            "as_of": now.astimezone(timezone.utc).isoformat(),
            "observed_masked": classified["masked"],
            "changed": changed,
            "unexpected_change": unexpected,
            "previous_masked": self.last_masked,
        }
        self.events.append(event)
        if classified["present"] and classified["masked"] not in {None, "invalid"}:
            self.last_masked = classified["masked"]
            self.last_fingerprint = fingerprint
        return event


def inspect_static_ip_infrastructure(
    *,
    now: datetime | None = None,
    observer: Callable[[], str] | None = None,
    config_path: str | None = None,
    addressing: str = "UNVERIFIED",
    dhcp_enabled: bool | None = None,
    isp_static_allocation_evidence: bool = False,
    broker_whitelist_confirmed: bool = False,
    previous_observed: str | None = None,
    detector: EgressChangeDetector | None = None,
) -> dict[str, Any]:
    """Assess static-IP readiness without changing host or broker configuration."""
    stamp = now or datetime.now(timezone.utc)
    observed = None
    observation_error = None
    if observer is not None:
        try:
            observed = str(observer()).strip()
        except Exception as exc:  # noqa: BLE001 - missing observation fails closed
            observation_error = type(exc).__name__
            observed = None

    classified = classify_observed_address(observed)
    history = detector or EgressChangeDetector()
    if previous_observed:
        history.observe(previous_observed, now=stamp)
    change = history.observe(observed, now=stamp) if observed or previous_observed else {
        "changed": False,
        "unexpected_change": False,
        "observed_masked": classified["masked"],
        "previous_masked": None,
        "as_of": stamp.astimezone(timezone.utc).isoformat(),
    }

    readiness = assess_static_ip_readiness(
        config_path=config_path,
        observer=(lambda: observed) if observed else None,
        addressing=addressing,
        broker_whitelist_confirmed=broker_whitelist_confirmed,
        now=stamp,
    )
    payload = readiness.to_dict()

    dhcp = True if dhcp_enabled is True else False if dhcp_enabled is False else None
    addressing_state = addressing
    if dhcp is True and addressing_state == "UNVERIFIED":
        addressing_state = "DHCP_OBSERVED_NOT_PROVEN_STATIC"
    if not isp_static_allocation_evidence:
        addressing_state = addressing_state if addressing_state != "STATIC" else "UNVERIFIED"

    verified = bool(
        payload.get("verified")
        and isp_static_allocation_evidence
        and broker_whitelist_confirmed
        and classified["suitable_public_egress"]
        and not change.get("unexpected_change")
    )
    classification = payload.get("classification") or NOT_CONFIGURED
    if not payload.get("configured"):
        classification = NOT_CONFIGURED
    elif verified:
        classification = "VERIFIED"
    elif payload.get("verified") and not broker_whitelist_confirmed:
        classification = "REQUIRES_EXTERNAL_VERIFICATION"
    elif change.get("unexpected_change"):
        classification = "UNEXPECTED_IP_CHANGE"
    elif observation_error or not classified["present"]:
        if payload.get("configured"):
            classification = "REQUIRES_OWNER_DECISION"

    missing = []
    if not payload.get("configured"):
        missing.append("static_ip_configuration")
    if not isp_static_allocation_evidence:
        missing.append("isp_static_allocation_evidence")
    if not broker_whitelist_confirmed:
        missing.append("broker_whitelist_confirmation")
    if not classified["present"]:
        missing.append("public_egress_observation")
    if classified["cgnat"]:
        missing.append("dedicated_public_address")

    return {
        "as_of": stamp.astimezone(timezone.utc).isoformat(),
        "classification": classification,
        "configured": bool(payload.get("configured")),
        "verified": verified,
        "ready": False,
        "broker_whitelist_confirmed": bool(broker_whitelist_confirmed),
        "isp_static_allocation_evidence": bool(isp_static_allocation_evidence),
        "dedicated_static_public_ip": verified,
        "primary_required": True,
        "secondary_supported": True,
        "secondary_required": False,
        "observed_masked": classified["masked"] or payload.get("observed_masked"),
        "observed_global": classified["global"],
        "cgnat": classified["cgnat"],
        "suitable_for_kite_order_apis": False,
        "addressing": addressing_state,
        "dhcp_enabled": dhcp,
        "unexpected_ip_change": bool(change.get("unexpected_change")),
        "whitelist_match": bool(payload.get("verified")) and bool(broker_whitelist_confirmed),
        "primary_ready": verified,
        "secondary_ready": False,
        "missing_evidence": missing,
        "observation_error": observation_error,
        "detail": payload.get("detail"),
        "owner_authorization_required": True,
        "purchase_executed": False,
        "network_configuration_changed": False,
        "whitelist_submitted": False,
        "note": "A currently observed public IP is not treated as static without ISP allocation evidence.",
    }
