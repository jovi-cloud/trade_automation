"""Immutable models for Stage L6.4 historical coverage and research readiness."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime


READINESS_READY = "READY"
READINESS_READY_WITH_LIMITATIONS = "READY_WITH_LIMITATIONS"
READINESS_NOT_READY = "NOT_READY"
READINESS_UNVERIFIED = "UNVERIFIED"


@dataclass(frozen=True)
class DailyCoverageEntry:
    """Per-date, per-timeframe coverage and quality diagnostic."""

    trading_date: date
    timeframe: str
    session_type: str
    verification_status: str
    expected_count: int | None
    actual_count: int
    missing_count: int | None
    duplicate_count: int
    unexpected_count: int
    first_bar_at: datetime | None
    last_bar_at: datetime | None
    session_integrity_status: str
    quality_is_valid: bool
    quality_error_count: int
    quality_warning_count: int


@dataclass(frozen=True)
class TimeframeCoverageSummary:
    """Aggregate coverage summary for one symbol and timeframe over a date range."""

    symbol: str
    timeframe: str
    start_date: date
    end_date: date
    first_bar_at: datetime | None
    last_bar_at: datetime | None
    total_candles: int
    verified_trading_sessions: int
    complete_sessions: int
    partial_sessions: int
    missing_data_sessions: int
    incomplete_data_sessions: int
    unexpected_data_sessions: int
    unverified_dates: int
    verified_non_trading_dates: int
    daily_entries: tuple[DailyCoverageEntry, ...]


@dataclass(frozen=True)
class MultiTimeframeComparison:
    """Comparison of 1-minute and 5-minute stored coverage across dates."""

    matching_dates: tuple[str, ...]
    only_1m_dates: tuple[str, ...]
    only_5m_dates: tuple[str, ...]
    per_date_comparison: tuple[tuple[str, int, int, str, str], ...]


@dataclass(frozen=True)
class ReadinessAssessment:
    """Transparent research readiness verdict with explicit reasons."""

    status: str
    reasons: tuple[str, ...]
    symbol: str
    timeframe: str
    dataset_id: str | None
    dataset_fingerprint: str | None
    record_count: int
    assessed_at: datetime


@dataclass(frozen=True)
class HistoricalCoverageReport:
    """Complete read-only historical coverage and readiness diagnostic report."""

    symbol: str
    start_date: date
    end_date: date
    timeframes: tuple[str, ...]
    summaries_by_timeframe: tuple[tuple[str, TimeframeCoverageSummary], ...]
    multi_timeframe_comparison: MultiTimeframeComparison | None
    readiness_by_timeframe: tuple[tuple[str, ReadinessAssessment], ...]
    assessed_at: datetime
