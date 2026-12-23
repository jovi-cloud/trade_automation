"""P4: Typed, validated Exchange Algo ID and order identification model.

Strictly separates:
1. exchange_algo_id (exchange-issued registered Algo ID -> Kite `algo_id`)
2. generic_algo_id (exchange-defined generic ID for <=10 OPS -> Kite `algo_id`)
3. broker_order_tag (application tracking tag -> Kite `tag`, max 8 alphanumeric)
4. strategy_version_id (internal StrategyGovernanceRegistry version ID)
5. decision_id & correlation_id (internal traceability IDs)

Never fabricates an exchange/generic Algo ID and never substitutes `tag` for `algo_id`.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

ALGO_MODE_REGISTERED = "REGISTERED_ALGO"
ALGO_MODE_GENERIC = "REGISTRATION_FREE_GENERIC"
ALGO_MODE_REGISTRATION_FREE_OMIT = "REGISTRATION_FREE_NO_ALGO_ID"
ALGO_MODE_UNVERIFIED = "UNVERIFIED_PENDING_CONFIRMATION"

_ALLOWED_MODES = frozenset(
    {ALGO_MODE_REGISTERED, ALGO_MODE_GENERIC, ALGO_MODE_REGISTRATION_FREE_OMIT, ALGO_MODE_UNVERIFIED}
)
_TAG_RE = re.compile(r"^[A-Za-z0-9]{1,8}$")
_ALGO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,64}$")


class AlgoIdentificationError(ValueError):
    """Raised when order identification is missing, malformed, or unverified."""


@dataclass(frozen=True)
class OrderIdentification:
    """Validated, non-interchangeable order identification metadata."""

    registration_mode: str = ALGO_MODE_UNVERIFIED
    exchange_algo_id: str | None = None
    generic_algo_id: str | None = None
    broker_order_tag: str | None = None
    strategy_version_id: str = ""
    decision_id: str = ""
    correlation_id: str = ""
    identifier_source: str = "UNVERIFIED"

    def __post_init__(self) -> None:
        if self.registration_mode not in _ALLOWED_MODES:
            raise AlgoIdentificationError(f"invalid_registration_mode:{self.registration_mode}")
        if not self.strategy_version_id.strip():
            raise AlgoIdentificationError("strategy_version_id_required")
        if not self.decision_id.strip():
            raise AlgoIdentificationError("decision_id_required")
        if not self.correlation_id.strip():
            raise AlgoIdentificationError("correlation_id_required")

        if self.broker_order_tag is not None:
            if not _TAG_RE.match(self.broker_order_tag):
                raise AlgoIdentificationError(
                    "invalid_broker_order_tag:must_be_1_to_8_alphanumeric"
                )

        if self.registration_mode == ALGO_MODE_REGISTERED:
            if not self.exchange_algo_id or not _ALGO_ID_RE.match(self.exchange_algo_id):
                raise AlgoIdentificationError("exchange_algo_id_missing_or_malformed")
            if self.broker_order_tag and self.exchange_algo_id == self.broker_order_tag:
                raise AlgoIdentificationError("broker_tag_cannot_substitute_for_exchange_algo_id")

        elif self.registration_mode == ALGO_MODE_GENERIC:
            if not self.generic_algo_id or not _ALGO_ID_RE.match(self.generic_algo_id):
                raise AlgoIdentificationError("generic_algo_id_missing_or_malformed")
            if self.broker_order_tag and self.generic_algo_id == self.broker_order_tag:
                raise AlgoIdentificationError("broker_tag_cannot_substitute_for_generic_algo_id")

    @property
    def effective_algo_id(self) -> str | None:
        """Return verified Kite `algo_id`, None if omitted under <=10 OPS FAQ, or fail closed."""
        if self.registration_mode == ALGO_MODE_REGISTERED and self.exchange_algo_id:
            return self.exchange_algo_id
        if self.registration_mode == ALGO_MODE_GENERIC and self.generic_algo_id:
            return self.generic_algo_id
        if self.registration_mode == ALGO_MODE_REGISTRATION_FREE_OMIT:
            return None
        raise AlgoIdentificationError(
            "algo_id_unverified_pending_broker_confirmation"
        )

    def to_broker_payload_fields(self) -> dict[str, Any]:
        """Return distinct Kite Connect `algo_id` (omitted if None) and `tag` parameters."""
        eff = self.effective_algo_id
        payload: dict[str, Any] = {"tag": self.broker_order_tag}
        if eff is not None:
            payload["algo_id"] = eff
        return payload

    def to_audit_dict(self) -> dict[str, Any]:
        return {
            "registration_mode": self.registration_mode,
            "exchange_algo_id": self.exchange_algo_id,
            "generic_algo_id": self.generic_algo_id,
            "broker_order_tag": self.broker_order_tag,
            "strategy_version_id": self.strategy_version_id,
            "decision_id": self.decision_id,
            "correlation_id": self.correlation_id,
            "identifier_source": self.identifier_source,
        }
