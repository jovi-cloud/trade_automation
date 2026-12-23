"""Deterministic M12.3 KiteTicker lifecycle integration tests (mocked transport)."""

from __future__ import annotations

import gc
import sys
import threading
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.integrations.kite.nfo_instruments import resolve_index_instrument, validate_master_rows
from src.integrations.kite.option_selection import (
    SelectionConfig,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_chain_snapshot import build_options_chain_snapshot
from src.integrations.kite.options_live_feed import (
    CONN_CONNECTED,
    CONN_EXHAUSTED,
    CONN_RECONNECTING,
    FEED_CONNECTED,
    FEED_DEGRADED,
    FEED_DISCONNECTED,
    OptionsLiveFeed,
)
from src.integrations.kite.options_ticker_lifecycle import (
    attach_options_ticker_lifecycle,
    configure_ticker_reconnect_bounds,
)

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2030, 1, 4, 10, 0, tzinfo=IST)


def _nse_rows():
    return [
        {
            "tradingsymbol": "NIFTY 50",
            "segment": "INDICES",
            "exchange": "NSE",
            "instrument_token": 256265,
        }
    ]


def _option_row(token, symbol, opt, strike, expiry="2030-01-09"):
    return {
        "instrument_token": token,
        "tradingsymbol": symbol,
        "name": "NIFTY",
        "instrument_type": opt,
        "exchange": "NFO",
        "segment": "NFO-OPT",
        "expiry": expiry,
        "strike": strike,
        "lot_size": 65,
        "tick_size": "0.05",
    }


def _nfo_rows(atm=22100):
    rows = []
    token = 100000
    for step in range(-12, 13):
        strike = atm + step * 50
        for opt in ("CE", "PE"):
            token += 1
            rows.append(_option_row(token, f"NIFTY30JAN{strike}{opt}", opt, strike))
    return rows


def _depth(bid, ask):
    return {
        "buy": [{"price": bid, "quantity": 100, "orders": 1}] * 5,
        "sell": [{"price": ask, "quantity": 100, "orders": 1}] * 5,
    }


def _option_packet(token, bid, ask, last, at):
    return {
        "instrument_token": token,
        "last_price": last,
        "exchange_timestamp": at,
        "mode": "full",
        "oi": 1200,
        "volume_traded": 5000,
        "depth": _depth(bid, ask),
    }


def _index_packet(token, last, at):
    return {
        "instrument_token": token,
        "last_price": last,
        "exchange_timestamp": at,
        "mode": "full",
        "tradable": False,
    }


def _feed(*, max_reconnect_attempts=5, max_quote_age_seconds=30):
    master = validate_master_rows(_nfo_rows())
    index = resolve_index_instrument(_nse_rows())
    expiry = resolve_expiry(master.contracts, date(2030, 1, 4))
    interval = derive_strike_interval(master.contracts, expiry)
    config = SelectionConfig(max_quote_age_seconds=max_quote_age_seconds)
    selection = select_window(
        master.contracts,
        expiry=expiry,
        anchor=Decimal("22180"),
        interval=interval,
        config=config,
    )
    return OptionsLiveFeed(
        index=index,
        contracts=master.contracts,
        selection=selection,
        config=config,
        max_reconnect_attempts=max_reconnect_attempts,
    )


class FakeTicker:
    """Minimal KiteTicker surface for lifecycle wiring."""

    MODE_FULL = "full"

    def __init__(self):
        self.subscribed = None
        self.mode = None
        self.subscribe_calls = 0
        self.stop_retry_calls = 0
        self.reconnect_max_tries = 50
        self.on_connect = None
        self.on_ticks = None
        self.on_close = None
        self.on_error = None
        self.on_reconnect = None
        self.on_noreconnect = None

    def subscribe(self, tokens):
        self.subscribe_calls += 1
        self.subscribed = list(tokens)

    def set_mode(self, mode, tokens):
        self.mode = (mode, list(tokens))

    def stop_retry(self):
        self.stop_retry_calls += 1

    def fire_connect(self):
        self.on_connect(self, {})

    def fire_close(self, code=1006, reason="abnormal"):
        self.on_close(self, code, reason)

    def fire_reconnect(self, attempt):
        self.on_reconnect(self, attempt)

    def fire_noreconnect(self):
        self.on_noreconnect(self)

    def fire_ticks(self, ticks):
        self.on_ticks(self, ticks)


def _full_window_packets(feed: OptionsLiveFeed, at=NOW, *, option_types=("CE", "PE")):
    packets = [_index_packet(256265, 22180, at)]
    for contract in feed.selection.selected:
        if contract.option_type not in option_types:
            continue
        base = 50 if contract.option_type == "CE" else 40
        packets.append(
            _option_packet(
                contract.instrument_token,
                f"{base}.00",
                f"{base}.10",
                base + 0.05,
                at,
            )
        )
    return packets


def _attach(feed: OptionsLiveFeed, ticker: FakeTicker, clock: dict | None = None):
    """Attach lifecycle with deterministic received_at (fixture clock, not wall time)."""
    state = clock if clock is not None else {"now": NOW}

    def on_ticks(batch):
        feed.ingest_packets(batch, received_at=state["now"])

    return attach_options_ticker_lifecycle(feed, ticker, on_ticks=on_ticks)


def _unload_kite_modules() -> None:
    for name in list(sys.modules):
        if name.startswith("src.integrations.kite") or name == "src.desk_ops.kite_live_source":
            del sys.modules[name]


class TickerLifecycleTests(unittest.TestCase):
    def test_disconnect_callback_invalidates_health_immediately(self):
        feed = _feed()
        ticker = FakeTicker()
        _attach(feed, ticker)
        ticker.fire_connect()
        ticker.fire_ticks(_full_window_packets(feed))
        self.assertTrue(feed.health(NOW).data_healthy)
        ticker.fire_close()
        health = feed.health(NOW)
        self.assertEqual(health.state, FEED_DISCONNECTED)
        self.assertFalse(health.data_healthy)
        self.assertFalse(health.subscriptions_restored)
        self.assertEqual(health.reason, "websocket_close")

    def test_reconnect_callback_enters_reconnecting_without_data_health(self):
        feed = _feed()
        ticker = FakeTicker()
        _attach(feed, ticker)
        ticker.fire_connect()
        ticker.fire_ticks(_full_window_packets(feed))
        ticker.fire_close()
        ticker.fire_reconnect(1)
        health = feed.health(NOW)
        self.assertEqual(health.connection_state, CONN_RECONNECTING)
        self.assertEqual(health.state, FEED_DEGRADED)
        self.assertFalse(health.data_healthy)
        snap = build_options_chain_snapshot(feed, NOW)
        self.assertEqual(snap.rows, ())

    def test_subscription_restoration_after_reconnect(self):
        feed = _feed()
        ticker = FakeTicker()
        _attach(feed, ticker)
        ticker.fire_connect()
        first_subs = list(ticker.subscribed)
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_connect()
        health = feed.health(NOW)
        self.assertEqual(health.connection_state, CONN_CONNECTED)
        self.assertTrue(health.subscriptions_restored)
        self.assertEqual(set(ticker.subscribed), set(feed.subscription_tokens()))
        self.assertEqual(set(ticker.subscribed), set(first_subs))
        self.assertGreaterEqual(ticker.subscribe_calls, 2)
        self.assertFalse(health.data_healthy)

    def test_reconnection_without_fresh_packets_not_healthy(self):
        feed = _feed()
        ticker = FakeTicker()
        clock = {"now": NOW - timedelta(seconds=60)}
        _attach(feed, ticker, clock)
        ticker.fire_connect()
        ticker.fire_ticks(_full_window_packets(feed, at=clock["now"]))
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_connect()
        later = NOW
        health = feed.health(later)
        self.assertTrue(health.subscriptions_restored)
        self.assertFalse(health.data_healthy)
        self.assertIsNone(build_options_chain_snapshot(feed, later).as_of)

    def test_reconnection_with_only_ce_packets_not_healthy(self):
        feed = _feed()
        ticker = FakeTicker()
        _attach(feed, ticker)
        ticker.fire_connect()
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_connect()
        ticker.fire_ticks(_full_window_packets(feed, option_types=("CE",)))
        health = feed.health(NOW)
        self.assertGreater(health.ce_fresh, 0)
        self.assertEqual(health.pe_fresh, 0)
        self.assertFalse(health.data_healthy)
        self.assertEqual(build_options_chain_snapshot(feed, NOW).rows, ())

    def test_reconnection_with_only_pe_packets_not_healthy(self):
        feed = _feed()
        ticker = FakeTicker()
        _attach(feed, ticker)
        ticker.fire_connect()
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_connect()
        ticker.fire_ticks(_full_window_packets(feed, option_types=("PE",)))
        health = feed.health(NOW)
        self.assertEqual(health.ce_fresh, 0)
        self.assertGreater(health.pe_fresh, 0)
        self.assertFalse(health.data_healthy)

    def test_reconnection_with_ce_and_pe_restores_data_health(self):
        feed = _feed()
        ticker = FakeTicker()
        clock = {"now": NOW}
        _attach(feed, ticker, clock)
        ticker.fire_connect()
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_connect()
        self.assertFalse(feed.health(NOW).data_healthy)
        t2 = NOW + timedelta(seconds=1)
        clock["now"] = t2
        ticker.fire_ticks(_full_window_packets(feed, at=t2))
        health = feed.health(t2)
        self.assertTrue(health.data_healthy)
        self.assertEqual(health.state, FEED_CONNECTED)
        self.assertGreater(health.ce_fresh, 0)
        self.assertGreater(health.pe_fresh, 0)
        snap = build_options_chain_snapshot(feed, t2)
        self.assertIsNotNone(snap.as_of)
        self.assertEqual(len(snap.rows), len(feed.selection.selected))

    def test_reconnection_exhaustion_fails_closed(self):
        feed = _feed(max_reconnect_attempts=2)
        ticker = FakeTicker()
        _attach(feed, ticker)
        configure_ticker_reconnect_bounds(ticker, 2)
        self.assertEqual(ticker.reconnect_max_tries, 2)
        ticker.fire_connect()
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_reconnect(2)
        ticker.fire_reconnect(3)
        health = feed.health(NOW)
        self.assertEqual(health.connection_state, CONN_EXHAUSTED)
        self.assertTrue(health.reconnect_exhausted)
        self.assertFalse(health.data_healthy)
        self.assertEqual(health.state, FEED_DISCONNECTED)
        self.assertGreaterEqual(ticker.stop_retry_calls, 1)
        ticker.fire_connect()
        self.assertFalse(feed.health(NOW).connected)
        self.assertFalse(feed.health(NOW).data_healthy)

    def test_on_noreconnect_fails_closed(self):
        feed = _feed(max_reconnect_attempts=5)
        ticker = FakeTicker()
        _attach(feed, ticker)
        ticker.fire_connect()
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_noreconnect()
        health = feed.health(NOW)
        self.assertTrue(health.reconnect_exhausted)
        self.assertEqual(health.connection_state, CONN_EXHAUSTED)
        self.assertFalse(health.data_healthy)

    def test_shutdown_during_reconnection(self):
        feed = _feed()
        stop = threading.Event()
        ticker = FakeTicker()
        lifecycle = _attach(feed, ticker)
        lifecycle.stop_event = stop
        ticker.fire_connect()
        ticker.fire_close()
        ticker.fire_reconnect(1)
        lifecycle.shutdown(reason="shutdown_during_reconnect")
        health = feed.health(NOW)
        self.assertTrue(feed.stopped)
        self.assertEqual(health.reason, "shutdown_during_reconnect")
        self.assertFalse(health.data_healthy)
        self.assertGreaterEqual(ticker.stop_retry_calls, 1)

    def test_late_callbacks_after_shutdown_do_not_revive(self):
        feed = _feed()
        ticker = FakeTicker()
        lifecycle = _attach(feed, ticker)
        ticker.fire_connect()
        lifecycle.shutdown(reason="operator_stop")
        ticker.fire_reconnect(1)
        ticker.fire_connect()
        ticker.fire_ticks(_full_window_packets(feed, at=NOW + timedelta(seconds=5)))
        health = feed.health(NOW + timedelta(seconds=5))
        self.assertTrue(feed.stopped)
        self.assertFalse(health.connected)
        self.assertFalse(health.subscriptions_restored)
        self.assertFalse(health.data_healthy)
        self.assertEqual(feed.ingest_packets([_index_packet(256265, 22180, NOW)]), ["FEED_STOPPED"])

    def test_repeated_disconnect_reconnect_cycles(self):
        feed = _feed(max_reconnect_attempts=5)
        ticker = FakeTicker()
        clock = {"now": NOW}
        _attach(feed, ticker, clock)
        ticker.fire_connect()
        for attempt in range(1, 4):
            ticker.fire_close()
            self.assertFalse(feed.health(clock["now"]).data_healthy)
            ticker.fire_reconnect(attempt)
            self.assertEqual(feed.health(clock["now"]).connection_state, CONN_RECONNECTING)
            ticker.fire_connect()
            self.assertTrue(feed.health(clock["now"]).subscriptions_restored)
            self.assertFalse(feed.health(clock["now"]).data_healthy)
            at = NOW + timedelta(seconds=attempt)
            clock["now"] = at
            ticker.fire_ticks(_full_window_packets(feed, at=at))
            health = feed.health(at)
            self.assertTrue(health.data_healthy)
            self.assertEqual(health.connection_state, CONN_CONNECTED)
        self.assertEqual(feed.health(NOW + timedelta(seconds=3)).reconnect_attempts, 3)

    def test_does_not_report_healthy_prematurely_on_connect_alone(self):
        feed = _feed()
        ticker = FakeTicker()
        _attach(feed, ticker)
        ticker.fire_connect()
        health = feed.health(NOW)
        self.assertEqual(health.state, FEED_DEGRADED)
        self.assertTrue(health.subscriptions_restored)
        self.assertFalse(health.data_healthy)
        self.assertEqual(health.connection_state, CONN_CONNECTED)


class ZzLifecycleCleanupTests(unittest.TestCase):
    def test_unload_kite_modules_after_suite(self):
        gc.collect()
        _unload_kite_modules()
        self.assertNotIn("src.integrations.kite", sys.modules)


if __name__ == "__main__":
    unittest.main()
