"""M10A static-IP readiness assessment.

Reuses the existing fail-closed egress verifier. This module never purchases an
address, never changes network configuration, and never submits an IP to the
broker. Observed addresses are masked. A missing configuration is NOT_CONFIGURED.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from src.compliance.egress_ip import (
    EgressIpConfig,
    EgressIpVerifier,
    UNCONFIGURED,
    mask_ip,
)

DEFAULT_CONFIG_PATH = Path("config/operator/static_ip.json")
NOT_CONFIGURED = "NOT_CONFIGURED"
REQUIRES_OWNER_DECISION = "REQUIRES_OWNER_DECISION"
REQUIRES_BROKER_ACTION = "REQUIRES_BROKER_ACTION"
REQUIRES_EXTERNAL_VERIFICATION = "REQUIRES_EXTERNAL_VERIFICATION"


@dataclass(frozen=True)
class StaticIpReadiness:
    classification: str
    configured: bool
    verified: bool
    broker_whitelist_confirmed: bool
    dedicated_static_public_ip: bool
    primary_required: bool
    secondary_supported: bool
    observed_masked: str | None
    addressing: str
    detail: str
    owner_authorization_required: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "classification": self.classification,
            "configured": self.configured,
            "verified": self.verified,
            "broker_whitelist_confirmed": self.broker_whitelist_confirmed,
            "dedicated_static_public_ip": self.dedicated_static_public_ip,
            "primary_required": self.primary_required,
            "secondary_supported": self.secondary_supported,
            "observed_masked": self.observed_masked,
            "addressing": self.addressing,
            "detail": self.detail,
            "owner_authorization_required": self.owner_authorization_required,
            "ready": False if not self.verified or not self.broker_whitelist_confirmed else True,
        }


def assess_static_ip_readiness(
    *,
    config_path: Path | str | None = None,
    observer: Callable[[], str] | None = None,
    addressing: str = "UNVERIFIED",
    broker_whitelist_confirmed: bool = False,
    now: datetime | None = None,
) -> StaticIpReadiness:
    """Assess static-IP readiness without changing host or broker configuration."""
    stamp = now or datetime.now(timezone.utc)
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    try:
        config = EgressIpConfig.from_file(path)
    except Exception as exc:  # noqa: BLE001 - malformed config fails closed
        return StaticIpReadiness(
            classification=NOT_CONFIGURED,
            configured=False,
            verified=False,
            broker_whitelist_confirmed=False,
            dedicated_static_public_ip=False,
            primary_required=True,
            secondary_supported=True,
            observed_masked=None,
            addressing=addressing,
            detail=f"static_ip_config_invalid:{type(exc).__name__}",
        )

    if not config.configured:
        return StaticIpReadiness(
            classification=NOT_CONFIGURED,
            configured=False,
            verified=False,
            broker_whitelist_confirmed=False,
            dedicated_static_public_ip=False,
            primary_required=True,
            secondary_supported=True,
            observed_masked=None,
            addressing=addressing,
            detail="no dedicated static public IP is configured for Kite order APIs",
        )

    verifier = EgressIpVerifier(config, observer, clock=lambda: stamp)
    check = verifier.verify()
    verified = bool(check.verified)
    if check.status == UNCONFIGURED:
        classification = NOT_CONFIGURED
    elif verified and broker_whitelist_confirmed:
        classification = "VERIFIED"
    elif verified:
        classification = REQUIRES_EXTERNAL_VERIFICATION
    else:
        classification = REQUIRES_OWNER_DECISION
    return StaticIpReadiness(
        classification=classification,
        configured=True,
        verified=verified,
        broker_whitelist_confirmed=bool(broker_whitelist_confirmed),
        dedicated_static_public_ip=verified,
        primary_required=True,
        secondary_supported=True,
        observed_masked=check.observed_masked or mask_ip(None),
        addressing=addressing,
        detail=check.detail or check.status,
    )
