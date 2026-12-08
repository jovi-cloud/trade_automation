"""Unit tests for Stage L4.1 volume_status, MarketBar compatibility, and consumers."""

from datetime import datetime, timezone
from decimal import Decimal
import unittest

from src.agents.momentum.config import ScannerConfig
from src.agents.momentum.prepare import _turnover, interval_volume
from src.agents.momentum.scanner import MomentumScanner
from src.agents.momentum.universe import InstrumentRef
from src.integrations.kite import (
    KiteTickError,
    LiveCandle,
    TIMEFRAME_5M,
    VOLUME_UNAVAILABLE,
)
from src.market_data import (
    IST,
    MarketBar,
    MarketDataError,
    VOLUME_AVAILABLE,
    validate_bars,
)


class MarketBarVolumeStatusTests(unittest.TestCase):
    def test_positional_constructor_backward_compatible_and_defaults_available(self):
        ts = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        bar = MarketBar(
            "RELIANCE",
            "NSE",
            "5m",
            ts,
            Decimal("100"),
            Decimal("101"),
            Decimal("99"),
            Decimal("100.5"),
            1000,
            "historical_csv",
            True,
        )
        self.assertEqual(bar.volume_status, VOLUME_AVAILABLE)

    def test_unavailable_volume_requires_zero_and_valid_status(self):
        ts = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
        ok = MarketBar(
            symbol="NIFTY",
            exchange="NSE",
            timeframe="5m",
            timestamp=ts,
            open=Decimal("25000"),
            high=Decimal("25050"),
            low=Decimal("24990"),
            close=Decimal("25020"),
            volume=0,
            source="kite_websocket",
            is_complete=True,
            volume_status=VOLUME_UNAVAILABLE,
        )
        self.assertEqual(ok.volume, 0)
        self.assertEqual(ok.volume_status, VOLUME_UNAVAILABLE)
        self.assertTrue(validate_bars([ok]).is_valid)

        with self.assertRaises(MarketDataError):
            MarketBar(
                symbol="NIFTY",
                exchange="NSE",
                timeframe="5m",
                timestamp=ts,
                open=Decimal("25000"),
                high=Decimal("25050"),
                low=Decimal("24990"),
                close=Decimal("25020"),
                volume=100,
                source="kite_websocket",
                is_complete=True,
                volume_status=VOLUME_UNAVAILABLE,
            )

        with self.assertRaises(MarketDataError):
            MarketBar(
                symbol="NIFTY",
                exchange="NSE",
                timeframe="5m",
                timestamp=ts,
                open=Decimal("25000"),
                high=Decimal("25050"),
                low=Decimal("24990"),
                close=Decimal("25020"),
                volume=0,
                source="kite_websocket",
                is_complete=True,
                volume_status="INVALID",
            )


class VolumeConsumerIntegrityTests(unittest.TestCase):
    def test_interval_volume_and_turnover_return_none_when_any_bar_unavailable(self):
        day = datetime(2026, 12, 4, 9, 15, tzinfo=IST).date()
        b1 = MarketBar(
            symbol="NIFTY",
            exchange="NSE",
            timeframe="5m",
            timestamp=datetime(2026, 12, 4, 9, 15, tzinfo=IST),
            open=Decimal("25000"),
            high=Decimal("25010"),
            low=Decimal("24990"),
            close=Decimal("25005"),
            volume=100,
            source="kite_historical",
            is_complete=True,
            volume_status=VOLUME_AVAILABLE,
        )
        b2 = MarketBar(
            symbol="NIFTY",
            exchange="NSE",
            timeframe="5m",
            timestamp=datetime(2026, 12, 4, 9, 20, tzinfo=IST),
            open=Decimal("25005"),
            high=Decimal("25020"),
            low=Decimal("25000"),
            close=Decimal("25015"),
            volume=0,
            source="kite_websocket",
            is_complete=True,
            volume_status=VOLUME_UNAVAILABLE,
        )
        by_instant = {
            b1.timestamp.astimezone(timezone.utc): b1,
            b2.timestamp.astimezone(timezone.utc): b2,
        }
        last_open = datetime(2026, 12, 4, 9, 20, tzinfo=IST)

        self.assertIsNone(interval_volume(by_instant, day, last_open))
        turnover, partial, present = _turnover(by_instant, day, last_open)
        self.assertIsNone(turnover)
        self.assertFalse(partial)
        self.assertEqual(len(present), 2)

    def test_scanner_handles_none_turnover_when_min_turnover_configured(self):
        prev = MarketBar(
            "TESTEQ", "NSE", "5m",
            datetime(2026, 12, 3, 15, 25, tzinfo=IST),
            Decimal("100"), Decimal("101"), Decimal("99"), Decimal("100"),
            100, "kite_historical", True, VOLUME_AVAILABLE,
        )
        cur = MarketBar(
            "TESTEQ", "NSE", "5m",
            datetime(2026, 12, 4, 9, 15, tzinfo=IST),
            Decimal("101"), Decimal("103"), Decimal("100"), Decimal("102"),
            0, "kite_websocket", True, VOLUME_UNAVAILABLE,
        )
        scanner = MomentumScanner(ScannerConfig(min_turnover=Decimal("1000")))
        result = scanner.scan(
            (InstrumentRef("TESTEQ", is_fno=True, is_active=True),),
            (prev, cur),
            datetime(2026, 12, 4, 10, 0, tzinfo=IST),
        )
        self.assertEqual(len(result.filtered_by_liquidity), 1)
        self.assertIsNone(result.filtered_by_liquidity[0].approximate_turnover)

    def test_live_candle_to_market_bar_opt_in_only(self):
        candle = LiveCandle(
            symbol="NIFTY",
            exchange="NSE",
            timeframe=TIMEFRAME_5M,
            timestamp=datetime(2026, 12, 4, 9, 15, tzinfo=IST),
            open=Decimal("25000"),
            high=Decimal("25010"),
            low=Decimal("24990"),
            close=Decimal("25005"),
            volume=None,
            volume_status=VOLUME_UNAVAILABLE,
            source="kite_websocket",
            is_complete=True,
        )
        with self.assertRaises(KiteTickError):
            candle.to_market_bar()

        bar = candle.to_market_bar(allow_unavailable_volume=True)
        self.assertEqual(bar.volume, 0)
        self.assertEqual(bar.volume_status, VOLUME_UNAVAILABLE)
