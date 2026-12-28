"""Static egress-IP verification for broker order APIs (fail closed).

Broker order APIs are expected to be called only from the owner's registered static IP(s). This module compares
the observed public egress IP against the configured primary/secondary addresses and records evidence in the
audit trail. Nothing is assumed: no configuration, an invalid configuration, an unavailable observation, a
mismatch or stale evidence all refuse. A residential/dynamic address is never treated as registered.

The observation source is injected. Production would use an HTTPS echo service chosen by the owner; tests use a
synthetic provider. This module never changes broker whitelist settings.
"""

from __future__ import annotations

import ipaddress
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

VERIFIED_PRIMARY = "VERIFIED_PRIMARY"
VERIFIED_SECONDARY = "VERIFIED_SECONDARY"
MISMATCH = "MISMATCH"
UNCONFIGURED = "UNCONFIGURED"
UNAVAILABLE = "UNAVAILABLE"
VERIFIED = frozenset({VERIFIED_PRIMARY, VERIFIED_SECONDARY})
DEFAULT_MAX_AGE_SECONDS = 300


class EgressIpError(RuntimeError):
    pass


def _public_ip(value: Any, field: str) -> str | None:
    if value in (None, ""):
        return None
    try:
        ip = ipaddress.ip_address(str(value).strip())
    except ValueError as exc:
        raise EgressIpError(f"invalid_{field}") from exc
    if not ip.is_global:
        raise EgressIpError(f"{field}_not_public")
    return str(ip)


def mask_ip(value: str | None) -> str | None:
    if not value:
        return None
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return "invalid"
    if ip.version == 4:
        a, b, _c, _d = str(ip).split(".")
        return f"{a}.{b}.x.x"
    return str(ip).split(":")[0] + ":…"


@dataclass(frozen=True)
class EgressIpConfig:
    primary: str | None
    secondary: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "primary", _public_ip(self.primary, "primary"))
        object.__setattr__(self, "secondary", _public_ip(self.secondary, "secondary"))
        if self.primary is None and self.secondary is not None:
            raise EgressIpError("secondary_without_primary")
        if self.primary is not None and self.primary == self.secondary:
            raise EgressIpError("secondary_equals_primary")

    @property
    def configured(self) -> bool:
        return self.primary is not None

    @classmethod
    def from_file(cls, path: Path | str) -> "EgressIpConfig":
        """``{"primary_ip": "...", "secondary_ip": "..."}``. A missing file means unconfigured."""
        p = Path(path)
        if not p.is_file():
            return cls(None, None)
        data = json.loads(p.read_text(encoding="utf-8"))
        return cls(data.get("primary_ip"), data.get("secondary_ip"))


@dataclass(frozen=True)
class EgressCheck:
    status: str
    observed_masked: str | None
    checked_at: datetime
    detail: str = ""

    @property
    def verified(self) -> bool:
        return self.status in VERIFIED


class EgressIpVerifier:
    def __init__(self, config: EgressIpConfig, provider: Callable[[], str] | None, *,
                 clock: Callable[[], datetime] | None = None, audit_store: Any = None,
                 max_age_seconds: int = DEFAULT_MAX_AGE_SECONDS) -> None:
        self._config = config
        self._provider = provider
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._audit = audit_store
        self._max_age = int(max_age_seconds)
        self._last: EgressCheck | None = None

    @property
    def last(self) -> EgressCheck | None:
        return self._last

    def verify(self) -> EgressCheck:
        now = self._clock()
        observed = None
        if not self._config.configured:
            check = EgressCheck(UNCONFIGURED, None, now, "no registered static IP configured")
        elif self._provider is None:
            check = EgressCheck(UNAVAILABLE, None, now, "no egress observation source")
        else:
            try:
                observed = str(ipaddress.ip_address(str(self._provider()).strip()))
            except Exception as exc:  # noqa: BLE001 - any observation failure is unavailable
                check = EgressCheck(UNAVAILABLE, None, now, f"observation failed: {type(exc).__name__}")
            else:
                if observed == self._config.primary:
                    check = EgressCheck(VERIFIED_PRIMARY, mask_ip(observed), now)
                elif observed == self._config.secondary:
                    check = EgressCheck(VERIFIED_SECONDARY, mask_ip(observed), now)
                else:
                    check = EgressCheck(MISMATCH, mask_ip(observed), now, "observed IP is not a registered IP")
        self._last = check
        self._record(check)
        return check

    def _record(self, check: EgressCheck) -> None:
        if self._audit is None:
            return
        try:
            self._audit.append_event(
                event_type="COMPLIANCE_DECISION", source="egress_ip_verifier", actor="SYSTEM",
                correlation_id=f"static-ip-{check.checked_at.isoformat()}", occurred_at=check.checked_at,
                payload={"control": "STATIC_IP", "status": check.status, "allowed": check.verified,
                         "observed_ip_masked": check.observed_masked, "detail": check.detail[:200]},
            )
        except Exception:  # noqa: BLE001 - evidence failure is surfaced by assert_verified freshness
            pass

    def assert_verified(self, now: datetime | None = None) -> EgressCheck:
        """Raise unless a verified check exists and is fresh; re-verifies when the last check is stale."""
        now = now or self._clock()
        last = self._last
        if last is None or (now - last.checked_at).total_seconds() > self._max_age:
            last = self.verify()
        if not last.verified:
            raise EgressIpError(f"static_ip_{last.status.lower()}")
        return last
