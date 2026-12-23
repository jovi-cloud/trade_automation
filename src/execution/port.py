"""Execution port interface (R1.1).

Adapters submit an immutable OrderAuthorisation and return broker-like facts.
Fills are never inferred from acknowledgements alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Mapping, Protocol

from src.execution.authorisation import OrderAuthorisation
from src.execution.ledger import (
    STATE_ACKED,
    STATE_CANCELLED,
    STATE_FILLED,
    STATE_PARTIAL,
    STATE_REJECTED,
    STATE_UNCERTAIN,
)


@dataclass(frozen=True)
class BrokerSubmitResult:
    """Broker-like outcome. ACK with filled_qty=0 is valid; fill requires qty+price."""

    state: str
    broker_order_id: str | None = None
    filled_qty: int = 0
    average_fill_price: Decimal | None = None
    detail: str = ""
    raw: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        allowed = {
            STATE_ACKED,
            STATE_REJECTED,
            STATE_PARTIAL,
            STATE_FILLED,
            STATE_UNCERTAIN,
            STATE_CANCELLED,
        }
        if self.state not in allowed:
            raise ValueError(f"invalid_broker_result_state:{self.state}")
        if self.state == STATE_ACKED and self.filled_qty != 0:
            raise ValueError("ack_must_not_imply_fill")
        if self.state in {STATE_PARTIAL, STATE_FILLED}:
            if self.filled_qty <= 0:
                raise ValueError("fill_requires_positive_filled_qty")
            if self.average_fill_price is None:
                raise ValueError("fill_requires_average_price")


class ExecutionPort(Protocol):
    """Submit / reconcile against a broker or paper pathway."""

    @property
    def name(self) -> str:
        ...

    def submit(self, auth: OrderAuthorisation) -> BrokerSubmitResult:
        ...

    def reconcile(self, client_order_id: str) -> BrokerSubmitResult | None:
        """Optional broker readback for an existing client order id."""
        ...
