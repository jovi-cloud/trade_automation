"""PAPER execution adapter (R1.1).

Wraps existing OptionsPaperService.admit without rewriting PAPER services.
Does not place broker orders.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from src.execution.authorisation import INTENT_ENTRY, INTENT_EXIT, OrderAuthorisation
from src.execution.ledger import STATE_FILLED, STATE_REJECTED
from src.execution.port import BrokerSubmitResult
from src.operational_risk import option_sizing as sz
from src.options_paper.service import ManualStop, OptionsPaperService, TargetInput
from src.risk.config import TradeCosts


@dataclass
class PaperSubmitContext:
    """Bound PAPER admission inputs for an ENTRY authorisation submit."""

    service: OptionsPaperService
    decision: sz.SizingDecision
    entry_time: datetime
    stop: ManualStop
    target: TargetInput | None
    cost_per_lot: TradeCosts
    option_type: str
    max_stop_age_seconds: int | None


class PaperExecutionAdapter:
    """Routes authorised ENTRY intents into the existing PAPER journal."""

    def __init__(self, context: PaperSubmitContext | None = None) -> None:
        self._context = context
        self.submit_calls: list[OrderAuthorisation] = []

    @property
    def name(self) -> str:
        return "PaperExecutionAdapter"

    def bind(self, context: PaperSubmitContext) -> None:
        self._context = context

    def submit(self, auth: OrderAuthorisation) -> BrokerSubmitResult:
        # Expiry / fingerprint checks are enforced by ExecutionGateway before submit.
        self.submit_calls.append(auth)
        if auth.intent_type == INTENT_EXIT:
            # R1.1: EXIT through PAPER mark/exit remains on OptionsPaperService.mark;
            # adapter records a synthetic filled exit intent acknowledgement only when
            # explicitly extended. For now EXIT via this adapter is refused.
            return BrokerSubmitResult(
                state=STATE_REJECTED,
                detail="paper_adapter_exit_not_via_admit",
                raw={"intent_type": INTENT_EXIT},
            )
        if auth.intent_type != INTENT_ENTRY:
            return BrokerSubmitResult(
                state=STATE_REJECTED,
                detail="paper_adapter_unsupported_intent",
                raw={"intent_type": auth.intent_type},
            )
        ctx = self._context
        if ctx is None:
            return BrokerSubmitResult(
                state=STATE_REJECTED,
                detail="paper_submit_context_missing",
            )
        if ctx.decision.candidate_id != auth.candidate_id:
            return BrokerSubmitResult(
                state=STATE_REJECTED,
                detail="paper_context_decision_mismatch",
            )
        if ctx.decision.quantity != auth.quantity or ctx.decision.lots != auth.lots:
            return BrokerSubmitResult(
                state=STATE_REJECTED,
                detail="paper_context_quantity_mismatch",
            )

        ok, code, trade_id = ctx.service.admit(
            auth.trace_id,
            ctx.decision,
            entry_time=ctx.entry_time,
            stop=ctx.stop,
            target=ctx.target,
            cost_per_lot=ctx.cost_per_lot,
            option_type=ctx.option_type,
            max_stop_age_seconds=ctx.max_stop_age_seconds,
            risk_snapshot=dict(auth.risk_snapshot),
        )
        if not ok:
            return BrokerSubmitResult(
                state=STATE_REJECTED,
                detail=f"paper_admit_refused:{code}",
                raw={"reason_code": code},
            )
        entry = Decimal(str(ctx.decision.trace.get("entry_premium")))
        return BrokerSubmitResult(
            state=STATE_FILLED,
            broker_order_id=trade_id,
            filled_qty=auth.quantity,
            average_fill_price=entry,
            detail="paper_admitted",
            raw={"trade_id": trade_id, "execution": "PAPER"},
        )

    def reconcile(self, client_order_id: str) -> BrokerSubmitResult | None:
        return None
