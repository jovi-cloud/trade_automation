"""Deterministic unit tests for Stage L1 tick normalisation and quality monitoring."""

import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import unittest

from src.integrations.kite import (
    ISSUE_DISCONNECTED,
    ISSUE_DUPLICATE_TICK,
    ISSUE_INCOMPLETE_SESSION,
    ISSUE_INVALID_TICK,
    ISSUE_MISSING_EXCHANGE_TS,
    ISSUE_OUT_OF_ORDER,
    ISSUE_STALE_FEED,
    ISSUE_VOLUME_REGRESSION,
    KiteTickError,
    LiveFeedHealthMonitor,
    LiveMarketState,
    normalize_ticker_packet,
)
from src.market_data.session import IST, SessionCoverage


def nifty_full_packet(
    *,
    price=25698.9,
    exchange_ts=datetime(2026, 12, 4, 9, 15, 1, tzinfo=IST),
):
    return {
        "tradable": False,
        "mode": "full",
        "instrument_token": 256265,
        "last_price": price,
        "ohlc": {
            "open": 25677.65,
            "high": 25802.65,
            "low": 25457.15,
            "close": 25648.5,
        },
        "exchange_timestamp": exchange_ts,
    }


class TickNormalisationTests(unittest.TestCase):
    def test_nifty_index_packet_preserves_unavailable_volume_as_none(self):
        recv = datetime(2026, 12, 4, 9, 15, 1, 500000, tzinfo=IST)
        # Naive datetime from KiteTicker._parse_binary is normalised to IST
        naive_exch = datetime(2026, 12, 4, 9, 15, 1)
        tick = normalize_ticker_packet(
            nifty_full_packet(exchange_ts=naive_exch),
            "NIFTY",
            received_at=recv,
        )
        self.assertEqual(tick.symbol, "NIFTY")
        self.assertEqual(tick.instrument_token, 256265)
        self.assertFalse(tick.tradable)
        self.assertEqual(tick.last_price, Decimal("25698.9"))
        self.assertIsNone(tick.volume_traded)
        self.assertEqual(tick.exchange_timestamp, datetime(2026, 12, 4, 9, 15, 1, tzinfo=IST))
        self.assertEqual(tick.received_at, recv)
        self.assertEqual(tick.ohlc["close"], Decimal("25648.5"))

    def test_genuine_zero_volume_stays_zero_distinct_from_none(self):
        recv = datetime(2026, 12, 4, 9, 15, 1, tzinfo=IST)
        raw = {
            "tradable": True,
            "mode": "full",
            "instrument_token": 738561,
            "last_price": 1341.6,
            "volume_traded": 0,
            "exchange_timestamp": datetime(2026, 12, 4, 9, 15, 1, tzinfo=IST),
        }
        tick = normalize_ticker_packet(raw, "RELIANCE", received_at=recv)
        self.assertEqual(tick.volume_traded, 0)
        self.assertIsNotNone(tick.volume_traded)

    def test_invalid_prices_and_volumes_are_rejected(self):
        recv = datetime(2026, 12, 4, 9, 15, 1, tzinfo=IST)
        for bad_price in (0, -10.5, None, True, "NaN"):
            with self.assertRaises(KiteTickError):
                normalize_ticker_packet(
                    nifty_full_packet(price=bad_price),
                    "NIFTY",
                    received_at=recv,
                )
        for bad_vol in (-1, 12.5, True):
            raw = nifty_full_packet()
            raw["volume_traded"] = bad_vol
            with self.assertRaises(KiteTickError):
                normalize_ticker_packet(raw, "RELIANCE", received_at=recv)

    def test_live_market_state_tracks_latest_tick(self):
        state = LiveMarketState()
        self.assertIsNone(state.get("NIFTY"))
        t1 = normalize_ticker_packet(
            nifty_full_packet(price=25700.0),
            "NIFTY",
            received_at=datetime(2026, 12, 4, 9, 15, 1, tzinfo=IST),
        )
        t2 = normalize_ticker_packet(
            nifty_full_packet(price=25705.5),
            "NIFTY",
            received_at=datetime(2026, 12, 4, 9, 15, 2, tzinfo=IST),
        )
        state.update(t1)
        state.update(t2)
        self.assertEqual(state.get("nifty").last_price, Decimal("25705.5"))
        self.assertEqual(list(state.snapshot().keys()), ["NIFTY"])


class LiveFeedHealthMonitorTests(unittest.TestCase):
    def test_detects_duplicates_out_of_order_and_missing_timestamps(self):
        monitor = LiveFeedHealthMonitor(require_exchange_timestamp=True)
        monitor.record_connect()
        t0 = datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST)

        # Valid first tick
        accepted = monitor.process_raw_tick(
            nifty_full_packet(price=25700.0, exchange_ts=t0),
            "NIFTY",
            received_at=t0,
        )
        self.assertIsNotNone(accepted)

        # Duplicate tick
        dup = monitor.process_raw_tick(
            nifty_full_packet(price=25700.0, exchange_ts=t0),
            "NIFTY",
            received_at=t0 + timedelta(seconds=1),
        )
        self.assertIsNone(dup)

        # Out-of-order tick
        ooo = monitor.process_raw_tick(
            nifty_full_packet(price=25699.0, exchange_ts=t0 - timedelta(seconds=2)),
            "NIFTY",
            received_at=t0 + timedelta(seconds=2),
        )
        self.assertIsNone(ooo)

        # Missing exchange_timestamp
        no_ts = monitor.process_raw_tick(
            nifty_full_packet(price=25701.0, exchange_ts=None),
            "NIFTY",
            received_at=t0 + timedelta(seconds=3),
        )
        self.assertIsNone(no_ts)

        # Invalid tick
        bad = monitor.process_raw_tick(
            nifty_full_packet(price=-5.0, exchange_ts=t0 + timedelta(seconds=4)),
            "NIFTY",
            received_at=t0 + timedelta(seconds=4),
        )
        self.assertIsNone(bad)

        snap = monitor.snapshot()
        self.assertEqual(snap.accepted_ticks, 1)
        self.assertEqual(snap.rejected_ticks, 4)
        self.assertEqual(snap.issue_counts[ISSUE_DUPLICATE_TICK], 1)
        self.assertEqual(snap.issue_counts[ISSUE_OUT_OF_ORDER], 1)
        self.assertEqual(snap.issue_counts[ISSUE_MISSING_EXCHANGE_TS], 1)
        self.assertEqual(snap.issue_counts[ISSUE_INVALID_TICK], 1)

    def test_volume_regression_rejected(self):
        monitor = LiveFeedHealthMonitor()
        t0 = datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST)
        r1 = {
            "tradable": True,
            "mode": "full",
            "instrument_token": 738561,
            "last_price": 1340.0,
            "volume_traded": 5000,
            "exchange_timestamp": t0,
        }
        r2 = dict(r1, volume_traded=4900, exchange_timestamp=t0 + timedelta(seconds=1))
        self.assertIsNotNone(monitor.process_raw_tick(r1, "RELIANCE", received_at=t0))
        self.assertIsNone(monitor.process_raw_tick(r2, "RELIANCE", received_at=t0 + timedelta(seconds=1)))
        self.assertEqual(monitor.snapshot().issue_counts[ISSUE_VOLUME_REGRESSION], 1)

    def test_staleness_checked_during_market_hours_only(self):
        monitor = LiveFeedHealthMonitor(stale_after=timedelta(seconds=10))
        t0 = datetime(2026, 12, 4, 9, 15, 0, tzinfo=IST)
        monitor.process_raw_tick(nifty_full_packet(exchange_ts=t0), "NIFTY", received_at=t0)

        # Within 10s -> not stale
        self.assertFalse(monitor.check_staleness("NIFTY", now=t0 + timedelta(seconds=8)))
        # Past 10s during market hours -> stale
        self.assertTrue(monitor.check_staleness("NIFTY", now=t0 + timedelta(seconds=12)))
        # Weekend -> not stale
        weekend = datetime(2026, 12, 5, 11, 0, tzinfo=IST)
        self.assertFalse(monitor.check_staleness("NIFTY", now=weekend))

    def test_disconnect_redacts_secrets_and_marks_incomplete_session(self):
        monitor = LiveFeedHealthMonitor()
        monitor.record_connect()
        secret = "my_secret_token_abc"
        at = datetime(2026, 12, 4, 11, 0, tzinfo=IST)
        monitor.record_disconnect(f"ws closed access_token={secret}", at=at, secrets=(secret,))

        coverage = SessionCoverage(
            missing_intervals=(),
            empty_sessions=(),
            unconfirmed_intervals=(),
        )
        self.assertFalse(monitor.check_session_completeness("NIFTY", coverage, at=at))

        snap = monitor.snapshot()
        self.assertFalse(snap.connected)
        self.assertFalse(snap.is_healthy)
        self.assertTrue(snap.interrupted_during_session)
        self.assertEqual(snap.disconnect_count, 1)
        self.assertNotIn(secret, snap.last_error)
        self.assertEqual(snap.issue_counts[ISSUE_DISCONNECTED], 1)
        self.assertEqual(snap.issue_counts[ISSUE_INCOMPLETE_SESSION], 1)

    def test_no_websocket_candle_or_order_calls_in_l1_modules(self):
        kite_dir = Path(__file__).resolve().parents[1] / "src" / "integrations" / "kite"
        forbidden = {
            "KiteTicker",
            "place_order",
            "modify_order",
            "cancel_order",
            "exit_order",
        }
        for fname in ("ticks.py", "live_quality.py"):
            path = kite_dir / fname
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, forbidden)
                elif isinstance(node, ast.Name):
                    self.assertNotIn(node.id, forbidden)

    def test_late_and_duplicate_tick_accounting_are_mutually_exclusive(self):
        monitor = LiveFeedHealthMonitor()
        t0 = datetime(2026, 12, 18, 15, 1, 58, tzinfo=IST)
        pkt1 = {
            "instrument_token": 256265,
            "last_price": 25760.5,
            "exchange_timestamp": t0,
        }
        # 1. Valid tick
        self.assertIsNotNone(monitor.process_raw_tick(pkt1, "NIFTY", received_at=t0))
        # 2. Exact duplicate tick
        self.assertIsNone(monitor.process_raw_tick(pkt1, "NIFTY", received_at=t0 + timedelta(seconds=1)))
        # 3. Valid packet that later hits a finalised candle bucket
        t1 = datetime(2026, 12, 18, 15, 1, 59, tzinfo=IST)
        pkt2 = {
            "instrument_token": 256265,
            "last_price": 25761.0,
            "exchange_timestamp": t1,
        }
        self.assertIsNotNone(monitor.process_raw_tick(pkt2, "NIFTY", received_at=t1 + timedelta(seconds=4)))
        monitor.record_late_tick("NIFTY", timestamp=t1 + timedelta(seconds=4), from_validated=True)

        snap = monitor.snapshot()
        self.assertEqual(snap.validated_ticks, 2)
        self.assertEqual(snap.accepted_ticks, 1)
        self.assertEqual(snap.rejected_ticks, 2)
        self.assertEqual(snap.accepted_ticks + snap.rejected_ticks, 3)
        self.assertEqual(snap.issue_counts["duplicate_tick"], 1)
        self.assertEqual(snap.issue_counts["late_tick"], 1)

        # Direct call without from_validated=True does not underflow accepted_ticks
        m2 = LiveFeedHealthMonitor()
        m2.record_late_tick("NIFTY", timestamp=t0)
        self.assertEqual(m2.snapshot().accepted_ticks, 0)
        self.assertEqual(m2.snapshot().rejected_ticks, 1)
