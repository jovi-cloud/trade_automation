"""OMS order request model, validation and broker tag derivation."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

INTENT_ENTRY = "ENTRY"
INTENT_EXIT = "EXIT"
INTENTS = frozenset({INTENT_ENTRY, INTENT_EXIT})

SIDE_BUY = "BUY"
SIDE_SELL = "SELL"
SIDES = frozenset({SIDE_BUY, SIDE_SELL})

ORDER_MARKET = "MARKET"
ORDER_LIMIT = "LIMIT"
ORDER_SL = "SL"
ORDER_SL_M = "SL-M"
ORDER_TYPES = frozenset({ORDER_MARKET, ORDER_LIMIT, ORDER_SL, ORDER_SL_M})
MARKET_PROTECTED_TYPES = frozenset({ORDER_MARKET, ORDER_SL_M})

PRODUCTS = frozenset({"NRML", "MIS"})
VALIDITIES = frozenset({"DAY", "IOC"})
EXCHANGES = frozenset({"NFO"})

BROKER_TAG_MAX_LEN = 20
DEFAULT_TAG_PREFIX = "QX"
_TAG_RE = re.compile(r"^[A-Za-z0-9]{1,20}$")
_TAG_PREFIX_RE = re.compile(r"^[A-Z0-9]{2,4}$")
_CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9:_\-.]{1,128}$")
_SYMBOL_RE = re.compile(r"^[A-Z0-9\-&]{1,40}$")

MARKET_PROTECTION_AUTO = Decimal("-1")
MARKET_PROTECTION_MAX = Decimal("100")


class OrderValidationError(ValueError):
    """The request is malformed and must never reach a broker."""


def validate_tag_prefix(prefix: str) -> str:
    if not isinstance(prefix, str) or not _TAG_PREFIX_RE.match(prefix):
        raise OrderValidationError(f"invalid_tag_prefix:{prefix!r}")
    return prefix


def broker_tag_for(client_order_id: str, prefix: str = DEFAULT_TAG_PREFIX) -> str:
    """Deterministic 20-character alphanumeric tag for a client order id.

    The same client order id always yields the same tag (idempotent replays and recovery locate the order by it).
    The tag identifies QORVEX orders only; it is not an exchange Algo ID.
    """
    digest = hashlib.sha256(str(client_order_id).encode("utf-8")).hexdigest().upper()
    return (validate_tag_prefix(prefix) + digest)[:BROKER_TAG_MAX_LEN]


def validate_broker_tag(tag: str) -> str:
    if not isinstance(tag, str) or not _TAG_RE.match(tag):
        raise OrderValidationError(f"invalid_broker_tag:{tag!r}")
    return tag


def _decimal(value: Any, name: str) -> Decimal | None:
    if value is None:
        return None
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise OrderValidationError(f"invalid_{name}:{value!r}") from exc
    if not dec.is_finite():
        raise OrderValidationError(f"invalid_{name}:{value!r}")
    return dec


@dataclass(frozen=True)
class OrderRequest:
    client_order_id: str
    intent: str
    exchange: str
    tradingsymbol: str
    side: str
    quantity: int
    order_type: str
    product: str = "NRML"
    validity: str = "DAY"
    price: Decimal | None = None
    trigger_price: Decimal | None = None
    market_protection: Decimal | None = None
    lot_size: int = 1
    strategy_ref: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)

    @property
    def broker_tag(self) -> str:
        return broker_tag_for(self.client_order_id)

    def canonical(self) -> dict[str, Any]:
        return {
            "client_order_id": self.client_order_id,
            "intent": self.intent,
            "exchange": self.exchange,
            "tradingsymbol": self.tradingsymbol,
            "side": self.side,
            "quantity": int(self.quantity),
            "order_type": self.order_type,
            "product": self.product,
            "validity": self.validity,
            "price": None if self.price is None else str(self.price),
            "trigger_price": None if self.trigger_price is None else str(self.trigger_price),
            "market_protection": None if self.market_protection is None else str(self.market_protection),
            "lot_size": int(self.lot_size),
            "strategy_ref": self.strategy_ref,
        }

    @property
    def fingerprint(self) -> str:
        blob = json.dumps(self.canonical(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    @property
    def signed_quantity(self) -> int:
        return int(self.quantity) if self.side == SIDE_BUY else -int(self.quantity)


def is_option_symbol(tradingsymbol: str) -> bool:
    return tradingsymbol.endswith(("CE", "PE"))


def validate_order_request(req: OrderRequest) -> OrderRequest:
    """Structural validation; raises :class:`OrderValidationError`."""
    if not isinstance(req.client_order_id, str) or not _CLIENT_ID_RE.match(req.client_order_id):
        raise OrderValidationError("invalid_client_order_id")
    if req.intent not in INTENTS:
        raise OrderValidationError(f"invalid_intent:{req.intent}")
    if req.exchange not in EXCHANGES:
        raise OrderValidationError(f"exchange_not_permitted:{req.exchange}")
    if not isinstance(req.tradingsymbol, str) or not _SYMBOL_RE.match(req.tradingsymbol):
        raise OrderValidationError("invalid_tradingsymbol")
    if req.side not in SIDES:
        raise OrderValidationError(f"invalid_side:{req.side}")
    if req.order_type not in ORDER_TYPES:
        raise OrderValidationError(f"invalid_order_type:{req.order_type}")
    if req.product not in PRODUCTS:
        raise OrderValidationError(f"invalid_product:{req.product}")
    if req.validity not in VALIDITIES:
        raise OrderValidationError(f"invalid_validity:{req.validity}")
    if isinstance(req.quantity, bool) or not isinstance(req.quantity, int) or req.quantity <= 0:
        raise OrderValidationError("invalid_quantity")
    if isinstance(req.lot_size, bool) or not isinstance(req.lot_size, int) or req.lot_size <= 0:
        raise OrderValidationError("invalid_lot_size")
    if req.quantity % req.lot_size != 0:
        raise OrderValidationError("quantity_not_lot_multiple")

    price = _decimal(req.price, "price")
    trigger = _decimal(req.trigger_price, "trigger_price")
    protection = _decimal(req.market_protection, "market_protection")

    if req.order_type in (ORDER_LIMIT, ORDER_SL):
        if price is None or price <= 0:
            raise OrderValidationError("limit_price_required")
    elif price is not None:
        raise OrderValidationError("price_not_allowed_for_order_type")
    if req.order_type in (ORDER_SL, ORDER_SL_M):
        if trigger is None or trigger <= 0:
            raise OrderValidationError("trigger_price_required")
    elif trigger is not None:
        raise OrderValidationError("trigger_not_allowed_for_order_type")
    if req.order_type == ORDER_SL_M and is_option_symbol(req.tradingsymbol):
        raise OrderValidationError("sl_m_not_supported_for_options")

    if req.order_type in MARKET_PROTECTED_TYPES:
        if protection is None:
            raise OrderValidationError("market_protection_required")
        if protection != MARKET_PROTECTION_AUTO and not (Decimal("0") < protection <= MARKET_PROTECTION_MAX):
            raise OrderValidationError("market_protection_out_of_range")
    elif protection is not None:
        raise OrderValidationError("market_protection_not_applicable")

    validate_broker_tag(req.broker_tag)
    return req
