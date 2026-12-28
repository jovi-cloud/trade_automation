"""M10B emergency-stop readiness.

Local blocking is distinct from broker-side cancellation. Live cancellation
remains disabled.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.execution.gates import broker_cancel_all_enabled, order_mutation_enabled
from src.execution.m9.contracts import require_aware
from src.execution.m9.emergency import evaluate_emergency_stop, local_stop_does_not_prove_broker_cancel


@dataclass
class PreparedCancellation:
    client_order_id: str
    broker_order_id: str | None
    prepared: bool
    transmitted: bool = False


@dataclass
class M10EmergencyReport:
    admission_blocked: bool
    mutation_blocked: bool
    outstanding_orders: list[str]
    prepared_cancellations: list[PreparedCancellation] = field(default_factory=list)
    broker_cancellation_verified: bool = False
    local_flag_is_not_broker_proof: bool = True
    remaining_positions: dict[str, int] = field(default_factory=dict)
    reconciliation_status: str = "UNKNOWN"
    live_cancel_all: str = "DISABLED"

    def to_dict(self) -> dict[str, Any]:
        return {
            "admission_blocked": self.admission_blocked,
            "mutation_blocked": self.mutation_blocked,
            "outstanding_orders": list(self.outstanding_orders),
            "prepared_cancellations": [
                {
                    "client_order_id": item.client_order_id,
                    "broker_order_id": item.broker_order_id,
                    "prepared": item.prepared,
                    "transmitted": item.transmitted,
                }
                for item in self.prepared_cancellations
            ],
            "broker_cancellation_verified": self.broker_cancellation_verified,
            "local_flag_is_not_broker_proof": self.local_flag_is_not_broker_proof,
            "remaining_positions": dict(self.remaining_positions),
            "reconciliation_status": self.reconciliation_status,
            "live_cancel_all": self.live_cancel_all,
        }


def evaluate_m10_emergency_stop(
    *,
    now: datetime,
    local_stop_active: bool,
    admission_refused: bool,
    outstanding_orders: list[dict[str, Any]] | None = None,
    simulated_cancel_report: Any = None,
    broker_open_orders_after: list[str] | None = None,
    remaining_positions: dict[str, int] | None = None,
    reconciliation_status: str = "UNKNOWN",
) -> M10EmergencyReport:
    require_aware(now, "now")
    if broker_cancel_all_enabled():
        raise RuntimeError("broker_cancel_all_must_remain_disabled_in_m10")
    outstanding = list(outstanding_orders or [])
    ids = [str(item.get("client_order_id") or item.get("broker_order_id") or "") for item in outstanding]
    prepared = [
        PreparedCancellation(
            client_order_id=str(item.get("client_order_id") or ""),
            broker_order_id=item.get("broker_order_id"),
            prepared=True,
            transmitted=False,
        )
        for item in outstanding
    ]
    base = evaluate_emergency_stop(
        now=now,
        local_stop_active=local_stop_active,
        admission_refused=admission_refused,
        mutation_refused=not order_mutation_enabled(),
        simulated_cancel_report=simulated_cancel_report,
        broker_open_orders_after=broker_open_orders_after,
        remaining_positions=remaining_positions,
        reconciliation_status=reconciliation_status,
    )
    verified = bool(base.broker_cancellation_verified)
    if local_stop_active and simulated_cancel_report is None:
        verified = False
    return M10EmergencyReport(
        admission_blocked=bool(local_stop_active and admission_refused),
        mutation_blocked=True,
        outstanding_orders=[i for i in ids if i],
        prepared_cancellations=prepared if local_stop_active else [],
        broker_cancellation_verified=verified,
        local_flag_is_not_broker_proof=local_stop_does_not_prove_broker_cancel(base),
        remaining_positions=dict(remaining_positions or {}),
        reconciliation_status=reconciliation_status,
    )
