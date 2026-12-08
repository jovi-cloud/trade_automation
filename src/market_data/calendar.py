"""Stage L5.1: Centralized, provenance-tracked NSE market calendar.

Supports regular sessions, weekends, full market holidays, special trading
sessions, Muhurat trading, exceptional open/close hours, and explicit
distinction between verified and unknown/unverified dates.

Independent of Kite authentication, WebSocket connections, and database state.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import json
from pathlib import Path

from src.market_data.errors import MarketDataError
from src.market_data.session import (
    IST,
    SESSION_CLOSE,
    SESSION_OPEN,
    TIMEFRAME_1M,
    TIMEFRAME_5M,
    is_weekend,
    require_aware,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CALENDAR_PATH = PROJECT_ROOT / "config" / "nse_calendar.json"

SESSION_TYPE_REGULAR = "REGULAR"
SESSION_TYPE_WEEKEND = "WEEKEND"
SESSION_TYPE_HOLIDAY = "HOLIDAY"
SESSION_TYPE_SPECIAL = "SPECIAL"
SESSION_TYPE_MUHURAT = "MUHURAT"
SESSION_TYPE_UNKNOWN = "UNKNOWN"

VALID_SESSION_TYPES = frozenset(
    {
        SESSION_TYPE_REGULAR,
        SESSION_TYPE_WEEKEND,
        SESSION_TYPE_HOLIDAY,
        SESSION_TYPE_SPECIAL,
        SESSION_TYPE_MUHURAT,
        SESSION_TYPE_UNKNOWN,
    }
)
TRADING_SESSION_TYPES = frozenset(
    {
        SESSION_TYPE_REGULAR,
        SESSION_TYPE_SPECIAL,
        SESSION_TYPE_MUHURAT,
    }
)

VERIFICATION_VERIFIED = "VERIFIED"
VERIFICATION_UNVERIFIED = "UNVERIFIED"
VALID_VERIFICATION_STATUSES = frozenset(
    {
        VERIFICATION_VERIFIED,
        VERIFICATION_UNVERIFIED,
    }
)

_TIMEFRAME_DELTAS = {
    TIMEFRAME_1M: timedelta(minutes=1),
    TIMEFRAME_5M: timedelta(minutes=5),
}


def _parse_date(value, field_name):
    if isinstance(value, datetime):
        raise MarketDataError(f"{field_name} must be a date, not datetime")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        raw = value.strip()
        try:
            return date.fromisoformat(raw)
        except ValueError as error:
            raise MarketDataError(f"Invalid {field_name}: {raw!r}") from error
    raise MarketDataError(f"{field_name} must be a date or ISO date string")


def _parse_optional_time(value, field_name):
    if value is None:
        return None
    if isinstance(value, time):
        if value.tzinfo is not None:
            raise MarketDataError(
                f"{field_name} must be a naive wall-clock time in Asia/Kolkata"
            )
        return value.replace(microsecond=0)
    if isinstance(value, str):
        raw = value.strip()
        try:
            parsed = time.fromisoformat(raw)
        except ValueError as error:
            raise MarketDataError(f"Invalid {field_name}: {raw!r}") from error
        if parsed.tzinfo is not None:
            raise MarketDataError(
                f"{field_name} must not include a timezone offset; Asia/Kolkata is used"
            )
        return parsed.replace(microsecond=0)
    raise MarketDataError(f"{field_name} must be a time, ISO time string, or None")


@dataclass(frozen=True)
class CalendarEntry:
    """One explicit NSE calendar override (holiday, special, Muhurat, or regular)."""

    trading_date: date
    session_type: str
    open_time: time | None = None
    close_time: time | None = None
    source: str = ""
    verification_status: str = VERIFICATION_VERIFIED
    effective_from: date | None = None
    effective_to: date | None = None
    notes: str | None = None

    def __post_init__(self):
        parsed_date = _parse_date(self.trading_date, "trading_date")
        if not isinstance(self.session_type, str) or not self.session_type.strip():
            raise MarketDataError("session_type is required")
        session_type = self.session_type.strip().upper()
        if session_type not in VALID_SESSION_TYPES or session_type == SESSION_TYPE_UNKNOWN:
            raise MarketDataError(f"Unsupported calendar entry session_type: {session_type}")

        if not isinstance(self.verification_status, str):
            raise MarketDataError("verification_status must be VERIFIED or UNVERIFIED")
        verification_status = self.verification_status.strip().upper()
        if verification_status not in VALID_VERIFICATION_STATUSES:
            raise MarketDataError(
                f"verification_status must be VERIFIED or UNVERIFIED, got {verification_status!r}"
            )

        if not isinstance(self.source, str) or not self.source.strip():
            raise MarketDataError("source/provenance is required for every calendar entry")
        source = self.source.strip()

        open_t = _parse_optional_time(self.open_time, "open_time")
        close_t = _parse_optional_time(self.close_time, "close_time")

        if session_type in TRADING_SESSION_TYPES:
            if open_t is None or close_t is None:
                raise MarketDataError(
                    f"{session_type} entry on {parsed_date.isoformat()} requires open_time and close_time"
                )
            if close_t <= open_t:
                raise MarketDataError(
                    f"close_time ({close_t}) must be later than open_time ({open_t})"
                )
        else:
            if open_t is not None or close_t is not None:
                raise MarketDataError(
                    f"{session_type} entry on {parsed_date.isoformat()} must not set open_time or close_time"
                )

        eff_from = (
            None
            if self.effective_from is None
            else _parse_date(self.effective_from, "effective_from")
        )
        eff_to = (
            None
            if self.effective_to is None
            else _parse_date(self.effective_to, "effective_to")
        )
        if eff_from is not None and eff_to is not None and eff_to < eff_from:
            raise MarketDataError("effective_to must not precede effective_from")

        object.__setattr__(self, "trading_date", parsed_date)
        object.__setattr__(self, "session_type", session_type)
        object.__setattr__(self, "open_time", open_t)
        object.__setattr__(self, "close_time", close_t)
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "verification_status", verification_status)
        object.__setattr__(self, "effective_from", eff_from)
        object.__setattr__(self, "effective_to", eff_to)


@dataclass(frozen=True)
class TradingSession:
    """Resolved NSE trading session for one calendar date in Asia/Kolkata."""

    trading_date: date
    session_type: str
    is_trading_day: bool
    open_at: datetime | None
    close_at: datetime | None
    source: str
    verification_status: str
    notes: str | None = None

    @property
    def is_verified(self):
        return self.verification_status == VERIFICATION_VERIFIED

    def contains(self, timestamp):
        """True when timestamp falls within [open_at, close_at) in Asia/Kolkata."""
        local = require_aware(timestamp, "timestamp")
        if not self.is_trading_day or self.open_at is None or self.close_at is None:
            return False
        return self.open_at <= local < self.close_at

    def expected_bar_times(self, timeframe=TIMEFRAME_5M):
        """Return expected Asia/Kolkata bar open timestamps for 1m or 5m."""
        if timeframe not in _TIMEFRAME_DELTAS:
            raise MarketDataError(f"Unsupported timeframe: {timeframe}")
        if not self.is_trading_day or self.open_at is None or self.close_at is None:
            return ()
        step = _TIMEFRAME_DELTAS[timeframe]
        times = []
        cursor = self.open_at
        while (cursor + step) <= self.close_at:
            times.append(cursor)
            cursor = cursor + step
        return tuple(times)


class NseMarketCalendar:
    """Centralized, dependency-injectable NSE session and holiday calendar."""

    def __init__(
        self,
        entries=(),
        *,
        verified_date_ranges=(),
        default_open=SESSION_OPEN,
        default_close=SESSION_CLOSE,
        default_source="NSE default regular schedule",
    ):
        open_t = _parse_optional_time(default_open, "default_open")
        close_t = _parse_optional_time(default_close, "default_close")
        if open_t is None or close_t is None or close_t <= open_t:
            raise MarketDataError("Invalid default session open/close times")
        if not isinstance(default_source, str) or not default_source.strip():
            raise MarketDataError("default_source is required")

        self._default_open = open_t
        self._default_close = close_t
        self._default_source = default_source.strip()

        by_date = {}
        for entry in entries:
            if not isinstance(entry, CalendarEntry):
                raise MarketDataError("entries must contain CalendarEntry instances")
            existing = by_date.get(entry.trading_date)
            if existing is not None:
                if existing == entry:
                    continue
                raise MarketDataError(
                    f"Conflicting calendar entries for {entry.trading_date.isoformat()}"
                )
            by_date[entry.trading_date] = entry
        self._entries = by_date

        ranges = []
        for item in verified_date_ranges:
            if not isinstance(item, (tuple, list)) or len(item) != 2:
                raise MarketDataError(
                    "verified_date_ranges entries must be (start_date, end_date)"
                )
            start_d = _parse_date(item[0], "verified_start")
            end_d = _parse_date(item[1], "verified_end")
            if end_d < start_d:
                raise MarketDataError("verified_end must not precede verified_start")
            ranges.append((start_d, end_d))
        self._verified_ranges = tuple(ranges)

    @classmethod
    def from_dict(cls, payload):
        """Construct an NseMarketCalendar from a parsed JSON dictionary."""
        if not isinstance(payload, dict):
            raise MarketDataError("Calendar payload must be a JSON object")
        raw_ranges = payload.get("verified_date_ranges") or ()
        verified_ranges = []
        for item in raw_ranges:
            if isinstance(item, dict):
                verified_ranges.append((item.get("start"), item.get("end")))
            else:
                verified_ranges.append(item)

        raw_entries = payload.get("entries") or ()
        entries = []
        for raw in raw_entries:
            if not isinstance(raw, dict):
                raise MarketDataError("Each calendar entry must be a JSON object")
            entries.append(
                CalendarEntry(
                    trading_date=raw.get("trading_date"),
                    session_type=raw.get("session_type"),
                    open_time=raw.get("open_time"),
                    close_time=raw.get("close_time"),
                    source=raw.get("source", ""),
                    verification_status=raw.get(
                        "verification_status", VERIFICATION_VERIFIED
                    ),
                    effective_from=raw.get("effective_from"),
                    effective_to=raw.get("effective_to"),
                    notes=raw.get("notes"),
                )
            )
        return cls(
            entries=entries,
            verified_date_ranges=verified_ranges,
            default_open=payload.get("default_open", SESSION_OPEN),
            default_close=payload.get("default_close", SESSION_CLOSE),
            default_source=payload.get(
                "default_source", "NSE default regular schedule"
            ),
        )

    @classmethod
    def from_json_file(cls, path=DEFAULT_CALENDAR_PATH):
        """Load an NseMarketCalendar from a JSON file on disk."""
        target = Path(path)
        if not target.exists():
            raise MarketDataError(f"Calendar file not found: {target}")
        try:
            payload = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise MarketDataError(f"Failed to load calendar file {target}: {error}") from error
        return cls.from_dict(payload)

    def _is_date_in_verified_ranges(self, day):
        return any(start_d <= day <= end_d for start_d, end_d in self._verified_ranges)

    def get_session(self, day):
        """Return the resolved TradingSession for day in Asia/Kolkata."""
        target_day = _parse_date(day, "day")
        entry = self._entries.get(target_day)
        if entry is not None:
            is_trading = entry.session_type in TRADING_SESSION_TYPES
            open_at = (
                datetime.combine(target_day, entry.open_time, tzinfo=IST)
                if is_trading
                else None
            )
            close_at = (
                datetime.combine(target_day, entry.close_time, tzinfo=IST)
                if is_trading
                else None
            )
            return TradingSession(
                trading_date=target_day,
                session_type=entry.session_type,
                is_trading_day=is_trading,
                open_at=open_at,
                close_at=close_at,
                source=entry.source,
                verification_status=entry.verification_status,
                notes=entry.notes,
            )

        if is_weekend(target_day):
            return TradingSession(
                trading_date=target_day,
                session_type=SESSION_TYPE_WEEKEND,
                is_trading_day=False,
                open_at=None,
                close_at=None,
                source="NSE weekend rule",
                verification_status=VERIFICATION_VERIFIED,
            )

        open_at = datetime.combine(target_day, self._default_open, tzinfo=IST)
        close_at = datetime.combine(target_day, self._default_close, tzinfo=IST)
        if self._is_date_in_verified_ranges(target_day):
            return TradingSession(
                trading_date=target_day,
                session_type=SESSION_TYPE_REGULAR,
                is_trading_day=True,
                open_at=open_at,
                close_at=close_at,
                source=self._default_source,
                verification_status=VERIFICATION_VERIFIED,
            )

        return TradingSession(
            trading_date=target_day,
            session_type=SESSION_TYPE_UNKNOWN,
            is_trading_day=True,
            open_at=open_at,
            close_at=close_at,
            source=self._default_source,
            verification_status=VERIFICATION_UNVERIFIED,
            notes="Date outside verified calendar ranges; default weekday schedule assumed",
        )

    def is_trading_day(self, day):
        return self.get_session(day).is_trading_day

    def is_holiday(self, day):
        return self.get_session(day).session_type == SESSION_TYPE_HOLIDAY

    def is_verified(self, day):
        return self.get_session(day).is_verified

    def is_in_session(self, timestamp):
        local = require_aware(timestamp, "timestamp")
        return self.get_session(local.date()).contains(local)

    def expected_bar_times(self, day, timeframe=TIMEFRAME_5M):
        return self.get_session(day).expected_bar_times(timeframe=timeframe)

    def iter_expected_bar_times(self, start, end, *, timeframe=TIMEFRAME_5M):
        start_ist = require_aware(start, "start")
        end_ist = require_aware(end, "end")
        if end_ist <= start_ist:
            raise MarketDataError("end must be later than start")
        if timeframe not in _TIMEFRAME_DELTAS:
            raise MarketDataError(f"Unsupported timeframe: {timeframe}")

        day = start_ist.date()
        last = end_ist.date()
        while day <= last:
            for bar_time in self.expected_bar_times(day, timeframe=timeframe):
                if start_ist <= bar_time < end_ist:
                    yield bar_time
            day += timedelta(days=1)

    def unverified_dates(self, start_day, end_day):
        start_d = _parse_date(start_day, "start_day")
        end_d = _parse_date(end_day, "end_day")
        if end_d < start_d:
            raise MarketDataError("end_day must not precede start_day")
        result = []
        cursor = start_d
        while cursor <= end_d:
            if not self.is_verified(cursor):
                result.append(cursor)
            cursor += timedelta(days=1)
        return tuple(result)
