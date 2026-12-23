"""Mock read-only broker for reconciliation tests (R1.3).

Never contacts Kite. Never places orders.
"""

from __future__ import annotations

from typing import Callable

from src.execution.broker_models import (
    BrokerOrderView,
    BrokerPositionView,
    BrokerReadSnapshot,
    BrokerTradeView,
)
from src.execution.broker_read import BrokerReadError


class MockBrokerReadClient:
    """Scriptable broker read surface for offline reconciliation tests."""

    def __init__(
        self,
        *,
        snapshot: BrokerReadSnapshot | None = None,
        order_histories: dict[str, tuple[BrokerOrderView, ...]] | None = None,
        error: Exception | None = None,
        snapshot_factory: Callable[[], BrokerReadSnapshot] | None = None,
    ) -> None:
        self._snapshot = snapshot
        self._factory = snapshot_factory
        self._order_histories = dict(order_histories or {})
        self._error = error
        self.fetch_calls = 0

    @property
    def name(self) -> str:
        return "MockBrokerReadClient"

    def set_snapshot(self, snapshot: BrokerReadSnapshot) -> None:
        self._snapshot = snapshot
        self._error = None

    def set_error(self, error: Exception) -> None:
        self._error = error

    def _load(self) -> BrokerReadSnapshot:
        self.fetch_calls += 1
        if self._error is not None:
            raise BrokerReadError(f"mock_broker_read_failed:{type(self._error).__name__}") from self._error
        if self._factory is not None:
            return self._factory()
        if self._snapshot is None:
            return BrokerReadSnapshot.incomplete("mock_snapshot_not_configured")
        return self._snapshot

    def fetch_snapshot(self) -> BrokerReadSnapshot:
        return self._load()

    def fetch_orders(self) -> tuple[BrokerOrderView, ...]:
        snap = self._load()
        if not snap.complete:
            raise BrokerReadError(f"incomplete_orders:{snap.detail}")
        return snap.orders

    def fetch_trades(self) -> tuple[BrokerTradeView, ...]:
        snap = self._load()
        if not snap.complete:
            raise BrokerReadError(f"incomplete_trades:{snap.detail}")
        return snap.trades

    def fetch_positions(self) -> tuple[BrokerPositionView, ...]:
        snap = self._load()
        if not snap.complete:
            raise BrokerReadError(f"incomplete_positions:{snap.detail}")
        return snap.positions

    def fetch_order_history(self, broker_order_id: str) -> tuple[BrokerOrderView, ...]:
        if self._error is not None:
            raise BrokerReadError(f"mock_broker_read_failed:{type(self._error).__name__}") from self._error
        if broker_order_id in self._order_histories:
            return self._order_histories[broker_order_id]
        snap = self._snapshot
        if snap is not None and broker_order_id in snap.order_histories:
            return snap.order_histories[broker_order_id]
        # Fall back to current order row if present.
        if snap is not None:
            matches = tuple(o for o in snap.orders if o.broker_order_id == broker_order_id)
            return matches
        return ()
