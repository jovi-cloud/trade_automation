"""M9 execution infrastructure.

Production execution architecture with live broker mutation remaining disabled.
A strategy signal never becomes an order. Simulated evidence is always labelled
synthetic. The Zerodha adapter refuses mutation locally before any network call.
"""

from src.execution.m9.contracts import (
    BrokerAcknowledgement,
    ClientOrderIdentity,
    ExecutionIntent,
    ExecutionRejection,
    FillEvent,
    InstrumentIdentity,
    OrderRequestContract,
    PositionSnapshot,
    ReconciliationResult,
    SafetyGateResult,
)
from src.execution.m9.disabled_zerodha_adapter import DisabledZerodhaExecutionAdapter
from src.execution.m9.readiness import build_m9_execution_view
from src.execution.m9.states import M9_STATES, map_oms_state

__all__ = [
    "BrokerAcknowledgement",
    "ClientOrderIdentity",
    "DisabledZerodhaExecutionAdapter",
    "ExecutionIntent",
    "ExecutionRejection",
    "FillEvent",
    "InstrumentIdentity",
    "M9_STATES",
    "OrderRequestContract",
    "PositionSnapshot",
    "ReconciliationResult",
    "SafetyGateResult",
    "build_m9_execution_view",
    "map_oms_state",
]
