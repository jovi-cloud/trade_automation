"""Classify momentum candidates for human review.

The evaluator reads a WatchlistCandidate and a MarketSentimentResult.
It does not load candles, call a model, or size a trade.
"""

from datetime import datetime

from src.agents.candidate_evaluator.classify import classify, optional_context_warning
from src.agents.candidate_evaluator.config import EvaluatorConfig
from src.agents.candidate_evaluator.dimensions import (
    evaluate_dimensions,
    evidence_warnings,
    read_measurements,
    unavailable_measurements,
)
from src.agents.candidate_evaluator.errors import EvaluatorError
from src.agents.candidate_evaluator.models import (
    DIMENSION_REGIME,
    CandidateEvaluation,
    EvaluationBatch,
)
from src.agents.market_sentiment.models import MarketSentimentResult
from src.agents.momentum.models import ScanResult, WatchlistCandidate, freeze_warnings
from src.market_data.errors import MarketDataError
from src.market_data.session import require_aware


def require_evaluated_at(as_of):
    """Convert a timezone-aware evaluation time to Asia/Kolkata."""
    if not isinstance(as_of, datetime) or as_of.tzinfo is None:
        raise EvaluatorError(
            "as_of must be timezone-aware. The computer's local zone is not used."
        )
    try:
        return require_aware(as_of, "as_of")
    except MarketDataError as error:
        raise EvaluatorError(str(error)) from error


class TradeCandidateEvaluator:
    """Apply configurable review rules to scanner candidates."""

    def __init__(self, config=None):
        self.config = config if config is not None else EvaluatorConfig()

    def evaluate(self, candidate, sentiment, as_of):
        """Classify one candidate. The candidate and sentiment objects are not modified."""
        if not isinstance(candidate, WatchlistCandidate):
            raise EvaluatorError("candidate must be a WatchlistCandidate")
        if not isinstance(sentiment, MarketSentimentResult):
            raise EvaluatorError("sentiment must be a MarketSentimentResult")
        evaluated_at = require_evaluated_at(as_of)
        config = self.config
        readings = read_measurements(candidate)
        dimensions = evaluate_dimensions(
            candidate,
            readings,
            sentiment,
            evaluated_at,
            config,
        )
        classification, reasons = classify(dimensions, config)
        regime_status = next(
            item.status for item in dimensions if item.dimension == DIMENSION_REGIME
        )
        warnings = freeze_warnings(
            tuple(candidate.warnings)
            + evidence_warnings(sentiment)
            + optional_context_warning(readings, config)
        )
        return CandidateEvaluation(
            symbol=candidate.symbol,
            evaluated_at=evaluated_at,
            direction=candidate.direction,
            classification=classification,
            dimensions=dimensions,
            reasons=reasons,
            warnings=warnings,
            unavailable=unavailable_measurements(readings, regime_status),
            config=config,
        )

    def evaluate_scan(self, scan, sentiment, as_of):
        """Evaluate long, short, unranked, and liquidity-filtered names in that order.

        A name that appears on more than one list is evaluated once per
        appearance. Rank is not an input.
        """
        if not isinstance(scan, ScanResult):
            raise EvaluatorError("scan must be a ScanResult")
        ordered = (
            scan.long_watchlist
            + scan.short_watchlist
            + scan.unranked
            + scan.filtered_by_liquidity
        )
        evaluations = tuple(
            self.evaluate(candidate, sentiment, as_of) for candidate in ordered
        )
        return EvaluationBatch(
            evaluated_at=require_evaluated_at(as_of),
            evaluations=evaluations,
        )
