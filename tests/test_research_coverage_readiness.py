"""Tests for Stage L6.4 Historical Coverage and Research Readiness Diagnostic."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from src.database.bars import PostgresMarketDataRepository
from src.database.connection import get_connection
from src.market_data import (
    DEFAULT_CALENDAR_PATH,
    INTEGRITY_NOT_A_TRADING_DAY,
    CalendarEntry,
    MarketBar,
    NseMarketCalendar,
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_REGULAR,
    SESSION_TYPE_SPECIAL,
    SESSION_TYPE_WEEKEND,
    VERIFICATION_VERIFIED,
    VOLUME_UNAVAILABLE,
)
from src.research import ResearchDatasetBuilder
from src.research.coverage import (
    HistoricalCoverageAnalyzer,
    READINESS_NOT_READY,
    READINESS_READY,
    READINESS_READY_WITH_LIMITATIONS,
    READINESS_UNVERIFIED,
    assess_dataset_readiness,
)


IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")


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
    *,
    timeframe: str = "5m",
    open_price: Decimal = Decimal("24000"),
    high_price: Decimal = Decimal("24020"),
    low_price: Decimal = Decimal("23990"),
    close_price: Decimal = Decimal("24010"),
) -> MarketBar:
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=open_price,
        high=high_price,
        low=low_price,
        close=close_price,
        volume=0,
        source="kite_historical",
        is_complete=True,
        volume_status=VOLUME_UNAVAILABLE,
    )


def _session_bars(
    d: date,
    open_t: time,
    close_t: time,
    *,
    timeframe: str = "5m",
    skip: set[datetime] | None = None,
) -> list[MarketBar]:
    step = timedelta(minutes=1 if timeframe == "1m" else 5)
    cur = datetime.combine(d, open_t, tzinfo=IST)
    end = datetime.combine(d, close_t, tzinfo=IST)
    skipped = skip or set()
    out = []
    while cur < end:
        if cur not in skipped:
            out.append(_bar(cur, timeframe=timeframe))
        cur += step
    return out


def _test_calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=date(2030, 1, 4),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(9, 30),  # 15x1m, 3x5m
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
                close_time=time(18, 15),  # 15x1m, 3x5m
                source="test_cal",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2030, 1, 4), date(2030, 1, 8)),),
        default_source="test_cal",
    )


class TestHistoricalCoverageAndReadiness(unittest.TestCase):
    """Covers all 19 required Stage L6.4 scenarios."""

    def setUp(self) -> None:
        self.cal = _test_calendar()
        self.clock_t = datetime(2030, 1, 9, 10, 0, tzinfo=IST)
        self.bars_1m_d4 = _session_bars(date(2030, 1, 4), time(9, 15), time(9, 30), timeframe="1m")
        self.bars_5m_d4 = _session_bars(date(2030, 1, 4), time(9, 15), time(9, 30), timeframe="5m")
        self.bars_1m_d8 = _session_bars(date(2030, 1, 8), time(18, 0), time(18, 15), timeframe="1m")
        self.bars_5m_d8 = _session_bars(date(2030, 1, 8), time(18, 0), time(18, 15), timeframe="5m")

    def test_01_complete_verified_session_is_ready(self) -> None:
        analyzer = HistoricalCoverageAnalyzer(
            _StubRepo(tuple(self.bars_1m_d4 + self.bars_5m_d4)),
            self.cal,
            clock=lambda: self.clock_t,
        )
        rep = analyzer.analyze(
            start_date=date(2030, 1, 4),
            end_date=date(2030, 1, 4),
            timeframes=("1m", "5m"),
        )
        readiness = dict(rep.readiness_by_timeframe)
        summaries = dict(rep.summaries_by_timeframe)

        self.assertEqual(readiness["1m"].status, READINESS_READY)
        self.assertEqual(readiness["5m"].status, READINESS_READY)
        self.assertEqual(summaries["1m"].total_candles, 15)
        self.assertEqual(summaries["5m"].total_candles, 3)

    def test_02_partial_session_is_ready_with_limitations(self) -> None:
        # Contiguous edge gap (only 09:20, 09:25 present) -> PARTIAL_SESSION
        partial = _session_bars(
            date(2030, 1, 4),
            time(9, 15),
            time(9, 30),
            timeframe="5m",
            skip={datetime(2030, 1, 4, 9, 15, tzinfo=IST)},
        )
        # Wait: 1 missing bar at open is MISSING_DATA unless >1 contiguous edge bars missing;
        # skip 09:15 and 09:20 (2 contiguous edge bars) -> PARTIAL_SESSION!
        partial_edge = [b for b in self.bars_5m_d4 if b.timestamp >= datetime(2030, 1, 4, 9, 25, tzinfo=IST)]
        analyzer = HistoricalCoverageAnalyzer(
            _StubRepo(tuple(partial_edge)),
            self.cal,
            clock=lambda: self.clock_t,
        )
        rep = analyzer.analyze(
            start_date=date(2030, 1, 4),
            end_date=date(2030, 1, 4),
            timeframes=("5m",),
        )
        readiness = dict(rep.readiness_by_timeframe)["5m"]
        self.assertEqual(readiness.status, READINESS_READY_WITH_LIMITATIONS)

    def test_03_missing_data_only_is_not_ready(self) -> None:
        # Single internal missing candle on the only verified session -> MISSING_DATA -> NOT_READY
        missing_mid = _session_bars(
            date(2030, 1, 4),
            time(9, 15),
            time(9, 30),
            timeframe="5m",
            skip={datetime(2030, 1, 4, 9, 20, tzinfo=IST)},
        )
        analyzer = HistoricalCoverageAnalyzer(
            _StubRepo(tuple(missing_mid)),
            self.cal,
            clock=lambda: self.clock_t,
        )
        rep = analyzer.analyze(
            start_date=date(2030, 1, 4),
            end_date=date(2030, 1, 4),
            timeframes=("5m",),
        )
        self.assertEqual(dict(rep.readiness_by_timeframe)["5m"].status, READINESS_NOT_READY)

    def test_04_and_05_duplicate_and_unexpected_timestamps_are_not_ready(self) -> None:
        dup = _bar(self.bars_5m_d4[0].timestamp.astimezone(UTC), timeframe="5m")
        outside = _bar(datetime(2030, 1, 4, 15, 35, tzinfo=IST), timeframe="5m")

        for extra in (dup, outside):
            analyzer = HistoricalCoverageAnalyzer(
                _StubRepo(tuple(self.bars_5m_d4 + [extra])),
                self.cal,
                clock=lambda: self.clock_t,
            )
            rep = analyzer.analyze(
                start_date=date(2030, 1, 4),
                end_date=date(2030, 1, 4),
                timeframes=("5m",),
            )
            self.assertEqual(dict(rep.readiness_by_timeframe)["5m"].status, READINESS_NOT_READY)

    def test_06_to_08_holiday_weekend_and_special_session(self) -> None:
        analyzer = HistoricalCoverageAnalyzer(
            _StubRepo(tuple(self.bars_5m_d4 + self.bars_5m_d8)),
            self.cal,
            clock=lambda: self.clock_t,
        )
        rep = analyzer.analyze(
            start_date=date(2030, 1, 4),
            end_date=date(2030, 1, 8),
            timeframes=("5m",),
        )
        summary = dict(rep.summaries_by_timeframe)["5m"]
        by_date = {e.trading_date: e for e in summary.daily_entries}

        self.assertEqual(by_date[date(2030, 1, 5)].session_type, SESSION_TYPE_WEEKEND)
        self.assertEqual(by_date[date(2030, 1, 5)].session_integrity_status, INTEGRITY_NOT_A_TRADING_DAY)
        self.assertEqual(by_date[date(2030, 1, 7)].session_type, SESSION_TYPE_HOLIDAY)
        self.assertEqual(by_date[date(2030, 1, 7)].session_integrity_status, INTEGRITY_NOT_A_TRADING_DAY)
        self.assertEqual(by_date[date(2030, 1, 8)].session_type, SESSION_TYPE_SPECIAL)
        self.assertEqual(dict(rep.readiness_by_timeframe)["5m"].status, READINESS_READY)

    def test_09_unverified_calendar_date_returns_unverified_with_none_expected(self) -> None:
        empty_cal = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        analyzer = HistoricalCoverageAnalyzer(
            _StubRepo(tuple(self.bars_5m_d4)),
            empty_cal,
            clock=lambda: self.clock_t,
        )
        rep = analyzer.analyze(
            start_date=date(2030, 1, 4),
            end_date=date(2030, 1, 4),
            timeframes=("5m",),
        )
        summary = dict(rep.summaries_by_timeframe)["5m"]
        self.assertEqual(summary.unverified_dates, 1)
        self.assertIsNone(summary.daily_entries[0].expected_count)
        self.assertIsNone(summary.daily_entries[0].missing_count)
        self.assertEqual(dict(rep.readiness_by_timeframe)["5m"].status, READINESS_UNVERIFIED)

    def test_10_empty_database_result_on_verified_day_is_not_ready(self) -> None:
        analyzer = HistoricalCoverageAnalyzer(
            _StubRepo(()),
            self.cal,
            clock=lambda: self.clock_t,
        )
        rep = analyzer.analyze(
            start_date=date(2030, 1, 4),
            end_date=date(2030, 1, 4),
            timeframes=("5m",),
        )
        self.assertEqual(dict(rep.readiness_by_timeframe)["5m"].status, READINESS_NOT_READY)

    def test_11_invalid_candle_is_not_ready(self) -> None:
        bad = _bar(
            self.bars_5m_d4[0].timestamp,
            timeframe="5m",
            open_price=Decimal("24050"),
            high_price=Decimal("24020"),
        )
        analyzer = HistoricalCoverageAnalyzer(
            _StubRepo(tuple([bad] + self.bars_5m_d4[1:])),
            self.cal,
            clock=lambda: self.clock_t,
        )
        rep = analyzer.analyze(
            start_date=date(2030, 1, 4),
            end_date=date(2030, 1, 4),
            timeframes=("5m",),
        )
        self.assertEqual(dict(rep.readiness_by_timeframe)["5m"].status, READINESS_NOT_READY)

    def test_12_to_15_multi_timeframe_comparison_and_different_date_ranges(self) -> None:
        # 2030-01-04 has both 1m and 5m; 2030-01-08 has only 1m (no 5m)
        analyzer = HistoricalCoverageAnalyzer(
            _StubRepo(tuple(self.bars_1m_d4 + self.bars_5m_d4 + self.bars_1m_d8)),
            self.cal,
            clock=lambda: self.clock_t,
        )
        rep = analyzer.analyze(
            start_date=date(2030, 1, 4),
            end_date=date(2030, 1, 8),
            timeframes=("1m", "5m"),
        )
        comp = rep.multi_timeframe_comparison
        self.assertIsNotNone(comp)
        self.assertEqual(comp.matching_dates, ("2030-01-04",))
        self.assertEqual(comp.only_1m_dates, ("2030-01-08",))
        self.assertEqual(comp.only_5m_dates, ())
        self.assertEqual(dict(rep.readiness_by_timeframe)["1m"].status, READINESS_READY)
        self.assertEqual(dict(rep.readiness_by_timeframe)["5m"].status, READINESS_READY_WITH_LIMITATIONS)

    def test_16_to_18_dataset_readiness_and_determinism(self) -> None:
        ds = ResearchDatasetBuilder(
            _StubRepo(tuple(self.bars_5m_d4)),
            self.cal,
            clock=lambda: self.clock_t,
        ).build(
            symbol="NIFTY",
            timeframe="5m",
            start=datetime(2030, 1, 4, 9, 15, tzinfo=IST),
            end=datetime(2030, 1, 4, 9, 30, tzinfo=IST),
        )
        r1 = assess_dataset_readiness(ds, clock=lambda: datetime(2030, 1, 9, 10, 0, tzinfo=IST))
        r2 = assess_dataset_readiness(ds, clock=lambda: datetime(2030, 1, 10, 12, 0, tzinfo=IST))
        self.assertEqual(r1.status, READINESS_READY)
        self.assertEqual(r1.dataset_id, ds.dataset_id)
        self.assertEqual(r1.dataset_fingerprint, ds.sha256_fingerprint)
        self.assertEqual(r1.status, r2.status)
        self.assertEqual(r1.reasons, r2.reasons)

    def test_19_database_read_only_verification(self) -> None:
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
            analyzer = HistoricalCoverageAnalyzer(repo, self.cal, clock=lambda: self.clock_t)
            rep = analyzer.analyze(
                start_date=date(2030, 1, 4),
                end_date=date(2030, 1, 4),
                timeframes=("5m",),
            )
            self.assertEqual(dict(rep.summaries_by_timeframe)["5m"].total_candles, before_count)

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


if __name__ == "__main__":
    unittest.main()
