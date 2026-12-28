"""Observational NSE session classification for live NIFTY intelligence (M8).

Uses the existing exchange calendar. Does not modify collector modules.
Weekend or holiday evidence is never classified as a fresh live session.
"""

from __future__ import annotations

from datetime import datetime, time
from pathlib import Path

from src.market_data.calendar import (
    DEFAULT_CALENDAR_PATH,
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_WEEKEND,
    NseMarketCalendar,
)
from src.market_data.session import IST, SESSION_CLOSE, SESSION_OPEN, require_aware

PRE_MARKET = "PRE_MARKET"
MARKET_OPEN = "MARKET_OPEN"
INTRADAY = "INTRADAY"
MARKET_CLOSE = "MARKET_CLOSE"
WEEKEND = "WEEKEND"
HOLIDAY = "HOLIDAY"
UNKNOWN = "UNKNOWN"
FEED_DISCONNECTED = "FEED_DISCONNECTED"
STALE_DATA = "STALE_DATA"

_OPEN_WINDOW_END = time(9, 30)


def classify_session_state(
    now: datetime,
    *,
    calendar: NseMarketCalendar | None = None,
    calendar_path: Path | None = None,
    bars_available: bool = True,
    freshness: str | None = None,
    feed_connected: bool | None = None,
) -> str:
    stamp = require_aware(now, "now").astimezone(IST)
    if feed_connected is False:
        return FEED_DISCONNECTED
    cal = calendar
    if cal is None:
        path = calendar_path or DEFAULT_CALENDAR_PATH
        try:
            cal = NseMarketCalendar.from_json_file(path)
        except Exception:  # noqa: BLE001
            cal = None
    day = stamp.date()
    session_type = None
    if cal is not None:
        try:
            info = cal.get_session(day)
            session_type = getattr(info, "session_type", None)
        except Exception:  # noqa: BLE001
            session_type = None
    if session_type == SESSION_TYPE_WEEKEND or stamp.weekday() >= 5:
        return WEEKEND
    if session_type == SESSION_TYPE_HOLIDAY:
        return HOLIDAY
    clock = stamp.time()
    if clock < SESSION_OPEN:
        state = PRE_MARKET
    elif SESSION_OPEN <= clock < _OPEN_WINDOW_END:
        state = MARKET_OPEN
    elif _OPEN_WINDOW_END <= clock < SESSION_CLOSE:
        state = INTRADAY
    else:
        state = MARKET_CLOSE
    if not bars_available and state in {MARKET_OPEN, INTRADAY}:
        return FEED_DISCONNECTED
    if freshness and freshness != "FRESH" and state in {MARKET_OPEN, INTRADAY}:
        return STALE_DATA
    return state
