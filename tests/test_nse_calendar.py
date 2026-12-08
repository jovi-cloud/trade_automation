"""Unit tests for Stage L5.1 centralized NSE market calendar."""

from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

from src.market_data import (
    CalendarEntry,
    DEFAULT_CALENDAR_PATH,
    IST,
    MarketDataError,
    NseMarketCalendar,
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_MUHURAT,
    SESSION_TYPE_REGULAR,
    SESSION_TYPE_SPECIAL,
    SESSION_TYPE_UNKNOWN,
    SESSION_TYPE_WEEKEND,
    TIMEFRAME_5M,
    VERIFICATION_UNVERIFIED,
    VERIFICATION_VERIFIED,
)
from src.market_data.session import TIMEFRAME_1M


class NseMarketCalendarTests(unittest.TestCase):
    def test_normal_trading_weekday_and_weekend_when_verified(self):
        cal = NseMarketCalendar(
            verified_date_ranges=((date(2026, 12, 1), date(2026, 12, 10)),),
            default_source="NSE 2026 circular",
        )
        fri = cal.get_session(date(2026, 12, 4))
        self.assertEqual(fri.session_type, SESSION_TYPE_REGULAR)
        self.assertTrue(fri.is_trading_day)
        self.assertTrue(fri.is_verified)
        self.assertEqual(fri.open_at, datetime(2026, 12, 4, 9, 15, tzinfo=IST))
        self.assertEqual(fri.close_at, datetime(2026, 12, 4, 15, 30, tzinfo=IST))
        self.assertEqual(len(fri.expected_bar_times(TIMEFRAME_1M)), 375)
        self.assertEqual(len(fri.expected_bar_times(TIMEFRAME_5M)), 75)

        sat = cal.get_session(date(2026, 12, 5))
        self.assertEqual(sat.session_type, SESSION_TYPE_WEEKEND)
        self.assertFalse(sat.is_trading_day)
        self.assertTrue(sat.is_verified)
        self.assertEqual(sat.expected_bar_times(TIMEFRAME_1M), ())
        self.assertEqual(sat.expected_bar_times(TIMEFRAME_5M), ())

    def test_full_holiday_special_session_muhurat_and_nonstandard_hours(self):
        cal = NseMarketCalendar(
            entries=(
                CalendarEntry(
                    trading_date=date(2026, 11, 9),
                    session_type=SESSION_TYPE_HOLIDAY,
                    source="Synthetic Test Holiday",
                    verification_status=VERIFICATION_VERIFIED,
                ),
                CalendarEntry(
                    trading_date=date(2026, 11, 8),  # Sunday Muhurat test
                    session_type=SESSION_TYPE_MUHURAT,
                    open_time=time(18, 15),
                    close_time=time(19, 15),
                    source="Synthetic Muhurat Circular",
                    verification_status=VERIFICATION_VERIFIED,
                ),
                CalendarEntry(
                    trading_date=date(2026, 2, 1),  # Sunday special session test
                    session_type=SESSION_TYPE_SPECIAL,
                    open_time=time(9, 15),
                    close_time=time(15, 30),
                    source="Synthetic Special Session",
                    verification_status=VERIFICATION_VERIFIED,
                ),
                CalendarEntry(
                    trading_date=date(2024, 5, 18),  # Historical non-standard hours
                    session_type=SESSION_TYPE_SPECIAL,
                    open_time=time(9, 0),
                    close_time=time(15, 0),
                    source="Historical Special Session",
                    verification_status=VERIFICATION_VERIFIED,
                ),
            ),
            verified_date_ranges=((date(2026, 11, 1), date(2026, 11, 30)),),
        )

        hol = cal.get_session(date(2026, 11, 9))
        self.assertEqual(hol.session_type, SESSION_TYPE_HOLIDAY)
        self.assertFalse(hol.is_trading_day)
        self.assertTrue(cal.is_holiday(date(2026, 11, 9)))
        self.assertEqual(hol.expected_bar_times(TIMEFRAME_1M), ())

        muh = cal.get_session(date(2026, 11, 8))
        self.assertEqual(muh.session_type, SESSION_TYPE_MUHURAT)
        self.assertTrue(muh.is_trading_day)
        self.assertEqual(len(muh.expected_bar_times(TIMEFRAME_1M)), 60)
        self.assertEqual(len(muh.expected_bar_times(TIMEFRAME_5M)), 12)
        self.assertEqual(
            muh.expected_bar_times(TIMEFRAME_1M)[0],
            datetime(2026, 11, 8, 18, 15, tzinfo=IST),
        )
        self.assertEqual(
            muh.expected_bar_times(TIMEFRAME_1M)[-1],
            datetime(2026, 11, 8, 19, 14, tzinfo=IST),
        )

        spec = cal.get_session(date(2026, 2, 1))
        self.assertEqual(spec.session_type, SESSION_TYPE_SPECIAL)
        self.assertTrue(spec.is_trading_day)
        self.assertEqual(len(spec.expected_bar_times(TIMEFRAME_5M)), 75)

        hist = cal.get_session(date(2024, 5, 18))
        self.assertEqual(len(hist.expected_bar_times(TIMEFRAME_1M)), 360)
        self.assertEqual(len(hist.expected_bar_times(TIMEFRAME_5M)), 72)

    def test_ist_timezone_conversion_and_naive_rejection(self):
        cal = NseMarketCalendar(
            verified_date_ranges=((date(2026, 12, 1), date(2026, 12, 31)),)
        )
        # 03:45 UTC == 09:15 IST; 10:00 UTC == 15:30 IST
        self.assertTrue(cal.is_in_session(datetime(2026, 12, 4, 3, 45, tzinfo=timezone.utc)))
        self.assertFalse(cal.is_in_session(datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)))
        with self.assertRaises(MarketDataError):
            cal.is_in_session(datetime(2026, 12, 4, 9, 15))

    def test_unknown_and_unverified_dates_and_template_file(self):
        cal = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        future_day = date(2030, 1, 4)  # Friday outside verified_date_ranges
        sess = cal.get_session(future_day)
        self.assertEqual(sess.session_type, SESSION_TYPE_UNKNOWN)
        self.assertEqual(sess.verification_status, VERIFICATION_UNVERIFIED)
        self.assertFalse(cal.is_verified(future_day))
        self.assertEqual(
            cal.unverified_dates(date(2030, 1, 4), date(2030, 1, 6)),
            (date(2030, 1, 4),),  # Sat & Sun are verified weekend rule
        )

    def test_malformed_calendar_entries_and_missing_files_rejected(self):
        with self.assertRaises(MarketDataError):
            CalendarEntry(
                trading_date=date(2026, 12, 4),
                session_type=SESSION_TYPE_HOLIDAY,
                open_time=time(9, 15),
                close_time=time(15, 30),
                source="Bad holiday",
            )
        with self.assertRaises(MarketDataError):
            CalendarEntry(
                trading_date=date(2026, 12, 4),
                session_type=SESSION_TYPE_SPECIAL,
                open_time=time(15, 0),
                close_time=time(9, 0),
                source="Inverted hours",
            )
        with self.assertRaises(MarketDataError):
            CalendarEntry(
                trading_date=date(2026, 12, 4),
                session_type=SESSION_TYPE_HOLIDAY,
                source="",
            )
        with self.assertRaises(MarketDataError):
            NseMarketCalendar(
                entries=(
                    CalendarEntry(
                        trading_date=date(2026, 12, 4),
                        session_type=SESSION_TYPE_HOLIDAY,
                        source="A",
                    ),
                    CalendarEntry(
                        trading_date=date(2026, 12, 4),
                        session_type=SESSION_TYPE_SPECIAL,
                        open_time=time(10, 0),
                        close_time=time(11, 0),
                        source="B",
                    ),
                )
            )
        with self.assertRaises(MarketDataError):
            NseMarketCalendar.from_json_file(Path("nonexistent_calendar_file.json"))

    def test_iter_expected_bar_times_and_json_dependency_injection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "custom_cal.json"
            path.write_text(
                """
                {
                  "verified_date_ranges": [{"start": "2026-12-04", "end": "2026-12-07"}],
                  "entries": [
                    {
                      "trading_date": "2026-12-07",
                      "session_type": "HOLIDAY",
                      "source": "Isolated Test",
                      "verification_status": "VERIFIED"
                    }
                  ]
                }
                """,
                encoding="utf-8",
            )
            cal = NseMarketCalendar.from_json_file(path)
            bars_1m = list(
                cal.iter_expected_bar_times(
                    datetime(2026, 12, 4, 15, 25, tzinfo=IST),
                    datetime(2026, 12, 7, 10, 0, tzinfo=IST),
                    timeframe=TIMEFRAME_1M,
                )
            )
            self.assertEqual(len(bars_1m), 5)  # 15:25..15:29 on Fri; Sat/Sun/Mon excluded
            bars_5m = list(
                cal.iter_expected_bar_times(
                    datetime(2026, 12, 4, 15, 20, tzinfo=IST),
                    datetime(2026, 12, 7, 10, 0, tzinfo=IST),
                    timeframe=TIMEFRAME_5M,
                )
            )
            self.assertEqual(
                bars_5m,
                [
                    datetime(2026, 12, 4, 15, 20, tzinfo=IST),
                    datetime(2026, 12, 4, 15, 25, tzinfo=IST),
                ],
            )


if __name__ == "__main__":
    unittest.main()
