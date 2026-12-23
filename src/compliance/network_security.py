"""P5: Static-IP readiness and outbound public IP verification service.

Never invents IP addresses, never attempts IP rotation or broker bypass, and
fails closed when static IPs are unconfigured, lookup fails, or observed IP mismatches.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
from typing import Callable

from src.compliance.audit_trail import AuditTrailStore


class StaticIpError(RuntimeError):
    """Raised on invalid static-IP configuration."""


def _validate_ip(raw: str | None, label: str) -> str | None:
    if raw is None or not str(raw).strip():
        return None
    text = str(raw).strip()
    try:
        return str(ipaddress.ip_address(text))
    except ValueError as exc:
        raise StaticIpError(f"invalid_{label}:{text}") from exc


@dataclass(frozen=True)
class StaticIpConfig:
    primary_ip: str | None = None
    secondary_ip: str | None = None

    def __post_init__(self) -> None:
        p = _validate_ip(self.primary_ip, "primary_ip")
        s = _validate_ip(self.secondary_ip, "secondary_ip")
        object.__setattr__(self, "primary_ip", p)
        object.__setattr__(self, "secondary_ip", s)

    def config_fingerprint(self) -> str:
        payload = json.dumps(
            {"primary_ip": self.primary_ip, "secondary_ip": self.secondary_ip},
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class StaticIpCheckResult:
    ready: bool
    status: str
    observed_ip: str | None
    matched_slot: str | None
    reason: str
    checked_at: str
    config_fingerprint: str = ""
    local_configured: bool = False
    broker_whitelist_confirmed: bool = False
    recovery_instruction: str = ""


class StaticIpVerificationService:
    """Fail-closed verifier comparing observed egress IP against configured static IPs."""

    def __init__(
        self,
        config: StaticIpConfig,
        *,
        ip_lookup_fn: Callable[[], str] | None = None,
        audit_store: AuditTrailStore | None = None,
        broker_whitelist_confirmed: bool = False,
    ) -> None:
        self._config = config
        self._ip_lookup = ip_lookup_fn
        self._audit = audit_store
        self._broker_whitelist_confirmed = bool(broker_whitelist_confirmed)

    def verify(self, *, correlation_id: str = "static-ip-check") -> StaticIpCheckResult:
        now_iso = datetime.now(timezone.utc).isoformat()
        fp = self._config.config_fingerprint()
        local_cfg = bool(self._config.primary_ip or self._config.secondary_ip)
        if not local_cfg:
            res = StaticIpCheckResult(
                ready=False,
                status="UNCONFIGURED",
                observed_ip=None,
                matched_slot=None,
                reason="static_ip_not_configured",
                checked_at=now_iso,
                config_fingerprint=fp,
                local_configured=False,
                broker_whitelist_confirmed=self._broker_whitelist_confirmed,
                recovery_instruction="Configure primary_ip (and optional secondary_ip) in StaticIpConfig.",
            )
            self._record(res, correlation_id)
            return res

        if self._ip_lookup is None:
            res = StaticIpCheckResult(
                ready=False,
                status="LOOKUP_UNAVAILABLE",
                observed_ip=None,
                matched_slot=None,
                reason="outbound_ip_lookup_not_configured",
                checked_at=now_iso,
                config_fingerprint=fp,
                local_configured=True,
                broker_whitelist_confirmed=self._broker_whitelist_confirmed,
                recovery_instruction="Provide an outbound IP lookup callable to verify egress IP.",
            )
            self._record(res, correlation_id)
            return res

        try:
            raw_obs = self._ip_lookup()
            observed = _validate_ip(raw_obs, "observed_ip")
        except Exception as exc:  # noqa: BLE001
            res = StaticIpCheckResult(
                ready=False,
                status="LOOKUP_FAILED",
                observed_ip=None,
                matched_slot=None,
                reason=f"outbound_ip_lookup_failed:{type(exc).__name__}",
                checked_at=now_iso,
                config_fingerprint=fp,
                local_configured=True,
                broker_whitelist_confirmed=self._broker_whitelist_confirmed,
                recovery_instruction="Check network connectivity and outbound IP lookup service.",
            )
            self._record(res, correlation_id)
            return res

        if observed is None:
            res = StaticIpCheckResult(
                ready=False,
                status="LOOKUP_FAILED",
                observed_ip=None,
                matched_slot=None,
                reason="outbound_ip_empty",
                checked_at=now_iso,
                config_fingerprint=fp,
                local_configured=True,
                broker_whitelist_confirmed=self._broker_whitelist_confirmed,
                recovery_instruction="Outbound IP lookup returned empty; verify egress resolver.",
            )
            self._record(res, correlation_id)
            return res

        if observed == self._config.primary_ip:
            res = StaticIpCheckResult(
                ready=True,
                status="MATCHED_PRIMARY",
                observed_ip=observed,
                matched_slot="PRIMARY",
                reason="OK",
                checked_at=now_iso,
                config_fingerprint=fp,
                local_configured=True,
                broker_whitelist_confirmed=self._broker_whitelist_confirmed,
                recovery_instruction="",
            )
        elif observed == self._config.secondary_ip:
            res = StaticIpCheckResult(
                ready=True,
                status="MATCHED_SECONDARY",
                observed_ip=observed,
                matched_slot="SECONDARY",
                reason="OK",
                checked_at=now_iso,
                config_fingerprint=fp,
                local_configured=True,
                broker_whitelist_confirmed=self._broker_whitelist_confirmed,
                recovery_instruction="",
            )
        else:
            res = StaticIpCheckResult(
                ready=False,
                status="MISMATCH",
                observed_ip=observed,
                matched_slot=None,
                reason=f"static_ip_mismatch:observed={observed}",
                checked_at=now_iso,
                config_fingerprint=fp,
                local_configured=True,
                broker_whitelist_confirmed=self._broker_whitelist_confirmed,
                recovery_instruction=f"Observed IP {observed} does not match configured static IP(s). Verify VPN/ISP egress.",
            )
        self._record(res, correlation_id)
        return res

    def _record(self, res: StaticIpCheckResult, correlation_id: str) -> None:
        if self._audit is not None:
            self._audit.append_event(
                event_type="COMPLIANCE_DECISION",
                source="static_ip_verification_service",
                actor="SYSTEM",
                correlation_id=correlation_id,
                payload={
                    "control": "STATIC_IP_VERIFICATION",
                    "ready": res.ready,
                    "status": res.status,
                    "observed_ip": res.observed_ip,
                    "matched_slot": res.matched_slot,
                    "reason": res.reason,
                },
            )
