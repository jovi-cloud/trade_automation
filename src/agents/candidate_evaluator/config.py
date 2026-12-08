"""Configurable review rules.

Defaults are data-quality and alignment gates, not a trading setup.
No rupee turnover floor and no relative-volume multiple are assumed.
Set those only when a desk has chosen an explicit threshold.
"""

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from src.agents.candidate_evaluator.errors import EvaluatorError
from src.agents.momentum.models import (
    WARNING_FORMING,
    WARNING_INCOMPLETE,
    WARNING_INVALID,
    WARNING_LATEST_PRICE,
    WARNING_PARTIAL_SESSION,
    WARNING_PREVIOUS_CLOSE,
    WARNING_DUPLICATE,
)

REGIME_GAP_WATCH = "watch"
REGIME_GAP_INSUFFICIENT = "insufficient"

DEFAULT_BLOCKING_WARNINGS = (
    WARNING_INVALID,
    WARNING_INCOMPLETE,
    WARNING_FORMING,
    WARNING_DUPLICATE,
    WARNING_PARTIAL_SESSION,
    WARNING_LATEST_PRICE,
    WARNING_PREVIOUS_CLOSE,
)


def _bool(value, name):
    if not isinstance(value, bool):
        raise EvaluatorError(f"{name} must be a bool")
    return value


def _optional_decimal(value, name, minimum):
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, float) or not isinstance(value, Decimal):
        raise EvaluatorError(f"{name} must be a Decimal or None")
    if not value.is_finite() or value < minimum:
        raise EvaluatorError(f"{name} must be at least {minimum}")
    return value


def _timedelta(value, name, allow_none):
    if value is None and allow_none:
        return None
    if not isinstance(value, timedelta) or value <= timedelta(0):
        article = " or None" if allow_none else ""
        raise EvaluatorError(f"{name} must be a positive timedelta{article}")
    return value


@dataclass(frozen=True)
class EvaluatorConfig:
    """Rules for classifying a watchlist candidate.

    min_relative_strength is a magnitude. Long candidates must be at or
    above it. Short candidates must be at or below its negative. The
    default of 0 means "not weaker than NIFTY" and rejects nothing that
    merely matches NIFTY. None disables that floor. A missing relative
    strength is never compared as zero.

    min_turnover and min_relative_volume default to None. A present
    measurement then passes that dimension. A missing measurement does
    not pass. There is no built-in rupee floor and no built-in volume
    multiple.

    max_completed_bar_age is a freshness limit. The scanner's 5-minute
    candle is complete at its open time plus bar_duration. At 10:00
    Asia/Kolkata, candles that opened at 09:45 or later are within the
    default 15 minutes. None disables the age check. A missing timestamp
    still fails data quality.

    Neutral regimes never exclude a candidate. They also do not confirm
    one. An opposed regime excludes only when exclude_opposed_regime
    is true. An insufficient regime becomes WATCH or INSUFFICIENT_DATA
    according to insufficient_regime, and never a pass.
    """

    exclude_opposed_regime: bool = True
    insufficient_regime: str = REGIME_GAP_WATCH
    min_relative_strength: Decimal | None = Decimal("0")
    require_relative_strength: bool = True
    min_abs_percentage_change: Decimal | None = None
    require_change_from_open: bool = False
    require_latest_candle_return: bool = False
    min_turnover: Decimal | None = None
    require_turnover: bool = True
    min_relative_volume: Decimal | None = None
    require_relative_volume: bool = False
    max_completed_bar_age: timedelta | None = timedelta(minutes=15)
    bar_duration: timedelta = timedelta(minutes=5)
    require_scan_timestamp_match: bool = True
    require_sentiment_timestamp_match: bool = True
    blocking_warnings: tuple = DEFAULT_BLOCKING_WARNINGS

    def __post_init__(self):
        _bool(self.exclude_opposed_regime, "exclude_opposed_regime")
        if self.insufficient_regime not in (REGIME_GAP_WATCH, REGIME_GAP_INSUFFICIENT):
            raise EvaluatorError("insufficient_regime must be 'watch' or 'insufficient'")
        _optional_decimal(self.min_relative_strength, "min_relative_strength", Decimal("0"))
        _bool(self.require_relative_strength, "require_relative_strength")
        _optional_decimal(
            self.min_abs_percentage_change,
            "min_abs_percentage_change",
            Decimal("0"),
        )
        _bool(self.require_change_from_open, "require_change_from_open")
        _bool(self.require_latest_candle_return, "require_latest_candle_return")
        _optional_decimal(self.min_turnover, "min_turnover", Decimal("0"))
        _bool(self.require_turnover, "require_turnover")
        _optional_decimal(self.min_relative_volume, "min_relative_volume", Decimal("0"))
        _bool(self.require_relative_volume, "require_relative_volume")
        _timedelta(self.max_completed_bar_age, "max_completed_bar_age", allow_none=True)
        _timedelta(self.bar_duration, "bar_duration", allow_none=False)
        _bool(self.require_scan_timestamp_match, "require_scan_timestamp_match")
        _bool(self.require_sentiment_timestamp_match, "require_sentiment_timestamp_match")
        warnings = self.blocking_warnings
        if not isinstance(warnings, tuple) or not all(isinstance(item, str) and item for item in warnings):
            raise EvaluatorError("blocking_warnings must be a tuple of warning codes")
