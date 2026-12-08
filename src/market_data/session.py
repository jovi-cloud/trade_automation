"""Regular NSE cash-session clock.

The session used here is 09:15–15:30 Asia/Kolkata. Five-minute candles are
timestamped at their open, so the last candle opens at 15:25.

Weekends are never treated as missing candles. This module does not contain
an NSE holiday list. Callers may pass holiday dates they already know.
A weekday with no candles is reported as an empty session, not as 75
ordinary missing candles, because that day may be a holiday.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from src.market_data.errors import MarketDataError

IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = time(9, 15)
SESSION_CLOSE = time(15, 30)
TIMEFRAME_1M = "1m"
TIMEFRAME_5M = "5m"
BAR_MINUTES = 5
BARS_PER_SESSION = 75  # 09:15 inclusive through 15:25 inclusive
BARS_PER_SESSION_1M = 375  # 09:15 inclusive through 15:29 inclusive

_TIMEFRAME_SPECS = {
    TIMEFRAME_1M: (1, BARS_PER_SESSION_1M),
    TIMEFRAME_5M: (BAR_MINUTES, BARS_PER_SESSION),
}


def require_aware(timestamp, name):
    if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
        raise MarketDataError(
            f"{name} must be timezone-aware. "
            "Trading dates are interpreted in Asia/Kolkata."
        )
    return timestamp.astimezone(IST)


def is_weekend(day):
    return day.weekday() >= 5


def session_bar_times(day, *, timeframe=TIMEFRAME_5M):
    """Open times of regular NSE candles on one date for timeframe ('1m' or '5m').

    Saturday and Sunday return no times. A holiday is not detected here.
    """
    if not isinstance(day, date):
        raise MarketDataError("day must be a date")
    if timeframe not in _TIMEFRAME_SPECS:
        raise MarketDataError(f"Unsupported timeframe: {timeframe}")
    if is_weekend(day):
        return ()
    step_minutes, count = _TIMEFRAME_SPECS[timeframe]
    opening = datetime.combine(day, SESSION_OPEN, tzinfo=IST)
    step = timedelta(minutes=step_minutes)
    return tuple(opening + (step * index) for index in range(count))


def iter_expected_bar_times(start, end, holidays=(), *, timeframe=TIMEFRAME_5M):
    """Session open times in [start, end), skipping weekends and given holidays.

    holidays is an optional set of dates supplied by the caller. No exchange
    holiday calendar is built into this function.
    """
    start_ist = require_aware(start, "start")
    end_ist = require_aware(end, "end")
    if end_ist <= start_ist:
        raise MarketDataError("end must be later than start")
    if timeframe not in _TIMEFRAME_SPECS:
        raise MarketDataError(f"Unsupported timeframe: {timeframe}")
    holiday_dates = frozenset(holidays)
    day = start_ist.date()
    last = end_ist.date()
    while day <= last:
        if not is_weekend(day) and day not in holiday_dates:
            for bar_time in session_bar_times(day, timeframe=timeframe):
                if start_ist <= bar_time < end_ist:
                    yield bar_time
        day += timedelta(days=1)


@dataclass(frozen=True)
class SessionCoverage:
    """Gaps inside a requested window.

    missing_intervals are session opens that have no candle on a day which
    already has at least one candle. empty_sessions are weekdays in the
    window with no candles at all. empty_sessions are not labelled as
    ordinary missing candles. unconfirmed_intervals have a candle whose
    is_complete flag is false, so they are not confirmed closes.
    """

    missing_intervals: tuple
    empty_sessions: tuple
    unconfirmed_intervals: tuple


def _in_window(bar, start, end):
    if bar.timestamp.tzinfo is None:
        return False
    return start <= bar.timestamp < end


def find_session_coverage(bars, start, end, holidays=(), *, timeframe=TIMEFRAME_5M):
    """Compare bars with the regular NSE session inside [start, end) for timeframe."""
    start_ist = require_aware(start, "start")
    end_ist = require_aware(end, "end")
    if end_ist <= start_ist:
        raise MarketDataError("end must be later than start")
    if timeframe not in _TIMEFRAME_SPECS:
        raise MarketDataError(f"Unsupported timeframe: {timeframe}")

    selected = [
        bar for bar in bars if bar.timeframe == timeframe and _in_window(bar, start, end)
    ]
    by_day = {}
    for bar in selected:
        day = bar.timestamp.astimezone(IST).date()
        by_day.setdefault(day, []).append(bar)

    missing = []
    empty = []
    unconfirmed = []
    for bar_time in iter_expected_bar_times(start, end, holidays, timeframe=timeframe):
        day = bar_time.date()
        day_bars = by_day.get(day, [])
        if not day_bars:
            if day not in empty:
                empty.append(day)
            continue
        same_instant = [
            bar
            for bar in day_bars
            if bar.timestamp.astimezone(timezone.utc)
            == bar_time.astimezone(timezone.utc)
        ]
        if not same_instant:
            missing.append(bar_time)
        elif not any(bar.is_complete for bar in same_instant):
            unconfirmed.append(bar_time)
    return SessionCoverage(
        missing_intervals=tuple(missing),
        empty_sessions=tuple(empty),
        unconfirmed_intervals=tuple(unconfirmed),
    )
