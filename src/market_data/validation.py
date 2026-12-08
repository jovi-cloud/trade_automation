"""Structural checks for OHLCV candles.

Invalid candles stay in the report. Nothing in this module rewrites a bad
price or drops a duplicate to force the series to look valid.
"""

from dataclasses import dataclass
from datetime import timedelta

from src.market_data.errors import MarketDataError, ValidationIssue
from src.market_data.models import (
    NSE,
    TIMEFRAME_5M,
    VOLUME_AVAILABLE,
    VOLUME_UNAVAILABLE,
)
from src.market_data.session import IST, TIMEFRAME_1M, find_session_coverage


@dataclass(frozen=True)
class BarValidation:
    """Result of checking a series.

    is_valid is true only when there are no structural issues. A valid series
    can still contain incomplete candles or session gaps. Confirmed closes
    are the bars for which is_complete is true.
    """

    issues: tuple
    missing_intervals: tuple
    empty_sessions: tuple
    unconfirmed_intervals: tuple
    incomplete_bars: tuple

    @property
    def is_valid(self):
        return not self.issues


def confirmed_bars(bars):
    """Return only candles explicitly marked complete."""
    return tuple(bar for bar in bars if bar.is_complete)


def _issue(code, message, bar=None):
    if bar is None:
        return ValidationIssue(code, message)
    return ValidationIssue(code, message, bar.symbol, bar.timestamp)


def _structural_issues(bars):
    issues = []
    seen = {}
    previous = {}
    for bar in bars:
        if bar.timestamp.tzinfo is None:
            issues.append(_issue("naive_timestamp", "timestamp is not timezone-aware", bar))
        for name in ("open", "high", "low", "close"):
            price = getattr(bar, name)
            if price <= 0:
                issues.append(
                    _issue(
                        "non_positive_price",
                        f"{name} must be greater than zero",
                        bar,
                    )
                )
        if bar.high < bar.open or bar.high < bar.close:
            issues.append(
                _issue(
                    "high_below_open_or_close",
                    "high must be greater than or equal to open and close",
                    bar,
                )
            )
        if bar.low > bar.open or bar.low > bar.close:
            issues.append(
                _issue(
                    "low_above_open_or_close",
                    "low must be less than or equal to open and close",
                    bar,
                )
            )
        if bar.high < bar.low:
            issues.append(
                _issue(
                    "high_below_low",
                    "high must be greater than or equal to low",
                    bar,
                )
            )
        if bar.volume < 0:
            issues.append(_issue("negative_volume", "volume must be zero or positive", bar))
        if bar.volume_status not in (VOLUME_AVAILABLE, VOLUME_UNAVAILABLE):
            issues.append(
                _issue(
                    "invalid_volume_status",
                    "volume_status must be AVAILABLE or UNAVAILABLE",
                    bar,
                )
            )
        elif bar.volume_status == VOLUME_UNAVAILABLE and bar.volume != 0:
            issues.append(
                _issue(
                    "unavailable_volume_non_zero",
                    "volume must be 0 when volume_status is UNAVAILABLE",
                    bar,
                )
            )
        if bar.timeframe in (TIMEFRAME_1M, TIMEFRAME_5M) and bar.timestamp.tzinfo is not None:
            local = bar.timestamp.astimezone(IST)
            minutes = (local.hour * 60) + local.minute
            open_minutes = (9 * 60) + 15
            on_weekday = local.weekday() < 5
            if bar.timeframe == TIMEFRAME_5M:
                last_minutes = (15 * 60) + 25
                aligned = (
                    on_weekday
                    and local.second == 0
                    and local.microsecond == 0
                    and (minutes - open_minutes) % 5 == 0
                    and open_minutes <= minutes <= last_minutes
                )
                if not aligned:
                    issues.append(
                        _issue(
                            "not_regular_5m_bar",
                            "5-minute bar is not an NSE regular-session open time",
                            bar,
                        )
                    )
            else:
                last_minutes = (15 * 60) + 29
                aligned = (
                    on_weekday
                    and local.second == 0
                    and local.microsecond == 0
                    and open_minutes <= minutes <= last_minutes
                )
                if not aligned:
                    issues.append(
                        _issue(
                            "not_regular_1m_bar",
                            "1-minute bar is not an NSE regular-session open time",
                            bar,
                        )
                    )
        key = bar.identity()
        if key in seen:
            issues.append(
                _issue(
                    "duplicate_bar",
                    "duplicate symbol, timeframe, and timestamp",
                    bar,
                )
            )
        else:
            seen[key] = bar
        series = (bar.symbol, bar.timeframe)
        prior = previous.get(series)
        if (
            prior is not None
            and bar.timestamp.tzinfo is not None
            and prior.tzinfo is not None
            and bar.timestamp < prior
        ):
            issues.append(
                _issue(
                    "unordered_bars",
                    "candles are not in chronological order",
                    bar,
                )
            )
        if bar.timestamp.tzinfo is not None:
            previous[series] = bar.timestamp
    return tuple(issues)


def validate_bars(bars, *, start=None, end=None, holidays=(), timeframe=None):
    """Validate OHLC, duplicates, order, timezone, and NSE session gaps.

    When start and end are omitted, gaps are checked only inside days that
    already contain candles. Weekends are ignored. Dates in holidays are
    ignored. Empty weekdays are listed on empty_sessions and are not turned
    into per-candle missing intervals.
    """
    issues = _structural_issues(bars)
    incomplete = tuple(bar for bar in bars if not bar.is_complete)
    nse_bars = [bar for bar in bars if bar.exchange == NSE]
    effective_tf = timeframe
    if effective_tf is None:
        observed_tfs = {
            bar.timeframe
            for bar in nse_bars
            if bar.timeframe in (TIMEFRAME_1M, TIMEFRAME_5M)
        }
        effective_tf = next(iter(observed_tfs)) if len(observed_tfs) == 1 else TIMEFRAME_5M

    if start is None and end is None:
        coverage = _coverage_inside_observed_days(nse_bars, holidays, timeframe=effective_tf)
    else:
        if start is None or end is None:
            raise MarketDataError("start and end must be supplied together")
        coverage = find_session_coverage(
            nse_bars, start, end, holidays, timeframe=effective_tf
        )
    return BarValidation(
        issues=issues,
        missing_intervals=coverage.missing_intervals,
        empty_sessions=coverage.empty_sessions,
        unconfirmed_intervals=coverage.unconfirmed_intervals,
        incomplete_bars=incomplete,
    )


def _coverage_inside_observed_days(bars, holidays, *, timeframe=TIMEFRAME_5M):
    from src.market_data.session import SessionCoverage

    if not bars:
        return SessionCoverage((), (), ())
    step = timedelta(minutes=1 if timeframe == TIMEFRAME_1M else 5)
    missing = []
    unconfirmed = []
    by_day = {}
    for bar in bars:
        if bar.timeframe != timeframe or bar.timestamp.tzinfo is None:
            continue
        day = bar.timestamp.astimezone(IST).date()
        by_day.setdefault(day, []).append(bar)
    for day_bars in by_day.values():
        instants = [bar.timestamp for bar in day_bars]
        start = min(instants)
        end = max(instants) + step
        coverage = find_session_coverage(
            day_bars, start, end, holidays, timeframe=timeframe
        )
        missing.extend(coverage.missing_intervals)
        unconfirmed.extend(coverage.unconfirmed_intervals)
    return SessionCoverage(tuple(missing), (), tuple(unconfirmed))
