"""Choose candles that were already complete at the scan timestamp.

A 5-minute candle is stamped at its open. It completes five minutes later,
so the 09:55 candle is usable at 10:00 and not before. Incomplete candles
and candles that close after as_of are ignored. No value is filled in for
a missing bar.
"""

from datetime import date, timedelta, timezone
from decimal import Decimal

from src.agents.momentum.models import (
    WARNING_DUPLICATE,
    WARNING_FORMING,
    WARNING_INCOMPLETE,
    WARNING_INVALID,
    WARNING_PARTIAL_SESSION,
    WARNING_PREVIOUS_CLOSE,
    SymbolSnapshot,
    freeze_warnings,
)
from src.market_data.models import NSE, TIMEFRAME_5M, VOLUME_AVAILABLE
from src.market_data.session import BAR_MINUTES, IST, is_weekend, session_bar_times
from src.market_data.validation import validate_bars


def _instant(timestamp):
    return timestamp.astimezone(timezone.utc)


def _close_time(timestamp):
    return timestamp.astimezone(IST) + timedelta(minutes=BAR_MINUTES)


def last_completed_open(scan_day, as_of):
    """Last regular-session open whose candle has closed by as_of."""
    completed = [
        bar_time
        for bar_time in session_bar_times(scan_day)
        if _close_time(bar_time) <= as_of
    ]
    if not completed:
        return None
    return completed[-1]


def index_visible_bars(bars, as_of):
    """Map symbol to completed, valid bars whose close time is at or before as_of.

    Also return per-symbol warnings for candles that were present but unusable.
    """
    scan_day = as_of.astimezone(IST).date()
    grouped = {}
    warnings = {}
    for bar in bars:
        if bar.exchange != NSE or bar.timeframe != TIMEFRAME_5M:
            continue
        local_open = bar.timestamp.astimezone(IST)
        if _close_time(local_open) > as_of:
            if local_open.date() == scan_day:
                warnings.setdefault(bar.symbol, set()).add(WARNING_FORMING)
            continue
        if not bar.is_complete:
            warnings.setdefault(bar.symbol, set()).add(WARNING_INCOMPLETE)
            continue
        if not validate_bars((bar,)).is_valid:
            warnings.setdefault(bar.symbol, set()).add(WARNING_INVALID)
            continue
        key = (bar.symbol, _instant(local_open))
        grouped.setdefault(key, []).append(bar)

    usable = {}
    for (symbol, instant), items in grouped.items():
        if len(items) > 1:
            warnings.setdefault(symbol, set()).add(WARNING_DUPLICATE)
            continue
        usable.setdefault(symbol, {})[instant] = items[0]
    return usable, warnings


def _bar_on(bars_by_instant, day, hour, minute):
    for bar_time in session_bar_times(day):
        if bar_time.hour == hour and bar_time.minute == minute:
            return bars_by_instant.get(_instant(bar_time))
    return None


def previous_session_close(bars_by_instant, scan_day, search_days):
    """Close of the latest prior session's 15:25 candle, if that candle exists.

    Weekends are skipped. A weekday without that candle is skipped rather
    than replaced with an earlier bar from the same day. The search stops
    after search_days calendar days.
    """
    day = scan_day - timedelta(days=1)
    searched = 0
    while searched < search_days:
        if not is_weekend(day):
            bar = _bar_on(bars_by_instant, day, 15, 25)
            if bar is not None:
                return bar.close, day
        searched += 1
        day -= timedelta(days=1)
    return None, None


def interval_volume(bars_by_instant, day, last_open):
    """Sum volume from 09:15 through the same clock time as last_open.

    Returns None when any candle in that interval is missing. Missing volume
    is not treated as zero.
    """
    if last_open is None:
        return None
    limit = (last_open.hour, last_open.minute)
    total = 0
    for bar_time in session_bar_times(day):
        clock = (bar_time.hour, bar_time.minute)
        if clock > limit:
            break
        bar = bars_by_instant.get(_instant(bar_time))
        if bar is None or bar.volume_status != VOLUME_AVAILABLE:
            return None
        total += bar.volume
    return total


def historical_interval_volumes(bars_by_instant, scan_day, last_open, search_days, required):
    """Most recent prior sessions that have the full same-clock interval."""
    volumes = []
    day = scan_day - timedelta(days=1)
    searched = 0
    while searched < search_days and len(volumes) < required:
        if not is_weekend(day):
            total = interval_volume(bars_by_instant, day, last_open)
            if total is not None:
                volumes.append(total)
        searched += 1
        day -= timedelta(days=1)
    return tuple(volumes)


def _turnover(bars_by_instant, day, last_open):
    if last_open is None:
        return Decimal("0"), True, []
    limit = (last_open.hour, last_open.minute)
    total = Decimal("0")
    partial = False
    unavailable_volume = False
    present = []
    for bar_time in session_bar_times(day):
        clock = (bar_time.hour, bar_time.minute)
        if clock > limit:
            break
        bar = bars_by_instant.get(_instant(bar_time))
        if bar is None:
            partial = True
            continue
        present.append(bar)
        if bar.volume_status != VOLUME_AVAILABLE:
            unavailable_volume = True
            continue
        total += bar.close * bar.volume
    if unavailable_volume:
        return None, partial, present
    return total, partial, present


def _fallback_previous_close(symbol, scan_day, previous_closes):
    if not previous_closes or symbol not in previous_closes:
        return None, None
    entry = previous_closes[symbol]
    if not isinstance(entry, tuple) or len(entry) != 2:
        return None, None
    close_price, session_day = entry
    if (
        isinstance(close_price, bool)
        or not isinstance(close_price, Decimal)
        or not close_price.is_finite()
        or close_price <= 0
    ):
        return None, None
    if not isinstance(session_day, date) or session_day >= scan_day:
        return None, None
    return close_price, session_day


def build_snapshot(
    symbol,
    bars_by_instant,
    as_of,
    config,
    extra_warnings=(),
    *,
    previous_closes=None,
):
    """Assemble one symbol's inputs from bars already filtered to as_of."""
    scan_day = as_of.astimezone(IST).date()
    last_open = last_completed_open(scan_day, as_of)
    warnings = set(extra_warnings)
    previous_close, previous_session = previous_session_close(
        bars_by_instant,
        scan_day,
        config.history_search_days,
    )
    if previous_close is None and previous_closes is not None:
        previous_close, previous_session = _fallback_previous_close(
            symbol,
            scan_day,
            previous_closes,
        )
    if previous_close is None:
        warnings.add(WARNING_PREVIOUS_CLOSE)

    opening_bar = _bar_on(bars_by_instant, scan_day, 9, 15)
    session_open = opening_bar.open if opening_bar is not None else None

    turnover, partial, present = _turnover(bars_by_instant, scan_day, last_open)
    if partial:
        warnings.add(WARNING_PARTIAL_SESSION)
    latest = max(present, key=lambda bar: bar.timestamp) if present else None
    cumulative = interval_volume(bars_by_instant, scan_day, last_open)
    history = historical_interval_volumes(
        bars_by_instant,
        scan_day,
        last_open,
        config.history_search_days,
        config.relative_volume_sessions,
    )
    if latest is None:
        latest_open = None
        latest_close = None
        latest_timestamp = None
    else:
        latest_open = latest.open
        latest_close = latest.close
        latest_timestamp = latest.timestamp.astimezone(IST)
    return SymbolSnapshot(
        symbol=symbol,
        previous_close=previous_close,
        previous_session=previous_session,
        session_open=session_open,
        latest_open=latest_open,
        latest_close=latest_close,
        latest_timestamp=latest_timestamp,
        cumulative_volume=cumulative,
        historical_cumulative_volumes=history,
        approximate_turnover=turnover,
        warnings=freeze_warnings(warnings),
    )
