"""Deterministic in-memory broker for OMS testing.

Behaviour is fully scripted by the test: no network, no SDK, no randomness. Fault injection
covers definitive rejection, rate limiting, timeouts before and after acceptance, transport
failures after acceptance and hung calls released by an event.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Callable

from src.execution.oms.broker import (
    BROKER_CANCELLED,
    BROKER_COMPLETE,
    BROKER_OPEN,
    BROKER_REJECTED,
    BROKER_TRIGGER_PENDING,
    BrokerAck,
    BrokerOrderPayload,
    BrokerOrderStatus,
    BrokerRateLimitedError,
    BrokerRejectedError,
    BrokerTimeoutError,
    BrokerTrade,
    BrokerTransportError,
)

ACCEPT = "ACCEPT"
REJECT = "REJECT"
RATE_LIMIT = "RATE_LIMIT"
TIMEOUT_BEFORE_ACCEPT = "TIMEOUT_BEFORE_ACCEPT"
TIMEOUT_AFTER_ACCEPT = "TIMEOUT_AFTER_ACCEPT"
TRANSPORT_AFTER_ACCEPT = "TRANSPORT_AFTER_ACCEPT"
HANG_THEN_ACCEPT = "HANG_THEN_ACCEPT"
ACCEPT_PENDING = "ACCEPT_PENDING"

MAX_MODIFICATIONS = 25
_TAG_RE = re.compile(r"^[A-Za-z0-9]{1,20}$")
_TERMINAL = frozenset({BROKER_COMPLETE, BROKER_REJECTED, BROKER_CANCELLED})


@dataclass(frozen=True)
class Behaviour:
    kind: str = ACCEPT
    reason: str = ""


@dataclass
class _MockOrder:
    broker_order_id: str
    payload: BrokerOrderPayload
    status: str
    quantity: int
    price: Decimal | None
    trigger_price: Decimal | None
    order_type: str
    filled: int = 0
    fill_value: Decimal = Decimal("0")
    status_message: str = ""
    expired: bool = False
    modifications: int = 0
    history: list[BrokerOrderStatus] = field(default_factory=list)
    trades: list[BrokerTrade] = field(default_factory=list)


class DeterministicMockBroker:
    """Implements :class:`~src.execution.oms.broker.BrokerOrderPort`."""

    def __init__(self, *, clock: Callable[[], datetime] | None = None, id_prefix: str = "MOCK") -> None:
        self._clock = clock or (lambda: datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc))
        self._prefix = id_prefix
        self._lock = threading.RLock()
        self._orders: dict[str, _MockOrder] = {}
        self._seq = 0
        self._trade_seq = 0
        self._submit_script: list[Behaviour] = []
        self._modify_script: list[Behaviour] = []
        self._cancel_script: list[Behaviour] = []
        self.release = threading.Event()
        self.calls: list[tuple[str, Any]] = []
        self.cancel_completes_immediately = True

    # ------------------------------------------------------------- scripting

    def script_submit(self, *behaviours: Behaviour | str) -> None:
        with self._lock:
            self._submit_script.extend(self._norm(b) for b in behaviours)

    def script_modify(self, *behaviours: Behaviour | str) -> None:
        with self._lock:
            self._modify_script.extend(self._norm(b) for b in behaviours)

    def script_cancel(self, *behaviours: Behaviour | str) -> None:
        with self._lock:
            self._cancel_script.extend(self._norm(b) for b in behaviours)

    @staticmethod
    def _norm(b: Behaviour | str) -> Behaviour:
        return b if isinstance(b, Behaviour) else Behaviour(kind=b)

    @staticmethod
    def _next(script: list[Behaviour]) -> Behaviour:
        return script.pop(0) if script else Behaviour()

    def _now(self) -> datetime:
        return self._clock()

    def _snapshot(self, o: _MockOrder) -> BrokerOrderStatus:
        avg = (o.fill_value / o.filled).quantize(Decimal("0.0001")) if o.filled else None
        return BrokerOrderStatus(
            broker_order_id=o.broker_order_id,
            tag=o.payload.tag,
            status=o.status,
            quantity=o.quantity,
            filled_quantity=o.filled,
            average_price=avg,
            price=o.price,
            trigger_price=o.trigger_price,
            status_message=o.status_message,
            exchange_timestamp=self._now(),
            expired=o.expired,
        )

    def _record(self, o: _MockOrder) -> None:
        o.history.append(self._snapshot(o))

    # ------------------------------------------------------------ port: write

    def submit(self, payload: BrokerOrderPayload) -> BrokerAck:
        with self._lock:
            self.calls.append(("submit", payload.tag))
            behaviour = self._next(self._submit_script)
        if behaviour.kind == HANG_THEN_ACCEPT:
            self.release.wait(timeout=30.0)
        if behaviour.kind == REJECT:
            raise BrokerRejectedError(behaviour.reason or "mock_rejected")
        if behaviour.kind == RATE_LIMIT:
            raise BrokerRateLimitedError("Too many requests")
        if behaviour.kind == TIMEOUT_BEFORE_ACCEPT:
            raise BrokerTimeoutError("mock_timeout_before_accept")
        self._validate_payload(payload)
        with self._lock:
            self._seq += 1
            oid = f"{self._prefix}{self._seq:012d}"
            pending = payload.order_type in ("SL", "SL-M")
            order = _MockOrder(
                broker_order_id=oid,
                payload=payload,
                status=BROKER_TRIGGER_PENDING if pending else (
                    "OPEN PENDING" if behaviour.kind == ACCEPT_PENDING else BROKER_OPEN
                ),
                quantity=int(payload.quantity),
                price=payload.price,
                trigger_price=payload.trigger_price,
                order_type=payload.order_type,
            )
            self._orders[oid] = order
            self._record(order)
        if behaviour.kind == TIMEOUT_AFTER_ACCEPT:
            raise BrokerTimeoutError("mock_timeout_after_accept")
        if behaviour.kind == TRANSPORT_AFTER_ACCEPT:
            raise BrokerTransportError("mock_connection_reset_after_accept")
        return BrokerAck(broker_order_id=oid, received_at=self._now())

    @staticmethod
    def _validate_payload(p: BrokerOrderPayload) -> None:
        if not _TAG_RE.match(p.tag or ""):
            raise BrokerRejectedError("InputException:invalid_tag")
        if p.quantity <= 0:
            raise BrokerRejectedError("InputException:invalid_quantity")
        if p.order_type in ("MARKET", "SL-M"):
            mp = p.market_protection
            if mp is None or mp == 0:
                raise BrokerRejectedError("InputException:market_protection_required")
        if p.order_type in ("LIMIT", "SL") and (p.price is None or p.price <= 0):
            raise BrokerRejectedError("InputException:price_required")

    def request_modification(
        self,
        broker_order_id: str,
        *,
        quantity: int | None = None,
        price: Decimal | None = None,
        trigger_price: Decimal | None = None,
        order_type: str | None = None,
    ) -> BrokerAck:
        with self._lock:
            self.calls.append(("modify", broker_order_id))
            behaviour = self._next(self._modify_script)
            if behaviour.kind == REJECT:
                raise BrokerRejectedError(behaviour.reason or "mock_modify_rejected")
            if behaviour.kind == RATE_LIMIT:
                raise BrokerRateLimitedError("Too many requests")
            if behaviour.kind == TIMEOUT_BEFORE_ACCEPT:
                raise BrokerTimeoutError("mock_modify_timeout")
            o = self._require_working(broker_order_id)
            if o.modifications >= MAX_MODIFICATIONS:
                raise BrokerRejectedError("Maximum allowed order modifications exceeded")
            if quantity is not None:
                if quantity < o.filled or quantity <= 0:
                    raise BrokerRejectedError("InputException:invalid_quantity")
                o.quantity = int(quantity)
            if price is not None:
                o.price = price
            if trigger_price is not None:
                o.trigger_price = trigger_price
            if order_type is not None:
                o.order_type = order_type
            o.modifications += 1
            self._record(o)
            if behaviour.kind == TIMEOUT_AFTER_ACCEPT:
                raise BrokerTimeoutError("mock_modify_timeout_after_accept")
            return BrokerAck(broker_order_id=broker_order_id, received_at=self._now())

    def request_cancellation(self, broker_order_id: str) -> BrokerAck:
        with self._lock:
            self.calls.append(("cancel", broker_order_id))
            behaviour = self._next(self._cancel_script)
            if behaviour.kind == REJECT:
                raise BrokerRejectedError(behaviour.reason or "mock_cancel_rejected")
            if behaviour.kind == RATE_LIMIT:
                raise BrokerRateLimitedError("Too many requests")
            if behaviour.kind == TIMEOUT_BEFORE_ACCEPT:
                raise BrokerTimeoutError("mock_cancel_timeout")
            o = self._require_working(broker_order_id)
            if self.cancel_completes_immediately:
                o.status = BROKER_CANCELLED
                o.status_message = "Cancelled by user"
            else:
                o.status = "CANCEL PENDING"
            self._record(o)
            if behaviour.kind == TIMEOUT_AFTER_ACCEPT:
                raise BrokerTimeoutError("mock_cancel_timeout_after_accept")
            return BrokerAck(broker_order_id=broker_order_id, received_at=self._now())

    def _require_working(self, broker_order_id: str) -> _MockOrder:
        o = self._orders.get(broker_order_id)
        if o is None:
            raise BrokerRejectedError("OrderException:order_not_found")
        if o.status in _TERMINAL:
            raise BrokerRejectedError(f"OrderException:order_in_terminal_state:{o.status}")
        return o

    # ------------------------------------------------------------- port: read

    def fetch_order_history(self, broker_order_id: str) -> list[BrokerOrderStatus]:
        with self._lock:
            self.calls.append(("history", broker_order_id))
            o = self._orders.get(broker_order_id)
            return [] if o is None else list(o.history)

    def fetch_orders(self) -> list[BrokerOrderStatus]:
        with self._lock:
            self.calls.append(("orders", None))
            return [self._snapshot(o) for o in self._orders.values()]

    def fetch_order_trades(self, broker_order_id: str) -> list[BrokerTrade]:
        with self._lock:
            self.calls.append(("trades", broker_order_id))
            o = self._orders.get(broker_order_id)
            return [] if o is None else list(o.trades)

    # ------------------------------------------------------- market simulation

    def order_ids(self) -> list[str]:
        with self._lock:
            return list(self._orders)

    def order_id_for_tag(self, tag: str) -> str | None:
        with self._lock:
            for oid, o in self._orders.items():
                if o.payload.tag == tag:
                    return oid
        return None

    def fill(self, broker_order_id: str, quantity: int, price: Decimal | str, *, trade_id: str | None = None) -> BrokerTrade:
        with self._lock:
            o = self._orders[broker_order_id]
            if o.status in _TERMINAL:
                raise RuntimeError(f"mock_fill_on_terminal:{o.status}")
            qty = int(quantity)
            if qty <= 0 or o.filled + qty > o.quantity:
                raise RuntimeError("mock_fill_quantity_invalid")
            self._trade_seq += 1
            px = Decimal(str(price))
            trade = BrokerTrade(
                trade_id=trade_id or f"T{self._trade_seq:010d}",
                broker_order_id=broker_order_id,
                tradingsymbol=o.payload.tradingsymbol,
                exchange=o.payload.exchange,
                transaction_type=o.payload.transaction_type,
                quantity=qty,
                price=px,
                fill_timestamp=self._now(),
            )
            o.trades.append(trade)
            o.filled += qty
            o.fill_value += px * qty
            o.status = BROKER_COMPLETE if o.filled == o.quantity else BROKER_OPEN
            self._record(o)
            return trade

    def exchange_reject(self, broker_order_id: str, reason: str) -> None:
        with self._lock:
            o = self._orders[broker_order_id]
            o.status = BROKER_REJECTED
            o.status_message = reason
            self._record(o)

    def expire(self, broker_order_id: str) -> None:
        with self._lock:
            o = self._orders[broker_order_id]
            o.status = BROKER_CANCELLED
            o.status_message = "Order expired at end of session"
            o.expired = True
            self._record(o)

    def confirm_pending_cancel(self, broker_order_id: str) -> None:
        with self._lock:
            o = self._orders[broker_order_id]
            if o.status == "CANCEL PENDING":
                o.status = BROKER_CANCELLED
                o.status_message = "Cancelled by user"
                self._record(o)

    def open_pending(self, broker_order_id: str) -> None:
        with self._lock:
            o = self._orders[broker_order_id]
            o.status = BROKER_OPEN
            self._record(o)

    def lose_order(self, broker_order_id: str) -> None:
        """Simulate an order the broker has no record of (e.g. lost request)."""
        with self._lock:
            self._orders.pop(broker_order_id, None)

    def replace_trade_ids(self, broker_order_id: str, mapping: dict[str, str]) -> None:
        with self._lock:
            o = self._orders[broker_order_id]
            o.trades = [replace(t, trade_id=mapping.get(t.trade_id, t.trade_id)) for t in o.trades]

    # ------------------------------------------------------------- read port

    def as_read_port(self) -> "MockBrokerReadPort":
        return MockBrokerReadPort(self)

    def net_positions(self) -> dict[tuple[str, str], int]:
        """Net quantity per (exchange, tradingsymbol) derived from this broker's trades."""
        with self._lock:
            net: dict[tuple[str, str], int] = {}
            for o in self._orders.values():
                for t in o.trades:
                    key = (t.exchange, t.tradingsymbol)
                    signed = int(t.quantity) if t.transaction_type == "BUY" else -int(t.quantity)
                    net[key] = net.get(key, 0) + signed
            return net


_NORMALISED_STATUS = {
    BROKER_OPEN: "OPEN",
    BROKER_TRIGGER_PENDING: "TRIGGER_PENDING",
    BROKER_COMPLETE: "COMPLETE",
    BROKER_REJECTED: "REJECTED",
    BROKER_CANCELLED: "CANCELLED",
}

READ_OK = "OK"
READ_INCOMPLETE = "INCOMPLETE"
READ_ERROR = "ERROR"
READ_HANG = "HANG"


class MockBrokerReadPort:
    """Read-only view of a :class:`DeterministicMockBroker` (``BrokerReadPort``).

    Orders, trades and positions come from the same state the OMS trades against. Test hooks
    inject read faults, orders and positions QORVEX did not create, and duplicated trades.
    """

    name = "mock_broker_read"

    def __init__(self, broker: DeterministicMockBroker) -> None:
        self._broker = broker
        self.fault = READ_OK
        self.release = threading.Event()
        self.external_orders: list[Any] = []
        self.external_positions: dict[tuple[str, str], int] = {}
        self.duplicate_trades = False
        self.reads = 0

    def _order_view(self, o: _MockOrder) -> Any:
        from src.execution.broker_models import BrokerOrderView

        status = _NORMALISED_STATUS.get(o.status, "OPEN" if o.status not in _TERMINAL else o.status)
        avg = (o.fill_value / o.filled).quantize(Decimal("0.0001")) if o.filled else None
        return BrokerOrderView(
            broker_order_id=o.broker_order_id,
            client_order_id=o.payload.tag,
            exchange=o.payload.exchange,
            tradingsymbol=o.payload.tradingsymbol,
            status=status,
            quantity=o.quantity,
            filled_quantity=o.filled,
            pending_quantity=0 if o.status in _TERMINAL else o.quantity - o.filled,
            average_price=avg,
            order_type=o.order_type,
            transaction_type=o.payload.transaction_type,
            product=o.payload.product,
            raw={"status": o.status, "expired": o.expired},
        )

    def fetch_snapshot(self) -> Any:
        from src.execution.broker_models import BrokerPositionView, BrokerReadSnapshot, BrokerTradeView

        self.reads += 1
        if self.fault == READ_HANG:
            self.release.wait(timeout=30.0)
        if self.fault == READ_ERROR:
            raise ConnectionError("mock_read_transport_error")
        if self.fault == READ_INCOMPLETE:
            return BrokerReadSnapshot.incomplete("mock_truncated_payload")
        b = self._broker
        with b._lock:
            b.calls.append(("read_snapshot", None))
            orders = [self._order_view(o) for o in b._orders.values()]
            trades = [
                BrokerTradeView(
                    trade_id=t.trade_id,
                    broker_order_id=t.broker_order_id,
                    exchange=t.exchange,
                    tradingsymbol=t.tradingsymbol,
                    quantity=int(t.quantity),
                    average_price=Decimal(str(t.price)),
                    client_order_id=o.payload.tag,
                    raw={"transaction_type": t.transaction_type},
                )
                for o in b._orders.values()
                for t in o.trades
            ]
        net = b.net_positions()
        for key, qty in self.external_positions.items():
            net[key] = net.get(key, 0) + int(qty)
        positions = [BrokerPositionView(exchange=k[0], tradingsymbol=k[1], quantity=q) for k, q in net.items() if q != 0]
        if self.duplicate_trades and trades:
            trades.append(trades[0])
        return BrokerReadSnapshot(
            orders=tuple(orders) + tuple(self.external_orders),
            trades=tuple(trades),
            positions=tuple(positions),
            complete=True,
        )
