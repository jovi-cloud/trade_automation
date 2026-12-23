"""Read-only broker port (R1.3).

No order placement, modification, or cancellation belongs on this interface.
"""

from __future__ import annotations

from typing import Protocol

from src.execution.broker_models import (
    BrokerOrderView,
    BrokerPositionView,
    BrokerReadSnapshot,
    BrokerTradeView,
)


class BrokerReadError(RuntimeError):
    """Broker read failed or returned an unusable payload."""


class BrokerReadPort(Protocol):
    """Fetch orders / trades / positions without mutating broker state."""

    @property
    def name(self) -> str:
        ...

    def fetch_snapshot(self) -> BrokerReadSnapshot:
        """Return a snapshot. Incomplete/error snapshots must set complete=False."""
        ...

    def fetch_order_history(self, broker_order_id: str) -> tuple[BrokerOrderView, ...]:
        ...

    def fetch_orders(self) -> tuple[BrokerOrderView, ...]:
        ...

    def fetch_trades(self) -> tuple[BrokerTradeView, ...]:
        ...

    def fetch_positions(self) -> tuple[BrokerPositionView, ...]:
        ...
