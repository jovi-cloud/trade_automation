"""M9 execution lifecycle.

Separates strategy signal, candidate, risk approval, execution intent, broker
order, acknowledgement, fill, position and reconciliation. A strategy signal
never automatically becomes an order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9 import states as S
from src.execution.m9.audit import LifecycleAuditLog, TransitionRecord
from src.execution.m9.contracts import (
    ContractValidationError,
    ExecutionIntent,
    ExecutionRejection,
    RiskDecision,
    StrategySignal,
    TradeCandidate,
    require_aware,
)
from src.execution.m9.states import InvalidM9TransitionError, assert_transition


@dataclass
class LifecycleOrder:
    order_id: str
    state: str
    signal: StrategySignal
    candidate: TradeCandidate | None = None
    risk: RiskDecision | None = None
    intent: ExecutionIntent | None = None
    filled_quantity: int = 0
    rejection_reason: str = ""
    history: list[str] = field(default_factory=list)


class SignalCannotBecomeOrderError(RuntimeError):
    """Raised when a caller tries to submit a strategy signal as an order."""


class ExecutionLifecycle:
    def __init__(self, audit: LifecycleAuditLog | None = None) -> None:
        self._audit = audit or LifecycleAuditLog()
        self._orders: dict[str, LifecycleOrder] = {}

    @property
    def audit(self) -> LifecycleAuditLog:
        return self._audit

    def create_from_signal(self, signal: StrategySignal, *, now: datetime) -> LifecycleOrder:
        signal.validate()
        require_aware(now, "now")
        order = LifecycleOrder(order_id=signal.signal_id, state=S.CREATED, signal=signal, history=[S.CREATED])
        self._orders[order.order_id] = order
        self._record(order, previous="", new=S.CREATED, trigger="signal_created", source="strategy", now=now, validation="ok")
        return order

    def submit_signal_as_order(self, signal: StrategySignal) -> None:
        signal.validate()
        raise SignalCannotBecomeOrderError("strategy_signal_must_not_become_an_order")

    def attach_candidate(self, order_id: str, candidate: TradeCandidate, *, now: datetime) -> LifecycleOrder:
        order = self._require(order_id)
        candidate.validate()
        if candidate.signal_id != order.signal.signal_id:
            raise ContractValidationError("candidate_signal_mismatch")
        self._transition(order, S.VALIDATING, trigger="candidate_created", source="evaluator", now=now)
        order.candidate = candidate
        return order

    def apply_risk(self, order_id: str, decision: RiskDecision, *, now: datetime) -> LifecycleOrder:
        order = self._require(order_id)
        decision.validate()
        if order.candidate is None or decision.candidate_id != order.candidate.candidate_id:
            raise ContractValidationError("risk_candidate_mismatch")
        order.risk = decision
        if not decision.approved:
            order.rejection_reason = decision.reason
            self._transition(order, S.REJECTED, trigger="risk_rejected", source="risk_engine", now=now, rejection=decision.reason)
            return order
        self._transition(order, S.READY, trigger="risk_approved", source="risk_engine", now=now)
        return order

    def attach_intent(self, order_id: str, intent: ExecutionIntent, *, now: datetime) -> LifecycleOrder:
        order = self._require(order_id)
        intent.validate()
        if order.risk is None or not order.risk.approved:
            raise ContractValidationError("intent_requires_risk_approval")
        if intent.decision_id != order.risk.decision_id:
            raise ContractValidationError("intent_decision_mismatch")
        order.intent = intent
        self._record(order, previous=order.state, new=order.state, trigger="intent_constructed", source="execution", now=now, validation="ok")
        return order

    def mark_submission_pending(self, order_id: str, *, now: datetime) -> LifecycleOrder:
        order = self._require(order_id)
        if order.intent is None:
            raise ContractValidationError("submission_requires_intent")
        if REAL_EXECUTION_AVAILABLE or order_mutation_enabled():
            # Even if gates were flipped elsewhere, this coordinator still refuses
            # live mutation. Live enablement is a later owner authorization.
            raise ContractValidationError("m9_live_mutation_not_authorized")
        self._transition(order, S.SUBMISSION_PENDING, trigger="submit_requested", source="oms", now=now)
        return order

    def apply_mapped_state(self, order_id: str, new_state: str, *, trigger: str, now: datetime, rejection: str = "") -> LifecycleOrder:
        order = self._require(order_id)
        if new_state == S.ACKNOWLEDGED:
            self._transition(order, S.ACKNOWLEDGED, trigger=trigger, source="broker", now=now)
            self._transition(order, S.OPEN, trigger="ack_opened", source="oms", now=now)
            return order
        self._transition(order, new_state, trigger=trigger, source="oms", now=now, rejection=rejection)
        return order

    def apply_fill(self, order_id: str, quantity: int, *, order_quantity: int, now: datetime) -> LifecycleOrder:
        order = self._require(order_id)
        if quantity <= 0:
            raise ContractValidationError("fill_quantity_must_be_positive")
        new_filled = order.filled_quantity + int(quantity)
        if new_filled > order_quantity:
            raise ContractValidationError("fill_exceeds_order_quantity")
        order.filled_quantity = new_filled
        target = S.FILLED if new_filled == order_quantity else S.PARTIALLY_FILLED
        self._transition(order, target, trigger="fill_applied", source="broker_trade", now=now)
        return order

    def mark_unknown(self, order_id: str, *, now: datetime, reason: str) -> LifecycleOrder:
        order = self._require(order_id)
        self._transition(order, S.UNKNOWN, trigger="unknown_outcome", source="oms", now=now, rejection=reason)
        self._transition(order, S.RECONCILIATION_REQUIRED, trigger="unknown_requires_reconciliation", source="oms", now=now, rejection=reason)
        return order

    def get(self, order_id: str) -> LifecycleOrder:
        return self._require(order_id)

    def rejection(self, order_id: str, *, now: datetime) -> ExecutionRejection:
        order = self._require(order_id)
        return ExecutionRejection(
            reason=order.rejection_reason or "rejected",
            rejected_at=now,
            correlation_id=order.order_id,
            stage=order.state,
            provenance=order.signal.provenance,
        ).validate()

    def _require(self, order_id: str) -> LifecycleOrder:
        order = self._orders.get(order_id)
        if order is None:
            raise KeyError(order_id)
        return order

    def _transition(
        self,
        order: LifecycleOrder,
        new_state: str,
        *,
        trigger: str,
        source: str,
        now: datetime,
        rejection: str = "",
    ) -> None:
        previous = order.state
        try:
            assert_transition(previous, new_state)
        except InvalidM9TransitionError:
            raise
        order.state = new_state
        order.history.append(new_state)
        if rejection:
            order.rejection_reason = rejection
        self._record(
            order,
            previous=previous,
            new=new_state,
            trigger=trigger,
            source=source,
            now=now,
            validation="ok",
            rejection=rejection,
        )

    def _record(
        self,
        order: LifecycleOrder,
        *,
        previous: str,
        new: str,
        trigger: str,
        source: str,
        now: datetime,
        validation: str,
        rejection: str = "",
    ) -> None:
        self._audit.append(
            TransitionRecord(
                event_id=f"{order.order_id}:{len(self._audit.records()) + 1}",
                order_id=order.order_id,
                previous_state=previous,
                new_state=new,
                timestamp=require_aware(now, "now"),
                trigger=trigger,
                source=source,
                validation_result=validation,
                rejection_reason=rejection,
                correlation_id=order.order_id,
            )
        )
