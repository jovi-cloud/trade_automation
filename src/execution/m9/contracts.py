"""Typed M9 execution contracts.

Every timestamp must be timezone-aware. Simulated values must be labelled
synthetic and must never be presented as genuine Zerodha account or market data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from src.execution.oms.model import (
    ORDER_TYPES,
    PRODUCTS,
    SIDES,
    OrderValidationError,
    validate_order_request,
)
from src.execution.oms.model import OrderRequest as OmsOrderRequest

PROVENANCE_GENUINE = "GENUINE"
PROVENANCE_SYNTHETIC = "SYNTHETIC"
PROVENANCE_UNAVAILABLE = "UNAVAILABLE"
PROVENANCES = frozenset({PROVENANCE_GENUINE, PROVENANCE_SYNTHETIC, PROVENANCE_UNAVAILABLE})

# Kite documents MARKET, LIMIT, SL and SL-M. Retail algo permission is not assumed
# for every documented type. M9 permits LIMIT and SL only until an owner decision.
M9_PERMITTED_ORDER_TYPES = frozenset({"LIMIT", "SL"})
M9_RESTRICTED_ORDER_TYPES = frozenset({"MARKET", "SL-M"})
M9_RESTRICTED_VALIDITIES = frozenset({"IOC"})

SIDE_BUY = "BUY"
SIDE_SELL = "SELL"


class ContractValidationError(ValueError):
    """A typed execution contract is malformed or incomplete."""


def require_aware(stamp: datetime, name: str = "timestamp") -> datetime:
    if not isinstance(stamp, datetime) or stamp.tzinfo is None:
        raise ContractValidationError(f"naive_{name}")
    return stamp


def require_provenance(value: str) -> str:
    text = str(value or "").strip().upper()
    if text not in PROVENANCES:
        raise ContractValidationError(f"invalid_provenance:{value!r}")
    return text


def _decimal(value: Any, name: str, *, required: bool = False) -> Decimal | None:
    if value is None:
        if required:
            raise ContractValidationError(f"{name}_required")
        return None
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ContractValidationError(f"invalid_{name}") from exc
    if not dec.is_finite():
        raise ContractValidationError(f"invalid_{name}")
    return dec


def _positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ContractValidationError(f"invalid_{name}")
    return value


@dataclass(frozen=True)
class InstrumentIdentity:
    exchange: str
    tradingsymbol: str
    lot_size: int
    instrument_token: int | None = None

    def validate(self) -> "InstrumentIdentity":
        if self.exchange != "NFO":
            raise ContractValidationError(f"exchange_not_permitted:{self.exchange}")
        if not str(self.tradingsymbol or "").strip():
            raise ContractValidationError("invalid_tradingsymbol")
        _positive_int(self.lot_size, "lot_size")
        if self.instrument_token is not None:
            _positive_int(self.instrument_token, "instrument_token")
        return self


@dataclass(frozen=True)
class ClientOrderIdentity:
    client_order_id: str
    idempotency_key: str
    correlation_id: str

    def validate(self) -> "ClientOrderIdentity":
        if not str(self.client_order_id or "").strip():
            raise ContractValidationError("invalid_client_order_id")
        if not str(self.idempotency_key or "").strip():
            raise ContractValidationError("invalid_idempotency_key")
        if not str(self.correlation_id or "").strip():
            raise ContractValidationError("invalid_correlation_id")
        return self


@dataclass(frozen=True)
class BrokerOrderIdentity:
    broker_order_id: str
    broker_tag: str
    exchange_order_id: str | None = None

    def validate(self) -> "BrokerOrderIdentity":
        if not str(self.broker_order_id or "").strip():
            raise ContractValidationError("invalid_broker_order_id")
        if not str(self.broker_tag or "").strip():
            raise ContractValidationError("invalid_broker_tag")
        return self


@dataclass(frozen=True)
class StrategySignal:
    signal_id: str
    instrument: InstrumentIdentity
    side: str
    created_at: datetime
    provenance: str
    rationale: str = ""

    def validate(self) -> "StrategySignal":
        if not str(self.signal_id or "").strip():
            raise ContractValidationError("invalid_signal_id")
        self.instrument.validate()
        if self.side not in SIDES:
            raise ContractValidationError(f"invalid_side:{self.side}")
        require_aware(self.created_at, "created_at")
        require_provenance(self.provenance)
        return self


@dataclass(frozen=True)
class TradeCandidate:
    candidate_id: str
    signal_id: str
    instrument: InstrumentIdentity
    side: str
    quantity: int
    created_at: datetime
    provenance: str
    status: str = "CREATED"

    def validate(self) -> "TradeCandidate":
        if not str(self.candidate_id or "").strip():
            raise ContractValidationError("invalid_candidate_id")
        if not str(self.signal_id or "").strip():
            raise ContractValidationError("candidate_requires_signal")
        self.instrument.validate()
        if self.side not in SIDES:
            raise ContractValidationError(f"invalid_side:{self.side}")
        qty = _positive_int(self.quantity, "quantity")
        if qty % self.instrument.lot_size != 0:
            raise ContractValidationError("quantity_not_lot_multiple")
        require_aware(self.created_at, "created_at")
        require_provenance(self.provenance)
        return self


@dataclass(frozen=True)
class RiskDecision:
    decision_id: str
    candidate_id: str
    approved: bool
    reason: str
    decided_at: datetime
    limits_source: str

    def validate(self) -> "RiskDecision":
        if not str(self.decision_id or "").strip():
            raise ContractValidationError("invalid_decision_id")
        if not str(self.candidate_id or "").strip():
            raise ContractValidationError("risk_decision_requires_candidate")
        if not str(self.reason or "").strip():
            raise ContractValidationError("risk_reason_required")
        require_aware(self.decided_at, "decided_at")
        if not str(self.limits_source or "").strip():
            raise ContractValidationError("risk_limits_source_required")
        return self


@dataclass(frozen=True)
class ExecutionIntent:
    intent_id: str
    candidate_id: str
    decision_id: str
    identity: ClientOrderIdentity
    instrument: InstrumentIdentity
    side: str
    quantity: int
    order_type: str
    product: str
    created_at: datetime
    provenance: str
    price: Decimal | None = None
    trigger_price: Decimal | None = None
    validity: str = "DAY"

    def validate(self) -> "ExecutionIntent":
        if not str(self.intent_id or "").strip():
            raise ContractValidationError("invalid_intent_id")
        if not str(self.candidate_id or "").strip() or not str(self.decision_id or "").strip():
            raise ContractValidationError("intent_requires_candidate_and_risk_decision")
        self.identity.validate()
        self.instrument.validate()
        if self.side not in SIDES:
            raise ContractValidationError(f"invalid_side:{self.side}")
        qty = _positive_int(self.quantity, "quantity")
        if qty % self.instrument.lot_size != 0:
            raise ContractValidationError("quantity_not_lot_multiple")
        if self.order_type not in ORDER_TYPES:
            raise ContractValidationError(f"invalid_order_type:{self.order_type}")
        if self.order_type in M9_RESTRICTED_ORDER_TYPES:
            raise ContractValidationError(f"order_type_not_permitted_for_algo:{self.order_type}")
        if self.order_type not in M9_PERMITTED_ORDER_TYPES:
            raise ContractValidationError(f"order_type_not_permitted_for_algo:{self.order_type}")
        if self.product not in PRODUCTS:
            raise ContractValidationError(f"invalid_product:{self.product}")
        if self.validity in M9_RESTRICTED_VALIDITIES:
            raise ContractValidationError(f"validity_not_permitted_for_algo:{self.validity}")
        if self.validity != "DAY":
            raise ContractValidationError(f"invalid_validity:{self.validity}")
        require_aware(self.created_at, "created_at")
        require_provenance(self.provenance)
        if self.order_type in {"LIMIT", "SL"}:
            price = _decimal(self.price, "price", required=True)
            if price is None or price <= 0:
                raise ContractValidationError("limit_price_required")
        if self.order_type == "SL":
            trigger = _decimal(self.trigger_price, "trigger_price", required=True)
            if trigger is None or trigger <= 0:
                raise ContractValidationError("trigger_price_required")
        return self

    def to_oms_request(self, *, intent: str = "ENTRY") -> OmsOrderRequest:
        self.validate()
        req = OmsOrderRequest(
            client_order_id=self.identity.client_order_id,
            intent=intent,
            exchange=self.instrument.exchange,
            tradingsymbol=self.instrument.tradingsymbol,
            side=self.side,
            quantity=self.quantity,
            order_type=self.order_type,
            product=self.product,
            validity=self.validity,
            price=self.price,
            trigger_price=self.trigger_price,
            lot_size=self.instrument.lot_size,
            strategy_ref=self.candidate_id,
            metadata={
                "decision_id": self.decision_id,
                "intent_id": self.intent_id,
                "correlation_id": self.identity.correlation_id,
                "idempotency_key": self.identity.idempotency_key,
                "provenance": self.provenance,
            },
        )
        try:
            return validate_order_request(req)
        except OrderValidationError as exc:
            raise ContractValidationError(str(exc)) from exc


@dataclass(frozen=True)
class OrderRequestContract:
    identity: ClientOrderIdentity
    instrument: InstrumentIdentity
    side: str
    quantity: int
    order_type: str
    product: str
    validity: str
    created_at: datetime
    provenance: str
    price: Decimal | None = None
    trigger_price: Decimal | None = None
    market_protection: Decimal | None = None

    def validate(self) -> "OrderRequestContract":
        self.identity.validate()
        self.instrument.validate()
        ExecutionIntent(
            intent_id=self.identity.correlation_id,
            candidate_id=self.identity.correlation_id,
            decision_id=self.identity.correlation_id,
            identity=self.identity,
            instrument=self.instrument,
            side=self.side,
            quantity=self.quantity,
            order_type=self.order_type,
            product=self.product,
            created_at=self.created_at,
            provenance=self.provenance,
            price=self.price,
            trigger_price=self.trigger_price,
            validity=self.validity,
        ).validate()
        return self


@dataclass(frozen=True)
class BrokerAcknowledgement:
    identity: ClientOrderIdentity
    broker: BrokerOrderIdentity
    received_at: datetime
    provenance: str
    status: str = "ACKNOWLEDGED"

    def validate(self) -> "BrokerAcknowledgement":
        self.identity.validate()
        self.broker.validate()
        require_aware(self.received_at, "received_at")
        require_provenance(self.provenance)
        if self.status != "ACKNOWLEDGED":
            raise ContractValidationError("acknowledgement_is_not_a_fill")
        return self


@dataclass(frozen=True)
class FillEvent:
    fill_id: str
    client_order_id: str
    broker_order_id: str
    quantity: int
    price: Decimal
    filled_at: datetime
    provenance: str
    remaining_quantity: int

    def validate(self) -> "FillEvent":
        if not str(self.fill_id or "").strip():
            raise ContractValidationError("invalid_fill_id")
        if not str(self.client_order_id or "").strip() or not str(self.broker_order_id or "").strip():
            raise ContractValidationError("fill_requires_order_identities")
        _positive_int(self.quantity, "quantity")
        price = _decimal(self.price, "price", required=True)
        if price is None or price <= 0:
            raise ContractValidationError("invalid_price")
        if isinstance(self.remaining_quantity, bool) or not isinstance(self.remaining_quantity, int) or self.remaining_quantity < 0:
            raise ContractValidationError("invalid_remaining_quantity")
        require_aware(self.filled_at, "filled_at")
        require_provenance(self.provenance)
        return self


@dataclass(frozen=True)
class PositionSnapshot:
    instrument: InstrumentIdentity
    net_quantity: int
    average_price: Decimal | None
    realised_pnl: Decimal | None
    unrealised_pnl: Decimal | None
    observed_at: datetime
    provenance: str

    def validate(self) -> "PositionSnapshot":
        self.instrument.validate()
        if isinstance(self.net_quantity, bool) or not isinstance(self.net_quantity, int):
            raise ContractValidationError("invalid_net_quantity")
        require_aware(self.observed_at, "observed_at")
        require_provenance(self.provenance)
        return self


@dataclass(frozen=True)
class ReconciliationResult:
    outcome: str
    observed_at: datetime
    provenance: str
    discrepancies: tuple[str, ...] = ()
    detail: str = ""

    def validate(self) -> "ReconciliationResult":
        allowed = {"CLEAN", "DISCREPANCY", "UNKNOWN", "STALE", "RECONCILIATION_REQUIRED"}
        if self.outcome not in allowed:
            raise ContractValidationError(f"invalid_reconciliation_outcome:{self.outcome}")
        require_aware(self.observed_at, "observed_at")
        require_provenance(self.provenance)
        if self.outcome == "CLEAN" and self.discrepancies:
            raise ContractValidationError("clean_result_cannot_carry_discrepancies")
        return self


@dataclass(frozen=True)
class ExecutionRejection:
    reason: str
    rejected_at: datetime
    correlation_id: str
    stage: str
    provenance: str

    def validate(self) -> "ExecutionRejection":
        if not str(self.reason or "").strip():
            raise ContractValidationError("rejection_reason_required")
        require_aware(self.rejected_at, "rejected_at")
        if not str(self.correlation_id or "").strip():
            raise ContractValidationError("invalid_correlation_id")
        if not str(self.stage or "").strip():
            raise ContractValidationError("rejection_stage_required")
        require_provenance(self.provenance)
        return self


@dataclass(frozen=True)
class SafetyGateResult:
    allowed: bool
    reasons: tuple[str, ...]
    assessed_at: datetime
    provenance: str
    evidence: Mapping[str, Any] = field(default_factory=dict)

    def validate(self) -> "SafetyGateResult":
        require_aware(self.assessed_at, "assessed_at")
        require_provenance(self.provenance)
        if self.allowed and self.reasons:
            raise ContractValidationError("allowed_gate_cannot_carry_blockers")
        if not self.allowed and not self.reasons:
            raise ContractValidationError("refused_gate_requires_reasons")
        return self
