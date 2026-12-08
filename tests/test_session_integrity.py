"""Tests for Stage L5.2 Market Session Integrity diagnostics."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from src.database.bars import PostgresMarketDataRepository
from src.database.connection import get_connection
from src.market_data import (
    DEFAULT_CALENDAR_PATH,
    INTEGRITY_COMPLETE,
    INTEGRITY_INCOMPLETE_DATA,
    INTEGRITY_IN_PROGRESS,
    INTEGRITY_MISSING_DATA,
    INTEGRITY_NOT_A_TRADING_DAY,
    INTEGRITY_PARTIAL_SESSION,
    INTEGRITY_UNEXPECTED_DATA,
    INTEGRITY_UNVERIFIED,
    CalendarEntry,
    MarketBar,
    MarketSessionIntegrityChecker,
    NseMarketCalendar,
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_MUHURAT,
    SESSION_TYPE_REGULAR,
    SESSION_TYPE_SPECIAL,
    VERIFICATION_UNVERIFIED,
    VERIFICATION_VERIFIED,
)


IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")


class InMemoryBarRepository:
    """Simple read-only in-memory repository stub for unit tests."""

    def __init__(self, bars: list[MarketBar] | None = None) -> None:
        self._bars = list(bars or [])
        self.calls: list[tuple[str, str, datetime, datetime]] = []

    def get_historical_bars(
        self,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> list[MarketBar]:
        self.calls.append((symbol, timeframe, start, end))
        return [
            bar
            for bar in self._bars
            if bar.symbol == symbol
            and bar.timeframe == timeframe
            and start <= bar.timestamp < end
        ]


def _make_bar(
    ts: datetime,
    *,
    symbol: str = "NIFTY",
    timeframe: str = "5m",
    is_complete: bool = True,
    source: str = "kite_historical",
) -> MarketBar:
    return MarketBar(
        symbol=symbol,
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=Decimal("24000.00"),
        high=Decimal("24010.00"),
        low=Decimal("23990.00"),
        close=Decimal("24005.00"),
        volume=0,
        source=source,
        is_complete=is_complete,
        volume_status="UNAVAILABLE",
    )


def _generate_session_bars(
    trading_date: date,
    open_time: time,
    close_time: time,
    *,
    timeframe: str = "5m",
    symbol: str = "NIFTY",
    skip_timestamps: set[datetime] | None = None,
    incomplete_timestamps: set[datetime] | None = None,
) -> list[MarketBar]:
    step = timedelta(minutes=1 if timeframe == "1m" else 5)
    current = datetime.combine(trading_date, open_time, tzinfo=IST)
    close_dt = datetime.combine(trading_date, close_time, tzinfo=IST)
    skipped = skip_timestamps or set()
    incomplete = incomplete_timestamps or set()
    bars: list[MarketBar] = []
    while current < close_dt:
        if current not in skipped:
            bars.append(
                _make_bar(
                    current,
                    symbol=symbol,
                    timeframe=timeframe,
                    is_complete=(current not in incomplete),
                )
            )
        current += step
    return bars


def _build_test_calendar() -> NseMarketCalendar:
    """Calendar with verified regular, holiday, special, muhurat, and unverified dates."""
    entries = (
        CalendarEntry(
            trading_date=date(2030, 1, 4),
            session_type=SESSION_TYPE_REGULAR,
            open_time=time(9, 15),
            close_time=time(15, 30),
            source="test_calendar",
            verification_status=VERIFICATION_VERIFIED,
            notes="Regular Session",
        ),
        CalendarEntry(
            trading_date=date(2030, 1, 6),
            session_type=SESSION_TYPE_MUHURAT,
            open_time=time(18, 0),
            close_time=time(19, 0),
            source="test_calendar",
            verification_status=VERIFICATION_VERIFIED,
            notes="Muhurat Session",
        ),
        CalendarEntry(
            trading_date=date(2030, 1, 7),
            session_type=SESSION_TYPE_HOLIDAY,
            source="test_calendar",
            verification_status=VERIFICATION_VERIFIED,
            notes="Test Holiday",
        ),
        CalendarEntry(
            trading_date=date(2030, 1, 8),
            session_type=SESSION_TYPE_SPECIAL,
            open_time=time(9, 15),
            close_time=time(10, 0),
            source="test_calendar",
            verification_status=VERIFICATION_VERIFIED,
            notes="Special Morning Session",
        ),
        CalendarEntry(
            trading_date=date(2030, 1, 9),
            session_type=SESSION_TYPE_REGULAR,
            open_time=time(9, 15),
            close_time=time(15, 30),
            source="test_calendar",
            verification_status=VERIFICATION_UNVERIFIED,
            notes="Unverified Entry",
        ),
    )
    return NseMarketCalendar(
        entries=entries,
        verified_date_ranges=((date(2030, 1, 4), date(2030, 1, 8)),),
        default_source="test_calendar",
    )


class TestMarketSessionIntegrity(unittest.TestCase):
    """Covers all 18 required diagnostic scenarios for Stage L5.2."""

    def setUp(self) -> None:
        self.calendar = _build_test_calendar()
        self.regular_day = date(2030, 1, 4)  # Friday
        self.weekend_day = date(2030, 1, 5)  # Saturday
        self.muhurat_day = date(2030, 1, 6)  # Sunday (Muhurat special)
        self.holiday_day = date(2030, 1, 7)  # Monday (Verified holiday)
        self.special_day = date(2030, 1, 8)  # Tuesday (Special 45m session)
        self.unverified_entry_day = date(2030, 1, 9)  # Wednesday (Explicit unverified)
        self.post_close = datetime(2030, 1, 4, 16, 0, tzinfo=IST)

    def test_01_complete_regular_session_1m_and_5m(self) -> None:
        bars_1m = _generate_session_bars(
            self.regular_day, time(9, 15), time(15, 30), timeframe="1m"
        )
        bars_5m = _generate_session_bars(
            self.regular_day, time(9, 15), time(15, 30), timeframe="5m"
        )
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(bars_1m + bars_5m),
            self.calendar,
            clock=lambda: self.post_close,
        )

        report_1m = checker.check_session("NIFTY", self.regular_day, "1m")
        report_5m = checker.check_session("NIFTY", self.regular_day, "5m")

        self.assertEqual(report_1m.status, INTEGRITY_COMPLETE)
        self.assertEqual(report_1m.expected_count, 375)
        self.assertEqual(report_1m.present_count, 375)
        self.assertEqual(report_1m.missing_count, 0)
        self.assertEqual(report_1m.incomplete_count, 0)
        self.assertEqual(report_1m.unexpected_count, 0)
        self.assertEqual(report_1m.duplicate_count, 0)
        self.assertEqual(report_1m.missing_ranges, ())

        self.assertEqual(report_5m.status, INTEGRITY_COMPLETE)
        self.assertEqual(report_5m.expected_count, 75)
        self.assertEqual(report_5m.present_count, 75)
        self.assertEqual(report_5m.missing_count, 0)
        self.assertIn("[COMPLETE]", report_5m.summary_text())

    def test_02_one_missing_1m_candle(self) -> None:
        missing_ts = datetime(2030, 1, 4, 10, 23, tzinfo=IST)
        bars = _generate_session_bars(
            self.regular_day,
            time(9, 15),
            time(15, 30),
            timeframe="1m",
            skip_timestamps={missing_ts},
        )
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(bars),
            self.calendar,
            clock=lambda: self.post_close,
        )

        report = checker.check_session("NIFTY", self.regular_day, "1m")

        self.assertEqual(report.status, INTEGRITY_MISSING_DATA)
        self.assertEqual(report.expected_count, 375)
        self.assertEqual(report.present_count, 374)
        self.assertEqual(report.missing_count, 1)
        self.assertEqual(len(report.missing_ranges), 1)
        self.assertEqual(report.missing_ranges[0].start, missing_ts)
        self.assertEqual(report.missing_ranges[0].end, missing_ts + timedelta(minutes=1))
        self.assertEqual(report.missing_ranges[0].count, 1)

    def test_03_one_missing_5m_candle(self) -> None:
        missing_ts = datetime(2030, 1, 4, 11, 10, tzinfo=IST)
        bars = _generate_session_bars(
            self.regular_day,
            time(9, 15),
            time(15, 30),
            timeframe="5m",
            skip_timestamps={missing_ts},
        )
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(bars),
            self.calendar,
            clock=lambda: self.post_close,
        )

        report = checker.check_session("NIFTY", self.regular_day, "5m")

        self.assertEqual(report.status, INTEGRITY_MISSING_DATA)
        self.assertEqual(report.expected_count, 75)
        self.assertEqual(report.present_count, 74)
        self.assertEqual(report.missing_count, 1)
        self.assertEqual(len(report.missing_ranges), 1)
        self.assertEqual(report.missing_ranges[0].start, missing_ts)
        self.assertEqual(report.missing_ranges[0].end, missing_ts + timedelta(minutes=5))
        self.assertEqual(report.missing_ranges[0].count, 1)

    def test_04_multiple_consecutive_missing_candles(self) -> None:
        gap = {
            datetime(2030, 1, 4, 12, 0, tzinfo=IST),
            datetime(2030, 1, 4, 12, 5, tzinfo=IST),
            datetime(2030, 1, 4, 12, 10, tzinfo=IST),
        }
        bars = _generate_session_bars(
            self.regular_day,
            time(9, 15),
            time(15, 30),
            timeframe="5m",
            skip_timestamps=gap,
        )
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(bars),
            self.calendar,
            clock=lambda: self.post_close,
        )

        report = checker.check_session("NIFTY", self.regular_day, "5m")

        self.assertEqual(report.status, INTEGRITY_MISSING_DATA)
        self.assertEqual(report.missing_count, 3)
        self.assertEqual(len(report.missing_ranges), 1)
        self.assertEqual(report.missing_ranges[0].start, datetime(2030, 1, 4, 12, 0, tzinfo=IST))
        self.assertEqual(report.missing_ranges[0].end, datetime(2030, 1, 4, 12, 15, tzinfo=IST))
        self.assertEqual(report.missing_ranges[0].count, 3)

    def test_05_unexpected_outside_session_misaligned_and_duplicate_candles(self) -> None:
        bars = _generate_session_bars(
            self.regular_day, time(9, 15), time(15, 30), timeframe="5m"
        )
        outside_bar = _make_bar(datetime(2030, 1, 4, 15, 35, tzinfo=IST), timeframe="5m")
        misaligned_bar = _make_bar(datetime(2030, 1, 4, 9, 17, tzinfo=IST), timeframe="5m")
        duplicate_bar = _make_bar(datetime(2030, 1, 4, 9, 20, tzinfo=IST), timeframe="5m")
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(bars + [outside_bar, misaligned_bar, duplicate_bar]),
            self.calendar,
            clock=lambda: self.post_close,
        )

        report = checker.check_session("NIFTY", self.regular_day, "5m")

        self.assertEqual(report.status, INTEGRITY_UNEXPECTED_DATA)
        self.assertEqual(report.unexpected_count, 2)
        self.assertEqual(report.duplicate_count, 1)
        self.assertEqual(report.present_count, 75)
        self.assertEqual(report.missing_count, 0)

    def test_06_incomplete_historical_candle_is_flagged(self) -> None:
        stale_ts = datetime(2030, 1, 4, 10, 0, tzinfo=IST)
        bars = _generate_session_bars(
            self.regular_day,
            time(9, 15),
            time(15, 30),
            timeframe="5m",
            incomplete_timestamps={stale_ts},
        )
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(bars),
            self.calendar,
            clock=lambda: self.post_close,
        )

        report = checker.check_session("NIFTY", self.regular_day, "5m")

        self.assertEqual(report.status, INTEGRITY_INCOMPLETE_DATA)
        self.assertEqual(report.incomplete_count, 1)
        self.assertEqual(report.forming_count, 0)
        self.assertEqual(report.missing_count, 0)

    def test_07_currently_forming_candle_does_not_fail_integrity(self) -> None:
        # At 09:27 IST: 09:15 and 09:20 are due & complete; 09:25 is forming (09:25..09:30).
        as_of_mid_session = datetime(2030, 1, 4, 9, 27, tzinfo=IST)
        bars = [
            _make_bar(datetime(2030, 1, 4, 9, 15, tzinfo=IST), timeframe="5m", is_complete=True),
            _make_bar(datetime(2030, 1, 4, 9, 20, tzinfo=IST), timeframe="5m", is_complete=True),
            _make_bar(datetime(2030, 1, 4, 9, 25, tzinfo=IST), timeframe="5m", is_complete=False),
        ]
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(bars),
            self.calendar,
            clock=lambda: as_of_mid_session,
        )

        report = checker.check_session("NIFTY", self.regular_day, "5m")

        self.assertEqual(report.status, INTEGRITY_IN_PROGRESS)
        self.assertEqual(report.expected_count, 75)
        self.assertEqual(report.present_count, 3)
        self.assertEqual(report.incomplete_count, 0)
        self.assertEqual(report.forming_count, 1)
        self.assertEqual(report.missing_count, 0)

    def test_08_verified_holiday_returns_not_a_trading_day(self) -> None:
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository([]),
            self.calendar,
            clock=lambda: datetime(2030, 1, 7, 16, 0, tzinfo=IST),
        )

        report = checker.check_session("NIFTY", self.holiday_day, "5m")

        self.assertEqual(report.status, INTEGRITY_NOT_A_TRADING_DAY)
        self.assertEqual(report.expected_count, 0)
        self.assertEqual(report.missing_count, 0)

        # If bars exist on a verified holiday, report UNEXPECTED_DATA.
        bad_repo = InMemoryBarRepository(
            [_make_bar(datetime(2030, 1, 7, 9, 15, tzinfo=IST), timeframe="5m")]
        )
        bad_checker = MarketSessionIntegrityChecker(
            bad_repo,
            self.calendar,
            clock=lambda: datetime(2030, 1, 7, 16, 0, tzinfo=IST),
        )
        bad_report = bad_checker.check_session("NIFTY", self.holiday_day, "5m")
        self.assertEqual(bad_report.status, INTEGRITY_UNEXPECTED_DATA)
        self.assertEqual(bad_report.unexpected_count, 1)

    def test_09_weekend_returns_not_a_trading_day(self) -> None:
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository([]),
            self.calendar,
            clock=lambda: datetime(2030, 1, 5, 16, 0, tzinfo=IST),
        )

        report = checker.check_session("NIFTY", self.weekend_day, "5m")

        self.assertEqual(report.status, INTEGRITY_NOT_A_TRADING_DAY)
        self.assertEqual(report.expected_count, 0)
        self.assertEqual(report.missing_count, 0)

    def test_10_special_and_muhurat_sessions_use_calendar_hours(self) -> None:
        special_bars = _generate_session_bars(
            self.special_day, time(9, 15), time(10, 0), timeframe="5m"
        )  # 9 bars
        muhurat_bars = _generate_session_bars(
            self.muhurat_day, time(18, 0), time(19, 0), timeframe="5m"
        )  # 12 bars
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(special_bars + muhurat_bars),
            self.calendar,
            clock=lambda: datetime(2030, 1, 8, 20, 0, tzinfo=IST),
        )

        special_report = checker.check_session("NIFTY", self.special_day, "5m")
        muhurat_report = checker.check_session("NIFTY", self.muhurat_day, "5m")

        self.assertEqual(special_report.status, INTEGRITY_COMPLETE)
        self.assertEqual(special_report.expected_count, 9)
        self.assertEqual(special_report.present_count, 9)
        self.assertEqual(special_report.session_type, SESSION_TYPE_SPECIAL)

        self.assertEqual(muhurat_report.status, INTEGRITY_COMPLETE)
        self.assertEqual(muhurat_report.expected_count, 12)
        self.assertEqual(muhurat_report.present_count, 12)
        self.assertEqual(muhurat_report.session_type, SESSION_TYPE_MUHURAT)

    def test_11_unknown_weekday_with_default_empty_calendar_returns_unverified(self) -> None:
        default_calendar = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository([]),
            default_calendar,
            clock=lambda: datetime(2030, 1, 10, 16, 0, tzinfo=IST),
        )

        report = checker.check_session("NIFTY", date(2030, 1, 10), "5m")

        self.assertEqual(report.status, INTEGRITY_UNVERIFIED)
        self.assertEqual(report.verification_status, VERIFICATION_UNVERIFIED)
        self.assertEqual(report.expected_count, 0)
        self.assertEqual(report.missing_count, 0)
        self.assertEqual(report.missing_ranges, ())

    def test_12_unverified_calendar_entry_returns_unverified(self) -> None:
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository([]),
            self.calendar,
            clock=lambda: datetime(2030, 1, 9, 16, 0, tzinfo=IST),
        )

        report = checker.check_session("NIFTY", self.unverified_entry_day, "5m")

        self.assertEqual(report.status, INTEGRITY_UNVERIFIED)
        self.assertEqual(report.verification_status, VERIFICATION_UNVERIFIED)
        self.assertEqual(report.expected_count, 0)
        self.assertEqual(report.missing_count, 0)

    def test_13_historical_session_completeness_and_check_date_range(self) -> None:
        bars_1m = _generate_session_bars(
            self.regular_day, time(9, 15), time(15, 30), timeframe="1m"
        )
        bars_5m = _generate_session_bars(
            self.regular_day, time(9, 15), time(15, 30), timeframe="5m"
        )
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(bars_1m + bars_5m),
            self.calendar,
            clock=lambda: datetime(2030, 1, 10, 12, 0, tzinfo=IST),
        )

        reports = checker.check_date_range(
            "NIFTY",
            self.regular_day,
            self.holiday_day,
            timeframes=("1m", "5m"),
        )
        by_key = {(r.trading_date, r.timeframe): r for r in reports}

        self.assertEqual(len(reports), 8)
        self.assertEqual(by_key[(self.regular_day, "1m")].status, INTEGRITY_COMPLETE)
        self.assertEqual(by_key[(self.regular_day, "5m")].status, INTEGRITY_COMPLETE)
        self.assertEqual(by_key[(self.weekend_day, "5m")].status, INTEGRITY_NOT_A_TRADING_DAY)
        self.assertEqual(by_key[(self.holiday_day, "5m")].status, INTEGRITY_NOT_A_TRADING_DAY)
        # Muhurat day had no bars in repo, so all 12 5m / 60 1m bars are missing.
        self.assertEqual(by_key[(self.muhurat_day, "5m")].status, INTEGRITY_MISSING_DATA)

    def test_14_partial_session_coverage_edge_and_mid_session(self) -> None:
        # Case A: Historical day with only afternoon bars (contiguous prefix missing from open)
        morning_cutoff = datetime(2030, 1, 4, 12, 0, tzinfo=IST)
        afternoon_bars = [
            b
            for b in _generate_session_bars(
                self.regular_day, time(9, 15), time(15, 30), timeframe="5m"
            )
            if b.timestamp >= morning_cutoff
        ]
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(afternoon_bars),
            self.calendar,
            clock=lambda: self.post_close,
        )
        edge_report = checker.check_session("NIFTY", self.regular_day, "5m")
        self.assertEqual(edge_report.status, INTEGRITY_PARTIAL_SESSION)
        self.assertGreater(edge_report.present_count, 0)
        self.assertGreater(edge_report.missing_count, 0)

        # Case B: Active session where some due bars exist and some are missing
        as_of_active = datetime(2030, 1, 4, 9, 30, tzinfo=IST)
        partial_active_bars = [
            _make_bar(datetime(2030, 1, 4, 9, 25, tzinfo=IST), timeframe="5m"),
        ]
        active_checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(partial_active_bars),
            self.calendar,
            clock=lambda: as_of_active,
        )
        active_report = active_checker.check_session("NIFTY", self.regular_day, "5m")
        self.assertEqual(active_report.status, INTEGRITY_PARTIAL_SESSION)
        self.assertEqual(active_report.expected_count, 75)
        self.assertEqual(active_report.present_count, 1)
        self.assertEqual(active_report.missing_count, 2)

    def test_15_1m_and_5m_evaluated_independently(self) -> None:
        # 1m is complete, 5m has a missing candle -> independent statuses.
        bars_1m = _generate_session_bars(
            self.regular_day, time(9, 15), time(15, 30), timeframe="1m"
        )
        bars_5m = _generate_session_bars(
            self.regular_day,
            time(9, 15),
            time(15, 30),
            timeframe="5m",
            skip_timestamps={datetime(2030, 1, 4, 14, 0, tzinfo=IST)},
        )
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(bars_1m + bars_5m),
            self.calendar,
            clock=lambda: self.post_close,
        )

        report_1m = checker.check_session("NIFTY", self.regular_day, "1m")
        report_5m = checker.check_session("NIFTY", self.regular_day, "5m")

        self.assertEqual(report_1m.status, INTEGRITY_COMPLETE)
        self.assertEqual(report_5m.status, INTEGRITY_MISSING_DATA)
        self.assertEqual(report_5m.missing_count, 1)

    def test_16_read_only_postgresql_verification_zero_db_writes(self) -> None:
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM market_bars "
                    "WHERE symbol = 'NIFTY' AND bar_time >= %s AND bar_time < %s",
                    (
                        datetime(2030, 1, 4, 0, 0, tzinfo=IST),
                        datetime(2030, 1, 5, 0, 0, tzinfo=IST),
                    ),
                )
                before_count = cur.fetchone()[0]

            repo = PostgresMarketDataRepository(conn)
            checker = MarketSessionIntegrityChecker(
                repo,
                self.calendar,
                clock=lambda: self.post_close,
            )
            report = checker.check_session("NIFTY", self.regular_day, "5m")

            self.assertEqual(report.status, INTEGRITY_MISSING_DATA)
            self.assertEqual(report.expected_count, 75)
            self.assertEqual(report.present_count, before_count)

            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM market_bars "
                    "WHERE symbol = 'NIFTY' AND bar_time >= %s AND bar_time < %s",
                    (
                        datetime(2030, 1, 4, 0, 0, tzinfo=IST),
                        datetime(2030, 1, 5, 0, 0, tzinfo=IST),
                    ),
                )
                after_count = cur.fetchone()[0]
            self.assertEqual(after_count, before_count)
        finally:
            conn.rollback()
            conn.close()

    def test_17_ist_timezone_handling_with_utc_stored_bars(self) -> None:
        # Bars returned in UTC must normalize to IST and align with IST session slots.
        ist_bars = _generate_session_bars(
            self.special_day, time(9, 15), time(10, 0), timeframe="5m"
        )
        utc_bars = [
            _make_bar(
                bar.timestamp.astimezone(UTC),
                symbol=bar.symbol,
                timeframe=bar.timeframe,
                is_complete=bar.is_complete,
            )
            for bar in ist_bars
        ]
        checker = MarketSessionIntegrityChecker(
            InMemoryBarRepository(utc_bars),
            self.calendar,
            clock=lambda: datetime(2030, 1, 8, 12, 0, tzinfo=UTC),
        )

        report = checker.check_session("NIFTY", self.special_day, "5m")

        self.assertEqual(report.status, INTEGRITY_COMPLETE)
        self.assertEqual(report.expected_open.tzinfo, IST)
        self.assertEqual(report.expected_close.tzinfo, IST)
        self.assertEqual(report.as_of.tzinfo, IST)
        self.assertEqual(report.present_count, 9)
        self.assertEqual(report.missing_count, 0)

    def test_18_never_reports_complete_when_expected_candles_are_missing(self) -> None:
        # Even with many bars present, 1 missing candle at open or close cannot be COMPLETE.
        for skip_ts in (
            datetime(2030, 1, 4, 9, 15, tzinfo=IST),
            datetime(2030, 1, 4, 15, 25, tzinfo=IST),
        ):
            bars = _generate_session_bars(
                self.regular_day,
                time(9, 15),
                time(15, 30),
                timeframe="5m",
                skip_timestamps={skip_ts},
            )
            checker = MarketSessionIntegrityChecker(
                InMemoryBarRepository(bars),
                self.calendar,
                clock=lambda: self.post_close,
            )
            report = checker.check_session("NIFTY", self.regular_day, "5m")
            self.assertNotEqual(report.status, INTEGRITY_COMPLETE)
            self.assertEqual(report.missing_count, 1)


if __name__ == "__main__":
    unittest.main()
