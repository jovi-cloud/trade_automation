"""Consolidated desk report. This is not an order or an entry signal."""

from dataclasses import dataclass
from datetime import date, datetime

STATUS_COMPLETED = "COMPLETED"
STATUS_PARTIAL = "PARTIAL"
STATUS_FAILED = "FAILED"

EXECUTION_COMPLETED = "COMPLETED"
EXECUTION_FAILED = "FAILED"
EXECUTION_SKIPPED = "SKIPPED"

AUDIT_COMPLETED = "COMPLETED"
AUDIT_FAILED = "FAILED"
AUDIT_NOT_RECORDED = "NOT_RECORDED"

OUTCOME_QUALIFIED = "CANDIDATES_FOR_REVIEW"
OUTCOME_NONE = "NO_TRADE_CANDIDATES"
OUTCOME_UNAVAILABLE = "EVALUATION_UNAVAILABLE"

COMPONENT_SENTIMENT = "market_sentiment"
COMPONENT_SCANNER = "momentum_scanner"
COMPONENT_EVALUATOR = "trade_candidate_evaluator"
COMPONENT_ORCHESTRATOR = "trade_desk_orchestrator"

DESK_NOTE = (
    "Daily desk report only. This is not an entry or exit signal, "
    "not an order, and not position sizing."
)


@dataclass(frozen=True)
class ComponentExecution:
    """What one component did, including the audit write when one was attempted."""

    component: str
    status: str
    error_type: str | None
    error_text: str | None
    skipped_reason: str | None
    audit_status: str
    audit_error_text: str | None
    run_id: int | None


@dataclass(frozen=True)
class DeskReport:
    """One orchestration pass over caller-supplied candles."""

    evaluated_at: datetime | None
    trading_date: date | None
    sentiment: object | None
    scan: object | None
    long_watchlist: tuple
    short_watchlist: tuple
    unranked: tuple
    filtered_by_liquidity: tuple
    evaluations: tuple | None
    qualified_for_review: tuple
    watch: tuple
    excluded: tuple
    insufficient_data: tuple
    candidate_outcome: str
    data_quality_warnings: tuple
    executions: tuple
    status: str
    request_error: str | None
    note: str = DESK_NOTE
