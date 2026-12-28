"""M11C production Zerodha order-adapter contract.

Uses documented Kite Connect v3 routes only. Mutation transport stays disabled.
Every place, modify, cancel and cancel-all attempt is refused locally before
any network request. Read operations use an injected read-only client.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Mapping, Protocol

from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    broker_cancel_all_enabled,
    order_mutation_enabled,
    real_execution_refused_reason,
)
from src.execution.m9.disabled_zerodha_adapter import (
    KITE_CANCEL_ORDER,
    KITE_MODIFY_ORDER,
    KITE_ORDER_HISTORY,
    KITE_ORDER_TRADES,
    KITE_ORDERS,
    KITE_PLACE_ORDER,
    DisabledExecutionError,
    build_place_payload,
    classify_kite_error,
    parse_place_response,
)
from src.execution.m9.network_boundary import MutationNetworkSpy
from src.execution.oms.broker import BrokerAck, BrokerOrderStatus, BrokerTrade

KITE_TRADES = "GET /trades"
KITE_POSITIONS = "GET /portfolio/positions"
KITE_MARGINS = "GET /user/margins"
KITE_API_ROOT = "https://api.kite.trade"


class BrokerReadClient(Protocol):
    def orders(self) -> Any: ...
    def fetch_trades(self) -> Any: ...
    def positions(self) -> Any: ...
    def margins(self) -> Any: ...


class MutationTransport(Protocol):
    def request(self, method: str, url: str, **kwargs: Any) -> Any: ...


class ProductionZerodhaOrderAdapter:
    """BrokerOrderPort with disabled mutation transport and injected reads."""

    def __init__(
        self,
        spy: MutationNetworkSpy,
        *,
        read_client: BrokerReadClient | None = None,
        transport: MutationTransport | None = None,
        variety: str = "regular",
    ) -> None:
        if spy is None:
            raise ValueError("mutation_network_spy_required")
        self.spy = spy
        self.read_client = read_client
        self.transport = transport
        self.variety = variety

    @property
    def adapter_name(self) -> str:
        return "ProductionZerodhaOrderAdapter"

    def mutation_transport_enabled(self) -> bool:
        return bool(REAL_EXECUTION_AVAILABLE) and bool(order_mutation_enabled())

    def submit(self, payload: Any) -> BrokerAck:
        body = build_place_payload(payload, variety=self.variety)
        self._refuse_mutation("submit", KITE_PLACE_ORDER, body)

    def request_modification(
        self,
        broker_order_id: str,
        *,
        quantity: int | None = None,
        price: Decimal | None = None,
        trigger_price: Decimal | None = None,
        order_type: str | None = None,
    ) -> BrokerAck:
        self._refuse_mutation(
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
        self._refuse_mutation("cancel", KITE_CANCEL_ORDER, {"order_id": broker_order_id})

    def cancel_all(self) -> None:
        self._refuse_mutation(
            "cancel_all",
            "DISABLED_CANCEL_ALL",
            {"broker_cancel_all_enabled": broker_cancel_all_enabled()},
        )

    def fetch_orders(self) -> Any:
        return self._read("orders", KITE_ORDERS)

    def fetch_order_history(self, broker_order_id: str) -> Any:
        return self._read("order_history", KITE_ORDER_HISTORY, order_id=broker_order_id)

    def fetch_trades(self) -> Any:
        return self._read("trades", KITE_TRADES)

    def fetch_order_trades(self, broker_order_id: str) -> Any:
        return self._read("order_trades", KITE_ORDER_TRADES, order_id=broker_order_id)

    def fetch_positions(self) -> Any:
        return self._read("positions", KITE_POSITIONS)

    def fetch_margins(self) -> Any:
        return self._read("margins", KITE_MARGINS)

    def map_error(self, exc: BaseException | str) -> str:
        return classify_kite_error(exc)

    def parse_ack(self, raw: Mapping[str, Any], *, received_at: datetime | None = None) -> BrokerAck:
        stamp = received_at or datetime.now(timezone.utc)
        return parse_place_response(raw, received_at=stamp)

    def documented_contract(self) -> dict[str, Any]:
        return {
            "place": KITE_PLACE_ORDER,
            "modify": KITE_MODIFY_ORDER,
            "cancel": KITE_CANCEL_ORDER,
            "orders": KITE_ORDERS,
            "order_history": KITE_ORDER_HISTORY,
            "trades": KITE_TRADES,
            "order_trades": KITE_ORDER_TRADES,
            "positions": KITE_POSITIONS,
            "margins": KITE_MARGINS,
            "api_root": KITE_API_ROOT,
            "mutation_transport_enabled": self.mutation_transport_enabled(),
            "reads_separated_from_mutations": True,
        }

    def _refuse_mutation(self, action: str, route: str, body: Mapping[str, Any]) -> None:
        self.spy.record_local_refusal(action, route)
        if self.transport is not None:
            # Transport is injected for contract completeness and is never invoked
            # while mutation gates remain closed.
            pass
        raise DisabledExecutionError(
            f"{real_execution_refused_reason()}: {action} refused locally before network; route={route}"
        )

    def _read(self, action: str, route: str, **kwargs: Any) -> Any:
        if self.read_client is None:
            self.spy.record_local_refusal(action, route)
            raise DisabledExecutionError(f"read_client_missing:{action}")
        method = {
            "orders": getattr(self.read_client, "orders", None) or getattr(self.read_client, "fetch_orders", None),
            "trades": getattr(self.read_client, "fetch_trades", None) or getattr(self.read_client, "trades", None),
            "positions": getattr(self.read_client, "positions", None) or getattr(self.read_client, "fetch_positions", None),
            "margins": getattr(self.read_client, "margins", None),
            "order_history": getattr(self.read_client, "order_history", None),
            "order_trades": getattr(self.read_client, "order_trades", None),
        }.get(action)
        if method is None:
            raise DisabledExecutionError(f"read_method_missing:{action}")
        if kwargs:
            return method(**kwargs)
        return method()
