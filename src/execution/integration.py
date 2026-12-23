"""Optional pipeline integration with ExecutionGateway (R1.2).

Default trading paths leave ``execution_route=None`` and admit PAPER directly.
When a route is supplied explicitly, admissions go through OrderAuthorisation →
ExecutionGateway → adapter. There is no silent fallback to direct admit.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.execution.authorisation import (
    INTENT_ENTRY,
    SIDE_BUY,
    AuthorisationError,
    build_order_authorisation,
)
from src.execution.gateway import (
    AdmissionBlocked,
    ExecutionGateway,
    ExecutionGatewayError,
    GatewaySubmitOutcome,
)
from src.execution.ledger import (
    STATE_FILLED,
    STATE_PARTIAL,
    STATE_REJECTED,
    STATE_UNCERTAIN,
)
from src.execution.paper_adapter import PaperExecutionAdapter, PaperSubmitContext
from src.operational_risk import option_sizing as sz
from src.options_paper.service import ManualStop, OptionsPaperService, TargetInput
from src.risk.config import TradeCosts

OUTCOME_ADMITTED = "admitted"
OUTCOME_BLOCKED = "blocked"
OUTCOME_DUPLICATE = "duplicate"

REASON_RISK_SNAPSHOT_REQUIRED = "RISK_SNAPSHOT_REQUIRED"
REASON_AUTHORISATION_REFUSED = "AUTHORISATION_REFUSED"
REASON_GATEWAY_BLOCKED = "EXECUTION_GATEWAY_BLOCKED"
REASON_MOCK_NO_FULL_FILL = "MOCK_NO_FULL_FILL"
REASON_ADAPTER_REJECTED = "EXECUTION_ADAPTER_REJECTED"
REASON_UNCERTAIN = "EXECUTION_UNCERTAIN"


@dataclass
class PipelineExecutionRoute:
    """Explicit opt-in execution route. Absence preserves direct PAPER admit."""

    gateway: ExecutionGateway
    governance_registry: Any | None = None
    strategy_version_id: str | None = None
    require_governance: bool = False
    order_identification: Any | None = None


@dataclass(frozen=True)
class GatewayAdmissionResult:
    outcome: str  # admitted | blocked | duplicate
    reason_code: str | None
    reason_detail: str | None
    trade_id: str | None
    filled_qty: int
    broker_order_id: str | None
    gateway_state: str | None
    idempotent_replay: bool


def _is_paper_adapter(gateway: ExecutionGateway) -> bool:
    adapter = getattr(gateway, "_adapter", None)
    return isinstance(adapter, PaperExecutionAdapter)


def admit_via_execution_gateway(
    route: PipelineExecutionRoute,
    *,
    trace_id: str,
    decision: sz.SizingDecision,
    risk_snapshot: dict[str, Any] | None,
    selected_symbol: str,
    option_type: str,
    stop: ManualStop,
    target: TargetInput | None,
    cost_per_lot: TradeCosts,
    max_stop_age_seconds: int | None,
    now: datetime,
    paper_ledger: OptionsPaperService,
    instrument_token: int | None = None,
) -> GatewayAdmissionResult:
    """Authorise and submit an ENTRY through the gateway. Never falls back to direct admit."""
    if risk_snapshot is None:
        return GatewayAdmissionResult(
            outcome=OUTCOME_BLOCKED,
            reason_code=REASON_RISK_SNAPSHOT_REQUIRED,
            reason_detail="Gateway route requires an immutable risk_snapshot",
            trade_id=None,
            filled_qty=0,
            broker_order_id=None,
            gateway_state=None,
            idempotent_replay=False,
        )
    if not decision.approved:
        return GatewayAdmissionResult(
            outcome=OUTCOME_BLOCKED,
            reason_code=decision.reason_code,
            reason_detail=decision.reason_detail,
            trade_id=None,
            filled_qty=0,
            broker_order_id=None,
            gateway_state=None,
            idempotent_replay=False,
        )

    if route.require_governance or route.governance_registry is not None:
        if route.governance_registry is None or not route.strategy_version_id:
            return GatewayAdmissionResult(
                outcome=OUTCOME_BLOCKED,
                reason_code="GOVERNANCE_UNAPPROVED",
                reason_detail="Strategy governance version required for gateway admission",
                trade_id=None,
                filled_qty=0,
                broker_order_id=None,
                gateway_state=None,
                idempotent_replay=False,
            )
        try:
            route.governance_registry.assert_live_eligible(route.strategy_version_id)
        except Exception as error:  # noqa: BLE001
            return GatewayAdmissionResult(
                outcome=OUTCOME_BLOCKED,
                reason_code="GOVERNANCE_UNAPPROVED",
                reason_detail=str(error),
                trade_id=None,
                filled_qty=0,
                broker_order_id=None,
                gateway_state=None,
                idempotent_replay=False,
            )

    try:
        auth = build_order_authorisation(
            decision=decision,
            risk_snapshot=risk_snapshot,
            contract_id=f"NFO:{selected_symbol}",
            intent_type=INTENT_ENTRY,
            side=SIDE_BUY,
            trace_id=trace_id,
            instrument_token=instrument_token,
            created_at=now,
            order_identification=route.order_identification,
        )
    except AuthorisationError as error:
        return GatewayAdmissionResult(
            outcome=OUTCOME_BLOCKED,
            reason_code=REASON_AUTHORISATION_REFUSED,
            reason_detail=str(error),
            trade_id=None,
            filled_qty=0,
            broker_order_id=None,
            gateway_state=None,
            idempotent_replay=False,
        )

    gateway = route.gateway
    if _is_paper_adapter(gateway):
        adapter: PaperExecutionAdapter = gateway._adapter  # type: ignore[attr-defined]
        adapter.bind(
            PaperSubmitContext(
                service=paper_ledger,
                decision=decision,
                entry_time=now,
                stop=stop,
                target=target,
                cost_per_lot=cost_per_lot,
                option_type=option_type,
                max_stop_age_seconds=max_stop_age_seconds,
            )
        )

    try:
        outcome: GatewaySubmitOutcome = gateway.submit(auth, now=now)
    except AdmissionBlocked as error:
        return GatewayAdmissionResult(
            outcome=OUTCOME_BLOCKED,
            reason_code=REASON_GATEWAY_BLOCKED,
            reason_detail=str(error),
            trade_id=None,
            filled_qty=0,
            broker_order_id=None,
            gateway_state=STATE_UNCERTAIN,
            idempotent_replay=False,
        )
    except ExecutionGatewayError as error:
        return GatewayAdmissionResult(
            outcome=OUTCOME_BLOCKED,
            reason_code=REASON_AUTHORISATION_REFUSED,
            reason_detail=str(error),
            trade_id=None,
            filled_qty=0,
            broker_order_id=None,
            gateway_state=None,
            idempotent_replay=False,
        )

    record = outcome.record
    state = record.state
    filled = int(record.filled_qty)
    broker_id = record.broker_order_id

    if outcome.idempotent_replay:
        if state == STATE_FILLED and (
            _is_paper_adapter(gateway) or filled == decision.quantity
        ):
            return GatewayAdmissionResult(
                outcome=OUTCOME_DUPLICATE,
                reason_code="DUPLICATE_CANDIDATE",
                reason_detail="Gateway idempotent replay; adapter not called again",
                trade_id=broker_id if _is_paper_adapter(gateway) else None,
                filled_qty=filled,
                broker_order_id=broker_id,
                gateway_state=state,
                idempotent_replay=True,
            )
        return GatewayAdmissionResult(
            outcome=OUTCOME_BLOCKED,
            reason_code=REASON_GATEWAY_BLOCKED,
            reason_detail=f"idempotent_replay_state={state}",
            trade_id=None,
            filled_qty=filled,
            broker_order_id=broker_id,
            gateway_state=state,
            idempotent_replay=True,
        )

    if state == STATE_UNCERTAIN:
        return GatewayAdmissionResult(
            outcome=OUTCOME_BLOCKED,
            reason_code=REASON_UNCERTAIN,
            reason_detail=record.broker_payload.get("detail")
            if isinstance(record.broker_payload, dict)
            else "execution_uncertain",
            trade_id=None,
            filled_qty=0,
            broker_order_id=broker_id,
            gateway_state=state,
            idempotent_replay=False,
        )

    if state == STATE_REJECTED:
        detail = ""
        if isinstance(record.broker_payload, dict):
            detail = str(record.broker_payload.get("detail") or "")
        # Preserve PAPER duplicate semantics when admit refused as duplicate.
        if detail.startswith("paper_admit_refused:DUPLICATE"):
            return GatewayAdmissionResult(
                outcome=OUTCOME_DUPLICATE,
                reason_code="DUPLICATE_CANDIDATE",
                reason_detail=detail,
                trade_id=None,
                filled_qty=0,
                broker_order_id=None,
                gateway_state=state,
                idempotent_replay=False,
            )
        return GatewayAdmissionResult(
            outcome=OUTCOME_BLOCKED,
            reason_code=REASON_ADAPTER_REJECTED,
            reason_detail=detail or "adapter_rejected",
            trade_id=None,
            filled_qty=0,
            broker_order_id=broker_id,
            gateway_state=state,
            idempotent_replay=False,
        )

    if state == STATE_PARTIAL:
        return GatewayAdmissionResult(
            outcome=OUTCOME_BLOCKED,
            reason_code=REASON_MOCK_NO_FULL_FILL,
            reason_detail=f"partial_fill_qty={filled}; full admission requires filled_qty={decision.quantity}",
            trade_id=None,
            filled_qty=filled,
            broker_order_id=broker_id,
            gateway_state=state,
            idempotent_replay=False,
        )

    if state == STATE_FILLED:
        if _is_paper_adapter(gateway):
            # PAPER trade already created inside PaperExecutionAdapter.
            return GatewayAdmissionResult(
                outcome=OUTCOME_ADMITTED,
                reason_code=sz.APPROVED,
                reason_detail="Admitted to options paper ledger via ExecutionGateway",
                trade_id=broker_id,
                filled_qty=filled,
                broker_order_id=broker_id,
                gateway_state=state,
                idempotent_replay=False,
            )
        # Mock (or non-paper) full fill: record execution without inventing a PAPER position.
        if filled != decision.quantity:
            return GatewayAdmissionResult(
                outcome=OUTCOME_BLOCKED,
                reason_code=REASON_MOCK_NO_FULL_FILL,
                reason_detail=f"filled_qty={filled} != authorised={decision.quantity}",
                trade_id=None,
                filled_qty=filled,
                broker_order_id=broker_id,
                gateway_state=state,
                idempotent_replay=False,
            )
        return GatewayAdmissionResult(
            outcome=OUTCOME_ADMITTED,
            reason_code=sz.APPROVED,
            reason_detail=f"Mock execution FILLED broker_order_id={broker_id}",
            trade_id=None,
            filled_qty=filled,
            broker_order_id=broker_id,
            gateway_state=state,
            idempotent_replay=False,
        )

    return GatewayAdmissionResult(
        outcome=OUTCOME_BLOCKED,
        reason_code=REASON_ADAPTER_REJECTED,
        reason_detail=f"unhandled_gateway_state={state}",
        trade_id=None,
        filled_qty=filled,
        broker_order_id=broker_id,
        gateway_state=state,
        idempotent_replay=False,
    )
