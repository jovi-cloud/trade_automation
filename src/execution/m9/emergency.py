"""M9 emergency-stop architecture.

A local stop flag is never proof that broker-side orders were cancelled.
Live cancel-all remains disabled. Simulated broker responses only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.execution.gates import broker_cancel_all_enabled, order_mutation_enabled
from src.execution.m9.contracts import require_aware
from src.execution.oms.emergency import STATUS_DISABLED, cancel_all_open


@dataclass
class EmergencyStopReport:
    admission_blocked: bool
    mutation_blocked: bool
    cancel_requested: bool
    broker_cancellation_verified: bool
    reconciliation_status: str
    local_flag_is_not_broker_proof: bool = True
    detail: str = ""
    remaining_orders: list[str] = field(default_factory=list)
    remaining_positions: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "admission_blocked": self.admission_blocked,
            "mutation_blocked": self.mutation_blocked,
            "cancel_requested": self.cancel_requested,
            "broker_cancellation_verified": self.broker_cancellation_verified,
            "reconciliation_status": self.reconciliation_status,
            "local_flag_is_not_broker_proof": self.local_flag_is_not_broker_proof,
            "detail": self.detail,
            "remaining_orders": list(self.remaining_orders),
            "remaining_positions": dict(self.remaining_positions),
        }


def evaluate_emergency_stop(
    *,
    now: datetime,
    local_stop_active: bool,
    admission_refused: bool,
    mutation_refused: bool,
    simulated_cancel_report: Any = None,
    broker_open_orders_after: list[str] | None = None,
    remaining_positions: dict[str, int] | None = None,
    reconciliation_status: str = "UNKNOWN",
) -> EmergencyStopReport:
    require_aware(now, "now")
    cancel_requested = False
    verified = False
    detail = "emergency_stop_clear" if not local_stop_active else "local_emergency_stop_active"
    if local_stop_active:
        # Cancel may be requested only in a future authorized mode.
        if simulated_cancel_report is not None:
            cancel_requested = True
            status = getattr(simulated_cancel_report, "status", None) or (
                simulated_cancel_report.get("status") if isinstance(simulated_cancel_report, dict) else None
            )
            verified = status == "COMPLETED" and not (broker_open_orders_after or [])
        else:
            detail = "local_stop_is_not_proof_of_broker_cancellation"
            verified = False
    return EmergencyStopReport(
        admission_blocked=bool(local_stop_active and admission_refused),
        mutation_blocked=bool(mutation_refused or not order_mutation_enabled()),
        cancel_requested=cancel_requested,
        broker_cancellation_verified=verified,
        reconciliation_status=reconciliation_status,
        detail=detail,
        remaining_orders=list(broker_open_orders_after or []),
        remaining_positions=dict(remaining_positions or {}),
    )


def request_simulated_cancel_all(oms: Any, *, operator: str, reason: str, now: datetime) -> Any:
    """Uses the existing OMS cancel-all path. Non-mock brokers remain refused."""
    require_aware(now, "now")
    if broker_cancel_all_enabled():
        raise RuntimeError("broker_cancel_all_must_remain_disabled_in_m9")
    return cancel_all_open(oms, operator=operator, reason=reason, now=now)


def local_stop_does_not_prove_broker_cancel(report: EmergencyStopReport) -> bool:
    if report.broker_cancellation_verified and report.detail == "local_stop_is_not_proof_of_broker_cancellation":
        return False
    return report.local_flag_is_not_broker_proof is True
