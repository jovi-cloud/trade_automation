"""Disabled Zerodha execution adapter.

Uses documented Kite Connect v3 order contracts for request construction and
response parsing. While execution is disabled, every mutation is rejected
locally and no HTTP request is transmitted to a broker mutation endpoint.
Read-only order/trade retrieval stays on the existing read-only client and is
not performed by this adapter.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Mapping

from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    broker_cancel_all_enabled,
    order_mutation_enabled,
    real_execution_refused_reason,
)
from src.execution.m9.contracts import require_aware
from src.execution.m9.network_boundary import MutationNetworkSpy
from src.execution.oms.broker import (
    BrokerAck,
    BrokerOrderStatus,
    BrokerRejectedError,
    BrokerTrade,
)
from src.execution.oms.model import validate_broker_tag

# Documented Kite Connect v3 order routes. No undocumented fields are invented.
KITE_PLACE_ORDER = "POST /orders/{variety}"
KITE_MODIFY_ORDER = "PUT /orders/{variety}/{order_id}"
KITE_CANCEL_ORDER = "DELETE /orders/{variety}/{order_id}"
KITE_ORDER_HISTORY = "GET /orders/{order_id}"
KITE_ORDERS = "GET /orders"
KITE_ORDER_TRADES = "GET /orders/{order_id}/trades"
DEFAULT_VARIETY = "regular"

DOCUMENTED_PLACE_FIELDS = (
    "variety",
    "exchange",
    "tradingsymbol",
    "transaction_type",
    "quantity",
    "product",
    "order_type",
    "price",
    "trigger_price",
    "validity",
    "tag",
    "market_protection",
)


class DisabledExecutionError(RuntimeError):
    """Mutation refused locally because live execution is disabled."""


class KiteErrorClassification:
    SESSION_EXPIRED = "SESSION_EXPIRED"
    RATE_LIMITED = "RATE_LIMITED"
    REJECTED = "REJECTED"
    TIMEOUT = "TIMEOUT"
    TRANSPORT = "TRANSPORT"
    UNKNOWN = "UNKNOWN"


def classify_kite_error(exc: BaseException | str) -> str:
    text = str(exc)
    name = type(exc).__name__ if isinstance(exc, BaseException) else ""
    lowered = f"{name}:{text}".lower()
    if "tokenexception" in lowered or "session" in lowered and "expir" in lowered:
        return KiteErrorClassification.SESSION_EXPIRED
    if "429" in lowered or "too many requests" in lowered or "ratelimit" in lowered:
        return KiteErrorClassification.RATE_LIMITED
    if "timeout" in lowered:
        return KiteErrorClassification.TIMEOUT
    if "connection" in lowered or "transport" in lowered:
        return KiteErrorClassification.TRANSPORT
    if "rejected" in lowered or "inputexception" in lowered or "orderexception" in lowered:
        return KiteErrorClassification.REJECTED
    return KiteErrorClassification.UNKNOWN


def build_place_payload(payload: Any, *, variety: str = DEFAULT_VARIETY) -> dict[str, Any]:
    validate_broker_tag(payload.tag)
    body = {
        "variety": variety,
        "exchange": payload.exchange,
        "tradingsymbol": payload.tradingsymbol,
        "transaction_type": payload.transaction_type,
        "quantity": int(payload.quantity),
        "product": payload.product,
        "order_type": payload.order_type,
        "validity": payload.validity,
        "tag": payload.tag,
    }
    if payload.price is not None:
        body["price"] = str(payload.price)
    if payload.trigger_price is not None:
        body["trigger_price"] = str(payload.trigger_price)
    if payload.market_protection is not None:
        body["market_protection"] = str(payload.market_protection)
    extra = set(body) - set(DOCUMENTED_PLACE_FIELDS)
    if extra:
        raise ValueError(f"undocumented_kite_fields:{sorted(extra)}")
    return body


def parse_place_response(raw: Mapping[str, Any], *, received_at: datetime) -> BrokerAck:
    require_aware(received_at, "received_at")
    data = raw.get("data") if isinstance(raw.get("data"), Mapping) else raw
    order_id = str((data or {}).get("order_id") or "").strip()
    if not order_id:
        raise BrokerRejectedError("kite_place_response_missing_order_id")
    return BrokerAck(broker_order_id=order_id, received_at=received_at)


@dataclass
class DisabledZerodhaExecutionAdapter:
    """BrokerOrderPort implementation that cannot mutate a live account."""

    spy: MutationNetworkSpy
    variety: str = DEFAULT_VARIETY

    def __post_init__(self) -> None:
        if self.spy is None:
            raise ValueError("mutation_network_spy_required")

    @property
    def adapter_name(self) -> str:
        return "DisabledZerodhaExecutionAdapter"

    def mutation_enabled(self) -> bool:
        return bool(REAL_EXECUTION_AVAILABLE) and bool(order_mutation_enabled())

    def submit(self, payload: Any) -> BrokerAck:
        body = build_place_payload(payload, variety=self.variety)
        self._refuse("submit", KITE_PLACE_ORDER, body)

    def request_modification(
        self,
        broker_order_id: str,
        *,
        quantity: int | None = None,
        price: Decimal | None = None,
        trigger_price: Decimal | None = None,
        order_type: str | None = None,
    ) -> BrokerAck:
        self._refuse(
            "modify",
            KITE_MODIFY_ORDER,
            {
                "order_id": broker_order_id,
                "quantity": quantity,
                "price": None if price is None else str(price),
                "trigger_price": None if trigger_price is None else str(trigger_price),
                "order_type": order_type,
            },
        )

    def request_cancellation(self, broker_order_id: str) -> BrokerAck:
        if broker_cancel_all_enabled():
            # Cancel-all remains independently gated and is still refused here.
            pass
        self._refuse("cancel", KITE_CANCEL_ORDER, {"order_id": broker_order_id})

    def fetch_order_history(self, broker_order_id: str) -> list[BrokerOrderStatus]:
        self._refuse_read("fetch_order_history", KITE_ORDER_HISTORY, {"order_id": broker_order_id})

    def fetch_orders(self) -> list[BrokerOrderStatus]:
        self._refuse_read("fetch_orders", KITE_ORDERS, {})

    def fetch_order_trades(self, broker_order_id: str) -> list[BrokerTrade]:
        self._refuse_read("fetch_order_trades", KITE_ORDER_TRADES, {"order_id": broker_order_id})

    def cancel_all(self) -> None:
        self._refuse("cancel_all", "DISABLED_CANCEL_ALL", {"broker_cancel_all_enabled": broker_cancel_all_enabled()})

    def _refuse(self, action: str, route: str, body: Mapping[str, Any]) -> None:
        self.spy.record_local_refusal(action, route)
        # Intentionally do not call self.spy.request: that would be an outbound attempt.
        raise DisabledExecutionError(
            f"{real_execution_refused_reason()}: {action} refused locally before network; route={route}"
        )

    def _refuse_read(self, action: str, route: str, body: Mapping[str, Any]) -> None:
        self.spy.record_local_refusal(action, route)
        raise DisabledExecutionError(
            f"execution_adapter_read_not_used: {action} stays on the read-only account/order client; route={route}"
        )


def production_oms_refuses_disabled_adapter() -> bool:
    """OMS construction already refuses any non-mock broker while mutation is disabled."""
    return not order_mutation_enabled()
