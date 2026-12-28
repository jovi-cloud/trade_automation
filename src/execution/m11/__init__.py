"""M11 execution infrastructure.

Authentication, static-IP, adapter, lifecycle, reconciliation, monitoring, risk,
emergency-stop and recovery are implemented while live broker mutation remains
disabled. Successful authentication never enables execution.
"""

from src.execution.m11.adapter import ProductionZerodhaOrderAdapter
from src.execution.m11.auth import ExecutionAuthController, assess_execution_authentication
from src.execution.m11.emergency import PersistentEmergencyStop
from src.execution.m11.readiness import build_m11_execution_view
from src.execution.m11.risk_gate import evaluate_m11_risk_gate
from src.execution.m11.static_ip import assess_m11_static_ip

__all__ = [
    "ExecutionAuthController",
    "PersistentEmergencyStop",
    "ProductionZerodhaOrderAdapter",
    "assess_execution_authentication",
    "assess_m11_static_ip",
    "build_m11_execution_view",
    "evaluate_m11_risk_gate",
]
