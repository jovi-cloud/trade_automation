"""Coordinate sentiment, the momentum scanner, and candidate review.

The caller supplies candles. This layer does not fetch data, place orders,
or recalculate component metrics.
"""

from datetime import datetime

from src.agents.candidate_evaluator import TradeCandidateEvaluator
from src.agents.candidate_evaluator.models import (
    CLASSIFICATION_EXCLUDED,
    CLASSIFICATION_INSUFFICIENT,
    CLASSIFICATION_QUALIFIED,
    CLASSIFICATION_WATCH,
)
from src.agents.market_sentiment import MarketSentimentAgent
from src.agents.momentum import MomentumScanner
from src.market_data.errors import MarketDataError
from src.market_data.session import require_aware
from src.orchestration.audit import DatabaseAgentRunAudit, exception_text
from src.orchestration.models import (
    AUDIT_COMPLETED,
    AUDIT_FAILED,
    AUDIT_NOT_RECORDED,
    COMPONENT_EVALUATOR,
    COMPONENT_ORCHESTRATOR,
    COMPONENT_SCANNER,
    COMPONENT_SENTIMENT,
    EXECUTION_COMPLETED,
    EXECUTION_FAILED,
    EXECUTION_SKIPPED,
    ComponentExecution,
)
from src.orchestration.report import build_report


def _summary(mapping):
    return None if mapping is None else dict(mapping)


def _request_label(as_of):
    if isinstance(as_of, datetime):
        return as_of.isoformat()
    return type(as_of).__name__


class TradeDeskOrchestrator:
    """Run the desk once and return a consolidated report."""

    def __init__(self, sentiment=None, scanner=None, evaluator=None, audit=None):
        self.sentiment = sentiment if sentiment is not None else MarketSentimentAgent()
        self.scanner = scanner if scanner is not None else MomentumScanner()
        self.evaluator = evaluator if evaluator is not None else TradeCandidateEvaluator()
        self.audit = audit if audit is not None else DatabaseAgentRunAudit()

    def run(self, instruments, bars, as_of, benchmark_bars=(), *, previous_closes=None):
        """Assess, scan, and review. Component failures stay in the report."""
        try:
            evaluated_at = require_aware(as_of, "as_of")
            instrument_rows = tuple(instruments)
            bar_rows = tuple(bars)
            benchmark_rows = tuple(benchmark_bars)
        except (MarketDataError, TypeError) as error:
            return self._reject_request(as_of, error)

        trading_date = evaluated_at.date()
        request_summary = {
            "as_of": evaluated_at.isoformat(),
            "trading_date": trading_date.isoformat(),
            "instrument_count": len(instrument_rows),
            "bar_count": len(bar_rows),
            "benchmark_bar_count": len(benchmark_rows),
        }
        executions = []

        extra_kwargs = (
            {"previous_closes": previous_closes}
            if previous_closes is not None
            else {}
        )
        sentiment_result, sentiment_execution = self._attempt(
            COMPONENT_SENTIMENT,
            request_summary,
            lambda: self.sentiment.assess(
                instrument_rows,
                bar_rows,
                evaluated_at,
                benchmark_rows,
                **extra_kwargs,
            ),
            lambda result: {
                "regime": result.regime,
                "evidence_quality": result.evidence_quality,
                "rule": result.rule,
                "warning_count": len(result.warnings),
            },
        )
        executions.append(sentiment_execution)

        scan_result, scanner_execution = self._attempt(
            COMPONENT_SCANNER,
            request_summary,
            lambda: self.scanner.scan(
                instrument_rows,
                bar_rows,
                evaluated_at,
                benchmark_rows,
                **extra_kwargs,
            ),
            lambda result: {
                "long_count": len(result.long_watchlist),
                "short_count": len(result.short_watchlist),
                "unranked_count": len(result.unranked),
                "filtered_count": len(result.filtered_by_liquidity),
            },
        )
        executions.append(scanner_execution)

        if sentiment_result is None or scan_result is None:
            evaluations = None
            executions.append(
                _skipped(
                    COMPONENT_EVALUATOR,
                    _evaluator_skip_reason(sentiment_result, scan_result),
                )
            )
        else:
            evaluations, evaluator_execution = self._attempt(
                COMPONENT_EVALUATOR,
                request_summary,
                lambda: self.evaluator.evaluate_scan(
                    scan_result,
                    sentiment_result,
                    evaluated_at,
                ),
                lambda result: _evaluation_summary(result),
            )
            executions.append(evaluator_execution)
            if evaluations is not None:
                evaluations = evaluations.evaluations

        report = build_report(
            evaluated_at,
            trading_date,
            sentiment_result,
            scan_result,
            evaluations,
            executions,
        )
        executions.append(
            self._record(
                COMPONENT_ORCHESTRATOR,
                request_summary,
                {
                    "status": report.status,
                    "candidate_outcome": report.candidate_outcome,
                    "qualified_count": len(report.qualified_for_review),
                    "watch_count": len(report.watch),
                    "excluded_count": len(report.excluded),
                    "insufficient_count": len(report.insufficient_data),
                },
                None,
            )
        )
        return build_report(
            evaluated_at,
            trading_date,
            sentiment_result,
            scan_result,
            evaluations,
            executions,
        )

    def _reject_request(self, as_of, error):
        text = exception_text(error)
        reason = "not run because the request was rejected"
        executions = [
            _skipped(COMPONENT_SENTIMENT, reason),
            _skipped(COMPONENT_SCANNER, reason),
            _skipped(COMPONENT_EVALUATOR, reason),
            self._record(
                COMPONENT_ORCHESTRATOR,
                {"as_of": _request_label(as_of)},
                None,
                error,
            ),
        ]
        return build_report(None, None, None, None, None, executions, request_error=text)

    def _attempt(self, component, request_summary, action, summarize):
        try:
            result = action()
        except Exception as error:
            return None, self._record(component, request_summary, None, error)
        return result, self._record(component, request_summary, summarize(result), None)

    def _record(self, component, request_summary, output_summary, error):
        """Write one audit row. A failed write does not replace the component error."""
        status = EXECUTION_FAILED if error is not None else EXECUTION_COMPLETED
        error_type = None if error is None else type(error).__name__
        error_text = None if error is None else exception_text(error)
        finish_status = "FAILED" if error is not None else "COMPLETED"
        run_id = None
        audit_status = AUDIT_NOT_RECORDED
        audit_error = None
        try:
            run_id = self.audit.start(component, _summary(request_summary))
        except Exception as audit_error_raised:
            audit_status = AUDIT_FAILED
            audit_error = exception_text(audit_error_raised)
        if run_id is not None:
            try:
                self.audit.finish(
                    run_id,
                    finish_status,
                    _summary(output_summary),
                    error_text,
                )
            except Exception as audit_error_raised:
                audit_status = AUDIT_FAILED
                audit_error = exception_text(audit_error_raised)
            else:
                audit_status = AUDIT_COMPLETED
        return ComponentExecution(
            component=component,
            status=status,
            error_type=error_type,
            error_text=error_text,
            skipped_reason=None,
            audit_status=audit_status,
            audit_error_text=audit_error,
            run_id=run_id,
        )


def _skipped(component, reason):
    return ComponentExecution(
        component=component,
        status=EXECUTION_SKIPPED,
        error_type=None,
        error_text=None,
        skipped_reason=reason,
        audit_status=AUDIT_NOT_RECORDED,
        audit_error_text=None,
        run_id=None,
    )


def _evaluator_skip_reason(sentiment_result, scan_result):
    missing = []
    if sentiment_result is None:
        missing.append("market sentiment failed")
    if scan_result is None:
        missing.append("the momentum scanner failed")
    return "not run because " + " and ".join(missing)


def _evaluation_summary(batch):
    counts = {
        "qualified_count": 0,
        "watch_count": 0,
        "excluded_count": 0,
        "insufficient_count": 0,
    }
    labels = {
        CLASSIFICATION_QUALIFIED: "qualified_count",
        CLASSIFICATION_WATCH: "watch_count",
        CLASSIFICATION_EXCLUDED: "excluded_count",
        CLASSIFICATION_INSUFFICIENT: "insufficient_count",
    }
    for evaluation in batch.evaluations:
        key = labels.get(evaluation.classification)
        if key is not None:
            counts[key] += 1
    return counts
