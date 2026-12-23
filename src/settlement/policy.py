"""Governed settlement policy. Separate from desk_config.json; never touches risk settings."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from src.compliance.governance import compute_config_fingerprint

POLICY_SCHEMA_VERSION = 1

STATUS_DEFAULT = "DEFAULT"
STATUS_APPROVED = "APPROVED"
STATUS_UNAPPROVED = "UNAPPROVED"
STATUS_INVALID = "INVALID"

_BOUNDS = {
    "min_age_seconds": (60, 3600),
    "required_matching_observations": (2, 5),
    "min_observation_gap_seconds": (10, 900),
    "unstable_after_disagreements": (1, 20),
}


class SettlementPolicyError(ValueError):
    pass


@dataclass(frozen=True)
class SettlementPolicy:
    """Initial rule under validation (F0/F1-F): not a guarantee of permanent correctness."""

    min_age_seconds: int = 120
    required_matching_observations: int = 2
    min_observation_gap_seconds: int = 60
    unstable_after_disagreements: int = 3

    def __post_init__(self) -> None:
        for name, (lo, hi) in _BOUNDS.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
                raise SettlementPolicyError(f"{name} must be an integer in [{lo}, {hi}]")

    @property
    def fingerprint(self) -> str:
        return compute_config_fingerprint({"schema_version": POLICY_SCHEMA_VERSION, **asdict(self)})


DEFAULT_POLICY = SettlementPolicy()


@dataclass(frozen=True)
class PolicyLoadResult:
    policy: SettlementPolicy
    status: str
    fingerprint: str
    detail: str = ""
    proposed: dict = field(default_factory=dict)


def _default(status: str, detail: str, proposed: dict | None = None) -> PolicyLoadResult:
    return PolicyLoadResult(DEFAULT_POLICY, status, DEFAULT_POLICY.fingerprint, detail, dict(proposed or {}))


def load_settlement_policy(path: Path | None) -> PolicyLoadResult:
    """Load an owner-approved policy file; anything else falls back to the defaults with a status."""
    if path is None or not Path(path).exists():
        return _default(STATUS_DEFAULT, "no policy file; defaults in effect")
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return _default(STATUS_INVALID, f"unreadable policy file ({type(exc).__name__})")
    if not isinstance(payload, dict) or payload.get("schema_version") != POLICY_SCHEMA_VERSION:
        return _default(STATUS_INVALID, "unsupported schema_version")
    raw = payload.get("policy")
    if not isinstance(raw, dict) or set(raw) - set(_BOUNDS):
        return _default(STATUS_INVALID, "policy must contain only known fields")
    try:
        candidate = SettlementPolicy(**raw)
    except (TypeError, SettlementPolicyError) as exc:
        return _default(STATUS_INVALID, str(exc), raw)
    approval = payload.get("approval")
    approved = (
        isinstance(approval, dict)
        and approval.get("owner_approved") is True
        and isinstance(approval.get("approved_by"), str) and approval["approved_by"].strip()
        and isinstance(approval.get("approved_at"), str) and approval["approved_at"].strip()
    )
    if not approved:
        return _default(STATUS_UNAPPROVED, "policy not owner-approved; defaults in effect", raw)
    return PolicyLoadResult(candidate, STATUS_APPROVED, candidate.fingerprint, "owner-approved policy", raw)
