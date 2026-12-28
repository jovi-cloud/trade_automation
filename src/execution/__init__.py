"""Execution foundation (R1.1–R1.7): authorisation, port, ledger, broker read, validation.

REAL Kite order mutation APIs are not invoked. Paper-coupled modules (paper_adapter,
integration) are loaded lazily and are not part of the production market-data path.
R1.7 adds readiness assessment, session evidence and approval-gated live checklist.
"""

from src.execution.authorisation import (
    INTENT_ENTRY,
    INTENT_EXIT,
    ORDER_TYPE_LIMIT,
    ORDER_TYPE_MARKET,
    PRODUCT_MIS,
    PRODUCT_NRML,
    SIDE_BUY,
    SIDE_SELL,
    AuthorisationError,
    OrderAuthorisation,
    build_order_authorisation,
)
from src.execution.broker_models import (
    BROKER_ORDER_CANCELLED,
    BROKER_ORDER_COMPLETE,
    BROKER_ORDER_OPEN,
    BROKER_ORDER_REJECTED,
    BrokerOrderView,
    BrokerPositionView,
    BrokerReadSnapshot,
    BrokerTradeView,
)
from src.execution.broker_read import BrokerReadError, BrokerReadPort
from src.execution.gates import (
    REAL_EXECUTION_AVAILABLE,
    broker_execution_status,
    execution_mode,
    order_mutation_enabled,
    real_execution_refused_reason,
)
from src.execution.gateway import AdmissionBlocked, ExecutionGateway, ExecutionGatewayError
from src.execution.kite_read_provider import (
    CONN_MISSING_SESSION,
    CONN_SESSION_READY,
    AuthenticatedKiteClientProvider,
    KiteReadDependencyError,
    KiteReadStack,
    compose_kite_read_stack,
)
from src.execution.ledger import (
    STATE_ACKED,
    STATE_AUTHORISED,
    STATE_CANCELLED,
    STATE_FILLED,
    STATE_PARTIAL,
    STATE_REJECTED,
    STATE_SUBMITTED,
    STATE_UNCERTAIN,
    BrokerOrderLedger,
    BrokerOrderRecord,
    LedgerError,
)
from src.execution.mock_broker_read import MockBrokerReadClient
from src.execution.mock_kite import MockBrokerEvent, MockKiteAdapter, MockKiteError
from src.execution.port import BrokerSubmitResult, ExecutionPort
from src.execution.collector_liveness import (
    CollectorLivenessProbe,
    CollectorLivenessReport,
)
from src.execution.real_operator import (
    RealOperatorError,
    RealOperatorHealthBindings,
    RealOperatorPaths,
    RealReadOnlyOperator,
)
from src.execution.real_prerequisites import (
    PrerequisiteObservation,
    observe_real_prerequisites,
)
from src.execution.live_validation_checklist import (
    format_live_validation_checklist,
    live_validation_checklist,
)
from src.execution.read_only_readiness import ReadinessCheck, ReadinessReport, assess_read_only_readiness
from src.execution.read_only_validation_harness import (
    ReadOnlyValidationHarness,
    ValidationHarnessError,
    build_mock_validation_harness,
)
from src.execution.real_readonly_desk_host import (
    RealDeskHostError,
    RealReadOnlyDeskHost,
    RealReadOnlyDeskHostPaths,
)
from src.execution.real_readonly_feed_bindings import (
    RealReadOnlyFeedBundle,
    compose_feed_bundle,
)
from src.execution.session_evidence import SessionEvidenceRecorder
from src.execution.validation_sources import (
    RESULT_BLOCKED,
    RESULT_NOT_TESTED,
    RESULT_PASS,
    RESULT_UNKNOWN,
    SOURCE_LIVE_BROKER_READ,
    SOURCE_LIVE_MARKET_DATA,
    SOURCE_MOCK,
    SOURCE_SYNTHETIC,
)
from src.execution.real_runtime import (
    RealExecutionRuntime,
    RealRuntimeError,
    RealRuntimePrerequisites,
    RealRuntimeStatus,
    build_real_execution_runtime,
    prerequisites_from_mapping,
    real_runtime_gate_status,
)
from src.execution.reconciliation import (
    DISC_INCOMPLETE_SNAPSHOT,
    DISC_LOCAL_MISSING_FROM_BROKER,
    DISC_POSITION_MISMATCH,
    DISC_UNKNOWN_BROKER_ORDER,
    Discrepancy,
    OrderReconciliationEngine,
    ReconciliationReport,
    VerifiedRecovery,
)
from src.execution.reconciliation_schedule import (
    TRIGGER_AFTER_APPLICATION_RESTART,
    TRIGGER_AFTER_UNCERTAIN_SUBMISSION,
    TRIGGER_BEFORE_ADMISSION_AFTER_DISCREPANCY,
    TRIGGER_PERIODIC_DURING_EXECUTION,
    TRIGGER_REAL_SESSION_STARTUP,
    ReconciliationSchedulePolicy,
    paper_schedule_policy,
    real_schedule_policy,
    run_reconciliation_cycle,
    should_run_reconciliation,
)

# Paper-coupled symbols load on first access, so importing src.execution (for example the
# safety gates) never imports the paper ledger.
_LAZY_PAPER_COUPLED = {
    "PaperExecutionAdapter": "src.execution.paper_adapter",
    "PaperSubmitContext": "src.execution.paper_adapter",
    "GatewayAdmissionResult": "src.execution.integration",
    "PipelineExecutionRoute": "src.execution.integration",
    "admit_via_execution_gateway": "src.execution.integration",
}


def __getattr__(name):
    module_name = _LAZY_PAPER_COUPLED.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    import importlib

    value = getattr(importlib.import_module(module_name), name)
    globals()[name] = value
    return value


__all__ = [
    "BROKER_ORDER_CANCELLED",
    "BROKER_ORDER_COMPLETE",
    "BROKER_ORDER_OPEN",
    "BROKER_ORDER_REJECTED",
    "CONN_MISSING_SESSION",
    "CONN_SESSION_READY",
    "DISC_INCOMPLETE_SNAPSHOT",
    "DISC_LOCAL_MISSING_FROM_BROKER",
    "DISC_POSITION_MISMATCH",
    "DISC_UNKNOWN_BROKER_ORDER",
    "INTENT_ENTRY",
    "INTENT_EXIT",
    "ORDER_TYPE_LIMIT",
    "ORDER_TYPE_MARKET",
    "PRODUCT_MIS",
    "PRODUCT_NRML",
    "REAL_EXECUTION_AVAILABLE",
    "SIDE_BUY",
    "SIDE_SELL",
    "STATE_ACKED",
    "STATE_AUTHORISED",
    "STATE_CANCELLED",
    "STATE_FILLED",
    "STATE_PARTIAL",
    "STATE_REJECTED",
    "STATE_SUBMITTED",
    "STATE_UNCERTAIN",
    "TRIGGER_AFTER_APPLICATION_RESTART",
    "TRIGGER_AFTER_UNCERTAIN_SUBMISSION",
    "TRIGGER_BEFORE_ADMISSION_AFTER_DISCREPANCY",
    "TRIGGER_PERIODIC_DURING_EXECUTION",
    "TRIGGER_REAL_SESSION_STARTUP",
    "AdmissionBlocked",
    "AuthenticatedKiteClientProvider",
    "AuthorisationError",
    "BrokerOrderLedger",
    "BrokerOrderRecord",
    "BrokerOrderView",
    "BrokerPositionView",
    "BrokerReadError",
    "BrokerReadPort",
    "BrokerReadSnapshot",
    "BrokerSubmitResult",
    "BrokerTradeView",
    "Discrepancy",
    "ExecutionGateway",
    "ExecutionGatewayError",
    "ExecutionPort",
    "GatewayAdmissionResult",
    "KiteReadDependencyError",
    "KiteReadStack",
    "LedgerError",
    "MockBrokerEvent",
    "MockBrokerReadClient",
    "MockKiteAdapter",
    "MockKiteError",
    "OrderAuthorisation",
    "OrderReconciliationEngine",
    "PaperExecutionAdapter",
    "PaperSubmitContext",
    "PipelineExecutionRoute",
    "CollectorLivenessProbe",
    "CollectorLivenessReport",
    "PrerequisiteObservation",
    "RESULT_BLOCKED",
    "RESULT_NOT_TESTED",
    "RESULT_PASS",
    "RESULT_UNKNOWN",
    "ReadOnlyValidationHarness",
    "ReadinessCheck",
    "ReadinessReport",
    "RealDeskHostError",
    "RealExecutionRuntime",
    "RealOperatorError",
    "RealOperatorHealthBindings",
    "RealOperatorPaths",
    "RealReadOnlyDeskHost",
    "RealReadOnlyDeskHostPaths",
    "RealReadOnlyFeedBundle",
    "RealReadOnlyOperator",
    "RealRuntimeError",
    "RealRuntimePrerequisites",
    "RealRuntimeStatus",
    "ReconciliationReport",
    "ReconciliationSchedulePolicy",
    "SOURCE_LIVE_BROKER_READ",
    "SOURCE_LIVE_MARKET_DATA",
    "SOURCE_MOCK",
    "SOURCE_SYNTHETIC",
    "SessionEvidenceRecorder",
    "ValidationHarnessError",
    "VerifiedRecovery",
    "admit_via_execution_gateway",
    "assess_read_only_readiness",
    "broker_execution_status",
    "build_mock_validation_harness",
    "build_order_authorisation",
    "build_real_execution_runtime",
    "compose_feed_bundle",
    "compose_kite_read_stack",
    "execution_mode",
    "format_live_validation_checklist",
    "live_validation_checklist",
    "observe_real_prerequisites",
    "order_mutation_enabled",
    "paper_schedule_policy",
    "prerequisites_from_mapping",
    "real_execution_refused_reason",
    "real_runtime_gate_status",
    "real_schedule_policy",
    "run_reconciliation_cycle",
    "should_run_reconciliation",
]
