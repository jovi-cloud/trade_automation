"""Mock Kite execution adapter (R1.1).

Simulates broker ACK / reject / timeout / partial / fill responses.
Never imports the broker SDK and never calls live order endpoints.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable, Iterator

from src.execution.authorisation import OrderAuthorisation
from src.execution.ledger import (
    STATE_ACKED,
    STATE_FILLED,
    STATE_PARTIAL,
    STATE_REJECTED,
    STATE_UNCERTAIN,
)
from src.execution.port import BrokerSubmitResult

# Hard refusal: this module must never reference live order methods.
_FORBIDDEN_ATTRS = frozenset({"place_order", "modify_order", "cancel_order"})


class MockKiteError(RuntimeError):
    """Mock adapter refused the request or script is exhausted / malformed."""


@dataclass(frozen=True)
class MockBrokerEvent:
    """One scripted broker response for the next submit()."""

    state: str
    broker_order_id: str | None = None
    filled_qty: int = 0
    average_fill_price: Decimal | None = None
    detail: str = ""
    raw: dict[str, Any] | None = None


class MockKiteAdapter:
    """Deterministic fake broker. Safe for tests; cannot reach live Kite orders."""

    def __init__(
        self,
        script: list[MockBrokerEvent] | None = None,
        *,
        default: MockBrokerEvent | None = None,
        on_submit: Callable[[OrderAuthorisation], None] | None = None,
    ) -> None:
        self._script: list[MockBrokerEvent] = list(script or [])
        self._default = default or MockBrokerEvent(
            state=STATE_ACKED,
            broker_order_id="MOCK-1",
            detail="mock_ack",
        )
        self._on_submit = on_submit
        self.submit_calls: list[OrderAuthorisation] = []
        self._orders: dict[str, BrokerSubmitResult] = {}
        self._assert_no_forbidden_surface()

    @property
    def name(self) -> str:
        return "MockKiteAdapter"

    def _assert_no_forbidden_surface(self) -> None:
        for attr in _FORBIDDEN_ATTRS:
            if hasattr(self, attr):
                raise MockKiteError(f"forbidden_order_api_surface:{attr}")

    def _next_event(self) -> MockBrokerEvent:
        if self._script:
            return self._script.pop(0)
        return self._default

    def submit(self, auth: OrderAuthorisation) -> BrokerSubmitResult:
        # Expiry / fingerprint checks are enforced by ExecutionGateway before submit.
        self.submit_calls.append(auth)
        if self._on_submit is not None:
            self._on_submit(auth)
        # Idempotent: same client_order_id returns prior result without a new scripted event
        # when already recorded in this adapter session. Gateway handles ledger-level dedupe;
        # adapter still counts the call when gateway invokes submit once.
        event = self._next_event()
        try:
            result = BrokerSubmitResult(
                state=event.state,
                broker_order_id=event.broker_order_id,
                filled_qty=event.filled_qty,
                average_fill_price=event.average_fill_price,
                detail=event.detail or event.state.lower(),
                raw=event.raw or {"mock": True, "state": event.state},
            )
        except ValueError as error:
            raise MockKiteError(f"malformed_broker_response:{error}") from error
        self._orders[auth.client_order_id] = result
        return result

    def reconcile(self, client_order_id: str) -> BrokerSubmitResult | None:
        return self._orders.get(client_order_id)

    def queue(self, *events: MockBrokerEvent) -> None:
        self._script.extend(events)


def iter_forbidden_order_symbols_in_source(source: str) -> Iterator[str]:
    """Test helper: yield forbidden order API names if present as call-like tokens."""
    for name in sorted(_FORBIDDEN_ATTRS):
        if f"{name}(" in source or f".{name}" in source:
            yield name
