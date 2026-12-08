"""Synthetic and CSV tests for market-data infrastructure. No network calls."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

from src.market_data import (
    HISTORICAL_CSV_SOURCE,
    IST,
    SYNTHETIC_SOURCE,
    CsvLoadError,
    CsvMarketDataProvider,
    MarketBar,
    MarketDataError,
    MarketDataProvider,
    SyntheticMarketDataProvider,
    confirmed_bars,
    validate_bars,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
MONDAY = date(2024, 1, 15)
SATURDAY = date(2024, 1, 13)
UTC = timezone.utc


def session_bounds(day):
    start = datetime.combine(day, time(9, 15), tzinfo=IST)
    end = datetime.combine(day, time(15, 30), tzinfo=IST)
    return start, end


def make_bar(minute=15, hour=9, **overrides):
    values = {
        "symbol": "ZZCSV",
        "exchange": "NSE",
        "timeframe": "5m",
        "timestamp": datetime(2024, 1, 15, hour, minute, tzinfo=IST),
        "open": Decimal("100"),
        "high": Decimal("101"),
        "low": Decimal("99"),
        "close": Decimal("100.5"),
        "volume": 10,
        "source": HISTORICAL_CSV_SOURCE,
        "is_complete": True,
    }
    values.update(overrides)
    return MarketBar(**values)


class MarketBarTests(unittest.TestCase):
    def test_valid_candle_keeps_its_fields(self):
        candle = make_bar()

        self.assertEqual(candle.symbol, "ZZCSV")
        self.assertEqual(candle.exchange, "NSE")
        self.assertEqual(candle.timeframe, "5m")
        self.assertEqual(candle.timestamp.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertTrue(validate_bars([candle]).is_valid)

    def test_doji_and_zero_volume_are_valid(self):
        candle = make_bar(
            open=Decimal("100"),
            high=Decimal("100"),
            low=Decimal("100"),
            close=Decimal("100"),
            volume=0,
        )

        report = validate_bars([candle])
        self.assertTrue(report.is_valid)
        self.assertEqual(report.missing_intervals, ())

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaises(MarketDataError):
            make_bar(timestamp=datetime(2024, 1, 15, 9, 15))


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.assertEqual(MONDAY.weekday(), 0)
        self.assertEqual(SATURDAY.weekday(), 5)

    def test_invalid_ohlc_and_volume_are_reported(self):
        broken = make_bar(
            open=Decimal("10"),
            high=Decimal("8"),
            low=Decimal("12"),
            close=Decimal("9"),
            volume=-5,
        )
        non_positive = make_bar(
            minute=20,
            open=Decimal("0"),
            high=Decimal("1"),
            low=Decimal("0.5"),
            close=Decimal("1"),
        )

        broken_codes = {issue.code for issue in validate_bars([broken]).issues}
        self.assertIn("high_below_open_or_close", broken_codes)
        self.assertIn("low_above_open_or_close", broken_codes)
        self.assertIn("high_below_low", broken_codes)
        self.assertIn("negative_volume", broken_codes)

        price_codes = {issue.code for issue in validate_bars([non_positive]).issues}
        self.assertIn("non_positive_price", price_codes)

    def test_duplicate_instants_are_reported_across_timezones(self):
        kolkata = make_bar()
        same_instant = make_bar(timestamp=datetime(2024, 1, 15, 3, 45, tzinfo=UTC))

        report = validate_bars([kolkata, same_instant])
        codes = [issue.code for issue in report.issues]
        self.assertIn("duplicate_bar", codes)
        self.assertNotIn("unordered_bars", codes)

    def test_reversed_candles_are_not_silently_reordered(self):
        report = validate_bars([make_bar(minute=20), make_bar(minute=15)])

        self.assertIn("unordered_bars", [issue.code for issue in report.issues])

    def test_missing_intervals_inside_a_session_with_data(self):
        start = datetime(2024, 1, 15, 9, 15, tzinfo=IST)
        end = datetime(2024, 1, 15, 9, 35, tzinfo=IST)
        bars = [make_bar(minute=15), make_bar(minute=30)]

        report = validate_bars(bars, start=start, end=end)

        self.assertTrue(report.is_valid)
        self.assertEqual(
            report.missing_intervals,
            (
                datetime(2024, 1, 15, 9, 20, tzinfo=IST),
                datetime(2024, 1, 15, 9, 25, tzinfo=IST),
            ),
        )
        self.assertEqual(report.empty_sessions, ())

    def test_weekday_with_no_candles_is_not_a_list_of_missing_bars(self):
        start, end = session_bounds(MONDAY)

        report = validate_bars([], start=start, end=end)

        self.assertEqual(report.missing_intervals, ())
        self.assertEqual(report.empty_sessions, (MONDAY,))

    def test_weekend_is_not_flagged(self):
        start = datetime.combine(SATURDAY, time(9, 15), tzinfo=IST)
        end = datetime.combine(date(2024, 1, 14), time(15, 30), tzinfo=IST)

        report = validate_bars([], start=start, end=end)

        self.assertEqual(report.missing_intervals, ())
        self.assertEqual(report.empty_sessions, ())

    def test_supplied_holiday_is_not_flagged(self):
        start, end = session_bounds(MONDAY)

        report = validate_bars([], start=start, end=end, holidays={MONDAY})

        self.assertEqual(report.missing_intervals, ())
        self.assertEqual(report.empty_sessions, ())

    def test_incomplete_candle_is_not_a_confirmed_close(self):
        start = datetime(2024, 1, 15, 9, 15, tzinfo=IST)
        end = datetime(2024, 1, 15, 9, 30, tzinfo=IST)
        forming = make_bar(minute=15, is_complete=False)
        closed = make_bar(minute=20)

        report = validate_bars([forming, closed], start=start, end=end)

        self.assertEqual(confirmed_bars([forming, closed]), (closed,))
        self.assertEqual(report.incomplete_bars, (forming,))
        self.assertEqual(
            report.unconfirmed_intervals,
            (datetime(2024, 1, 15, 9, 15, tzinfo=IST),),
        )
        self.assertEqual(
            report.missing_intervals,
            (datetime(2024, 1, 15, 9, 25, tzinfo=IST),),
        )
        self.assertNotIn(forming.timestamp, report.missing_intervals)


class CsvProviderTests(unittest.TestCase):
    def test_loads_sorts_and_normalizes_ist_file(self):
        provider = CsvMarketDataProvider(
            FIXTURES / "historical_5m_ist.csv",
            naive_timestamp_timezone=IST,
        )
        start, end = session_bounds(MONDAY)

        bars = provider.get_historical_bars("zzcsv", "5m", start, end)

        self.assertIsInstance(provider, MarketDataProvider)
        self.assertEqual(provider.name, HISTORICAL_CSV_SOURCE)
        self.assertEqual([bar.timestamp.hour for bar in bars], [9, 9, 9])
        self.assertEqual([bar.timestamp.minute for bar in bars], [15, 20, 25])
        self.assertEqual(bars[0].open, Decimal("100"))
        self.assertEqual(bars[0].close, Decimal("100.5"))
        self.assertEqual(bars[0].volume, 100)
        self.assertEqual(bars[0].source, HISTORICAL_CSV_SOURCE)
        self.assertTrue(all(bar.is_complete for bar in bars))
        self.assertTrue(all(bar.timestamp.utcoffset() == timedelta(hours=5, minutes=30) for bar in bars))
        self.assertTrue(validate_bars(bars, start=start, end=end).is_valid)

    def test_utc_timestamps_convert_to_kolkata(self):
        provider = CsvMarketDataProvider(
            FIXTURES / "historical_5m_utc.csv",
            naive_timestamp_timezone=UTC,
        )
        start, end = session_bounds(MONDAY)

        bars = provider.get_historical_bars("ZZCSV", "5m", start, end)

        self.assertEqual(bars[0].timestamp, datetime(2024, 1, 15, 9, 15, tzinfo=IST))
        self.assertEqual(bars[1].timestamp, datetime(2024, 1, 15, 9, 20, tzinfo=IST))
        self.assertEqual(bars[0].timestamp.astimezone(UTC).hour, 3)

    def test_naive_clock_uses_the_supplied_zone(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "clock.csv"
            path.write_text(
                "timestamp,open,high,low,close,volume\n"
                "2024-01-15 09:15:00,100,101,99,100.5,10\n",
                encoding="utf-8",
            )
            as_utc = CsvMarketDataProvider(path, naive_timestamp_timezone="UTC")
            as_ist = CsvMarketDataProvider(path, naive_timestamp_timezone="Asia/Kolkata")
            start = datetime(2024, 1, 15, 0, 0, tzinfo=UTC)
            end = datetime(2024, 1, 15, 18, 0, tzinfo=UTC)

            utc_bar = as_utc.get_historical_bars("ZZCSV", "5m", start, end)[0]
            ist_bar = as_ist.get_historical_bars("ZZCSV", "5m", start, end)[0]

        self.assertEqual(utc_bar.timestamp, datetime(2024, 1, 15, 14, 45, tzinfo=IST))
        self.assertEqual(ist_bar.timestamp, datetime(2024, 1, 15, 9, 15, tzinfo=IST))
        self.assertEqual(ist_bar.timestamp.astimezone(UTC), datetime(2024, 1, 15, 3, 45, tzinfo=UTC))

    def test_malformed_rows_fail_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "broken.csv"
            path.write_text(
                "symbol,timestamp,open,high,low,close,volume\n"
                "ZZCSV,2024-01-15 09:15:00,100,101,99,100.5,100\n"
                "ZZCSV,not-a-time,100,101,99,100,10\n"
                "ZZCSV,2024-01-15 09:25:00,,101,99,100,10\n",
                encoding="utf-8",
            )
            provider = CsvMarketDataProvider(path, naive_timestamp_timezone=IST)
            start, end = session_bounds(MONDAY)
            with self.assertRaises(CsvLoadError) as raised:
                provider.get_historical_bars("ZZCSV", "5m", start, end)

        message = str(raised.exception)
        self.assertIn("row 3", message)
        self.assertIn("row 4", message)
        self.assertIn("not-a-time", message)
        self.assertIn("open is missing", message)
        self.assertGreaterEqual(len(raised.exception.errors), 2)

    def test_duplicate_csv_rows_are_not_dropped(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dupes.csv"
            path.write_text(
                "timestamp,open,high,low,close,volume\n"
                "2024-01-15 09:15:00,100,101,99,100.5,10\n"
                "2024-01-15 09:15:00,100,101,99,100.5,10\n",
                encoding="utf-8",
            )
            provider = CsvMarketDataProvider(path, naive_timestamp_timezone=IST)
            start, end = session_bounds(MONDAY)
            with self.assertRaises(CsvLoadError) as raised:
                provider.get_historical_bars("ZZCSV", "5m", start, end)

        self.assertIn("duplicate candle", str(raised.exception))

    def test_directory_lookup_and_explicit_incomplete_flag(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ZZCSV.csv"
            path.write_text(
                "symbol,timestamp,open,high,low,close,volume,is_complete\n"
                "ZZCSV,2024-01-15 09:15:00,100,101,99,100.5,10,false\n",
                encoding="utf-8",
            )
            provider = CsvMarketDataProvider(folder, naive_timestamp_timezone=IST)
            start, end = session_bounds(MONDAY)
            bars = provider.get_historical_bars("ZZCSV", "5m", start, end)

        self.assertEqual(len(bars), 1)
        self.assertFalse(bars[0].is_complete)
        self.assertEqual(confirmed_bars(bars), ())

    def test_end_timestamp_is_exclusive(self):
        provider = CsvMarketDataProvider(
            FIXTURES / "historical_5m_ist.csv",
            naive_timestamp_timezone=IST,
        )
        start = datetime(2024, 1, 15, 9, 15, tzinfo=IST)
        end = datetime(2024, 1, 15, 9, 25, tzinfo=IST)

        bars = provider.get_historical_bars("ZZCSV", "5m", start, end)

        self.assertEqual([bar.timestamp.minute for bar in bars], [15, 20])


class SyntheticProviderTests(unittest.TestCase):
    def setUp(self):
        self.provider = SyntheticMarketDataProvider()
        self.start, self.end = session_bounds(MONDAY)

    def _bars(self, symbol):
        return self.provider.get_historical_bars(symbol, "5m", self.start, self.end)

    def test_output_is_labelled_synthetic_and_repeatable(self):
        self.assertIsInstance(self.provider, MarketDataProvider)
        self.assertTrue(self.provider.is_synthetic)
        first = self._bars("SYNTH_NORMAL")
        second = self._bars("SYNTH_NORMAL")

        self.assertEqual(first, second)
        self.assertEqual(len(first), 75)
        self.assertTrue(all(bar.source == SYNTHETIC_SOURCE for bar in first))
        self.assertTrue(all(bar.symbol.startswith("SYNTH_") for bar in first))
        self.assertTrue(all(bar.is_complete for bar in first))
        self.assertNotEqual(self.provider.name, HISTORICAL_CSV_SOURCE)

    def test_real_symbol_is_rejected(self):
        with self.assertRaises(MarketDataError) as raised:
            self._bars("RELIANCE")

        self.assertIn("actual market data", str(raised.exception))

    def test_normal_movement_has_no_session_gaps(self):
        bars = self._bars("SYNTH_NORMAL")
        report = validate_bars(bars, start=self.start, end=self.end)

        self.assertTrue(report.is_valid)
        self.assertEqual(report.missing_intervals, ())
        self.assertGreater(bars[-1].close, bars[0].close)
        self.assertTrue(all(bar.volume > 0 for bar in bars))

    def test_upward_and_downward_impulses(self):
        upward = self._bars("SYNTH_IMPULSE_UP")
        downward = self._bars("SYNTH_IMPULSE_DOWN")

        self.assertGreater(
            upward[20].close - upward[10].close,
            upward[9].close - upward[0].close,
        )
        self.assertEqual(downward[9].close, Decimal("199.80"))
        self.assertLess(downward[30].close, downward[10].close)
        self.assertTrue(validate_bars(upward).is_valid)
        self.assertTrue(validate_bars(downward).is_valid)

    def test_controlled_pullback_holds_above_the_impulse_origin(self):
        bars = self._bars("SYNTH_PULLBACK")
        pullback_low = min(bar.low for bar in bars[6:9])

        self.assertLess(bars[8].close, bars[5].close)
        self.assertGreater(pullback_low, bars[0].low)
        self.assertGreater(bars[9].close, bars[8].close)
        self.assertTrue(validate_bars(bars).is_valid)

    def test_missing_candles_stay_missing(self):
        bars = self._bars("SYNTH_MISSING")
        report = validate_bars(bars, start=self.start, end=self.end)

        self.assertEqual(len(bars), 73)
        self.assertEqual(
            report.missing_intervals,
            (
                datetime(2024, 1, 15, 9, 35, tzinfo=IST),
                datetime(2024, 1, 15, 9, 40, tzinfo=IST),
            ),
        )
        self.assertTrue(all(bar.source == SYNTHETIC_SOURCE for bar in bars))

    def test_zero_volume_candles_are_explicit(self):
        bars = self._bars("SYNTH_ZERO_VOLUME")

        self.assertTrue(all(bar.volume == 0 for bar in bars))
        self.assertTrue(validate_bars(bars).is_valid)
        self.assertTrue(all(bar.source == SYNTHETIC_SOURCE for bar in bars))

    def test_saturday_produces_no_candles(self):
        start = datetime.combine(SATURDAY, time(9, 15), tzinfo=IST)
        end = datetime.combine(SATURDAY, time(15, 30), tzinfo=IST)

        bars = self.provider.get_historical_bars("SYNTH_NORMAL", "5m", start, end)

        self.assertEqual(bars, ())


if __name__ == "__main__":
    unittest.main()
