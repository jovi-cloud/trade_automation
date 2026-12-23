"""Normalised broker read models (R1.3).

Kite-specific payload shapes stay in ``src.integrations.kite``. These models are
the only view the reconciliation engine consumes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Mapping, Sequence

# Normalised broker order statuses (not Zerodha strings).
BROKER_ORDER_OPEN = "OPEN"
BROKER_ORDER_COMPLETE = "COMPLETE"
BROKER_ORDER_REJECTED = "REJECTED"
BROKER_ORDER_CANCELLED = "CANCELLED"
BROKER_ORDER_TRIGGER_PENDING = "TRIGGER_PENDING"
BROKER_ORDER_UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class BrokerOrderView:
    broker_order_id: str
    client_order_id: str | None
    exchange: str
    tradingsymbol: str
    status: str
    quantity: int
    filled_quantity: int
    pending_quantity: int
    average_price: Decimal | None
    order_type: str | None = None
    transaction_type: str | None = None
    product: str | None = None
    raw: Mapping[str, Any] = field(default_factory=dict)

    @property
    def contract_id(self) -> str:
        return f"{self.exchange}:{self.tradingsymbol}"


@dataclass(frozen=True)
class BrokerTradeView:
    trade_id: str
    broker_order_id: str
    exchange: str
    tradingsymbol: str
    quantity: int
    average_price: Decimal
    client_order_id: str | None = None
    raw: Mapping[str, Any] = field(default_factory=dict)

    @property
    def contract_id(self) -> str:
        return f"{self.exchange}:{self.tradingsymbol}"


@dataclass(frozen=True)
class BrokerPositionView:
    exchange: str
    tradingsymbol: str
    quantity: int
    average_price: Decimal | None = None
    product: str | None = None
    raw: Mapping[str, Any] = field(default_factory=dict)

    @property
    def contract_id(self) -> str:
        return f"{self.exchange}:{self.tradingsymbol}"


@dataclass(frozen=True)
class BrokerReadSnapshot:
    """One read of broker state.

    ``complete=False`` means the response cannot be trusted as exhaustive
    (transport error, truncated payload, or explicit incompleteness). An empty
    but complete snapshot is allowed; an empty incomplete snapshot is not proof
    of flat books.
    """

    orders: tuple[BrokerOrderView, ...]
    trades: tuple[BrokerTradeView, ...]
    positions: tuple[BrokerPositionView, ...]
    complete: bool
    detail: str = ""
    order_histories: Mapping[str, tuple[BrokerOrderView, ...]] = field(default_factory=dict)

    @classmethod
    def incomplete(cls, detail: str) -> BrokerReadSnapshot:
        return cls(orders=(), trades=(), positions=(), complete=False, detail=detail)
