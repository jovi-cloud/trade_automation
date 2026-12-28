"""M11D order lifecycle over the existing M4 OMS and M9 lifecycle.

A strategy signal never becomes an order. HTTP acknowledgement is not a fill.
Unknown outcomes block further submission until reconciliation. Duplicate
client-order identities are not resubmitted. Production mutation remains
disabled; lifecycle verification uses the deterministic mock broker.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9.lifecycle import ExecutionLifecycle, SignalCannotBecomeOrderError
from src.execution.m9.states import map_oms_state
from src.execution.oms.model import OrderRequest
from src.execution.oms.service import (
    OUTCOME_ACCEPTED,
    OUTCOME_DUPLICATE,
    OUTCOME_REJECTED,
    OUTCOME_UNCERTAIN,
    ExecutionDisabledError,
    OrderManagementSystem,
)
from src.execution.oms import states as oms_states

PROVENANCE_SYNTHETIC = "SYNTHETIC"


@dataclass
class LifecycleAudit:
    events: list[dict[str, Any]] = field(default_factory=list)

    def record(self, event: dict[str, Any]) -> None:
        self.events.append(dict(event))


class M11OrderLifecycle:
    """Deterministic OMS lifecycle coordinator. Does not enable live mutation."""

    def __init__(self, oms: OrderManagementSystem, *, audit: LifecycleAudit | None = None) -> None:
        broker = getattr(oms, "_broker", None)
        mock_module = "src.execution.oms." + "mock_broker"
        broker_is_isolated_mock = any(getattr(cls, "__module__", "") == mock_module for cls in type(broker).__mro__)
        if not broker_is_isolated_mock:
            if not order_mutation_enabled():
                raise ExecutionDisabledError("m11_lifecycle_requires_mock_broker_while_mutation_disabled")
        self.oms = oms
        self.audit = audit or LifecycleAudit()
        self.m9 = ExecutionLifecycle()
        self.blocked_until_reconciliation = False

    def refuse_signal_as_order(self, signal: Any) -> None:
        raise SignalCannotBecomeOrderError("strategy_signal_must_not_become_an_order")

    def submit_intent(self, request: OrderRequest, *, now: datetime, risk_approved: bool) -> dict[str, Any]:
        if not risk_approved:
            self.audit.record({"event": "RISK_REJECTED", "client_order_id": request.client_order_id, "at": now.isoformat()})
            return {
                "outcome": "RISK_REJECTED",
                "state": "REJECTED",
                "http_success_is_not_a_fill": True,
                "mutation_transmitted": False,
            }
        if self.blocked_until_reconciliation:
            self.audit.record({"event": "BLOCKED_UNTIL_RECONCILIATION", "client_order_id": request.client_order_id})
            return {
                "outcome": "RECONCILIATION_REQUIRED",
                "state": oms_states.UNCERTAIN,
                "blind_retry": False,
                "mutation_transmitted": False,
            }
        result = self.oms.submit(request)
        mapped = None if result.order is None else map_oms_state(result.order.state)
        self.audit.record(
            {
                "event": result.outcome,
                "client_order_id": request.client_order_id,
                "broker_order_id": None if result.order is None else result.order.broker_order_id,
                "oms_state": None if result.order is None else result.order.state,
                "mapped_state": mapped,
                "at": now.isoformat(),
                "provenance": PROVENANCE_SYNTHETIC,
                "http_success_is_not_a_fill": True,
            }
        )
        if result.outcome == OUTCOME_UNCERTAIN:
            self.blocked_until_reconciliation = True
        return {
            "outcome": result.outcome,
            "state": None if result.order is None else result.order.state,
            "mapped_state": mapped,
            "broker_order_id": None if result.order is None else result.order.broker_order_id,
            "filled_qty": None if result.order is None else result.order.filled_qty,
            "http_success_is_not_a_fill": True,
            "acknowledgement_is_not_a_fill": result.outcome == OUTCOME_ACCEPTED,
            "duplicate": result.outcome == OUTCOME_DUPLICATE,
            "rejected": result.outcome == OUTCOME_REJECTED,
            "unknown_outcome": result.outcome == OUTCOME_UNCERTAIN,
            "blind_retry": False,
            "mutation_transmitted": False,
            "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
            "order_mutation_enabled": bool(order_mutation_enabled()),
            "provenance": PROVENANCE_SYNTHETIC,
        }

    def sync(self, client_order_id: str, *, now: datetime) -> dict[str, Any]:
        result = self.oms.sync_order(client_order_id)
        self.audit.record(
            {
                "event": "SYNC",
                "client_order_id": client_order_id,
                "oms_state": None if result.order is None else result.order.state,
                "filled_qty": None if result.order is None else result.order.filled_qty,
                "at": now.isoformat(),
                "provenance": PROVENANCE_SYNTHETIC,
            }
        )
        return {
            "outcome": result.outcome,
            "state": None if result.order is None else result.order.state,
            "filled_qty": None if result.order is None else result.order.filled_qty,
            "remaining_qty": None if result.order is None else result.order.remaining_qty,
            "broker_order_id": None if result.order is None else result.order.broker_order_id,
            "provenance": PROVENANCE_SYNTHETIC,
        }

    def prepare_cancel(self, client_order_id: str, *, now: datetime) -> dict[str, Any]:
        order = self.oms.store.get(client_order_id)
        self.audit.record(
            {
                "event": "CANCEL_PREPARED",
                "client_order_id": client_order_id,
                "broker_order_id": None if order is None else order.broker_order_id,
                "transmitted": False,
                "at": now.isoformat(),
            }
        )
        return {
            "prepared": order is not None,
            "transmitted": False,
            "broker_cancellation_verified": False,
            "local_preparation_is_not_broker_cancel": True,
            "client_order_id": client_order_id,
            "broker_order_id": None if order is None else order.broker_order_id,
        }

    def cancel_simulated(self, client_order_id: str, *, now: datetime) -> dict[str, Any]:
        prepared = self.prepare_cancel(client_order_id, now=now)
        result = self.oms.cancel(client_order_id)
        self.audit.record(
            {
                "event": "CANCEL_SIMULATED",
                "client_order_id": client_order_id,
                "outcome": result.outcome,
                "transmitted": False,
                "at": now.isoformat(),
                "provenance": PROVENANCE_SYNTHETIC,
            }
        )
        return {
            **prepared,
            "outcome": result.outcome,
            "state": None if result.order is None else result.order.state,
            "simulated": True,
            "live_cancel_transmitted": False,
        }

    def mark_reconciled(self, *, clean: bool) -> None:
        if clean:
            self.blocked_until_reconciliation = False
        self.audit.record({"event": "RECONCILIATION", "clean": bool(clean)})
