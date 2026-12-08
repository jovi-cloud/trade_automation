"""Stage L5.2: Read-only Market Session Integrity diagnostics.

Compares stored PostgreSQL candles against NseMarketCalendar session schedules
for 1m and 5m timeframes without modifying, repairing, or fabricating data.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from src.market_data.calendar import (
    NseMarketCalendar,
    SESSION_TYPE_UNKNOWN,
    VERIFICATION_UNVERIFIED,
)
from src.market_data.errors import MarketDataError
from src.market_data.session import IST, TIMEFRAME_1M, TIMEFRAME_5M, require_aware

INTEGRITY_COMPLETE = "COMPLETE"
INTEGRITY_MISSING_DATA = "MISSING_DATA"
INTEGRITY_INCOMPLETE_DATA = "INCOMPLETE_DATA"
INTEGRITY_UNEXPECTED_DATA = "UNEXPECTED_DATA"
INTEGRITY_PARTIAL_SESSION = "PARTIAL_SESSION"
INTEGRITY_UNVERIFIED = "UNVERIFIED"
INTEGRITY_NOT_A_TRADING_DAY = "NOT_A_TRADING_DAY"
INTEGRITY_IN_PROGRESS = "IN_PROGRESS"

_STEP_FOR_TIMEFRAME = {
    TIMEFRAME_1M: timedelta(minutes=1),
    TIMEFRAME_5M: timedelta(minutes=5),
}


@dataclass(frozen=True)
class MissingTimestampRange:
    """Contiguous [start, end) range of missing expected candle opens."""

    start: datetime
    end: datetime
    count: int


@dataclass(frozen=True)
class SessionIntegrityReport:
    """Structured diagnostic result for one (symbol, trading_date, timeframe)."""

    symbol: str
    trading_date: date
    timeframe: str
    session_type: str
    verification_status: str
    expected_open: datetime | None
    expected_close: datetime | None
    expected_count: int
    present_count: int
    missing_count: int
    incomplete_count: int
    unexpected_count: int
    duplicate_count: int
    forming_count: int
    missing_ranges: tuple
    status: str
    as_of: datetime
    notes: str | None = None

    def summary_text(self):
        """Return a readable single-line diagnostic summary."""
        window = (
            f"{self.expected_open.strftime('%H:%M')}-{self.expected_close.strftime('%H:%M')} IST"
            if self.expected_open is not None and self.expected_close is not None
            else "no-session"
        )
        return (
            f"[{self.status}] {self.symbol} {self.trading_date.isoformat()} {self.timeframe} "
            f"({self.session_type}/{self.verification_status}, {window}): "
            f"present={self.present_count}/{self.expected_count}, "
            f"missing={self.missing_count}, incomplete={self.incomplete_count}, "
            f"unexpected={self.unexpected_count}, duplicates={self.duplicate_count}"
        )


def _group_missing_ranges(missing_timestamps, step):
    ordered = sorted(missing_timestamps)
    if not ordered:
        return ()
    ranges = []
    block_start = ordered[0]
    block_end = block_start + step
    count = 1
    for ts in ordered[1:]:
        if ts == block_end:
            block_end = ts + step
            count += 1
        else:
            ranges.append(
                MissingTimestampRange(start=block_start, end=block_end, count=count)
            )
            block_start = ts
            block_end = ts + step
            count = 1
    ranges.append(
        MissingTimestampRange(start=block_start, end=block_end, count=count)
    )
    return tuple(ranges)


class MarketSessionIntegrityChecker:
    """Read-only diagnostic checker for stored 1m and 5m NSE market sessions."""

    def __init__(self, repository, calendar, *, clock=None):
        if repository is None:
            raise MarketDataError("repository is required")
        if not isinstance(calendar, NseMarketCalendar):
            raise MarketDataError("calendar must be an NseMarketCalendar")
        self._repository = repository
        self._calendar = calendar
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))

    def check_session(
        self,
        symbol,
        trading_date,
        timeframe=TIMEFRAME_5M,
        *,
        as_of=None,
    ):
        """Inspect stored candles for one (symbol, trading_date, timeframe) read-only."""
        if not isinstance(symbol, str) or not symbol.strip():
            raise MarketDataError("symbol is required")
        norm_symbol = symbol.strip().upper()
        if timeframe not in _STEP_FOR_TIMEFRAME:
            raise MarketDataError(f"Unsupported timeframe: {timeframe}")
        if isinstance(trading_date, datetime) or not isinstance(trading_date, date):
            raise MarketDataError("trading_date must be a date")

        as_of_ist = require_aware(
            self._clock() if as_of is None else as_of,
            "as_of",
        )
        step = _STEP_FOR_TIMEFRAME[timeframe]
        session = self._calendar.get_session(trading_date)

        day_start = datetime.combine(trading_date, datetime.min.time(), tzinfo=IST)
        day_end = day_start + timedelta(days=1)
        stored_bars = self._repository.get_historical_bars(
            norm_symbol, timeframe, day_start, day_end
        )

        # Group stored bars by IST timestamp to detect duplicates without mutating DB.
        by_ts = {}
        duplicate_count = 0
        for bar in stored_bars:
            ts_ist = bar.timestamp.astimezone(IST)
            if ts_ist in by_ts:
                duplicate_count += 1
            else:
                by_ts[ts_ist] = bar

        # Case 1: Non-trading day (verified weekend or verified holiday).
        if not session.is_trading_day:
            unexpected_count = len(stored_bars)
            status = (
                INTEGRITY_UNEXPECTED_DATA
                if unexpected_count > 0
                else INTEGRITY_NOT_A_TRADING_DAY
            )
            return SessionIntegrityReport(
                symbol=norm_symbol,
                trading_date=trading_date,
                timeframe=timeframe,
                session_type=session.session_type,
                verification_status=session.verification_status,
                expected_open=None,
                expected_close=None,
                expected_count=0,
                present_count=len(by_ts),
                missing_count=0,
                incomplete_count=0,
                unexpected_count=unexpected_count,
                duplicate_count=duplicate_count,
                forming_count=0,
                missing_ranges=(),
                status=status,
                as_of=as_of_ist,
                notes=session.notes,
            )

        # Case 2: Unverified calendar date — do not assume verified session or fabricate gaps.
        if (
            session.verification_status == VERIFICATION_UNVERIFIED
            or session.session_type == SESSION_TYPE_UNKNOWN
        ):
            return SessionIntegrityReport(
                symbol=norm_symbol,
                trading_date=trading_date,
                timeframe=timeframe,
                session_type=session.session_type,
                verification_status=session.verification_status,
                expected_open=None,
                expected_close=None,
                expected_count=0,
                present_count=len(by_ts),
                missing_count=0,
                incomplete_count=0,
                unexpected_count=0,
                duplicate_count=duplicate_count,
                forming_count=0,
                missing_ranges=(),
                status=INTEGRITY_UNVERIFIED,
                as_of=as_of_ist,
                notes="Calendar date is unverified; expected schedule not asserted",
            )

        # Case 3: Verified trading session (REGULAR, SPECIAL, or MUHURAT).
        expected_bars = session.expected_bar_times(timeframe)
        expected_set = set(expected_bars)
        unexpected_bars = [ts for ts in by_ts if ts not in expected_set]

        due_expected = [t for t in expected_bars if (t + step) <= as_of_ist]
        forming_expected = [t for t in expected_bars if t <= as_of_ist < (t + step)]

        missing_due = []
        incomplete_due = []
        present_due_count = 0
        for t in due_expected:
            bar = by_ts.get(t)
            if bar is None:
                missing_due.append(t)
            else:
                present_due_count += 1
                if not bar.is_complete:
                    incomplete_due.append(t)

        forming_count = 0
        for t in forming_expected:
            bar = by_ts.get(t)
            if bar is not None and not bar.is_complete:
                forming_count += 1

        present_expected_count = sum(1 for t in expected_bars if t in by_ts)
        missing_ranges = _group_missing_ranges(missing_due, step)

        # Precedence rules
        if unexpected_bars or duplicate_count > 0:
            status = INTEGRITY_UNEXPECTED_DATA
        elif incomplete_due:
            status = INTEGRITY_INCOMPLETE_DATA
        elif missing_due:
            if present_due_count > 0 and as_of_ist < session.close_at:
                status = INTEGRITY_PARTIAL_SESSION
            elif (
                present_due_count > 0
                and len(missing_due) > 1
                and len(missing_ranges) == 1
                and (
                    missing_due[0] == expected_bars[0]
                    or missing_due[-1] == expected_bars[-1]
                )
            ):
                status = INTEGRITY_PARTIAL_SESSION
            else:
                status = INTEGRITY_MISSING_DATA
        elif as_of_ist < session.close_at:
            status = INTEGRITY_IN_PROGRESS
        else:
            status = INTEGRITY_COMPLETE

        return SessionIntegrityReport(
            symbol=norm_symbol,
            trading_date=trading_date,
            timeframe=timeframe,
            session_type=session.session_type,
            verification_status=session.verification_status,
            expected_open=session.open_at,
            expected_close=session.close_at,
            expected_count=len(expected_bars),
            present_count=present_expected_count,
            missing_count=len(missing_due),
            incomplete_count=len(incomplete_due),
            unexpected_count=len(unexpected_bars),
            duplicate_count=duplicate_count,
            forming_count=forming_count,
            missing_ranges=missing_ranges,
            status=status,
            as_of=as_of_ist,
            notes=session.notes,
        )

    def check_date_range(
        self,
        symbol,
        start_date,
        end_date,
        timeframes=(TIMEFRAME_1M, TIMEFRAME_5M),
        *,
        as_of=None,
    ):
        """Run check_session across [start_date, end_date] inclusive for each timeframe."""
        if isinstance(start_date, datetime) or not isinstance(start_date, date):
            raise MarketDataError("start_date must be a date")
        if isinstance(end_date, datetime) or not isinstance(end_date, date):
            raise MarketDataError("end_date must be a date")
        if end_date < start_date:
            raise MarketDataError("end_date must not precede start_date")

        reports = []
        cursor = start_date
        while cursor <= end_date:
            for tf in timeframes:
                reports.append(
                    self.check_session(symbol, cursor, tf, as_of=as_of)
                )
            cursor += timedelta(days=1)
        return tuple(reports)
