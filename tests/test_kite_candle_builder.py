"""Deterministic unit tests for Stage L2 live 1m and 5m candle construction."""

import ast
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
import unittest

from src.integrations.kite import (
    KiteTickError,
    LiveCandleBuilder,
    LiveTick,
    TIMEFRAME_1M,
    TIMEFRAME_5M,
    VOLUME_AVAILABLE,
    VOLUME_UNAVAILABLE,
    candle_open_for,
)
from src.market_data.session import IST


def make_tick(
    price,
    ts,
    *,
    symbol="NIFTY",
    token=256265,
    volume=None,
    tradable=False,
):
    return LiveTick(
        symbol=symbol,
        instrument_token=token,
        mode="full",
        tradable=tradable,
        last_price=Decimal(str(price)),
        volume_traded=volume,
        exchange_timestamp=ts,
        received_at=ts,
    )


class CandleBoundaryTests(unittest.TestCase):
    def test_exact_1m_and_5m_boundaries_in_ist(self):
        ts = datetime(2026, 12, 4, 9, 19, 59, 999000, tzinfo=IST)
        self.assertEqual(
            candle_open_for(ts, TIMEFRAME_1M),
            datetime(2026, 12, 4, 9, 19, 0, tzinfo=IST),
        )
        self.assertEqual(
            candle_open_for(ts, TIMEFRAME_5M),
            datetime(2026, 12, 4, 9, 15, 0, tzinfo=IST),
        )
        ts2 = datetime(2026, 12, 4, 9, 20, 0, tzinfo=IST)
        self.assertEqual(
            candle_open_for(ts2, TIMEFRAME_5M),
            datetime(2026, 12, 4, 9, 20, 0, tzinfo=IST),
        )


class NiftyLiveCandleBuilderTests(unittest.TestCase):
    def test_simultaneous_1m_and_5m_ohlc_and_unavailable_volume(self):
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        t0 = datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST)
        ticks = [
            make_tick("25700.00", t0),
            make_tick("25720.50", t0 + timedelta(seconds=20)),
            make_tick("25690.25", t0 + timedelta(seconds=40)),
            # Crosses into 09:16 (completes 09:15 1m; 09:15 5m stays forming)
            make_tick("25710.00", datetime(2026, 12, 4, 9, 16, 5, tzinfo=IST)),
            make_tick("25730.00", datetime(2026, 12, 4, 9, 16, 30, tzinfo=IST)),
            # Crosses into 09:20 (completes 09:16 1m AND 09:15 5m)
            make_tick("25725.00", datetime(2026, 12, 4, 9, 20, 1, tzinfo=IST)),
        ]

        emitted = []
        for tick in ticks:
            emitted.extend(builder.process_tick(tick))

        bars_1m = builder.completed_candles(TIMEFRAME_1M, "NIFTY")
        bars_5m = builder.completed_candles(TIMEFRAME_5M, "NIFTY")
        self.assertEqual(len(bars_1m), 2)
        self.assertEqual(len(bars_5m), 1)
        self.assertEqual(len(emitted), 3)

        b1 = bars_1m[0]
        self.assertEqual(b1.timestamp, datetime(2026, 12, 4, 9, 15, 0, tzinfo=IST))
        self.assertEqual(b1.open, Decimal("25700.00"))
        self.assertEqual(b1.high, Decimal("25720.50"))
        self.assertEqual(b1.low, Decimal("25690.25"))
        self.assertEqual(b1.close, Decimal("25690.25"))
        self.assertEqual(b1.tick_count, 3)
        self.assertIsNone(b1.volume)
        self.assertEqual(b1.volume_status, VOLUME_UNAVAILABLE)
        self.assertTrue(b1.is_complete)

        # Must NOT silently coerce unavailable volume (None) to 0
        with self.assertRaises(KiteTickError):
            b1.to_market_bar()

        b5 = bars_5m[0]
        self.assertEqual(b5.timestamp, datetime(2026, 12, 4, 9, 15, 0, tzinfo=IST))
        self.assertEqual(b5.open, Decimal("25700.00"))
        self.assertEqual(b5.high, Decimal("25730.00"))
        self.assertEqual(b5.low, Decimal("25690.25"))
        self.assertEqual(b5.close, Decimal("25730.00"))
        self.assertEqual(b5.tick_count, 5)
        self.assertIsNone(b5.volume)

        forming_1m = builder.forming_candles("NIFTY", TIMEFRAME_1M)
        forming_5m = builder.forming_candles("NIFTY", TIMEFRAME_5M)
        self.assertEqual(len(forming_1m), 1)
        self.assertEqual(len(forming_5m), 1)
        self.assertFalse(forming_1m[0].is_complete)
        self.assertFalse(forming_5m[0].is_complete)

    def test_volume_accumulation_without_double_counting_and_mid_session_startup(self):
        builder = LiveCandleBuilder(allowed_symbols=("TESTEQ",))
        # Mid-session startup at 10:15:10 with cumulative day volume already at 50000
        t0 = datetime(2026, 12, 4, 10, 15, 10, tzinfo=IST)
        builder.process_tick(
            make_tick("100.0", t0, symbol="TESTEQ", token=1, volume=50000, tradable=True)
        )
        builder.process_tick(
            make_tick(
                "101.0",
                t0 + timedelta(seconds=20),
                symbol="TESTEQ",
                token=1,
                volume=50250,
                tradable=True,
            )
        )
        # Next 1m bucket 10:16:05
        builder.process_tick(
            make_tick(
                "102.0",
                datetime(2026, 12, 4, 10, 16, 5, tzinfo=IST),
                symbol="TESTEQ",
                token=1,
                volume=50400,
                tradable=True,
            )
        )
        # Flush at 10:20:02 (after default 2s grace) completes 10:16 1m and 10:15 5m
        builder.flush(datetime(2026, 12, 4, 10, 20, 2, tzinfo=IST))

        bars_1m = builder.completed_candles(TIMEFRAME_1M, "TESTEQ")
        bars_5m = builder.completed_candles(TIMEFRAME_5M, "TESTEQ")
        # First 1m bar got delta 0 on baseline + 250 = 250 (NOT 50250), marked is_partial=True
        self.assertEqual(bars_1m[0].volume, 250)
        self.assertEqual(bars_1m[0].volume_status, VOLUME_AVAILABLE)
        self.assertTrue(bars_1m[0].is_partial)
        self.assertEqual(bars_1m[1].volume, 150)
        self.assertFalse(bars_1m[1].is_partial)
        self.assertEqual(bars_5m[0].volume, 400)
        self.assertEqual(bars_5m[0].to_market_bar().volume, 400)

    def test_genuine_zero_volume_preserved_distinct_from_none(self):
        builder = LiveCandleBuilder(allowed_symbols=("TESTEQ",))
        t0 = datetime(2026, 12, 4, 9, 15, 1, tzinfo=IST)
        builder.process_tick(
            make_tick("100.0", t0, symbol="TESTEQ", token=1, volume=0, tradable=True)
        )
        builder.flush(datetime(2026, 12, 4, 9, 20, 0, tzinfo=IST))
        c1 = builder.completed_candles(TIMEFRAME_1M, "TESTEQ")[0]
        self.assertEqual(c1.volume, 0)
        self.assertEqual(c1.volume_status, VOLUME_AVAILABLE)
        self.assertEqual(c1.to_market_bar().volume, 0)

    def test_missing_intervals_are_not_fabricated(self):
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        builder.process_tick(make_tick("25700", datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST)))
        # Skip 09:16 and 09:17 completely
        builder.process_tick(make_tick("25710", datetime(2026, 12, 4, 9, 18, 5, tzinfo=IST)))
        builder.flush(datetime(2026, 12, 4, 9, 20, 0, tzinfo=IST))

        bars_1m = builder.completed_candles(TIMEFRAME_1M, "NIFTY")
        self.assertEqual(
            [b.timestamp for b in bars_1m],
            [
                datetime(2026, 12, 4, 9, 15, 0, tzinfo=IST),
                datetime(2026, 12, 4, 9, 18, 0, tzinfo=IST),
            ],
        )

    def test_duplicate_out_of_order_and_out_of_session_ticks_ignored(self):
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        t0 = datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST)
        # Pre-market and post-market ignored
        builder.process_tick(make_tick("25600", datetime(2026, 12, 4, 9, 14, 59, tzinfo=IST)))
        builder.process_tick(make_tick("25800", datetime(2026, 12, 4, 15, 30, 0, tzinfo=IST)))

        builder.process_tick(make_tick("25700", t0))
        # Duplicate and out-of-order ticks must NOT increment late-tick counters
        builder.process_tick(make_tick("25700", t0))
        builder.process_tick(make_tick("25999", t0 - timedelta(seconds=5)))

        forming = builder.forming_candles("NIFTY", TIMEFRAME_1M)
        self.assertEqual(len(forming), 1)
        self.assertEqual(forming[0].tick_count, 1)
        self.assertEqual(forming[0].high, Decimal("25700"))
        self.assertEqual(builder.late_ticks, 0)
        self.assertEqual(builder.late_ticks_by_timeframe[TIMEFRAME_1M], 0)
        self.assertEqual(builder.late_ticks_by_timeframe[TIMEFRAME_5M], 0)

    def test_completion_grace_respected_on_flush(self):
        builder = LiveCandleBuilder(
            allowed_symbols=("NIFTY",),
            completion_grace=timedelta(seconds=2),
        )
        t0 = datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST)
        builder.process_tick(make_tick("25700", t0))
        # At 09:16:01 (before 2s grace), 09:15 1m must still be forming
        self.assertEqual(builder.flush(datetime(2026, 12, 4, 9, 16, 1, tzinfo=IST)), ())
        self.assertEqual(len(builder.forming_candles("NIFTY", TIMEFRAME_1M)), 1)
        # At 09:16:02 (grace elapsed), 09:15 1m completes
        flushed = builder.flush(datetime(2026, 12, 4, 9, 16, 2, tzinfo=IST))
        self.assertEqual(len(flushed), 1)
        self.assertEqual(flushed[0].timeframe, TIMEFRAME_1M)

    def test_late_tick_before_grace_expires_updates_forming_candle(self):
        # Default 2s completion grace
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        builder.process_tick(make_tick("25700", datetime(2026, 12, 4, 11, 26, 50, tzinfo=IST)))
        # Wall clock reaches 11:27:01 (within 2s grace) -> still forming
        self.assertEqual(builder.flush(datetime(2026, 12, 4, 11, 27, 1, tzinfo=IST)), ())
        # Late 11:26:59 tick arrives before grace expires -> updates 11:26:00 1m OHLC
        builder.process_tick(make_tick("25740", datetime(2026, 12, 4, 11, 26, 59, tzinfo=IST)))
        # Now flush at 11:27:02 -> completes with 25740 as high/close, count=1
        flushed = builder.flush(datetime(2026, 12, 4, 11, 27, 2, tzinfo=IST))
        self.assertEqual(len(flushed), 1)
        self.assertEqual(flushed[0].high, Decimal("25740"))
        self.assertEqual(flushed[0].close, Decimal("25740"))
        self.assertEqual(flushed[0].tick_count, 2)

    def test_late_tick_after_finalization_never_recreates_bucket_and_counts_late_tick(self):
        late_events = []
        builder = LiveCandleBuilder(
            allowed_symbols=("NIFTY",),
            on_late_tick=lambda tick, late_buckets: late_events.append((late_buckets, tick.last_price)),
        )
        builder.process_tick(make_tick("25700", datetime(2026, 12, 4, 11, 26, 55, tzinfo=IST)))
        # Flush 11:26 1m at 11:27:02 (11:25 5m stays forming)
        flushed = builder.flush(datetime(2026, 12, 4, 11, 27, 2, tzinfo=IST))
        self.assertEqual(len(flushed), 1)
        self.assertEqual(len(builder.completed_candles(TIMEFRAME_1M, "NIFTY")), 1)

        # Late ticks for 11:26:58 and 11:26:59 arrive after 11:26 1m was finalized
        builder.process_tick(make_tick("25999", datetime(2026, 12, 4, 11, 26, 58, tzinfo=IST)))
        builder.process_tick(make_tick("25950", datetime(2026, 12, 4, 11, 26, 59, tzinfo=IST)))
        # Subsequent flush must NOT recreate or recount 11:26 1m
        self.assertEqual(builder.flush(datetime(2026, 12, 4, 11, 27, 5, tzinfo=IST)), ())

        bars_1m = builder.completed_candles(TIMEFRAME_1M, "NIFTY")
        self.assertEqual(len(bars_1m), 1)
        self.assertEqual(bars_1m[0].high, Decimal("25700"))
        self.assertEqual(builder.late_ticks, 2)
        self.assertEqual(builder.late_ticks_by_timeframe[TIMEFRAME_1M], 2)
        self.assertEqual(builder.late_ticks_by_timeframe[TIMEFRAME_5M], 0)
        self.assertEqual(len(late_events), 2)
        # 5m candle (11:25) remained forming and absorbed the 25999/25950 ticks
        forming_5m = builder.forming_candles("NIFTY", TIMEFRAME_5M)
        self.assertEqual(len(forming_5m), 1)
        self.assertEqual(forming_5m[0].high, Decimal("25999"))

    def test_tick_late_for_both_timeframes_counts_once_globally_and_per_timeframe(self):
        callbacks = []
        builder = LiveCandleBuilder(
            allowed_symbols=("NIFTY",),
            on_late_tick=lambda tick, late_buckets: callbacks.append((tick, late_buckets)),
        )
        builder.process_tick(make_tick("25700", datetime(2026, 12, 4, 11, 29, 50, tzinfo=IST)))
        # Flush at 11:30:02 finalizes BOTH 11:29 1m AND 11:25 5m
        flushed = builder.flush(datetime(2026, 12, 4, 11, 30, 2, tzinfo=IST))
        self.assertEqual(len(flushed), 2)

        # Single late tick at 11:29:59 is late for BOTH 1m and 5m
        builder.process_tick(make_tick("25750", datetime(2026, 12, 4, 11, 29, 59, tzinfo=IST)))
        self.assertEqual(builder.late_ticks, 1)
        self.assertEqual(builder.late_ticks_by_timeframe[TIMEFRAME_1M], 1)
        self.assertEqual(builder.late_ticks_by_timeframe[TIMEFRAME_5M], 1)
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(len(callbacks[0][1]), 2)

    def test_non_nifty_symbol_rejected_by_default_scope(self):
        builder = LiveCandleBuilder()
        with self.assertRaises(KiteTickError):
            builder.process_tick(
                make_tick(
                    "1340",
                    datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST),
                    symbol="RELIANCE",
                    token=738561,
                )
            )

    def test_no_websocket_db_or_order_calls_in_candle_builder(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "src"
            / "integrations"
            / "kite"
            / "candle_builder.py"
        )
        forbidden = {
            "KiteTicker",
            "place_order",
            "modify_order",
            "cancel_order",
            "psycopg",
        }
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, forbidden)
            elif isinstance(node, ast.Name):
                self.assertNotIn(node.id, forbidden)
