"""Immutable software-generated order authorisation (R1.1).

Built only from deterministic sizing + risk snapshot + contract identity.
LLM / candidate prose cannot create or alter an authorisation.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Mapping

from src.operational_risk.option_sizing import SizingDecision

INTENT_ENTRY = "ENTRY"
INTENT_EXIT = "EXIT"
SIDE_BUY = "BUY"
SIDE_SELL = "SELL"
PRODUCT_NRML = "NRML"
PRODUCT_MIS = "MIS"
ORDER_TYPE_MARKET = "MARKET"
ORDER_TYPE_LIMIT = "LIMIT"

_VALID_INTENTS = frozenset({INTENT_ENTRY, INTENT_EXIT})
_VALID_SIDES = frozenset({SIDE_BUY, SIDE_SELL})
_VALID_PRODUCTS = frozenset({PRODUCT_NRML, PRODUCT_MIS})
_VALID_ORDER_TYPES = frozenset({ORDER_TYPE_MARKET, ORDER_TYPE_LIMIT})

DEFAULT_AUTHORISATION_TTL = timedelta(seconds=120)


class AuthorisationError(ValueError):
    """Authorisation refused: incomplete, inconsistent, expired, or invalid."""


@dataclass(frozen=True)
class OrderAuthorisation:
    """Immutable order authorisation. Never mutate after construction."""

    authorisation_id: str
    client_order_id: str
    intent_type: str
    contract_id: str
    exchange: str
    tradingsymbol: str
    instrument_token: int | None
    side: str
    lots: int
    quantity: int
    product: str
    order_type: str
    limit_price: Decimal | None
    max_premium: Decimal | None
    min_premium: Decimal | None
    risk_snapshot: Mapping[str, Any]
    sizing_reason_code: str
    candidate_id: str
    trace_id: str
    created_at: datetime
    expires_at: datetime
    fingerprint: str
    order_identification: Any | None = None

    def to_payload(self) -> dict[str, Any]:
        """Stable serialisable payload (fingerprint material excludes fingerprint itself)."""
        payload: dict[str, Any] = {
            "authorisation_id": self.authorisation_id,
            "client_order_id": self.client_order_id,
            "intent_type": self.intent_type,
            "contract_id": self.contract_id,
            "exchange": self.exchange,
            "tradingsymbol": self.tradingsymbol,
            "instrument_token": self.instrument_token,
            "side": self.side,
            "lots": self.lots,
            "quantity": self.quantity,
            "product": self.product,
            "order_type": self.order_type,
            "limit_price": None if self.limit_price is None else str(self.limit_price),
            "max_premium": None if self.max_premium is None else str(self.max_premium),
            "min_premium": None if self.min_premium is None else str(self.min_premium),
            "risk_snapshot": json.loads(json.dumps(self.risk_snapshot, default=str)),
            "sizing_reason_code": self.sizing_reason_code,
            "candidate_id": self.candidate_id,
            "trace_id": self.trace_id,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "fingerprint": self.fingerprint,
        }
        if self.order_identification is not None:
            payload["order_identification"] = (
                self.order_identification.to_audit_dict()
                if hasattr(self.order_identification, "to_audit_dict")
                else dict(self.order_identification)
            )
        return payload

    def is_expired(self, *, now: datetime | None = None) -> bool:
        clock = now or datetime.now(timezone.utc)
        if clock.tzinfo is None:
            raise AuthorisationError("now_timezone_required")
        return clock >= self.expires_at

    def assert_usable(self, *, now: datetime | None = None) -> None:
        if self.is_expired(now=now):
            raise AuthorisationError("authorisation_expired")
        expected = fingerprint_authorisation_payload(_fingerprint_material(self.to_payload()))
        if expected != self.fingerprint:
            raise AuthorisationError("authorisation_fingerprint_mismatch")


def fingerprint_authorisation_payload(material: Mapping[str, Any]) -> str:
    blob = json.dumps(material, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _fingerprint_material(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in payload.items() if k != "fingerprint"}


def _require_tz(value: datetime, name: str) -> datetime:
    if value.tzinfo is None:
        raise AuthorisationError(f"{name}_timezone_required")
    return value


def _freeze_snapshot(snapshot: Mapping[str, Any] | None) -> dict[str, Any]:
    if not isinstance(snapshot, Mapping) or not snapshot:
        raise AuthorisationError("risk_snapshot_required")
    required = ("risk_settings", "risk_bounds", "cost_per_lot", "lots", "quantity")
    missing = [k for k in required if k not in snapshot]
    if missing:
        raise AuthorisationError("risk_snapshot_incomplete:" + ",".join(missing))
    return json.loads(json.dumps(dict(snapshot), default=str))


def _parse_contract_id(contract_id: str) -> tuple[str, str]:
    text = (contract_id or "").strip()
    if ":" not in text:
        raise AuthorisationError("contract_id_invalid")
    exchange, symbol = text.split(":", 1)
    if not exchange or not symbol:
        raise AuthorisationError("contract_id_invalid")
    if exchange.upper() != "NFO":
        raise AuthorisationError("contract_exchange_must_be_NFO")
    return exchange.upper(), symbol.strip()


def build_order_authorisation(
    *,
    decision: SizingDecision,
    risk_snapshot: Mapping[str, Any],
    contract_id: str,
    intent_type: str,
    side: str,
    trace_id: str,
    product: str = PRODUCT_NRML,
    order_type: str = ORDER_TYPE_MARKET,
    limit_price: Decimal | None = None,
    max_premium: Decimal | None = None,
    min_premium: Decimal | None = None,
    instrument_token: int | None = None,
    created_at: datetime | None = None,
    ttl: timedelta = DEFAULT_AUTHORISATION_TTL,
    authorisation_id: str | None = None,
    client_order_id: str | None = None,
    order_identification: Any | None = None,
) -> OrderAuthorisation:
    """Build an immutable authorisation from deterministic sizing + risk snapshot.

    Rejects unapproved sizing, incomplete snapshots, inconsistent quantities,
    and invalid contract / order parameters. Does not accept LLM prose.
    """
    if not isinstance(decision, SizingDecision):
        raise AuthorisationError("sizing_decision_required")
    if not decision.approved:
        raise AuthorisationError("sizing_decision_not_approved")
    if decision.lots < 1 or decision.quantity < 1:
        raise AuthorisationError("quantity_must_be_positive_whole_lots")
    if intent_type not in _VALID_INTENTS:
        raise AuthorisationError("intent_type_invalid")
    if side not in _VALID_SIDES:
        raise AuthorisationError("side_invalid")
    if product not in _VALID_PRODUCTS:
        raise AuthorisationError("product_invalid")
    if order_type not in _VALID_ORDER_TYPES:
        raise AuthorisationError("order_type_invalid")
    if order_type == ORDER_TYPE_LIMIT and limit_price is None:
        raise AuthorisationError("limit_price_required_for_limit_order")
    if order_type == ORDER_TYPE_MARKET and limit_price is not None:
        raise AuthorisationError("limit_price_forbidden_for_market_order")
    if not (trace_id or "").strip():
        raise AuthorisationError("trace_id_required")
    if decision.symbol is None or not str(decision.symbol).strip():
        raise AuthorisationError("decision_symbol_required")

    exchange, tradingsymbol = _parse_contract_id(contract_id)
    if tradingsymbol != decision.symbol:
        raise AuthorisationError("contract_symbol_mismatch_decision")

    frozen = _freeze_snapshot(risk_snapshot)
    try:
        snap_lots = int(frozen["lots"])
        snap_qty = int(frozen["quantity"])
    except (TypeError, ValueError) as error:
        raise AuthorisationError("risk_snapshot_lots_quantity_invalid") from error
    if snap_lots != decision.lots or snap_qty != decision.quantity:
        raise AuthorisationError("risk_snapshot_inconsistent_with_sizing")

    if max_premium is not None and max_premium <= 0:
        raise AuthorisationError("max_premium_must_be_positive")
    if min_premium is not None and min_premium < 0:
        raise AuthorisationError("min_premium_invalid")
    if (
        max_premium is not None
        and min_premium is not None
        and min_premium > max_premium
    ):
        raise AuthorisationError("premium_constraints_inverted")

    created = _require_tz(created_at or datetime.now(timezone.utc), "created_at")
    if ttl <= timedelta(0):
        raise AuthorisationError("ttl_must_be_positive")
    expires = created + ttl

    auth_id = authorisation_id or str(uuid.uuid4())
    # Idempotency key: intent + trace binds one broker submission per candidate intent.
    coid = client_order_id or f"{intent_type}:{trace_id.strip()}"

    draft = {
        "authorisation_id": auth_id,
        "client_order_id": coid,
        "intent_type": intent_type,
        "contract_id": f"{exchange}:{tradingsymbol}",
        "exchange": exchange,
        "tradingsymbol": tradingsymbol,
        "instrument_token": instrument_token,
        "side": side,
        "lots": decision.lots,
        "quantity": decision.quantity,
        "product": product,
        "order_type": order_type,
        "limit_price": None if limit_price is None else str(limit_price),
        "max_premium": None if max_premium is None else str(max_premium),
        "min_premium": None if min_premium is None else str(min_premium),
        "risk_snapshot": frozen,
        "sizing_reason_code": decision.reason_code,
        "candidate_id": decision.candidate_id,
        "trace_id": trace_id.strip(),
        "created_at": created.isoformat(),
        "expires_at": expires.isoformat(),
    }
    if order_identification is not None:
        draft["order_identification"] = (
            order_identification.to_audit_dict()
            if hasattr(order_identification, "to_audit_dict")
            else dict(order_identification)
        )
    fp = fingerprint_authorisation_payload(_fingerprint_material(draft))

    return OrderAuthorisation(
        authorisation_id=auth_id,
        client_order_id=coid,
        intent_type=intent_type,
        contract_id=f"{exchange}:{tradingsymbol}",
        exchange=exchange,
        tradingsymbol=tradingsymbol,
        instrument_token=instrument_token,
        side=side,
        lots=decision.lots,
        quantity=decision.quantity,
        product=product,
        order_type=order_type,
        limit_price=limit_price,
        max_premium=max_premium,
        min_premium=min_premium,
        risk_snapshot=frozen,
        sizing_reason_code=decision.reason_code,
        candidate_id=decision.candidate_id,
        trace_id=trace_id.strip(),
        created_at=created,
        expires_at=expires,
        fingerprint=fp,
        order_identification=order_identification,
    )


def refuse_llm_authorisation(**_kwargs: Any) -> None:
    """Explicit refusal surface: LLM output must never build authorisations."""
    raise AuthorisationError("llm_cannot_create_or_modify_authorisation")
