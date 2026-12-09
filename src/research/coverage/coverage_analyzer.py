"""Read-only historical coverage analyzer over repository, calendar, and L5 validators."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any, Callable, Iterable

from src.market_data.calendar import NseMarketCalendar, VERIFICATION_VERIFIED
from src.market_data.models import MarketBar
from src.market_data.quality_validation import CandleQualityConfig, CandleQualityValidator
from src.market_data.session import IST, require_aware
from src.market_data.session_integrity import (
    INTEGRITY_COMPLETE,
    INTEGRITY_INCOMPLETE_DATA,
    INTEGRITY_MISSING_DATA,
    INTEGRITY_NOT_A_TRADING_DAY,
    INTEGRITY_PARTIAL_SESSION,
    INTEGRITY_UNEXPECTED_DATA,
    INTEGRITY_UNVERIFIED,
    MarketSessionIntegrityChecker,
)
from src.research.coverage.models import (
    DailyCoverageEntry,
    HistoricalCoverageReport,
    MultiTimeframeComparison,
    TimeframeCoverageSummary,
)
from src.research.coverage.readiness import assess_coverage_readiness
from src.research.exceptions import (
    InvalidResearchRangeError,
    UnsupportedResearchScopeError,
)
from src.research.models import (
    SUPPORTED_RESEARCH_SYMBOLS,
    SUPPORTED_RESEARCH_TIMEFRAMES,
)


class HistoricalCoverageAnalyzer:
    """Read-only NIFTY historical coverage and readiness diagnostic."""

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

    def analyze(
        self,
        *,
        symbol: str = "NIFTY",
        start_date: date,
        end_date: date,
        timeframes: Iterable[str] = ("1m", "5m"),
    ) -> HistoricalCoverageReport:
        """Analyze historical coverage and research readiness across [start_date, end_date]."""
        norm_symbol = str(symbol or "").strip().upper()
        if norm_symbol not in SUPPORTED_RESEARCH_SYMBOLS:
            raise UnsupportedResearchScopeError(
                f"Unsupported coverage symbol {norm_symbol!r}; only {SUPPORTED_RESEARCH_SYMBOLS} supported"
            )
        norm_tfs = tuple(dict.fromkeys(str(tf).strip() for tf in timeframes))
        if not norm_tfs:
            raise UnsupportedResearchScopeError("At least one timeframe is required")
        for tf in norm_tfs:
            if tf not in SUPPORTED_RESEARCH_TIMEFRAMES:
                raise UnsupportedResearchScopeError(
                    f"Unsupported coverage timeframe {tf!r}; only {SUPPORTED_RESEARCH_TIMEFRAMES} supported"
                )
        if not isinstance(start_date, date) or not isinstance(end_date, date) or end_date < start_date:
            raise InvalidResearchRangeError("end_date must be >= start_date")

        now_ist = require_aware(self._clock(), "assessed_at").astimezone(IST)
        range_start = datetime.combine(start_date, time(0, 0), tzinfo=IST)
        range_end = datetime.combine(end_date + timedelta(days=1), time(0, 0), tzinfo=IST)

        summaries: dict[str, TimeframeCoverageSummary] = {}
        readiness: dict[str, object] = {}

        for tf in norm_tfs:
            bars = self._repository.get_historical_bars(
                norm_symbol,
                tf,
                range_start,
                range_end,
            )
            bars_by_date: dict[date, list[MarketBar]] = {}
            for bar in bars:
                bars_by_date.setdefault(bar.timestamp.astimezone(IST).date(), []).append(bar)

            integrity_reports = self._integrity_checker.check_date_range(
                norm_symbol,
                start_date,
                end_date,
                timeframes=(tf,),
                as_of=now_ist,
            )

            daily_entries: list[DailyCoverageEntry] = []
            verified_trading = 0
            complete = 0
            partial = 0
            missing = 0
            incomplete = 0
            unexpected = 0
            unverified = 0
            non_trading = 0

            for rep in integrity_reports:
                day_bars = bars_by_date.get(rep.trading_date, [])
                q_res = self._quality_validator.validate_batch(day_bars, as_of=now_ist)
                is_verified = rep.verification_status == VERIFICATION_VERIFIED

                if not is_verified:
                    unverified += 1
                    expected_cnt = None
                    missing_cnt = None
                elif rep.status == INTEGRITY_NOT_A_TRADING_DAY:
                    non_trading += 1
                    expected_cnt = 0
                    missing_cnt = 0
                else:
                    verified_trading += 1
                    expected_cnt = rep.expected_count
                    missing_cnt = rep.missing_count

                if rep.status == INTEGRITY_COMPLETE:
                    complete += 1
                elif rep.status == INTEGRITY_PARTIAL_SESSION:
                    partial += 1
                elif rep.status == INTEGRITY_MISSING_DATA:
                    missing += 1
                elif rep.status == INTEGRITY_INCOMPLETE_DATA:
                    incomplete += 1
                elif rep.status == INTEGRITY_UNEXPECTED_DATA:
                    unexpected += 1

                first_ts = day_bars[0].timestamp.astimezone(IST) if day_bars else None
                last_ts = day_bars[-1].timestamp.astimezone(IST) if day_bars else None

                daily_entries.append(
                    DailyCoverageEntry(
                        trading_date=rep.trading_date,
                        timeframe=tf,
                        session_type=rep.session_type,
                        verification_status=rep.verification_status,
                        expected_count=expected_cnt,
                        actual_count=len(day_bars),
                        missing_count=missing_cnt,
                        duplicate_count=rep.duplicate_count,
                        unexpected_count=rep.unexpected_count,
                        first_bar_at=first_ts,
                        last_bar_at=last_ts,
                        session_integrity_status=rep.status,
                        quality_is_valid=q_res.is_valid,
                        quality_error_count=q_res.error_count,
                        quality_warning_count=q_res.warning_count,
                    )
                )

            ordered_all = sorted(bars, key=lambda b: b.timestamp)
            summary = TimeframeCoverageSummary(
                symbol=norm_symbol,
                timeframe=tf,
                start_date=start_date,
                end_date=end_date,
                first_bar_at=ordered_all[0].timestamp.astimezone(IST) if ordered_all else None,
                last_bar_at=ordered_all[-1].timestamp.astimezone(IST) if ordered_all else None,
                total_candles=len(ordered_all),
                verified_trading_sessions=verified_trading,
                complete_sessions=complete,
                partial_sessions=partial,
                missing_data_sessions=missing,
                incomplete_data_sessions=incomplete,
                unexpected_data_sessions=unexpected,
                unverified_dates=unverified,
                verified_non_trading_dates=non_trading,
                daily_entries=tuple(daily_entries),
            )
            summaries[tf] = summary
            readiness[tf] = assess_coverage_readiness(summary, clock=lambda: now_ist)

        comparison = None
        if "1m" in summaries and "5m" in summaries:
            comparison = self._compare_timeframes(summaries["1m"], summaries["5m"])

        return HistoricalCoverageReport(
            symbol=norm_symbol,
            start_date=start_date,
            end_date=end_date,
            timeframes=norm_tfs,
            summaries_by_timeframe=tuple((tf, summaries[tf]) for tf in norm_tfs),
            multi_timeframe_comparison=comparison,
            readiness_by_timeframe=tuple((tf, readiness[tf]) for tf in norm_tfs),
            assessed_at=now_ist,
        )

    @staticmethod
    def _compare_timeframes(
        s_1m: TimeframeCoverageSummary,
        s_5m: TimeframeCoverageSummary,
    ) -> MultiTimeframeComparison:
        by_date_1m = {e.trading_date: e for e in s_1m.daily_entries}
        by_date_5m = {e.trading_date: e for e in s_5m.daily_entries}
        all_dates = sorted(set(by_date_1m.keys()) | set(by_date_5m.keys()))

        matching: list[str] = []
        only_1m: list[str] = []
        only_5m: list[str] = []
        per_date: list[tuple[str, int, int, str, str]] = []

        for d in all_dates:
            e1 = by_date_1m[d]
            e5 = by_date_5m[d]
            d_iso = d.isoformat()
            if e1.actual_count > 0 and e5.actual_count > 0:
                matching.append(d_iso)
            elif e1.actual_count > 0 and e5.actual_count == 0:
                only_1m.append(d_iso)
            elif e5.actual_count > 0 and e1.actual_count == 0:
                only_5m.append(d_iso)
            per_date.append(
                (
                    d_iso,
                    e1.actual_count,
                    e5.actual_count,
                    e1.session_integrity_status,
                    e5.session_integrity_status,
                )
            )

        return MultiTimeframeComparison(
            matching_dates=tuple(matching),
            only_1m_dates=tuple(only_1m),
            only_5m_dates=tuple(only_5m),
            per_date_comparison=tuple(per_date),
        )
