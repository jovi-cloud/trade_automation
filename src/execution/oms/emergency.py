"""Emergency cancel-all through the OMS (separately gated).

Cancels every open OMS order with the normal ``OrderManagementSystem.cancel`` path (admission, central rate
limiter, deadline, UNCERTAIN handling), so emergency cancels are rate-limited and audited like any other request.
Against anything but the local simulated broker it refuses unless ``gates.broker_cancel_all_enabled()``, which is
False and additionally requires order mutation to be enabled.

It never flattens positions: closing a position is an EXIT order that needs an explicit decision, and an
unreachable broker makes both cancels and exits uncertain. The report lists what was cancelled, what is pending or
uncertain, what was refused, and which positions remain open, so the operator can act on the broker terminal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from src.execution import gates
from src.execution.oms import states as S
from src.execution.oms.mock_broker import DeterministicMockBroker

STATUS_COMPLETED = "COMPLETED"
STATUS_INCOMPLETE = "INCOMPLETE"
STATUS_DISABLED = "DISABLED"


@dataclass
class CancelAllReport:
    status: str
    cancelled: list[str] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    uncertain: list[str] = field(default_factory=list)
    refused: dict[str, str] = field(default_factory=dict)
    open_positions: dict[str, int] = field(default_factory=dict)
    detail: str = ""


def cancel_all_open(oms: Any, *, operator: str, reason: str, audit_store: Any = None,
                    now: datetime | None = None) -> CancelAllReport:
    if not operator.strip() or not reason.strip():
        raise ValueError("operator_and_reason_required")
    broker = getattr(oms, "_broker", None)
    if not isinstance(broker, DeterministicMockBroker) and not gates.broker_cancel_all_enabled():
        report = CancelAllReport(STATUS_DISABLED, detail="broker_cancel_all_disabled: no broker request was sent")
        _audit(audit_store, report, operator, reason, now)
        return report

    report = CancelAllReport(STATUS_COMPLETED)
    for order in oms.store.list_orders(S.OPEN_STATES):
        cid = order.client_order_id
        result = oms.cancel(cid)
        final = result.order.state if result.order is not None else order.state
        if final == S.CANCELLED:
            report.cancelled.append(cid)
        elif final in (S.EXPIRED, S.REJECTED, S.FILLED):
            report.refused[cid] = f"terminal:{final}"
        elif final == S.PENDING_CANCEL:
            report.pending.append(cid)
        elif final == S.UNCERTAIN:
            report.uncertain.append(cid)
        else:
            report.refused[cid] = result.reason or result.outcome
    report.open_positions = {f"{p.exchange}:{p.tradingsymbol}": p.net_qty for p in oms.store.positions() if p.net_qty}
    if report.pending or report.uncertain or any(not r.startswith("terminal:") for r in report.refused.values()):
        report.status = STATUS_INCOMPLETE
    _audit(audit_store, report, operator, reason, now)
    return report


def _audit(store: Any, report: CancelAllReport, operator: str, reason: str, now: datetime | None) -> None:
    if store is None:
        return
    at = now or datetime.now(timezone.utc)
    store.append_event(
        event_type="COMPLIANCE_DECISION", source="oms_emergency", actor=operator,
        correlation_id=f"cancel-all-{at.isoformat()}", occurred_at=at,
        payload={"control": "EMERGENCY_CANCEL_ALL", "allowed": report.status != STATUS_DISABLED,
                 "status": report.status, "reason": reason[:200], "cancelled": len(report.cancelled),
                 "pending": len(report.pending), "uncertain": len(report.uncertain), "refused": len(report.refused),
                 "open_positions": len(report.open_positions), "detail": report.detail},
    )
