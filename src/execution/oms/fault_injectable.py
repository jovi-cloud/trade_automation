"""Fault-injectable simulated broker for M9.

All evidence is labelled SYNTHETIC. This module never talks to Zerodha and
never presents simulated values as genuine account or market data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable

from src.execution.oms.broker import BrokerAck, BrokerOrderPayload
from src.execution.oms.mock_broker import (
    ACCEPT_PENDING,
    REJECT,
    TIMEOUT_AFTER_ACCEPT,
    TIMEOUT_BEFORE_ACCEPT,
    TRANSPORT_AFTER_ACCEPT,
    Behaviour,
    DeterministicMockBroker,
)

PROVENANCE = "SYNTHETIC"
LABEL = "SIMULATED_BROKER_EVIDENCE"

SCENARIO_NORMAL_ACK = "normal_acknowledgement"
SCENARIO_IMMEDIATE_REJECTION = "immediate_rejection"
SCENARIO_DELAYED_ACK = "delayed_acknowledgement"
SCENARIO_SUBMISSION_TIMEOUT = "submission_timeout"
SCENARIO_DUPLICATE_ACK = "duplicate_acknowledgement"
SCENARIO_PARTIAL_FILL = "partial_fill"
SCENARIO_MULTIPLE_PARTIAL_FILLS = "multiple_partial_fills"
SCENARIO_COMPLETE_FILL = "complete_fill"
SCENARIO_CANCEL_ACK = "cancellation_acknowledgement"
SCENARIO_CANCEL_REJECTION = "cancellation_rejection"
SCENARIO_UNKNOWN_OUTCOME = "unknown_broker_outcome"
SCENARIO_CONNECTION_INTERRUPTION = "connection_interruption"
SCENARIO_OUT_OF_ORDER_STATUS = "out_of_order_status_updates"
SCENARIO_DUPLICATE_FILL = "duplicate_fill_events"
SCENARIO_POSITION_DISCREPANCY = "internal_broker_position_discrepancy"

ALL_SCENARIOS = (
    SCENARIO_NORMAL_ACK,
    SCENARIO_IMMEDIATE_REJECTION,
    SCENARIO_DELAYED_ACK,
    SCENARIO_SUBMISSION_TIMEOUT,
    SCENARIO_DUPLICATE_ACK,
    SCENARIO_PARTIAL_FILL,
    SCENARIO_MULTIPLE_PARTIAL_FILLS,
    SCENARIO_COMPLETE_FILL,
    SCENARIO_CANCEL_ACK,
    SCENARIO_CANCEL_REJECTION,
    SCENARIO_UNKNOWN_OUTCOME,
    SCENARIO_CONNECTION_INTERRUPTION,
    SCENARIO_OUT_OF_ORDER_STATUS,
    SCENARIO_DUPLICATE_FILL,
    SCENARIO_POSITION_DISCREPANCY,
)


@dataclass(frozen=True)
class SimulatedEvidence:
    scenario: str
    provenance: str = PROVENANCE
    label: str = LABEL
    detail: str = ""
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario": self.scenario,
            "provenance": self.provenance,
            "label": self.label,
            "detail": self.detail,
            "payload": dict(self.payload),
            "genuine": False,
        }


class FaultInjectableSimulatedBroker(DeterministicMockBroker):
    """Deterministic mock broker with explicit M9 fault scenarios."""

    def __init__(self, *, clock: Callable[[], datetime] | None = None, id_prefix: str = "SIM") -> None:
        super().__init__(clock=clock, id_prefix=id_prefix)
        self.scenario = SCENARIO_NORMAL_ACK
        self.evidence: list[SimulatedEvidence] = []
        self._duplicate_acks: dict[str, BrokerAck] = {}

    def prepare(self, scenario: str) -> None:
        if scenario not in ALL_SCENARIOS:
            raise ValueError(f"unknown_simulated_scenario:{scenario}")
        self.scenario = scenario
        if scenario == SCENARIO_IMMEDIATE_REJECTION:
            self.script_submit(Behaviour(REJECT, "simulated_immediate_rejection"))
        elif scenario == SCENARIO_DELAYED_ACK:
            self.script_submit(ACCEPT_PENDING)
        elif scenario == SCENARIO_SUBMISSION_TIMEOUT:
            self.script_submit(TIMEOUT_BEFORE_ACCEPT)
        elif scenario == SCENARIO_UNKNOWN_OUTCOME:
            self.script_submit(TIMEOUT_AFTER_ACCEPT)
        elif scenario == SCENARIO_CONNECTION_INTERRUPTION:
            self.script_submit(TRANSPORT_AFTER_ACCEPT)
        elif scenario == SCENARIO_CANCEL_REJECTION:
            self.script_cancel(REJECT)
        elif scenario == SCENARIO_CANCEL_ACK:
            self.cancel_completes_immediately = True
        self._note(scenario, "scenario_prepared")

    def submit(self, payload: BrokerOrderPayload) -> BrokerAck:
        ack = super().submit(payload)
        if self.scenario == SCENARIO_DUPLICATE_ACK:
            self._duplicate_acks[payload.tag] = ack
            self._note(self.scenario, "duplicate_ack_armed", {"broker_order_id": ack.broker_order_id})
        self._note(self.scenario, "submit", {"broker_order_id": ack.broker_order_id, "tag": payload.tag})
        return ack

    def duplicate_acknowledgement(self, tag: str) -> BrokerAck:
        ack = self._duplicate_acks.get(tag)
        if ack is None:
            raise RuntimeError("duplicate_ack_not_armed")
        self._note(SCENARIO_DUPLICATE_ACK, "duplicate_acknowledgement", {"broker_order_id": ack.broker_order_id})
        return ack

    def apply_partial_fill(self, broker_order_id: str, quantity: int, price: Decimal | str) -> SimulatedEvidence:
        trade = self.fill(broker_order_id, quantity, price)
        return self._note(
            SCENARIO_PARTIAL_FILL,
            "partial_fill",
            {"trade_id": trade.trade_id, "quantity": trade.quantity, "price": str(trade.price)},
        )

    def apply_complete_fill(self, broker_order_id: str, price: Decimal | str) -> SimulatedEvidence:
        order = next(o for o in self.fetch_orders() if o.broker_order_id == broker_order_id)
        remaining = int(order.quantity) - int(order.filled_quantity)
        trade = self.fill(broker_order_id, remaining, price)
        return self._note(
            SCENARIO_COMPLETE_FILL,
            "complete_fill",
            {"trade_id": trade.trade_id, "quantity": trade.quantity, "price": str(trade.price)},
        )

    def inject_duplicate_fill(self, broker_order_id: str, trade_id: str, quantity: int, price: Decimal | str) -> SimulatedEvidence:
        existing = [t for t in self.fetch_order_trades(broker_order_id) if t.trade_id == trade_id]
        if not existing:
            raise RuntimeError("duplicate_fill_requires_existing_trade")
        with self._lock:
            order = self._orders[broker_order_id]
            order.trades.append(existing[0])
        return self._note(
            SCENARIO_DUPLICATE_FILL,
            "duplicate_fill_injected",
            {"trade_id": trade_id, "quantity": int(quantity), "price": str(price)},
        )

    def inject_out_of_order_status(self, broker_order_id: str) -> SimulatedEvidence:
        history = list(self.fetch_order_history(broker_order_id))
        history.reverse()
        return self._note(
            SCENARIO_OUT_OF_ORDER_STATUS,
            "history_reversed_for_consumer",
            {"count": len(history), "statuses": [h.status for h in history]},
        )

    def labelled_positions(self) -> dict[str, Any]:
        net = {f"{ex}:{sym}": qty for (ex, sym), qty in self.net_positions().items()}
        return {"provenance": PROVENANCE, "label": LABEL, "genuine": False, "positions": net}

    def _note(self, scenario: str, detail: str, payload: dict[str, Any] | None = None) -> SimulatedEvidence:
        item = SimulatedEvidence(scenario=scenario, detail=detail, payload=payload or {})
        self.evidence.append(item)
        return item


def assert_synthetic(evidence: SimulatedEvidence | dict[str, Any]) -> None:
    payload = evidence.to_dict() if isinstance(evidence, SimulatedEvidence) else dict(evidence)
    if payload.get("provenance") != PROVENANCE or payload.get("genuine") is True:
        raise RuntimeError("simulated_evidence_must_remain_synthetic")
