"""Tests for Stage L6.1 Research Dataset Builder and Manifest."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from src.database.bars import PostgresMarketDataRepository
from src.database.connection import get_connection
from src.market_data import (
    DEFAULT_CALENDAR_PATH,
    INTEGRITY_COMPLETE,
    INTEGRITY_MISSING_DATA,
    INTEGRITY_UNVERIFIED,
    CalendarEntry,
    MarketBar,
    NseMarketCalendar,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
    VOLUME_UNAVAILABLE,
)
from src.research import (
    InvalidResearchRangeError,
    ResearchDatasetBuilder,
    UnsupportedResearchScopeError,
)


IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")


class _StubBarRepository:
    name = "stub_repo"

    def __init__(self, bars: list[MarketBar] | tuple[MarketBar, ...] = ()) -> None:
        self._bars = tuple(bars)

    def get_historical_bars(self, symbol, timeframe, start, end):
        return tuple(
            b
            for b in self._bars
            if b.symbol == symbol
            and b.timeframe == timeframe
            and start <= b.timestamp < end
        )


def _make_bar(
    ts: datetime,
    *,
    symbol: str = "NIFTY",
    timeframe: str = "5m",
    open_price: Decimal = Decimal("24000.00"),
    high_price: Decimal = Decimal("24020.00"),
    low_price: Decimal = Decimal("23990.00"),
    close_price: Decimal = Decimal("24010.00"),
    volume: int = 0,
    volume_status: str = VOLUME_UNAVAILABLE,
    source: str = "kite_historical",
    is_complete: bool = True,
) -> MarketBar:
    return MarketBar(
        symbol=symbol,
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=open_price,
        high=high_price,
        low=low_price,
        close=close_price,
        volume=volume,
        source=source,
        is_complete=is_complete,
        volume_status=volume_status,
    )


def _generate_bars(
    trading_date: date,
    open_time: time,
    close_time: time,
    *,
    timeframe: str = "5m",
    skip_timestamps: set[datetime] | None = None,
) -> list[MarketBar]:
    step = timedelta(minutes=1 if timeframe == "1m" else 5)
    cur = datetime.combine(trading_date, open_time, tzinfo=IST)
    end = datetime.combine(trading_date, close_time, tzinfo=IST)
    skipped = skip_timestamps or set()
    bars = []
    while cur < end:
        if cur not in skipped:
            bars.append(_make_bar(cur, timeframe=timeframe))
        cur += step
    return bars


def _verified_short_calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=date(2030, 1, 4),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(9, 30),  # 15x 1m, 3x 5m
                source="test_calendar",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2030, 1, 4), date(2030, 1, 4)),),
        default_source="test_calendar",
    )


class TestResearchDatasetBuilder(unittest.TestCase):
    """Covers all 17 required test scenarios for Stage L6.1."""

    def setUp(self) -> None:
        self.calendar = _verified_short_calendar()
        self.day = date(2030, 1, 4)
        self.start = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        self.end = datetime(2030, 1, 4, 9, 30, tzinfo=IST)
        self.now = datetime(2030, 1, 4, 16, 0, tzinfo=IST)
        self.bars_1m = _generate_bars(self.day, time(9, 15), time(9, 30), timeframe="1m")
        self.bars_5m = _generate_bars(self.day, time(9, 15), time(9, 30), timeframe="5m")

    def test_01_valid_1m_dataset(self) -> None:
        builder = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_1m),
            self.calendar,
            clock=lambda: self.now,
        )
        ds = builder.build(symbol="NIFTY", timeframe="1m", start=self.start, end=self.end)

        self.assertEqual(ds.symbol, "NIFTY")
        self.assertEqual(ds.timeframe, "1m")
        self.assertEqual(ds.record_count, 15)
        self.assertTrue(ds.manifest.quality_is_valid)
        self.assertEqual(ds.manifest.session_integrity_status, INTEGRITY_COMPLETE)
        self.assertEqual(ds.manifest.missing_intervals_count, 0)
        self.assertEqual(len(ds.sha256_fingerprint), 64)

    def test_02_valid_5m_dataset(self) -> None:
        builder = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m),
            self.calendar,
            clock=lambda: self.now,
        )
        ds = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertEqual(ds.symbol, "NIFTY")
        self.assertEqual(ds.timeframe, "5m")
        self.assertEqual(ds.record_count, 3)
        self.assertTrue(ds.manifest.quality_is_valid)
        self.assertEqual(ds.manifest.session_integrity_status, INTEGRITY_COMPLETE)
        self.assertEqual(ds.manifest.actual_start, self.bars_5m[0].timestamp)
        self.assertEqual(ds.manifest.actual_end, self.bars_5m[-1].timestamp)

    def test_03_unsupported_symbol_rejected(self) -> None:
        builder = ResearchDatasetBuilder(_StubBarRepository(), self.calendar)
        with self.assertRaises(UnsupportedResearchScopeError):
            builder.build(symbol="RELIANCE", timeframe="5m", start=self.start, end=self.end)

    def test_04_unsupported_timeframe_rejected(self) -> None:
        builder = ResearchDatasetBuilder(_StubBarRepository(), self.calendar)
        with self.assertRaises(UnsupportedResearchScopeError):
            builder.build(symbol="NIFTY", timeframe="15m", start=self.start, end=self.end)

    def test_05_invalid_date_range_rejected(self) -> None:
        builder = ResearchDatasetBuilder(_StubBarRepository(), self.calendar)
        with self.assertRaises(InvalidResearchRangeError):
            builder.build(symbol="NIFTY", timeframe="5m", start=self.end, end=self.start)
        with self.assertRaises(InvalidResearchRangeError):
            builder.build(
                symbol="NIFTY",
                timeframe="5m",
                start=datetime(2030, 1, 4, 9, 15),  # naive
                end=self.end,
            )

    def test_06_empty_result_handled_explicitly(self) -> None:
        builder = ResearchDatasetBuilder(
            _StubBarRepository([]),
            self.calendar,
            clock=lambda: self.now,
        )
        ds = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertEqual(ds.record_count, 0)
        self.assertEqual(ds.bars, ())
        self.assertIsNone(ds.manifest.actual_start)
        self.assertIsNone(ds.manifest.actual_end)
        self.assertEqual(ds.manifest.session_integrity_status, INTEGRITY_MISSING_DATA)
        self.assertEqual(ds.manifest.missing_intervals_count, 3)

    def test_07_duplicate_timestamps_preserved_and_flagged(self) -> None:
        dup_bar = _make_bar(self.bars_5m[0].timestamp.astimezone(UTC), timeframe="5m")
        builder = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m + [dup_bar]),
            self.calendar,
            clock=lambda: self.now,
        )
        ds = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertEqual(ds.record_count, 4)  # not silently discarded
        self.assertFalse(ds.manifest.quality_is_valid)
        self.assertEqual(ds.manifest.duplicate_count, 1)

    def test_08_out_of_order_source_records_sorted_deterministically(self) -> None:
        reversed_bars = list(reversed(self.bars_5m))
        b1 = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m), self.calendar, clock=lambda: self.now
        )
        b2 = ResearchDatasetBuilder(
            _StubBarRepository(reversed_bars), self.calendar, clock=lambda: self.now
        )
        ds1 = b1.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)
        ds2 = b2.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertEqual([b.timestamp for b in ds2.bars], [b.timestamp for b in ds1.bars])
        self.assertEqual(ds1.sha256_fingerprint, ds2.sha256_fingerprint)

    def test_09_invalid_ohlc_records_preserved_and_flagged(self) -> None:
        bad_bar = _make_bar(
            self.bars_5m[1].timestamp,
            timeframe="5m",
            open_price=Decimal("24050.00"),  # open > high
            high_price=Decimal("24020.00"),
        )
        builder = ResearchDatasetBuilder(
            _StubBarRepository([self.bars_5m[0], bad_bar, self.bars_5m[2]]),
            self.calendar,
            clock=lambda: self.now,
        )
        ds = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertEqual(ds.record_count, 3)  # bad record not silently dropped
        self.assertFalse(ds.manifest.quality_is_valid)
        self.assertGreater(ds.manifest.quality_error_count, 0)

    def test_10_unavailable_nifty_volume_preserved_valid(self) -> None:
        builder = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m),
            self.calendar,
            clock=lambda: self.now,
        )
        ds = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)
        self.assertTrue(all(b.volume_status == VOLUME_UNAVAILABLE for b in ds.bars))
        self.assertTrue(ds.manifest.quality_is_valid)

    def test_11_missing_intervals_detected_and_not_marked_complete(self) -> None:
        missing_ts = datetime(2030, 1, 4, 9, 20, tzinfo=IST)
        partial = _generate_bars(
            self.day, time(9, 15), time(9, 30), timeframe="5m", skip_timestamps={missing_ts}
        )
        builder = ResearchDatasetBuilder(
            _StubBarRepository(partial),
            self.calendar,
            clock=lambda: self.now,
        )
        ds = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertEqual(ds.manifest.session_integrity_status, INTEGRITY_MISSING_DATA)
        self.assertEqual(ds.manifest.missing_intervals_count, 1)
        self.assertEqual(len(ds.manifest.missing_ranges), 1)

    def test_12_unverified_calendar_dates_not_marked_complete(self) -> None:
        empty_cal = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        builder = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m),
            empty_cal,
            clock=lambda: self.now,
        )
        ds = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertEqual(ds.manifest.session_integrity_status, INTEGRITY_UNVERIFIED)
        self.assertEqual(ds.manifest.calendar_verified_dates, ())
        self.assertEqual(ds.manifest.calendar_unverified_dates, ("2030-01-04",))

    def test_13_deterministic_fingerprint(self) -> None:
        builder = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m),
            self.calendar,
            clock=lambda: self.now,
        )
        ds1 = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)
        ds2 = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertEqual(ds1.sha256_fingerprint, ds2.sha256_fingerprint)
        self.assertEqual(ds1.dataset_id, ds2.dataset_id)

    def test_14_fingerprint_changes_when_candle_data_changes(self) -> None:
        modified = list(self.bars_5m)
        modified[0] = _make_bar(
            modified[0].timestamp,
            timeframe="5m",
            close_price=Decimal("24011.00"),
        )
        ds1 = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m), self.calendar, clock=lambda: self.now
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)
        ds2 = ResearchDatasetBuilder(
            _StubBarRepository(modified), self.calendar, clock=lambda: self.now
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertNotEqual(ds1.sha256_fingerprint, ds2.sha256_fingerprint)
        self.assertNotEqual(ds1.dataset_id, ds2.dataset_id)

    def test_15_fingerprint_independent_of_generation_timestamp(self) -> None:
        t1 = datetime(2030, 1, 4, 16, 0, tzinfo=IST)
        t2 = datetime(2030, 1, 5, 10, 30, tzinfo=IST)
        ds1 = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m), self.calendar, clock=lambda: t1
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)
        ds2 = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m), self.calendar, clock=lambda: t2
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertNotEqual(ds1.manifest.generated_at, ds2.manifest.generated_at)
        self.assertEqual(ds1.sha256_fingerprint, ds2.sha256_fingerprint)
        self.assertEqual(ds1.dataset_id, ds2.dataset_id)

    def test_16_immutable_dataset_and_manifest(self) -> None:
        ds = ResearchDatasetBuilder(
            _StubBarRepository(self.bars_5m), self.calendar, clock=lambda: self.now
        ).build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)

        self.assertIsInstance(ds.bars, tuple)
        with self.assertRaises(FrozenInstanceError):
            ds.record_count = 999  # type: ignore[misc]
        with self.assertRaises(FrozenInstanceError):
            ds.manifest.quality_is_valid = False  # type: ignore[misc]

    def test_17_database_unchanged_after_dataset_generation(self) -> None:
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM market_bars "
                    "WHERE symbol = 'NIFTY' AND bar_time >= %s AND bar_time < %s",
                    (self.start, self.end),
                )
                before_count = cur.fetchone()[0]

            repo = PostgresMarketDataRepository(conn)
            builder = ResearchDatasetBuilder(repo, self.calendar, clock=lambda: self.now)
            ds = builder.build(symbol="NIFTY", timeframe="5m", start=self.start, end=self.end)
            self.assertEqual(ds.record_count, before_count)

            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM market_bars "
                    "WHERE symbol = 'NIFTY' AND bar_time >= %s AND bar_time < %s",
                    (self.start, self.end),
                )
                after_count = cur.fetchone()[0]
            self.assertEqual(after_count, before_count)
        finally:
            conn.rollback()
            conn.close()


if __name__ == "__main__":
    unittest.main()
