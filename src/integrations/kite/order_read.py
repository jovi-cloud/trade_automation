"""Kite Connect read-only order / trade / position normalisation (R1.3).

Parses Zerodha-shaped dict payloads into ``src.execution.broker_models``.
Does not place, modify, or cancel orders. Live network use requires an injected
authenticated client; this milestone's tests use mocks only.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Mapping, Sequence

from src.execution.broker_models import (
    BROKER_ORDER_CANCELLED,
    BROKER_ORDER_COMPLETE,
    BROKER_ORDER_OPEN,
    BROKER_ORDER_REJECTED,
    BROKER_ORDER_TRIGGER_PENDING,
    BROKER_ORDER_UNKNOWN,
    BrokerOrderView,
    BrokerPositionView,
    BrokerReadSnapshot,
    BrokerTradeView,
)
from src.execution.broker_read import BrokerReadError

# Zerodha status → normalised status
_STATUS_MAP = {
    "OPEN": BROKER_ORDER_OPEN,
    "OPEN PENDING": BROKER_ORDER_OPEN,
    "TRIGGER PENDING": BROKER_ORDER_TRIGGER_PENDING,
    "COMPLETE": BROKER_ORDER_COMPLETE,
    "CANCELLED": BROKER_ORDER_CANCELLED,
    "REJECTED": BROKER_ORDER_REJECTED,
}


def _dec(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def normalise_kite_order_status(raw: str | None) -> str:
    if not raw:
        return BROKER_ORDER_UNKNOWN
    return _STATUS_MAP.get(str(raw).strip().upper(), BROKER_ORDER_UNKNOWN)


def parse_kite_order(payload: Mapping[str, Any]) -> BrokerOrderView:
    """Parse one Kite order dict. Raises BrokerReadError on unusable rows."""
    if not isinstance(payload, Mapping):
        raise BrokerReadError("kite_order_not_object")
    order_id = payload.get("order_id")
    if order_id is None or str(order_id).strip() == "":
        raise BrokerReadError("kite_order_missing_order_id")
    exchange = str(payload.get("exchange") or "").strip().upper()
    symbol = str(payload.get("tradingsymbol") or "").strip()
    if not exchange or not symbol:
        raise BrokerReadError("kite_order_missing_instrument")
    qty = _int(payload.get("quantity"))
    filled = _int(payload.get("filled_quantity"))
    pending = _int(payload.get("pending_quantity"), default=max(0, qty - filled))
    tag = payload.get("tag")
    client_id = None if tag in (None, "") else str(tag)
    avg = _dec(payload.get("average_price"))
    # ACK/open with average_price but zero fill must not be treated as a fill upstream.
    if filled <= 0:
        avg = None
    return BrokerOrderView(
        broker_order_id=str(order_id),
        client_order_id=client_id,
        exchange=exchange,
        tradingsymbol=symbol,
        status=normalise_kite_order_status(
            None if payload.get("status") is None else str(payload.get("status"))
        ),
        quantity=qty,
        filled_quantity=filled,
        pending_quantity=pending,
        average_price=avg,
        order_type=None if payload.get("order_type") is None else str(payload.get("order_type")),
        transaction_type=(
            None
            if payload.get("transaction_type") is None
            else str(payload.get("transaction_type"))
        ),
        product=None if payload.get("product") is None else str(payload.get("product")),
        raw=dict(payload),
    )


def parse_kite_trade(payload: Mapping[str, Any]) -> BrokerTradeView:
    if not isinstance(payload, Mapping):
        raise BrokerReadError("kite_trade_not_object")
    trade_id = payload.get("trade_id") or payload.get("fill_timestamp")
    order_id = payload.get("order_id")
    if trade_id is None or order_id is None:
        raise BrokerReadError("kite_trade_missing_ids")
    exchange = str(payload.get("exchange") or "").strip().upper()
    symbol = str(payload.get("tradingsymbol") or "").strip()
    qty = _int(payload.get("quantity"))
    avg = _dec(payload.get("average_price"))
    if not exchange or not symbol or qty <= 0 or avg is None:
        raise BrokerReadError("kite_trade_incomplete")
    tag = payload.get("tag")
    return BrokerTradeView(
        trade_id=str(trade_id),
        broker_order_id=str(order_id),
        exchange=exchange,
        tradingsymbol=symbol,
        quantity=qty,
        average_price=avg,
        client_order_id=None if tag in (None, "") else str(tag),
        raw=dict(payload),
    )


def parse_kite_position(payload: Mapping[str, Any]) -> BrokerPositionView | None:
    """Parse one net position. Returns None for zero-qty rows (not an error)."""
    if not isinstance(payload, Mapping):
        raise BrokerReadError("kite_position_not_object")
    exchange = str(payload.get("exchange") or "").strip().upper()
    symbol = str(payload.get("tradingsymbol") or "").strip()
    qty = _int(payload.get("quantity"))
    if not exchange or not symbol:
        raise BrokerReadError("kite_position_missing_instrument")
    if qty == 0:
        return None
    return BrokerPositionView(
        exchange=exchange,
        tradingsymbol=symbol,
        quantity=qty,
        average_price=_dec(payload.get("average_price")),
        product=None if payload.get("product") is None else str(payload.get("product")),
        raw=dict(payload),
    )


def parse_kite_orders(rows: Sequence[Any]) -> tuple[BrokerOrderView, ...]:
    if not isinstance(rows, (list, tuple)):
        raise BrokerReadError("kite_orders_not_sequence")
    return tuple(parse_kite_order(row) for row in rows)


def parse_kite_trades(rows: Sequence[Any]) -> tuple[BrokerTradeView, ...]:
    if not isinstance(rows, (list, tuple)):
        raise BrokerReadError("kite_trades_not_sequence")
    return tuple(parse_kite_trade(row) for row in rows)


def parse_kite_positions(payload: Mapping[str, Any] | Sequence[Any]) -> tuple[BrokerPositionView, ...]:
    """Accept Kite ``positions()`` net list or ``{"net": [...], "day": [...]}``."""
    if isinstance(payload, Mapping):
        rows = payload.get("net")
        if rows is None:
            raise BrokerReadError("kite_positions_missing_net")
    elif isinstance(payload, (list, tuple)):
        rows = payload
    else:
        raise BrokerReadError("kite_positions_invalid")
    out: list[BrokerPositionView] = []
    for row in rows:
        pos = parse_kite_position(row)
        if pos is not None:
            out.append(pos)
    return tuple(out)


class KiteBrokerReadClient:
    """Read-only adapter over an injected Kite-like client.

    Expected client methods: ``orders()``, ``trades()``, ``positions()``,
    ``order_history(order_id)``, and optionally ``profile()`` / ``margins()``.
    No place/modify/cancel methods are called.
    """

    def __init__(self, client_factory: Callable[[], Any]) -> None:
        self._client_factory = client_factory
        for forbidden in ("place_order", "modify_order", "cancel_order"):
            if hasattr(self, forbidden):
                raise RuntimeError(f"forbidden_order_api_surface:{forbidden}")

    @property
    def name(self) -> str:
        return "KiteBrokerReadClient"

    def _client(self) -> Any:
        return self._client_factory()

    def profile(self) -> Any:
        try:
            return self._client().profile()
        except Exception as error:  # noqa: BLE001
            raise BrokerReadError(f"kite_profile_failed:{type(error).__name__}") from error

    def margins(self) -> Any:
        try:
            return self._client().margins()
        except Exception as error:  # noqa: BLE001
            raise BrokerReadError(f"kite_margins_failed:{type(error).__name__}") from error

    def positions(self) -> Any:
        try:
            return self._client().positions()
        except Exception as error:  # noqa: BLE001
            raise BrokerReadError(f"kite_positions_failed:{type(error).__name__}") from error

    def orders(self) -> Any:
        try:
            return self._client().orders()
        except Exception as error:  # noqa: BLE001
            raise BrokerReadError(f"kite_orders_failed:{type(error).__name__}") from error

    def fetch_orders(self) -> tuple[BrokerOrderView, ...]:
        try:
            raw = self._client().orders()
        except Exception as error:  # noqa: BLE001
            raise BrokerReadError(f"kite_orders_failed:{type(error).__name__}") from error
        return parse_kite_orders(raw)

    def fetch_trades(self) -> tuple[BrokerTradeView, ...]:
        try:
            raw = self._client().trades()
        except Exception as error:  # noqa: BLE001
            raise BrokerReadError(f"kite_trades_failed:{type(error).__name__}") from error
        return parse_kite_trades(raw)

    def fetch_positions(self) -> tuple[BrokerPositionView, ...]:
        try:
            raw = self._client().positions()
        except Exception as error:  # noqa: BLE001
            raise BrokerReadError(f"kite_positions_failed:{type(error).__name__}") from error
        return parse_kite_positions(raw)

    def fetch_order_history(self, broker_order_id: str) -> tuple[BrokerOrderView, ...]:
        try:
            raw = self._client().order_history(broker_order_id)
        except Exception as error:  # noqa: BLE001
            raise BrokerReadError(f"kite_order_history_failed:{type(error).__name__}") from error
        return parse_kite_orders(raw)

    def fetch_snapshot(self) -> BrokerReadSnapshot:
        try:
            orders = self.fetch_orders()
            trades = self.fetch_trades()
            positions = self.fetch_positions()
        except BrokerReadError as error:
            return BrokerReadSnapshot.incomplete(str(error))
        # Detect duplicate broker order ids (data-quality fail closed at reconcile).
        return BrokerReadSnapshot(
            orders=orders,
            trades=trades,
            positions=positions,
            complete=True,
            detail="kite_snapshot_ok",
        )
