"""M10 production-readiness architecture.

Live execution remains disabled. Static IP is assessed, not provisioned.
Read-only account observation stays separate from execution authorization.
"""

from src.execution.m10.compliance import compliance_matrix, compliance_ready, matrix_payload
from src.execution.m10.egress_monitor import inspect_static_ip_infrastructure
from src.execution.m10.ops_monitor import OpsMonitor
from src.execution.m10.owner_decisions import owner_decision_register
from src.execution.m10.pilot import build_live_pilot_package
from src.execution.m10.pretrade import evaluate_m10_pretrade_gate
from src.execution.m10.production_readiness import build_production_readiness
from src.execution.m10.readiness import build_m10_readiness_view
from src.execution.m10.recovery import recovery_procedures
from src.execution.m10.session import assess_execution_auth_lifecycle
from src.execution.m10.static_ip import assess_static_ip_readiness
from src.execution.m10.tagging import assess_tagging_readiness
from src.execution.m10.whitelist import prepare_whitelist_package

__all__ = [
    "OpsMonitor",
    "assess_execution_auth_lifecycle",
    "assess_static_ip_readiness",
    "assess_tagging_readiness",
    "build_live_pilot_package",
    "build_m10_readiness_view",
    "build_production_readiness",
    "compliance_matrix",
    "compliance_ready",
    "evaluate_m10_pretrade_gate",
    "inspect_static_ip_infrastructure",
    "matrix_payload",
    "owner_decision_register",
    "prepare_whitelist_package",
    "recovery_procedures",
]
