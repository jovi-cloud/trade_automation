"""Shared dataset verification, session grouping, and Decimal statistics helpers."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import statistics
from typing import Callable

from src.market_data.calendar import VERIFICATION_VERIFIED
from src.market_data.models import MarketBar
from src.market_data.session import IST, require_aware
from src.market_data.session_integrity import (
    INTEGRITY_COMPLETE,
    SessionIntegrityReport,
)
from src.research.analytics.models import AnalyticsMetadata, DescriptiveStats
from src.research.exceptions import ResearchError
from src.research.manifest import compute_dataset_fingerprint
from src.research.models import (
    ResearchDataset,
    SUPPORTED_RESEARCH_SYMBOLS,
    SUPPORTED_RESEARCH_TIMEFRAMES,
)


def verify_dataset_preconditions(dataset: ResearchDataset) -> None:
    """Verify dataset identity, scope, and recomputed SHA-256 fingerprint."""
    if not isinstance(dataset, ResearchDataset):
        raise ResearchError("dataset must be a ResearchDataset")
    if dataset.symbol not in SUPPORTED_RESEARCH_SYMBOLS:
        raise ResearchError(f"Unsupported symbol for analytics: {dataset.symbol!r}")
    if dataset.timeframe not in SUPPORTED_RESEARCH_TIMEFRAMES:
        raise ResearchError(f"Unsupported timeframe for analytics: {dataset.timeframe!r}")
    if dataset.sha256_fingerprint != dataset.manifest.sha256_fingerprint:
        raise ResearchError("Dataset fingerprint does not match manifest fingerprint")
    if dataset.dataset_id != dataset.manifest.dataset_id:
        raise ResearchError("Dataset id does not match manifest dataset_id")

    computed = compute_dataset_fingerprint(
        symbol=dataset.symbol,
        timeframe=dataset.timeframe,
        start=dataset.start,
        end=dataset.end,
        bars=dataset.bars,
    )
    if computed != dataset.sha256_fingerprint:
        raise ResearchError(
            f"Dataset fingerprint verification failed (expected={dataset.sha256_fingerprint}, computed={computed})"
        )


def compute_descriptive_stats(values: list[Decimal]) -> DescriptiveStats | None:
    """Compute exact Decimal mean/median/min/max and sample N-1 std_dev."""
    if not values:
        return None
    n = len(values)
    total = sum(values, Decimal("0"))
    mean = total / Decimal(n)

    ordered = sorted(values)
    mid = n // 2
    if n % 2 == 1:
        median = ordered[mid]
    else:
        median = (ordered[mid - 1] + ordered[mid]) / Decimal("2")

    std_dev: Decimal | None = None
    if n >= 2:
        # statistics.stdev uses sample (N-1) denominator; float conversion documented.
        std_dev = Decimal(str(statistics.stdev([float(v) for v in ordered])))

    return DescriptiveStats(
        count=n,
        mean=mean,
        median=median,
        minimum=ordered[0],
        maximum=ordered[-1],
        std_dev=std_dev,
    )


def _is_valid_price_bar(bar: MarketBar) -> bool:
    return (
        bar.is_complete
        and bar.open > 0
        and bar.high > 0
        and bar.low > 0
        and bar.close > 0
        and bar.high >= bar.low
        and bar.low <= bar.open <= bar.high
        and bar.low <= bar.close <= bar.high
    )


def group_verified_sessions(
    dataset: ResearchDataset,
    *,
    require_complete_sessions: bool = True,
) -> tuple[
    dict[date, list[MarketBar]],
    dict[date, SessionIntegrityReport],
    tuple[tuple[str, str], ...],
    int,
    int,
]:
    """Group valid bars by verified trading date, recording all exclusions."""
    verify_dataset_preconditions(dataset)

    reports_by_date: dict[date, SessionIntegrityReport] = {
        r.trading_date: r for r in dataset.manifest.session_integrity_reports
    }
    bars_by_date: dict[date, list[MarketBar]] = {}
    excluded_sessions: dict[date, str] = {}
    records_excluded = 0

    for bar in dataset.bars:
        ts_ist = bar.timestamp.astimezone(IST)
        d = ts_ist.date()
        report = reports_by_date.get(d)

        if report is None:
            excluded_sessions[d] = "missing_session_integrity_report"
            records_excluded += 1
            continue
        if report.verification_status != VERIFICATION_VERIFIED:
            excluded_sessions[d] = f"unverified_calendar:{report.verification_status}"
            records_excluded += 1
            continue
        if require_complete_sessions and report.status != INTEGRITY_COMPLETE:
            excluded_sessions[d] = f"session_integrity:{report.status}"
            records_excluded += 1
            continue
        if not _is_valid_price_bar(bar):
            records_excluded += 1
            continue
        bars_by_date.setdefault(d, []).append(bar)

    # Also record verified-but-incomplete dates that had 0 bars in dataset
    for d, report in sorted(reports_by_date.items()):
        if d not in bars_by_date and d not in excluded_sessions:
            if report.verification_status != VERIFICATION_VERIFIED:
                excluded_sessions[d] = f"unverified_calendar:{report.verification_status}"
            elif require_complete_sessions and report.status != INTEGRITY_COMPLETE:
                excluded_sessions[d] = f"session_integrity:{report.status}"

    records_used = sum(len(v) for v in bars_by_date.values())
    excluded_tuple = tuple(
        (d.isoformat(), reason) for d, reason in sorted(excluded_sessions.items())
    )
    return bars_by_date, reports_by_date, excluded_tuple, records_used, records_excluded


def build_metadata(
    dataset: ResearchDataset,
    *,
    calculation_name: str,
    parameters: tuple[tuple[str, object], ...],
    records_used: int,
    records_excluded: int,
    excluded_sessions: tuple[tuple[str, str], ...],
    clock: Callable[[], datetime] | None = None,
) -> AnalyticsMetadata:
    now_ist = require_aware(
        clock() if clock is not None else datetime.now(IST),
        "calculated_at",
    ).astimezone(IST)
    return AnalyticsMetadata(
        dataset_id=dataset.dataset_id,
        dataset_fingerprint=dataset.sha256_fingerprint,
        symbol=dataset.symbol,
        timeframe=dataset.timeframe,
        calculation_name=calculation_name,
        parameters=parameters,
        records_used=records_used,
        records_excluded=records_excluded,
        excluded_sessions=excluded_sessions,
        calculated_at=now_ist,
    )
