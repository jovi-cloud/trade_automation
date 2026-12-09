"""Explicit deterministic research readiness rules."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from src.market_data.calendar import VERIFICATION_VERIFIED
from src.market_data.session import IST, require_aware
from src.research.analytics._common import verify_dataset_preconditions
from src.research.coverage.models import (
    READINESS_NOT_READY,
    READINESS_READY,
    READINESS_READY_WITH_LIMITATIONS,
    READINESS_UNVERIFIED,
    ReadinessAssessment,
    TimeframeCoverageSummary,
)
from src.research.models import ResearchDataset


def assess_coverage_readiness(
    summary: TimeframeCoverageSummary,
    *,
    dataset_id: str | None = None,
    dataset_fingerprint: str | None = None,
    clock: Callable[[], datetime] | None = None,
) -> ReadinessAssessment:
    """Assign READY, READY_WITH_LIMITATIONS, NOT_READY, or UNVERIFIED with reasons."""
    now_ist = require_aware(
        clock() if clock is not None else datetime.now(IST),
        "assessed_at",
    ).astimezone(IST)

    reasons: list[str] = []
    has_quality_errors = any(e.quality_error_count > 0 for e in summary.daily_entries)
    has_unexpected = any(e.unexpected_count > 0 for e in summary.daily_entries)
    has_duplicates = any(e.duplicate_count > 0 for e in summary.daily_entries)
    has_warnings = any(e.quality_warning_count > 0 for e in summary.daily_entries)

    if has_quality_errors:
        reasons.append("blocking_quality_errors_detected")
    if has_unexpected:
        reasons.append("unexpected_candles_detected")
    if has_duplicates:
        reasons.append("duplicate_timestamps_detected")
    if summary.unverified_dates > 0:
        reasons.append(f"unverified_calendar_dates={summary.unverified_dates}")
    if summary.incomplete_data_sessions > 0:
        reasons.append(f"incomplete_data_sessions={summary.incomplete_data_sessions}")
    if summary.missing_data_sessions > 0:
        reasons.append(f"missing_data_sessions={summary.missing_data_sessions}")
    if summary.partial_sessions > 0:
        reasons.append(f"partial_sessions={summary.partial_sessions}")
    if has_warnings:
        reasons.append("non_blocking_quality_warnings_present")

    if has_quality_errors or has_unexpected or has_duplicates:
        status = READINESS_NOT_READY
    elif summary.unverified_dates > 0 and summary.verified_trading_sessions == 0:
        status = READINESS_UNVERIFIED
    elif (
        summary.verified_trading_sessions > 0
        and summary.complete_sessions == 0
        and summary.partial_sessions == 0
    ):
        status = READINESS_NOT_READY
        if summary.total_candles == 0:
            reasons.append("no_candles_in_verified_sessions")
    elif (
        summary.unverified_dates > 0
        or summary.missing_data_sessions > 0
        or summary.incomplete_data_sessions > 0
        or summary.partial_sessions > 0
        or has_warnings
    ):
        status = READINESS_READY_WITH_LIMITATIONS
    elif summary.verified_trading_sessions == 0:
        status = READINESS_READY_WITH_LIMITATIONS
        reasons.append("no_verified_trading_sessions_in_range")
    else:
        status = READINESS_READY
        reasons.append("all_verified_sessions_complete_and_valid")

    return ReadinessAssessment(
        status=status,
        reasons=tuple(reasons),
        symbol=summary.symbol,
        timeframe=summary.timeframe,
        dataset_id=dataset_id,
        dataset_fingerprint=dataset_fingerprint,
        record_count=summary.total_candles,
        assessed_at=now_ist,
    )


def assess_dataset_readiness(
    dataset: ResearchDataset,
    *,
    clock: Callable[[], datetime] | None = None,
) -> ReadinessAssessment:
    """Assess readiness of an existing ResearchDataset without modifying it."""
    verify_dataset_preconditions(dataset)
    now_ist = require_aware(
        clock() if clock is not None else datetime.now(IST),
        "assessed_at",
    ).astimezone(IST)

    m = dataset.manifest
    reports = m.session_integrity_reports
    verified_trading = sum(
        1
        for r in reports
        if r.verification_status == VERIFICATION_VERIFIED and r.expected_count > 0
    )
    complete = sum(1 for r in reports if r.status == "COMPLETE")
    partial = sum(1 for r in reports if r.status == "PARTIAL_SESSION")
    missing = sum(1 for r in reports if r.status == "MISSING_DATA")
    incomplete = sum(1 for r in reports if r.status == "INCOMPLETE_DATA")
    unexpected = sum(1 for r in reports if r.status == "UNEXPECTED_DATA")
    unverified = len(m.calendar_unverified_dates)

    reasons: list[str] = []
    if not m.quality_is_valid or m.quality_error_count > 0:
        reasons.append(f"quality_errors={m.quality_error_count}")
    if m.duplicate_count > 0:
        reasons.append(f"duplicate_timestamps={m.duplicate_count}")
    if unexpected > 0:
        reasons.append(f"unexpected_data_sessions={unexpected}")
    if unverified > 0:
        reasons.append(f"unverified_calendar_dates={unverified}")
    if incomplete > 0:
        reasons.append(f"incomplete_data_sessions={incomplete}")
    if missing > 0:
        reasons.append(f"missing_data_sessions={missing}")
    if partial > 0:
        reasons.append(f"partial_sessions={partial}")
    if m.quality_warning_count > 0:
        reasons.append(f"quality_warnings={m.quality_warning_count}")

    if not m.quality_is_valid or m.quality_error_count > 0 or m.duplicate_count > 0 or unexpected > 0:
        status = READINESS_NOT_READY
    elif unverified > 0 and verified_trading == 0:
        status = READINESS_UNVERIFIED
    elif verified_trading > 0 and complete == 0 and partial == 0:
        status = READINESS_NOT_READY
        if dataset.record_count == 0:
            reasons.append("empty_dataset")
    elif unverified > 0 or missing > 0 or incomplete > 0 or partial > 0 or m.quality_warning_count > 0:
        status = READINESS_READY_WITH_LIMITATIONS
    elif verified_trading == 0:
        status = READINESS_READY_WITH_LIMITATIONS
        reasons.append("no_verified_trading_sessions_in_range")
    else:
        status = READINESS_READY
        reasons.append("all_verified_sessions_complete_and_valid")

    return ReadinessAssessment(
        status=status,
        reasons=tuple(reasons),
        symbol=dataset.symbol,
        timeframe=dataset.timeframe,
        dataset_id=dataset.dataset_id,
        dataset_fingerprint=dataset.sha256_fingerprint,
        record_count=dataset.record_count,
        assessed_at=now_ist,
    )
