"""Persistent local PAPER venue for the OMS.

A :class:`DeterministicMockBroker` whose order book survives restarts (SQLite) and which fills every
accepted LIMIT order completely at its limit price on submission. MARKET and stop orders are refused:
the PAPER fill model has no market-protection or trigger simulation. No network, no SDK, no broker.

Because it is a ``DeterministicMockBroker``, the OMS treats it as non-real and never needs the
real-execution gates. Reconciliation reads the persisted venue book through the inherited read port,
so after a restart the OMS is still compared against an independent record of what the venue filled.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import closing
from dataclasses import asdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

from src.execution.oms.broker import (
    BrokerAck,
    BrokerOrderPayload,
    BrokerOrderStatus,
    BrokerRejectedError,
    BrokerTrade,
)
from src.execution.oms.mock_broker import DeterministicMockBroker, _MockOrder

PAPER_VENUE_PREFIX = "PAPER"
_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS paper_venue_orders ("
    "broker_order_id TEXT PRIMARY KEY, seq INTEGER NOT NULL, payload TEXT NOT NULL)"
)


def _dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _ts(value: Any) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def _encode(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    raise TypeError(type(value).__name__)


def _status_from(d: dict[str, Any]) -> BrokerOrderStatus:
    return BrokerOrderStatus(
        broker_order_id=d["broker_order_id"], tag=d["tag"], status=d["status"], quantity=int(d["quantity"]),
        filled_quantity=int(d["filled_quantity"]), average_price=_dec(d["average_price"]), price=_dec(d["price"]),
        trigger_price=_dec(d["trigger_price"]), status_message=d["status_message"],
        exchange_timestamp=_ts(d["exchange_timestamp"]), expired=bool(d["expired"]), raw=dict(d.get("raw") or {}),
    )


def _trade_from(d: dict[str, Any]) -> BrokerTrade:
    return BrokerTrade(
        trade_id=d["trade_id"], broker_order_id=d["broker_order_id"], tradingsymbol=d["tradingsymbol"],
        exchange=d["exchange"], transaction_type=d["transaction_type"], quantity=int(d["quantity"]),
        price=Decimal(str(d["price"])), fill_timestamp=datetime.fromisoformat(d["fill_timestamp"]),
    )


def _order_to_json(o: _MockOrder) -> str:
    data = {
        "broker_order_id": o.broker_order_id,
        "payload": asdict(o.payload),
        "status": o.status,
        "quantity": o.quantity,
        "price": o.price,
        "trigger_price": o.trigger_price,
        "order_type": o.order_type,
        "filled": o.filled,
        "fill_value": o.fill_value,
        "status_message": o.status_message,
        "expired": o.expired,
        "modifications": o.modifications,
        "history": [asdict(h) for h in o.history],
        "trades": [asdict(t) for t in o.trades],
    }
    return json.dumps(data, default=_encode, sort_keys=True, separators=(",", ":"))


def _order_from_json(blob: str) -> _MockOrder:
    d = json.loads(blob)
    p = d["payload"]
    payload = BrokerOrderPayload(
        tag=p["tag"], exchange=p["exchange"], tradingsymbol=p["tradingsymbol"],
        transaction_type=p["transaction_type"], quantity=int(p["quantity"]), order_type=p["order_type"],
        product=p["product"], validity=p["validity"], price=_dec(p["price"]), trigger_price=_dec(p["trigger_price"]),
        market_protection=_dec(p["market_protection"]),
    )
    return _MockOrder(
        broker_order_id=d["broker_order_id"], payload=payload, status=d["status"], quantity=int(d["quantity"]),
        price=_dec(d["price"]), trigger_price=_dec(d["trigger_price"]), order_type=d["order_type"],
        filled=int(d["filled"]), fill_value=Decimal(str(d["fill_value"])), status_message=d["status_message"],
        expired=bool(d["expired"]), modifications=int(d["modifications"]),
        history=[_status_from(h) for h in d["history"]], trades=[_trade_from(t) for t in d["trades"]],
    )


class PaperVenueBroker(DeterministicMockBroker):
    """Persistent PAPER venue: LIMIT orders fill in full at the limit price on submission."""

    def __init__(self, db_path: Path | str, *, clock: Callable[[], datetime]) -> None:
        super().__init__(clock=clock, id_prefix=PAPER_VENUE_PREFIX)
        self._db = Path(db_path)
        self._db.parent.mkdir(parents=True, exist_ok=True)
        self._persist_lock = threading.Lock()
        with closing(sqlite3.connect(self._db, timeout=10.0)) as conn, conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(_SCHEMA)
            rows = conn.execute("SELECT payload, seq FROM paper_venue_orders ORDER BY seq").fetchall()
        for blob, seq in rows:
            order = _order_from_json(blob)
            self._orders[order.broker_order_id] = order
            self._seq = max(self._seq, int(seq))
            self._trade_seq += len(order.trades)

    @property
    def path(self) -> Path:
        return self._db

    def _persist(self, broker_order_id: str) -> None:
        with self._lock:
            order = self._orders.get(broker_order_id)
            if order is None:
                return
            blob = _order_to_json(order)
            seq = int(broker_order_id[len(PAPER_VENUE_PREFIX):])
        with self._persist_lock, closing(sqlite3.connect(self._db, timeout=10.0)) as conn, conn:
            conn.execute(
                "INSERT INTO paper_venue_orders (broker_order_id, seq, payload) VALUES (?,?,?) "
                "ON CONFLICT(broker_order_id) DO UPDATE SET payload=excluded.payload",
                (broker_order_id, seq, blob),
            )

    def submit(self, payload: BrokerOrderPayload) -> BrokerAck:
        if payload.order_type != "LIMIT":
            raise BrokerRejectedError(f"paper_venue_limit_orders_only:{payload.order_type}")
        ack = super().submit(payload)
        with self._lock:
            order = self._orders[ack.broker_order_id]
            if order.filled < order.quantity:
                super().fill(ack.broker_order_id, order.quantity - order.filled, order.price)
        self._persist(ack.broker_order_id)
        return ack

    def request_modification(self, broker_order_id: str, **kwargs: Any) -> BrokerAck:
        ack = super().request_modification(broker_order_id, **kwargs)
        self._persist(broker_order_id)
        return ack

    def request_cancellation(self, broker_order_id: str) -> BrokerAck:
        ack = super().request_cancellation(broker_order_id)
        self._persist(broker_order_id)
        return ack

    def fill(self, broker_order_id: str, quantity: int, price: Decimal | str, *, trade_id: str | None = None) -> BrokerTrade:
        trade = super().fill(broker_order_id, quantity, price, trade_id=trade_id)
        self._persist(broker_order_id)
        return trade

    def exchange_reject(self, broker_order_id: str, reason: str) -> None:
        super().exchange_reject(broker_order_id, reason)
        self._persist(broker_order_id)

    def expire(self, broker_order_id: str) -> None:
        super().expire(broker_order_id)
        self._persist(broker_order_id)
