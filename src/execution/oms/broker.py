"""Broker port used by the OMS and its data transfer objects.

Method names deliberately differ from vendor SDK order methods; the only implementation in this
repository is :mod:`src.execution.oms.mock_broker`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Mapping, Protocol, Sequence, runtime_checkable

# Broker-reported order statuses (Kite vocabulary, upper case).
BROKER_OPEN = "OPEN"
BROKER_TRIGGER_PENDING = "TRIGGER PENDING"
BROKER_COMPLETE = "COMPLETE"
BROKER_REJECTED = "REJECTED"
BROKER_CANCELLED = "CANCELLED"
BROKER_TRANSIENT = frozenset(
    {
        "PUT ORDER REQ RECEIVED",
        "VALIDATION PENDING",
        "OPEN PENDING",
        "MODIFY VALIDATION PENDING",
        "MODIFY PENDING",
        "CANCEL PENDING",
        "TRIGGER PENDING",
        "AMO REQ RECEIVED",
    }
)


class BrokerError(RuntimeError):
    """Base class for broker interaction failures."""


class BrokerRejectedError(BrokerError):
    """The broker definitively refused the request; nothing was placed or changed."""


class BrokerRateLimitedError(BrokerRejectedError):
    """HTTP 429 equivalent: definitively not accepted."""


class BrokerTimeoutError(BrokerError):
    """No response within the deadline; outcome unknown."""


class BrokerTransportError(BrokerError):
    """Connection failed mid-request; outcome unknown."""


@dataclass(frozen=True)
class BrokerOrderPayload:
    tag: str
    exchange: str
    tradingsymbol: str
    transaction_type: str
    quantity: int
    order_type: str
    product: str
    validity: str
    price: Decimal | None = None
    trigger_price: Decimal | None = None
    market_protection: Decimal | None = None


@dataclass(frozen=True)
class BrokerAck:
    broker_order_id: str
    received_at: datetime


@dataclass(frozen=True)
class BrokerOrderStatus:
    broker_order_id: str
    tag: str
    status: str
    quantity: int
    filled_quantity: int
    average_price: Decimal | None
    price: Decimal | None
    trigger_price: Decimal | None
    status_message: str
    exchange_timestamp: datetime | None
    expired: bool = False
    raw: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BrokerTrade:
    trade_id: str
    broker_order_id: str
    tradingsymbol: str
    exchange: str
    transaction_type: str
    quantity: int
    price: Decimal
    fill_timestamp: datetime


@runtime_checkable
class BrokerOrderPort(Protocol):
    def submit(self, payload: BrokerOrderPayload) -> BrokerAck: ...

    def request_modification(
        self,
        broker_order_id: str,
        *,
        quantity: int | None = None,
        price: Decimal | None = None,
        trigger_price: Decimal | None = None,
        order_type: str | None = None,
    ) -> BrokerAck: ...

    def request_cancellation(self, broker_order_id: str) -> BrokerAck: ...

    def fetch_order_history(self, broker_order_id: str) -> Sequence[BrokerOrderStatus]: ...

    def fetch_orders(self) -> Sequence[BrokerOrderStatus]: ...

    def fetch_order_trades(self, broker_order_id: str) -> Sequence[BrokerTrade]: ...
