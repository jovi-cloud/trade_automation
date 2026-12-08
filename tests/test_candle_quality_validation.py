"""Tests for Stage L5.3 Candle Quality Validation."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from src.database.bars import PostgresMarketDataRepository
from src.database.connection import get_connection
from src.integrations.kite.candle_builder import LiveCandle
from src.market_data import (
    CATEGORY_DIAGNOSTIC,
    CATEGORY_OHLC,
    CATEGORY_TIMESTAMP,
    CATEGORY_VOLUME,
    CalendarEntry,
    CandleQualityConfig,
    CandleQualityValidator,
    MarketBar,
    NseMarketCalendar,
    SESSION_TYPE_REGULAR,
    SEVERITY_ERROR,
    SEVERITY_WARNING,
    VERIFICATION_VERIFIED,
    VOLUME_AVAILABLE,
    VOLUME_UNAVAILABLE,
)


IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")


def _make_bar(
    *,
    symbol: str = "NIFTY",
    timeframe: str = "5m",
    timestamp: datetime | None = None,
    open_price: Decimal = Decimal("24000.00"),
    high_price: Decimal = Decimal("24020.00"),
    low_price: Decimal = Decimal("23990.00"),
    close_price: Decimal = Decimal("24010.00"),
    volume: int = 0,
    volume_status: str = VOLUME_UNAVAILABLE,
    is_complete: bool = True,
    source: str = "kite_historical",
) -> MarketBar:
    return MarketBar(
        symbol=symbol,
        exchange="NSE",
        timeframe=timeframe,
        timestamp=timestamp or datetime(2030, 1, 4, 9, 15, tzinfo=IST),
        open=open_price,
        high=high_price,
        low=low_price,
        close=close_price,
        volume=volume,
        source=source,
        is_complete=is_complete,
        volume_status=volume_status,
    )


def _verified_calendar() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=date(2030, 1, 4),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(15, 30),
                source="test_calendar",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2030, 1, 4), date(2030, 1, 4)),),
        default_source="test_calendar",
    )


class TestCandleQualityValidation(unittest.TestCase):
    """Covers all 20 required test scenarios for Stage L5.3."""

    def setUp(self) -> None:
        self.calendar = _verified_calendar()
        self.as_of = datetime(2030, 1, 4, 16, 0, tzinfo=IST)
        self.validator = CandleQualityValidator(
            calendar=self.calendar,
            clock=lambda: self.as_of,
        )

    def test_01_valid_candle(self) -> None:
        bar = _make_bar(timeframe="5m")
        result = self.validator.validate_candle(bar)

        self.assertTrue(result.is_valid)
        self.assertFalse(result.has_warnings)
        self.assertFalse(result.is_forming)
        self.assertFalse(result.is_overdue_incomplete)
        self.assertEqual(result.errors, ())
        self.assertEqual(result.warnings, ())

    def test_02_negative_price(self) -> None:
        bar = _make_bar(
            open_price=Decimal("-100.00"),
            high_price=Decimal("24020.00"),
            low_price=Decimal("-100.00"),
            close_price=Decimal("24010.00"),
        )
        result = self.validator.validate_candle(bar)

        self.assertFalse(result.is_valid)
        codes = {issue.code for issue in result.errors}
        self.assertIn("NON_POSITIVE_PRICE", codes)
        self.assertTrue(all(issue.severity == SEVERITY_ERROR for issue in result.errors))

    def test_03_zero_price(self) -> None:
        bar = _make_bar(
            open_price=Decimal("24000.00"),
            high_price=Decimal("24020.00"),
            low_price=Decimal("0"),
            close_price=Decimal("24010.00"),
        )
        result = self.validator.validate_candle(bar)

        self.assertFalse(result.is_valid)
        self.assertIn("NON_POSITIVE_PRICE", {e.code for e in result.errors})

    def test_04_high_below_low(self) -> None:
        bar = _make_bar(
            open_price=Decimal("24000.00"),
            high_price=Decimal("23980.00"),
            low_price=Decimal("24010.00"),
            close_price=Decimal("24005.00"),
        )
        result = self.validator.validate_candle(bar)

        self.assertFalse(result.is_valid)
        self.assertIn("HIGH_BELOW_LOW", {e.code for e in result.errors})

    def test_05_open_above_high(self) -> None:
        bar = _make_bar(
            open_price=Decimal("24050.00"),
            high_price=Decimal("24020.00"),
            low_price=Decimal("23990.00"),
            close_price=Decimal("24010.00"),
        )
        result = self.validator.validate_candle(bar)

        self.assertFalse(result.is_valid)
        codes = {e.code for e in result.errors}
        self.assertIn("OPEN_OUTSIDE_RANGE", codes)
        self.assertTrue(any(e.category == CATEGORY_OHLC for e in result.errors))

    def test_06_close_below_low(self) -> None:
        bar = _make_bar(
            open_price=Decimal("24000.00"),
            high_price=Decimal("24020.00"),
            low_price=Decimal("23990.00"),
            close_price=Decimal("23950.00"),
        )
        result = self.validator.validate_candle(bar)

        self.assertFalse(result.is_valid)
        self.assertIn("CLOSE_OUTSIDE_RANGE", {e.code for e in result.errors})

    def test_07_negative_volume(self) -> None:
        bar = _make_bar(volume=-5, volume_status=VOLUME_AVAILABLE)
        result = self.validator.validate_candle(bar)

        self.assertFalse(result.is_valid)
        codes = {e.code for e in result.errors}
        self.assertIn("NEGATIVE_VOLUME", codes)
        self.assertTrue(any(e.category == CATEGORY_VOLUME for e in result.errors))

    def test_08_available_volume(self) -> None:
        zero_vol = _make_bar(symbol="RELIANCE", volume=0, volume_status=VOLUME_AVAILABLE)
        pos_vol = _make_bar(symbol="RELIANCE", volume=12500, volume_status=VOLUME_AVAILABLE)

        res_zero = self.validator.validate_candle(zero_vol)
        res_pos = self.validator.validate_candle(pos_vol)

        self.assertTrue(res_zero.is_valid)
        self.assertTrue(res_pos.is_valid)

    def test_09_unavailable_volume_preserved_and_not_flagged_as_volume_spike(self) -> None:
        # Both MarketBar (volume=0, UNAVAILABLE) and LiveCandle (volume=None, UNAVAILABLE)
        bar = _make_bar(volume=0, volume_status=VOLUME_UNAVAILABLE)
        live = LiveCandle(
            symbol="NIFTY",
            exchange="NSE",
            timeframe="5m",
            timestamp=datetime(2030, 1, 4, 9, 20, tzinfo=IST),
            open=Decimal("24010.00"),
            high=Decimal("24030.00"),
            low=Decimal("24000.00"),
            close=Decimal("24025.00"),
            volume=None,
            volume_status=VOLUME_UNAVAILABLE,
            source="kite_websocket",
            is_complete=True,
        )
        cfg = CandleQualityConfig(max_volume_spike_ratio=Decimal("2"))
        validator = CandleQualityValidator(
            config=cfg,
            calendar=self.calendar,
            clock=lambda: self.as_of,
        )

        batch = validator.validate_batch([bar, live])
        self.assertTrue(batch.is_valid)
        self.assertEqual(batch.warning_count, 0)

    def test_10_misaligned_1m_timestamp(self) -> None:
        bar = _make_bar(
            timeframe="1m",
            timestamp=datetime(2030, 1, 4, 9, 15, 30, tzinfo=IST),
        )
        result = self.validator.validate_candle(bar)

        self.assertFalse(result.is_valid)
        codes = {e.code for e in result.errors}
        self.assertIn("MISALIGNED_TIMESTAMP", codes)
        self.assertTrue(any(e.category == CATEGORY_TIMESTAMP for e in result.errors))

    def test_11_misaligned_5m_timestamp(self) -> None:
        bar = _make_bar(
            timeframe="5m",
            timestamp=datetime(2030, 1, 4, 9, 17, tzinfo=IST),
        )
        result = self.validator.validate_candle(bar)

        self.assertFalse(result.is_valid)
        self.assertIn("MISALIGNED_TIMESTAMP", {e.code for e in result.errors})

    def test_12_duplicate_candle(self) -> None:
        b1 = _make_bar(timestamp=datetime(2030, 1, 4, 9, 15, tzinfo=IST))
        # Same instant expressed in UTC must still be detected as duplicate!
        b2 = _make_bar(timestamp=datetime(2030, 1, 4, 3, 45, tzinfo=UTC))

        batch = self.validator.validate_batch([b1, b2])

        self.assertFalse(batch.is_valid)
        self.assertEqual(batch.valid_count, 1)
        self.assertEqual(batch.invalid_count, 1)
        self.assertEqual(len(batch.duplicate_timestamps), 1)
        self.assertEqual(batch.duplicate_timestamps[0], datetime(2030, 1, 4, 9, 15, tzinfo=IST))
        self.assertIn("DUPLICATE_TIMESTAMP", {e.code for e in batch.errors})

    def test_13_forming_candle_is_not_invalid(self) -> None:
        # 5m candle starting 09:20 completes at 09:25; at 09:22 it is still forming.
        forming_bar = _make_bar(
            timeframe="5m",
            timestamp=datetime(2030, 1, 4, 9, 20, tzinfo=IST),
            is_complete=False,
        )
        result = self.validator.validate_candle(
            forming_bar,
            as_of=datetime(2030, 1, 4, 9, 22, tzinfo=IST),
        )

        self.assertTrue(result.is_valid)
        self.assertTrue(result.is_forming)
        self.assertFalse(result.is_overdue_incomplete)
        self.assertEqual(result.errors, ())

    def test_14_overdue_incomplete_candle_is_error(self) -> None:
        overdue_bar = _make_bar(
            timeframe="5m",
            timestamp=datetime(2030, 1, 4, 9, 20, tzinfo=IST),
            is_complete=False,
        )
        result = self.validator.validate_candle(
            overdue_bar,
            as_of=datetime(2030, 1, 4, 9, 25, tzinfo=IST),
        )

        self.assertFalse(result.is_valid)
        self.assertFalse(result.is_forming)
        self.assertTrue(result.is_overdue_incomplete)
        self.assertIn("OVERDUE_INCOMPLETE_CANDLE", {e.code for e in result.errors})

    def test_15_suspicious_price_movement_warning(self) -> None:
        cfg = CandleQualityConfig(max_price_change_pct=Decimal("0.02"))
        validator = CandleQualityValidator(
            config=cfg,
            calendar=self.calendar,
            clock=lambda: self.as_of,
        )
        b1 = _make_bar(
            timestamp=datetime(2030, 1, 4, 9, 15, tzinfo=IST),
            open_price=Decimal("24000.00"),
            high_price=Decimal("24020.00"),
            low_price=Decimal("23990.00"),
            close_price=Decimal("24000.00"),
        )
        # 5% jump from 24000 -> 25200 is mathematically valid, emits WARNING only.
        b2 = _make_bar(
            timestamp=datetime(2030, 1, 4, 9, 20, tzinfo=IST),
            open_price=Decimal("25100.00"),
            high_price=Decimal("25220.00"),
            low_price=Decimal("25090.00"),
            close_price=Decimal("25200.00"),
        )

        batch = validator.validate_batch([b1, b2])
        self.assertTrue(batch.is_valid)
        self.assertEqual(batch.error_count, 0)
        self.assertEqual(batch.warning_count, 1)
        self.assertEqual(batch.warnings[0].code, "SUSPICIOUS_PRICE_CHANGE")
        self.assertEqual(batch.warnings[0].severity, SEVERITY_WARNING)
        self.assertEqual(batch.warnings[0].category, CATEGORY_DIAGNOSTIC)

    def test_16_suspicious_range_warning(self) -> None:
        cfg = CandleQualityConfig(max_range_pct=Decimal("0.01"))
        validator = CandleQualityValidator(
            config=cfg,
            calendar=self.calendar,
            clock=lambda: self.as_of,
        )
        # Range (24500 - 24000) / 24000 = ~2.08% > 1%, valid OHLC -> WARNING only.
        wide_bar = _make_bar(
            open_price=Decimal("24050.00"),
            high_price=Decimal("24500.00"),
            low_price=Decimal("24000.00"),
            close_price=Decimal("24100.00"),
        )
        result = validator.validate_candle(wide_bar)

        self.assertTrue(result.is_valid)
        self.assertTrue(result.has_warnings)
        self.assertEqual(result.warnings[0].code, "SUSPICIOUS_OHLC_RANGE")
        self.assertEqual(result.warnings[0].severity, SEVERITY_WARNING)

    def test_17_batch_validation_mixed_valid_invalid_and_warnings(self) -> None:
        cfg = CandleQualityConfig(max_range_pct=Decimal("0.02"))
        validator = CandleQualityValidator(
            config=cfg,
            calendar=self.calendar,
            clock=lambda: self.as_of,
        )
        valid_bar = _make_bar(timestamp=datetime(2030, 1, 4, 9, 15, tzinfo=IST))
        warn_bar = _make_bar(
            timestamp=datetime(2030, 1, 4, 9, 20, tzinfo=IST),
            open_price=Decimal("24100.00"),
            high_price=Decimal("24700.00"),
            low_price=Decimal("24000.00"),
            close_price=Decimal("24200.00"),
        )
        bad_bar = _make_bar(
            timestamp=datetime(2030, 1, 4, 9, 25, tzinfo=IST),
            open_price=Decimal("24000.00"),
            high_price=Decimal("24010.00"),
            low_price=Decimal("24020.00"),
            close_price=Decimal("24015.00"),
        )

        batch = validator.validate_batch([valid_bar, warn_bar, bad_bar])

        self.assertFalse(batch.is_valid)
        self.assertEqual(batch.total_count, 3)
        self.assertEqual(batch.valid_count, 2)
        self.assertEqual(batch.invalid_count, 1)
        self.assertEqual(batch.warning_candle_count, 1)
        self.assertIn("[INVALID]", batch.summary_text())

    def test_18_ist_timestamp_handling_from_utc_input(self) -> None:
        # 2030-01-04 03:45 UTC == 2030-01-04 09:15 IST
        utc_bar = _make_bar(timestamp=datetime(2030, 1, 4, 3, 45, tzinfo=UTC))
        result = self.validator.validate_candle(utc_bar)

        self.assertTrue(result.is_valid)
        self.assertEqual(result.timestamp, datetime(2030, 1, 4, 9, 15, tzinfo=IST))
        self.assertEqual(result.timestamp.tzinfo, IST)

    def test_19_decimal_precision_preserved(self) -> None:
        # Sub-paisa / 6-decimal precision difference must not be lost via float rounding.
        bar = _make_bar(
            open_price=Decimal("24000.123456"),
            high_price=Decimal("24000.123457"),
            low_price=Decimal("24000.123455"),
            close_price=Decimal("24000.123456"),
        )
        result = self.validator.validate_candle(bar)
        self.assertTrue(result.is_valid)

        # Violation by 0.000001 must still be caught accurately!
        bad_precision_bar = _make_bar(
            open_price=Decimal("24000.123458"),
            high_price=Decimal("24000.123457"),
            low_price=Decimal("24000.123455"),
            close_price=Decimal("24000.123456"),
        )
        bad_result = self.validator.validate_candle(bad_precision_bar)
        self.assertFalse(bad_result.is_valid)
        self.assertIn("OPEN_OUTSIDE_RANGE", {e.code for e in bad_result.errors})

    def test_20_no_database_writes_during_validation(self) -> None:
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
            bars = repo.get_historical_bars(
                "NIFTY",
                "5m",
                datetime(2030, 1, 4, 0, 0, tzinfo=IST),
                datetime(2030, 1, 5, 0, 0, tzinfo=IST),
            )
            batch = self.validator.validate_batch(bars)
            self.assertEqual(batch.total_count, before_count)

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
