"""Assemble a desk report from component outputs. No metrics are recalculated."""

from src.agents.candidate_evaluator.models import (
    CLASSIFICATION_EXCLUDED,
    CLASSIFICATION_INSUFFICIENT,
    CLASSIFICATION_QUALIFIED,
    CLASSIFICATION_WATCH,
)
from src.orchestration.models import (
    DESK_NOTE,
    OUTCOME_NONE,
    OUTCOME_QUALIFIED,
    OUTCOME_UNAVAILABLE,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PARTIAL,
    EXECUTION_COMPLETED,
    COMPONENT_ORCHESTRATOR,
    DeskReport,
)


def _select(evaluations, classification):
    return tuple(item for item in evaluations if item.classification == classification)


def collect_warnings(sentiment, scan, evaluations):
    """Union of warnings the components already attached. Order is sorted."""
    found = []
    if sentiment is not None:
        found.extend(sentiment.warnings)
        found.extend(sentiment.benchmark.warnings)
    if scan is not None:
        found.extend(scan.benchmark_warnings)
        for candidate in (
            scan.long_watchlist
            + scan.short_watchlist
            + scan.unranked
            + scan.filtered_by_liquidity
        ):
            found.extend(candidate.warnings)
    if evaluations:
        for evaluation in evaluations:
            found.extend(evaluation.warnings)
    return tuple(sorted(set(found)))


def candidate_outcome(evaluations):
    """NO_TRADE_CANDIDATES when review ran and nothing qualified."""
    if evaluations is None:
        return OUTCOME_UNAVAILABLE
    qualified = _select(evaluations, CLASSIFICATION_QUALIFIED)
    if not qualified:
        return OUTCOME_NONE
    return OUTCOME_QUALIFIED


def orchestration_status(executions):
    """COMPLETED only when sentiment, the scanner, and the evaluator all finished."""
    components = tuple(
        item for item in executions if item.component != COMPONENT_ORCHESTRATOR
    )
    if components and all(item.status == EXECUTION_COMPLETED for item in components):
        return STATUS_COMPLETED
    if any(item.status == EXECUTION_COMPLETED for item in components):
        return STATUS_PARTIAL
    return STATUS_FAILED


def build_report(evaluated_at, trading_date, sentiment, scan, evaluations, executions, request_error=None):
    """Copy component outputs into one report. Missing sections stay empty or None."""
    if scan is None:
        long_watchlist = ()
        short_watchlist = ()
        unranked = ()
        filtered = ()
    else:
        long_watchlist = tuple(scan.long_watchlist)
        short_watchlist = tuple(scan.short_watchlist)
        unranked = tuple(scan.unranked)
        filtered = tuple(scan.filtered_by_liquidity)
    if evaluations is None:
        qualified = ()
        watch = ()
        excluded = ()
        insufficient = ()
    else:
        qualified = _select(evaluations, CLASSIFICATION_QUALIFIED)
        watch = _select(evaluations, CLASSIFICATION_WATCH)
        excluded = _select(evaluations, CLASSIFICATION_EXCLUDED)
        insufficient = _select(evaluations, CLASSIFICATION_INSUFFICIENT)
    return DeskReport(
        evaluated_at=evaluated_at,
        trading_date=trading_date,
        sentiment=sentiment,
        scan=scan,
        long_watchlist=long_watchlist,
        short_watchlist=short_watchlist,
        unranked=unranked,
        filtered_by_liquidity=filtered,
        evaluations=evaluations,
        qualified_for_review=qualified,
        watch=watch,
        excluded=excluded,
        insufficient_data=insufficient,
        candidate_outcome=candidate_outcome(evaluations),
        data_quality_warnings=collect_warnings(sentiment, scan, evaluations),
        executions=tuple(executions),
        status=orchestration_status(executions),
        request_error=request_error,
        note=DESK_NOTE,
    )
