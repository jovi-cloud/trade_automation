"""Immutable models for Stage L6.3 descriptive NIFTY market-structure analytics."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class AnalyticsMetadata:
    """Traceability metadata linking every analytics result to its source dataset."""

    dataset_id: str
    dataset_fingerprint: str
    symbol: str
    timeframe: str
    calculation_name: str
    parameters: tuple[tuple[str, object], ...]
    records_used: int
    records_excluded: int
    excluded_sessions: tuple[tuple[str, str], ...]
    calculated_at: datetime


@dataclass(frozen=True)
class DescriptiveStats:
    """Pure descriptive summary statistics over a non-empty Decimal sample."""

    count: int
    mean: Decimal
    median: Decimal
    minimum: Decimal
    maximum: Decimal
    std_dev: Decimal | None


@dataclass(frozen=True)
class SessionReturnItem:
    """Single verified trading session return summary."""

    trading_date: date
    session_open: Decimal
    session_close: Decimal
    abs_change: Decimal
    pct_return: Decimal


@dataclass(frozen=True)
class SessionReturnsReport:
    """Descriptive session-level return analysis."""

    metadata: AnalyticsMetadata
    sessions: tuple[SessionReturnItem, ...]
    positive_count: int
    negative_count: int
    unchanged_count: int
    abs_change_stats: DescriptiveStats | None
    pct_return_stats: DescriptiveStats | None


@dataclass(frozen=True)
class RangeBucketCount:
    """Session count within a caller-configured descriptive range bucket."""

    label: str
    lower_exclusive: Decimal | None
    upper_inclusive: Decimal | None
    count: int


@dataclass(frozen=True)
class SessionRangeItem:
    """Single verified trading session high-low range summary."""

    trading_date: date
    session_open: Decimal
    session_high: Decimal
    session_low: Decimal
    daily_range: Decimal
    range_pct_of_open: Decimal


@dataclass(frozen=True)
class RangeProfilesReport:
    """Descriptive daily range and configurable bucket distribution."""

    metadata: AnalyticsMetadata
    sessions: tuple[SessionRangeItem, ...]
    daily_range_stats: DescriptiveStats | None
    range_pct_stats: DescriptiveStats | None
    buckets: tuple[RangeBucketCount, ...]


@dataclass(frozen=True)
class OvernightGapItem:
    """Single verified consecutive trading-day overnight gap."""

    prev_date: date
    curr_date: date
    prev_close: Decimal
    curr_open: Decimal
    abs_gap: Decimal
    pct_gap: Decimal


@dataclass(frozen=True)
class OvernightGapsReport:
    """Descriptive overnight gap analysis across consecutive verified sessions."""

    metadata: AnalyticsMetadata
    gaps: tuple[OvernightGapItem, ...]
    excluded_transitions: tuple[tuple[str, str, str], ...]
    positive_count: int
    negative_count: int
    zero_count: int
    abs_gap_stats: DescriptiveStats | None
    pct_gap_stats: DescriptiveStats | None


@dataclass(frozen=True)
class TimeOfDayBucket:
    """Descriptive intraday movement summary for one time-of-day interval."""

    bucket_label: str
    offset_minutes: int
    observation_count: int
    abs_move_stats: DescriptiveStats | None
    pct_move_stats: DescriptiveStats | None
    bar_range_stats: DescriptiveStats | None


@dataclass(frozen=True)
class TimeOfDayReport:
    """Descriptive time-of-day price movement distribution."""

    metadata: AnalyticsMetadata
    interval_minutes: int
    buckets: tuple[TimeOfDayBucket, ...]


@dataclass(frozen=True)
class SessionVolatilityItem:
    """Session-level descriptive movement summary."""

    trading_date: date
    cc_observations: int
    mean_abs_cc_return: Decimal | None
    cc_return_std_dev: Decimal | None
    mean_bar_range_pct: Decimal | None


@dataclass(frozen=True)
class VolatilityProfilesReport:
    """Descriptive realized-movement summary (no technical indicators)."""

    metadata: AnalyticsMetadata
    cc_observations_used: int
    transitions_excluded_for_gaps: int
    mean_abs_cc_return: Decimal | None
    cc_return_std_dev: Decimal | None
    mean_bar_range_pct: Decimal | None
    session_profiles: tuple[SessionVolatilityItem, ...]
