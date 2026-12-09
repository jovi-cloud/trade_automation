"""Tests for Stage L6.3 Descriptive NIFTY Market-Structure Analytics."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from src.market_data import (
    DEFAULT_CALENDAR_PATH,
    CalendarEntry,
    MarketBar,
    NseMarketCalendar,
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_REGULAR,
    SESSION_TYPE_SPECIAL,
    VERIFICATION_VERIFIED,
    VOLUME_UNAVAILABLE,
)
from src.research import ResearchDatasetBuilder
from src.research.analytics import (
    analyze_overnight_gaps,
    analyze_range_profiles,
    analyze_session_returns,
    analyze_time_of_day,
    analyze_volatility_profiles,
)


IST = ZoneInfo("Asia/Kolkata")


class _StubRepo:
    name = "stub_repo"

    def __init__(self, bars: tuple[MarketBar, ...] = ()) -> None:
        self._bars = bars

    def get_historical_bars(self, symbol, timeframe, start, end):
        return tuple(
            b
            for b in self._bars
            if b.symbol == symbol
            and b.timeframe == timeframe
            and start <= b.timestamp < end
        )


def _bar(
    ts: datetime,
    o: str,
    h: str,
    l: str,
    c: str,
    *,
    is_complete: bool = True,
) -> MarketBar:
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe="5m",
        timestamp=ts,
        open=Decimal(o),
        high=Decimal(h),
        low=Decimal(l),
        close=Decimal(c),
        volume=0,
        source="kite_historical",
        is_complete=is_complete,
        volume_status=VOLUME_UNAVAILABLE,
    )


def _multi_day_calendar() -> NseMarketCalendar:
    # 2030-01-03 Thu (Regular 09:15-09:30, 3x5m)
    # 2030-01-04 Fri (Regular 09:15-09:30, 3x5m)
    # 2030-01-05 Sat (Weekend)
    # 2030-01-06 Sun (Weekend)
    # 2030-01-07 Mon (Verified Holiday)
    # 2030-01-08 Tue (Special 18:00-18:15, 3x5m)
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=date(2030, 1, 3),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(9, 30),
                source="test_cal",
                verification_status=VERIFICATION_VERIFIED,
            ),
            CalendarEntry(
                trading_date=date(2030, 1, 4),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(9, 30),
                source="test_cal",
                verification_status=VERIFICATION_VERIFIED,
            ),
            CalendarEntry(
                trading_date=date(2030, 1, 7),
                session_type=SESSION_TYPE_HOLIDAY,
                source="test_cal",
                verification_status=VERIFICATION_VERIFIED,
            ),
            CalendarEntry(
                trading_date=date(2030, 1, 8),
                session_type=SESSION_TYPE_SPECIAL,
                open_time=time(18, 0),
                close_time=time(18, 15),
                source="test_cal",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2030, 1, 3), date(2030, 1, 8)),),
        default_source="test_cal",
    )


class TestDescriptiveAnalytics(unittest.TestCase):
    """Covers all required L6.3 analytics scenarios."""

    def setUp(self) -> None:
        self.calendar = _multi_day_calendar()
        self.start = datetime(2030, 1, 3, 9, 15, tzinfo=IST)
        self.end = datetime(2030, 1, 8, 18, 15, tzinfo=IST)
        self.clock_t = datetime(2030, 1, 9, 10, 0, tzinfo=IST)

        # Day 1 (2030-01-03): open=100, high=106, low=98, close=105 (+5%)
        d1 = (
            _bar(datetime(2030, 1, 3, 9, 15, tzinfo=IST), "100", "103", "98", "102"),
            _bar(datetime(2030, 1, 3, 9, 20, tzinfo=IST), "102", "106", "101", "104"),
            _bar(datetime(2030, 1, 3, 9, 25, tzinfo=IST), "104", "105", "103", "105"),
        )
        # Day 2 (2030-01-04): open=106 (+1 gap vs 105), high=108, low=100, close=100 (-6 / 106)
        d2 = (
            _bar(datetime(2030, 1, 4, 9, 15, tzinfo=IST), "106", "108", "104", "105"),
            _bar(datetime(2030, 1, 4, 9, 20, tzinfo=IST), "105", "105", "101", "102"),
            _bar(datetime(2030, 1, 4, 9, 25, tzinfo=IST), "102", "103", "100", "100"),
        )
        # Day 3 (2030-01-08 Special after weekend+holiday): open=100 (0 gap vs 100), high=102, low=99, close=100 (0% unchanged)
        d3 = (
            _bar(datetime(2030, 1, 8, 18, 0, tzinfo=IST), "100", "102", "99", "101"),
            _bar(datetime(2030, 1, 8, 18, 5, tzinfo=IST), "101", "101", "99", "100"),
            _bar(datetime(2030, 1, 8, 18, 10, tzinfo=IST), "100", "101", "99", "100"),
        )
        self.all_bars = d1 + d2 + d3
        self.dataset = ResearchDatasetBuilder(
            _StubRepo(self.all_bars),
            self.calendar,
            clock=lambda: self.clock_t,
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

    def test_01_session_returns_positive_negative_and_unchanged(self) -> None:
        rep = analyze_session_returns(self.dataset, clock=lambda: self.clock_t)

        self.assertEqual(rep.metadata.dataset_id, self.dataset.dataset_id)
        self.assertEqual(rep.metadata.dataset_fingerprint, self.dataset.sha256_fingerprint)
        self.assertEqual(len(rep.sessions), 3)
        self.assertEqual(rep.positive_count, 1)
        self.assertEqual(rep.negative_count, 1)
        self.assertEqual(rep.unchanged_count, 1)
        self.assertEqual(rep.abs_change_stats.minimum, Decimal("-6"))
        self.assertEqual(rep.abs_change_stats.maximum, Decimal("5"))
        self.assertEqual(rep.abs_change_stats.median, Decimal("0"))
        self.assertIsNotNone(rep.pct_return_stats.std_dev)

    def test_02_range_profiles_and_configurable_buckets(self) -> None:
        # Day 1 range: 106 - 98 = 8 (8/100 = 0.08)
        # Day 2 range: 108 - 100 = 8 (8/106 = ~0.07547)
        # Day 3 range: 102 - 99 = 3 (3/100 = 0.03)
        rep = analyze_range_profiles(
            self.dataset,
            bucket_thresholds=(Decimal("0.05"), Decimal("0.078")),
            clock=lambda: self.clock_t,
        )

        self.assertEqual(len(rep.sessions), 3)
        self.assertEqual(rep.daily_range_stats.minimum, Decimal("3"))
        self.assertEqual(rep.daily_range_stats.maximum, Decimal("8"))
        self.assertEqual(rep.daily_range_stats.median, Decimal("8"))
        self.assertEqual(len(rep.buckets), 3)
        self.assertEqual([b.count for b in rep.buckets], [1, 1, 1])

    def test_03_overnight_gaps_with_weekend_and_holiday_transitions(self) -> None:
        rep = analyze_overnight_gaps(
            self.dataset,
            calendar=self.calendar,
            clock=lambda: self.clock_t,
        )

        # Both (01-03 -> 01-04) and (01-04 -> 01-08 across Sat/Sun/Holiday) are valid!
        self.assertEqual(len(rep.gaps), 2)
        self.assertEqual(rep.excluded_transitions, ())
        self.assertEqual(rep.gaps[0].abs_gap, Decimal("1"))
        self.assertEqual(rep.gaps[1].abs_gap, Decimal("0"))
        self.assertEqual(rep.positive_count, 1)
        self.assertEqual(rep.zero_count, 1)
        self.assertEqual(rep.negative_count, 0)

    def test_04_overnight_gaps_excludes_missing_trading_day_transition(self) -> None:
        # Drop Day 2 (2030-01-04) so transition 2030-01-03 -> 2030-01-08 crosses missing trading day
        only_d1_d3 = self.all_bars[:3] + self.all_bars[6:]
        ds = ResearchDatasetBuilder(
            _StubRepo(only_d1_d3),
            self.calendar,
            clock=lambda: self.clock_t,
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        rep = analyze_overnight_gaps(ds, calendar=self.calendar, clock=lambda: self.clock_t)
        self.assertEqual(len(rep.gaps), 0)
        self.assertEqual(len(rep.excluded_transitions), 1)
        self.assertIn("missing_intervening_trading_day:2030-01-04", rep.excluded_transitions[0][2])

    def test_05_time_of_day_respects_special_sessions_and_missing_candles(self) -> None:
        # Drop middle candle of Day 1 (09:20) and check time-of-day with require_complete_sessions=False
        partial_bars = tuple(
            b for b in self.all_bars if b.timestamp != datetime(2030, 1, 3, 9, 20, tzinfo=IST)
        )
        ds = ResearchDatasetBuilder(
            _StubRepo(partial_bars),
            self.calendar,
            clock=lambda: self.clock_t,
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        rep = analyze_time_of_day(
            ds,
            interval_minutes=5,
            require_complete_sessions=False,
            clock=lambda: self.clock_t,
        )
        # Buckets +0m..+5m (3 obs: d1, d2, d3 special 18:00), +5m..+10m (2 obs: d2, d3), +10m..+15m (3 obs)
        by_offset = {b.offset_minutes: b for b in rep.buckets}
        self.assertEqual(by_offset[0].observation_count, 3)
        self.assertEqual(by_offset[5].observation_count, 2)
        self.assertEqual(by_offset[10].observation_count, 3)

    def test_06_volatility_profiles_excludes_cross_gap_transitions(self) -> None:
        # With missing 09:20 on Day 1 and require_complete_sessions=False:
        # Day 1 has 09:15 and 09:25 -> 10m apart != 5m -> transition excluded!
        partial_bars = tuple(
            b for b in self.all_bars if b.timestamp != datetime(2030, 1, 3, 9, 20, tzinfo=IST)
        )
        ds = ResearchDatasetBuilder(
            _StubRepo(partial_bars),
            self.calendar,
            clock=lambda: self.clock_t,
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        rep = analyze_volatility_profiles(
            ds,
            require_complete_sessions=False,
            clock=lambda: self.clock_t,
        )
        self.assertEqual(rep.transitions_excluded_for_gaps, 1)
        self.assertEqual(rep.cc_observations_used, 4)  # 2 from d2 + 2 from d3
        self.assertIsNotNone(rep.mean_abs_cc_return)
        self.assertIsNotNone(rep.cc_return_std_dev)

    def test_07_empty_and_single_observation_datasets(self) -> None:
        empty_ds = ResearchDatasetBuilder(
            _StubRepo(()),
            self.calendar,
            clock=lambda: self.clock_t,
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        ret_empty = analyze_session_returns(empty_ds, clock=lambda: self.clock_t)
        self.assertEqual(ret_empty.sessions, ())
        self.assertIsNone(ret_empty.abs_change_stats)
        self.assertIsNone(ret_empty.pct_return_stats)

        # Single complete session (Day 1 only) -> std_dev MUST be None (not 0)
        single_ds = ResearchDatasetBuilder(
            _StubRepo(self.all_bars[:3]),
            self.calendar,
            clock=lambda: datetime(2030, 1, 3, 16, 0, tzinfo=IST),
        ).build(
            symbol="NIFTY",
            timeframe="5m",
            start=datetime(2030, 1, 3, 9, 15, tzinfo=IST),
            end=datetime(2030, 1, 3, 9, 30, tzinfo=IST),
        )
        ret_single = analyze_session_returns(single_ds, clock=lambda: self.clock_t)
        self.assertEqual(ret_single.abs_change_stats.count, 1)
        self.assertIsNone(ret_single.abs_change_stats.std_dev)

    def test_08_unverified_and_incomplete_sessions_excluded_and_deterministic(self) -> None:
        empty_cal = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        unverified_ds = ResearchDatasetBuilder(
            _StubRepo(self.all_bars[:3]),
            empty_cal,
            clock=lambda: self.clock_t,
        ).build(
            symbol="NIFTY",
            timeframe="5m",
            start=datetime(2030, 1, 3, 9, 15, tzinfo=IST),
            end=datetime(2030, 1, 3, 9, 30, tzinfo=IST),
        )

        rep = analyze_session_returns(unverified_ds, clock=lambda: self.clock_t)
        self.assertEqual(rep.sessions, ())
        self.assertEqual(rep.metadata.records_used, 0)
        self.assertEqual(rep.metadata.records_excluded, 3)
        self.assertIn("unverified_calendar:UNVERIFIED", rep.metadata.excluded_sessions[0][1])

        # Determinism independent of calculation clock + no source dataset mutation
        orig_fp = self.dataset.sha256_fingerprint
        r1 = analyze_session_returns(
            self.dataset, clock=lambda: datetime(2030, 1, 9, 10, 0, tzinfo=IST)
        )
        r2 = analyze_session_returns(
            self.dataset, clock=lambda: datetime(2030, 1, 10, 15, 0, tzinfo=IST)
        )
        self.assertEqual(r1.sessions, r2.sessions)
        self.assertEqual(r1.abs_change_stats, r2.abs_change_stats)
        self.assertEqual(self.dataset.sha256_fingerprint, orig_fp)


if __name__ == "__main__":
    unittest.main()
