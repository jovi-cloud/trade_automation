"""Asia/Kolkata timestamp handling. Candle timestamps denote the bar OPEN time."""

from __future__ import annotations

from datetime import datetime

from .models import IST

_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%d-%m-%Y %H:%M:%S",
            "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M")


def parse_ist(raw: str | None) -> datetime | None:
    """Parse a source timestamp. Naive values are interpreted as Asia/Kolkata; aware values are converted."""
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        dt = None
        for fmt in _FORMATS:
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            return None
    return dt.replace(tzinfo=IST) if dt.tzinfo is None else dt.astimezone(IST)


_CALENDAR = None


def load_calendar():
    """The shared NSE session calendar (config/nse_calendar.json, read-only)."""
    global _CALENDAR
    if _CALENDAR is None:
        from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar

        _CALENDAR = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
    return _CALENDAR
