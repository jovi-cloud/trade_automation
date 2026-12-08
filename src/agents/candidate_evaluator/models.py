"""Review classifications. These are not entry signals, orders, or targets."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from src.agents.candidate_evaluator.config import EvaluatorConfig

CLASSIFICATION_QUALIFIED = "QUALIFIED_FOR_REVIEW"
CLASSIFICATION_WATCH = "WATCH"
CLASSIFICATION_EXCLUDED = "EXCLUDED"
CLASSIFICATION_INSUFFICIENT = "INSUFFICIENT_DATA"

STATUS_PASS = "PASS"
STATUS_FAIL = "FAIL"
STATUS_UNAVAILABLE = "UNAVAILABLE"
STATUS_UNCONFIRMED = "UNCONFIRMED"

DIMENSION_DATA_QUALITY = "data_quality"
DIMENSION_REGIME = "regime_alignment"
DIMENSION_MOMENTUM = "momentum"
DIMENSION_RELATIVE_STRENGTH = "relative_strength"
DIMENSION_LIQUIDITY = "liquidity"
DIMENSION_RELATIVE_VOLUME = "relative_volume"

WARNING_SENTIMENT_EVIDENCE_LOW = "sentiment_evidence_low"
WARNING_SENTIMENT_EVIDENCE_INSUFFICIENT = "sentiment_evidence_insufficient"
WARNING_OPTIONAL_MEASUREMENT = "optional_measurement_unavailable"

EVALUATION_NOTE = (
    "Candidate review classification only. This is not an entry signal, "
    "not an order, not a stop, and not a target."
)


@dataclass(frozen=True)
class DimensionResult:
    """One configured check. measured stays None when the input was missing."""

    dimension: str
    status: str
    measured: Decimal | str | None
    threshold: Decimal | None
    reason: str


@dataclass(frozen=True)
class CandidateEvaluation:
    """Suitability of one scanner candidate for further human review."""

    symbol: str
    evaluated_at: datetime
    direction: str
    classification: str
    dimensions: tuple
    reasons: tuple
    warnings: tuple
    unavailable: tuple
    config: EvaluatorConfig
    note: str = EVALUATION_NOTE


@dataclass(frozen=True)
class EvaluationBatch:
    """Evaluations for the candidates on one scan result, in watchlist order."""

    evaluated_at: datetime
    evaluations: tuple
    note: str = EVALUATION_NOTE
