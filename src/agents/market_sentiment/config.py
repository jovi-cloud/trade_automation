"""Transparent thresholds for the market regime.

A positive NIFTY candle is not enough. Bullish and bearish regimes require
the previous-session-close direction and confirming breadth. The breadth
threshold is above 50 so a split market stays neutral.
"""

from dataclasses import dataclass
from decimal import Decimal

from src.agents.momentum.config import DEFAULT_BENCHMARK
from src.agents.market_sentiment.errors import SentimentError


def _positive_int(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise SentimentError(f"{name} must be a positive int")
    return value


def _breadth_threshold(value, name):
    if not isinstance(value, Decimal) or not value.is_finite():
        raise SentimentError(f"{name} must be a Decimal")
    if value <= Decimal("50") or value > Decimal("100"):
        raise SentimentError(f"{name} must be greater than 50 and at most 100")
    return value


@dataclass(frozen=True)
class SentimentConfig:
    """Regime rules and the history window used to find the previous close.

    build_snapshot reads history_search_days and relative_volume_sessions.
    Relative volume is not part of the sentiment decision.
    """

    benchmark_symbol: str = DEFAULT_BENCHMARK
    bullish_advancing_percent: Decimal = Decimal("60")
    bearish_declining_percent: Decimal = Decimal("60")
    minimum_breadth_sample: int = 5
    high_evidence_sample: int = 20
    max_excluded_share_for_high: Decimal = Decimal("0.25")
    history_search_days: int = 120
    relative_volume_sessions: int = 20

    def __post_init__(self):
        symbol = str(self.benchmark_symbol).strip().upper()
        if not symbol:
            raise SentimentError("benchmark_symbol is required")
        object.__setattr__(self, "benchmark_symbol", symbol)
        _breadth_threshold(self.bullish_advancing_percent, "bullish_advancing_percent")
        _breadth_threshold(self.bearish_declining_percent, "bearish_declining_percent")
        _positive_int(self.minimum_breadth_sample, "minimum_breadth_sample")
        _positive_int(self.high_evidence_sample, "high_evidence_sample")
        if self.high_evidence_sample < self.minimum_breadth_sample:
            raise SentimentError("high_evidence_sample cannot be below minimum_breadth_sample")
        share = self.max_excluded_share_for_high
        if not isinstance(share, Decimal) or share < 0 or share > 1:
            raise SentimentError("max_excluded_share_for_high must be a Decimal from 0 to 1")
        _positive_int(self.history_search_days, "history_search_days")
        _positive_int(self.relative_volume_sessions, "relative_volume_sessions")
