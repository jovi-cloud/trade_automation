"""Read-only ResearchDatasetBuilder using L4/L5 public interfaces."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable

from src.market_data.calendar import NseMarketCalendar, VERIFICATION_VERIFIED
from src.market_data.models import MarketBar
from src.market_data.quality_validation import CandleQualityConfig, CandleQualityValidator
from src.market_data.session import IST, require_aware
from src.market_data.session_integrity import (
    INTEGRITY_COMPLETE,
    INTEGRITY_INCOMPLETE_DATA,
    INTEGRITY_IN_PROGRESS,
    INTEGRITY_MISSING_DATA,
    INTEGRITY_NOT_A_TRADING_DAY,
    INTEGRITY_PARTIAL_SESSION,
    INTEGRITY_UNEXPECTED_DATA,
    INTEGRITY_UNVERIFIED,
    MarketSessionIntegrityChecker,
    MissingTimestampRange,
    SessionIntegrityReport,
)
from src.research.exceptions import (
    InvalidResearchRangeError,
    UnsupportedResearchScopeError,
)
from src.research.manifest import (
    FINGERPRINT_ALGORITHM,
    build_dataset_id,
    compute_dataset_fingerprint,
)
from src.research.models import (
    ResearchDataset,
    ResearchDatasetManifest,
    SUPPORTED_RESEARCH_SYMBOLS,
    SUPPORTED_RESEARCH_TIMEFRAMES,
)


def _aggregate_integrity_status(reports: tuple[SessionIntegrityReport, ...]) -> str:
    if not reports:
        return INTEGRITY_UNVERIFIED
    statuses = {r.status for r in reports}
    if INTEGRITY_UNEXPECTED_DATA in statuses:
        return INTEGRITY_UNEXPECTED_DATA
    if INTEGRITY_INCOMPLETE_DATA in statuses:
        return INTEGRITY_INCOMPLETE_DATA
    if INTEGRITY_MISSING_DATA in statuses:
        return INTEGRITY_MISSING_DATA
    if INTEGRITY_PARTIAL_SESSION in statuses:
        return INTEGRITY_PARTIAL_SESSION
    if INTEGRITY_UNVERIFIED in statuses:
        return INTEGRITY_UNVERIFIED
    if INTEGRITY_IN_PROGRESS in statuses:
        return INTEGRITY_IN_PROGRESS
    if INTEGRITY_COMPLETE in statuses:
        return INTEGRITY_COMPLETE
    if statuses == {INTEGRITY_NOT_A_TRADING_DAY}:
        return INTEGRITY_NOT_A_TRADING_DAY
    return INTEGRITY_UNVERIFIED


def _bar_sort_key(bar: MarketBar) -> tuple[object, ...]:
    return (
        bar.timestamp.astimezone(IST),
        bar.symbol,
        bar.timeframe,
        bar.source,
        bar.open,
        bar.high,
        bar.low,
        bar.close,
        bar.volume,
        bar.volume_status,
        bar.is_complete,
    )


class ResearchDatasetBuilder:
    """Builds immutable, validated NIFTY 50 research datasets from L4/L5 interfaces."""

    def __init__(
        self,
        repository: Any,
        calendar: NseMarketCalendar,
        *,
        integrity_checker: MarketSessionIntegrityChecker | None = None,
        quality_validator: CandleQualityValidator | None = None,
        quality_config: CandleQualityConfig | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if repository is None or not hasattr(repository, "get_historical_bars"):
            raise ValueError("repository must implement get_historical_bars()")
        if not isinstance(calendar, NseMarketCalendar):
            raise ValueError("calendar must be an NseMarketCalendar")
        self._repository = repository
        self._calendar = calendar
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))
        self._integrity_checker = (
            integrity_checker
            if integrity_checker is not None
            else MarketSessionIntegrityChecker(repository, calendar, clock=self._clock)
        )
        self._quality_validator = (
            quality_validator
            if quality_validator is not None
            else CandleQualityValidator(
                config=quality_config,
                calendar=calendar,
                clock=self._clock,
            )
        )

    def build(
        self,
        *,
        symbol: str = "NIFTY",
        timeframe: str = "5m",
        start: datetime,
        end: datetime,
    ) -> ResearchDataset:
        """Retrieve, order, validate, and fingerprint a NIFTY research dataset."""
        norm_symbol = str(symbol or "").strip().upper()
        norm_tf = str(timeframe or "").strip()
        if norm_symbol not in SUPPORTED_RESEARCH_SYMBOLS:
            raise UnsupportedResearchScopeError(
                f"Unsupported research symbol {norm_symbol!r}; only {SUPPORTED_RESEARCH_SYMBOLS} supported"
            )
        if norm_tf not in SUPPORTED_RESEARCH_TIMEFRAMES:
            raise UnsupportedResearchScopeError(
                f"Unsupported research timeframe {norm_tf!r}; only {SUPPORTED_RESEARCH_TIMEFRAMES} supported"
            )

        try:
            start_ist = require_aware(start, "start").astimezone(IST)
            end_ist = require_aware(end, "end").astimezone(IST)
        except ValueError as error:
            raise InvalidResearchRangeError(str(error)) from error
        if end_ist <= start_ist:
            raise InvalidResearchRangeError("end must be later than start")

        generated_at = require_aware(self._clock(), "generated_at").astimezone(IST)

        raw_bars = self._repository.get_historical_bars(
            norm_symbol,
            norm_tf,
            start_ist,
            end_ist,
        )
        ordered_bars = tuple(sorted(raw_bars, key=_bar_sort_key))

        start_date = start_ist.date()
        end_date = (end_ist - timedelta(microseconds=1)).date()
        integrity_reports = self._integrity_checker.check_date_range(
            norm_symbol,
            start_date,
            end_date,
            timeframes=(norm_tf,),
            as_of=generated_at,
        )

        verified_dates = tuple(
            r.trading_date.isoformat()
            for r in integrity_reports
            if r.verification_status == VERIFICATION_VERIFIED
        )
        unverified_dates = tuple(
            r.trading_date.isoformat()
            for r in integrity_reports
            if r.verification_status != VERIFICATION_VERIFIED
        )
        missing_ranges: list[MissingTimestampRange] = []
        for r in integrity_reports:
            missing_ranges.extend(r.missing_ranges)
        missing_count = sum(r.missing_count for r in integrity_reports)

        quality_result = self._quality_validator.validate_batch(
            ordered_bars,
            as_of=generated_at,
        )

        fingerprint = compute_dataset_fingerprint(
            symbol=norm_symbol,
            timeframe=norm_tf,
            start=start_ist,
            end=end_ist,
            bars=ordered_bars,
        )
        dataset_id = build_dataset_id(norm_symbol, norm_tf, fingerprint)

        actual_start = ordered_bars[0].timestamp.astimezone(IST) if ordered_bars else None
        actual_end = ordered_bars[-1].timestamp.astimezone(IST) if ordered_bars else None
        provider_name = str(
            getattr(self._repository, "name", type(self._repository).__name__)
        )
        calendar_source = str(getattr(self._calendar, "_default_source", "NseMarketCalendar"))

        manifest = ResearchDatasetManifest(
            dataset_id=dataset_id,
            symbol=norm_symbol,
            timeframe=norm_tf,
            requested_start=start_ist,
            requested_end=end_ist,
            actual_start=actual_start,
            actual_end=actual_end,
            generated_at=generated_at,
            record_count=len(ordered_bars),
            source_provider=provider_name,
            timezone="Asia/Kolkata",
            calendar_source=calendar_source,
            calendar_verified_dates=verified_dates,
            calendar_unverified_dates=unverified_dates,
            session_integrity_status=_aggregate_integrity_status(integrity_reports),
            session_integrity_reports=integrity_reports,
            missing_intervals_count=missing_count,
            missing_ranges=tuple(missing_ranges),
            quality_is_valid=quality_result.is_valid,
            quality_error_count=quality_result.error_count,
            quality_warning_count=quality_result.warning_count,
            duplicate_count=len(quality_result.duplicate_timestamps),
            fingerprint_algorithm=FINGERPRINT_ALGORITHM,
            sha256_fingerprint=fingerprint,
        )
        return ResearchDataset(
            dataset_id=dataset_id,
            symbol=norm_symbol,
            timeframe=norm_tf,
            start=start_ist,
            end=end_ist,
            bars=ordered_bars,
            record_count=len(ordered_bars),
            sha256_fingerprint=fingerprint,
            manifest=manifest,
        )
