"""Sentiment output. This is an environment assessment, not a trade signal."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

ASSESSMENT_NOTE = (
    "Market environment assessment only. This is not a trade signal, "
    "not an order, and not a confirmed setup."
)

BENCHMARK_AVAILABLE = "AVAILABLE"
BENCHMARK_UNAVAILABLE = "UNAVAILABLE"

REGIME_BULLISH = "BULLISH"
REGIME_BEARISH = "BEARISH"
REGIME_NEUTRAL = "NEUTRAL"
REGIME_INSUFFICIENT = "INSUFFICIENT_DATA"

EVIDENCE_HIGH = "HIGH"
EVIDENCE_MODERATE = "MODERATE"
EVIDENCE_LOW = "LOW"
EVIDENCE_INSUFFICIENT = "INSUFFICIENT"

RULE_INSUFFICIENT_BENCHMARK = "insufficient_benchmark"
RULE_INSUFFICIENT_BREADTH = "insufficient_breadth_sample"
RULE_BULLISH = "bullish_previous_close_and_advancing_breadth"
RULE_BEARISH = "bearish_previous_close_and_declining_breadth"
RULE_BENCHMARK_UNCHANGED = "benchmark_previous_close_unchanged"
RULE_POSITIVE_WITHOUT_BREADTH = "positive_benchmark_without_confirming_breadth"
RULE_NEGATIVE_WITHOUT_BREADTH = "negative_benchmark_without_confirming_breadth"

WARNING_EXCLUDED = "stocks_excluded_from_breadth"


@dataclass(frozen=True)
class BenchmarkAssessment:
    """NIFTY metrics at as_of. Unavailable fields stay None."""

    symbol: str
    status: str
    previous_close_change: Decimal | None
    change_from_open: Decimal | None
    latest_candle_return: Decimal | None
    direction: str
    latest_completed_timestamp: datetime | None
    previous_session: date | None
    warnings: tuple


@dataclass(frozen=True)
class BreadthAssessment:
    """Advance/decline counts for stocks with a valid previous-close comparison.

    Percentages use counted as the denominator. Excluded names are reported
    and are not given a direction.
    """

    eligible_count: int
    counted: int
    excluded_count: int
    excluded_symbols: tuple
    advancing: int
    declining: int
    neutral: int
    advancing_percent: Decimal | None
    declining_percent: Decimal | None
    neutral_percent: Decimal | None
    warnings: tuple


@dataclass(frozen=True)
class MarketSentimentResult:
    """Structured NSE environment assessment."""

    as_of: datetime
    benchmark: BenchmarkAssessment
    breadth: BreadthAssessment
    regime: str
    evidence_quality: str
    rule: str
    warnings: tuple
    rationale: str
    note: str = ASSESSMENT_NOTE
