"""M12.4-B bounded reconnect instrumentation tests (mocked transport only)."""

from __future__ import annotations

import gc
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.kite_options_smoke import (
    EVENT_DATA_HEALTHY,
    EVENT_DATA_UNHEALTHY,
    KiteOptionsSmokeRunner,
    MIN_DURATION_SECONDS,
    attach_ticker_to_runner,
    run_mocked_smoke,
)
from src.integrations.kite.nfo_instruments import resolve_index_instrument, validate_master_rows
from src.integrations.kite.option_selection import (
    SelectionConfig,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_live_feed import (
    CONN_CONNECTED,
    CONN_DISCONNECTED,
    CONN_EXHAUSTED,
    CONN_RECONNECTING,
    OptionsLiveFeed,
)
from src.integrations.kite.options_ticker_lifecycle import (
    EVENT_CONNECTED_SUBS_RESTORED,
    EVENT_DISCONNECTED,
    EVENT_RECONNECT_EXHAUSTED,
    EVENT_RECONNECTING,
    EVENT_SHUTDOWN,
    attach_options_ticker_lifecycle,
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
    MODE_FULL = "full"

    def __init__(self):
        self.subscribed = None
        self.mode = None
        self.subscribe_calls = 0
        self.stop_retry_calls = 0
        self.reconnect_max_tries = 50
        self.connect_calls = 0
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

    def connect(self, threaded=True):
        self.connect_calls += 1
        # Threaded connect returns before on_connect in real SDK; tests may fire later.

    def fire_connect(self):
        self.on_connect(self, {})

    def fire_close(self):
        self.on_close(self, 1006, "abnormal")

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


def _unload_kite_modules() -> None:
    for name in list(sys.modules):
        if (
            name.startswith("src.integrations.kite")
            or name == "src.desk_ops.kite_live_source"
            or name == "src.desk_ops.kite_options_smoke"
        ):
            del sys.modules[name]


class ReconnectInstrumentationTests(unittest.TestCase):
    def test_reconnect_attempt_accounting(self):
        feed = _feed(max_reconnect_attempts=3)
        runner = KiteOptionsSmokeRunner(feed=feed, clock=lambda: NOW)
        stop = threading.Event()
        ticker = FakeTicker()
        attach_ticker_to_runner(runner, ticker, feed, stop=stop)
        ticker.fire_connect()
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_reconnect(2)
        self.assertEqual(runner.counters.reconnect_attempts, 2)
        self.assertEqual(runner.counters.disconnect_events, 1)
        events = [e["event"] for e in runner._lifecycle_events]
        self.assertIn(EVENT_DISCONNECTED, events)
        self.assertEqual(events.count(EVENT_RECONNECTING), 2)

    def test_lifecycle_event_ordering_and_timestamps(self):
        feed = _feed()
        clock = {"now": NOW}
        runner = KiteOptionsSmokeRunner(feed=feed, clock=lambda: clock["now"])
        stop = threading.Event()
        ticker = FakeTicker()
        attach_ticker_to_runner(runner, ticker, feed, stop=stop)

        ticker.fire_connect()
        clock["now"] = NOW + timedelta(seconds=1)
        ticker.fire_ticks(_full_window_packets(feed, at=clock["now"]))
        clock["now"] = NOW + timedelta(seconds=2)
        ticker.fire_close()
        clock["now"] = NOW + timedelta(seconds=3)
        ticker.fire_reconnect(1)
        clock["now"] = NOW + timedelta(seconds=4)
        ticker.fire_connect()

        names = [e["event"] for e in runner._lifecycle_events]
        self.assertLess(names.index(EVENT_CONNECTED_SUBS_RESTORED), names.index(EVENT_DISCONNECTED))
        self.assertLess(names.index(EVENT_DISCONNECTED), names.index(EVENT_RECONNECTING))
        self.assertLess(
            names.index(EVENT_RECONNECTING),
            names.index(EVENT_CONNECTED_SUBS_RESTORED, names.index(EVENT_DISCONNECTED)),
        )
        for entry in runner._lifecycle_events:
            self.assertIn("ts", entry)
            self.assertTrue(entry["ts"])

    def test_connected_versus_data_healthy_transitions(self):
        feed = _feed()
        runner = KiteOptionsSmokeRunner(feed=feed, clock=lambda: NOW)
        stop = threading.Event()
        ticker = FakeTicker()
        attach_ticker_to_runner(runner, ticker, feed, stop=stop)
        ticker.fire_connect()
        health = feed.health(NOW)
        self.assertTrue(health.subscriptions_restored)
        self.assertFalse(health.data_healthy)
        events = [e["event"] for e in runner._lifecycle_events]
        self.assertIn(EVENT_CONNECTED_SUBS_RESTORED, events)
        # Not yet DATA_HEALTHY
        self.assertNotIn(EVENT_DATA_HEALTHY, events)

        ticker.fire_ticks(_full_window_packets(feed))
        events = [e["event"] for e in runner._lifecycle_events]
        self.assertIn(EVENT_DATA_HEALTHY, events)
        self.assertTrue(feed.health(NOW).data_healthy)

        ticker.fire_close()
        self.assertFalse(feed.health(NOW).data_healthy)
        events = [e["event"] for e in runner._lifecycle_events]
        self.assertIn(EVENT_DATA_UNHEALTHY, events)

    def test_post_reconnect_ce_pe_acceptance_evidence(self):
        feed = _feed()
        clock = {"now": NOW}
        runner = KiteOptionsSmokeRunner(feed=feed, clock=lambda: clock["now"])
        stop = threading.Event()
        ticker = FakeTicker()
        attach_ticker_to_runner(runner, ticker, feed, stop=stop)

        ticker.fire_connect()
        ticker.fire_ticks(_full_window_packets(feed, at=NOW))
        self.assertEqual(runner.counters.post_reconnect_ce_accepted, 0)
        self.assertEqual(runner.counters.post_reconnect_pe_accepted, 0)
        self.assertTrue(runner._saw_data_healthy_before_disconnect)

        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_connect()
        self.assertTrue(runner._subscriptions_restored_after_reconnect)
        self.assertFalse(feed.health(clock["now"]).data_healthy)

        t2 = NOW + timedelta(seconds=2)
        clock["now"] = t2
        ticker.fire_ticks(_full_window_packets(feed, at=t2, option_types=("CE",)))
        self.assertGreater(runner.counters.post_reconnect_ce_accepted, 0)
        self.assertEqual(runner.counters.post_reconnect_pe_accepted, 0)
        self.assertFalse(feed.health(t2).data_healthy)

        t3 = NOW + timedelta(seconds=3)
        clock["now"] = t3
        # Fresh full window on new timestamps → both sides post-reconnect + healthy.
        ticker.fire_ticks(_full_window_packets(feed, at=t3))
        self.assertGreater(runner.counters.post_reconnect_ce_accepted, 0)
        self.assertGreater(runner.counters.post_reconnect_pe_accepted, 0)
        self.assertTrue(feed.health(t3).data_healthy)
        self.assertTrue(runner._saw_data_healthy_after_reconnect)
        self.assertIsNotNone(runner._data_healthy_restored_at)

    def test_premature_mark_connected_prevented_after_threaded_connect(self):
        feed = _feed()
        runner = KiteOptionsSmokeRunner(
            feed=feed,
            clock=lambda: NOW,
            duration_seconds=MIN_DURATION_SECONDS,
            sleeper=lambda _s: None,
            monotonic=lambda: 0.0,
        )
        stop = threading.Event()
        ticker = FakeTicker()

        def connect(active: KiteOptionsSmokeRunner) -> None:
            attach_ticker_to_runner(active, ticker, feed, stop=stop)
            ticker.connect(threaded=True)
            # Simulate SDK: connect() returned, on_connect not yet fired.

        ticks = {"t": 0.0}

        def mono():
            return ticks["t"]

        def sleeper(_s):
            ticks["t"] += MIN_DURATION_SECONDS + 1

        runner.sleeper = sleeper
        runner.monotonic = mono
        runner.stop_event = stop
        report = runner.run_bounded(connect=connect, disconnect=lambda _r: None)

        # Before on_connect: must not claim restored subscriptions via premature mark.
        self.assertFalse(feed.connected)
        self.assertFalse(feed._subscriptions_restored)
        self.assertEqual(feed._connection_state, CONN_DISCONNECTED)
        self.assertFalse(report.connection_ok)

        ticker.fire_connect()
        self.assertTrue(feed.connected)
        self.assertTrue(feed._subscriptions_restored)
        self.assertEqual(feed._connection_state, CONN_CONNECTED)
        self.assertTrue(runner._connection_ok)

    def test_exhaustion_and_shutdown_behaviour(self):
        feed = _feed(max_reconnect_attempts=2)
        runner = KiteOptionsSmokeRunner(feed=feed, clock=lambda: NOW)
        stop = threading.Event()
        ticker = FakeTicker()
        lifecycle = attach_ticker_to_runner(runner, ticker, feed, stop=stop)
        ticker.fire_connect()
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_reconnect(2)
        ticker.fire_reconnect(3)
        self.assertEqual(feed._connection_state, CONN_EXHAUSTED)
        self.assertTrue(runner._reconnect_exhausted)
        self.assertGreaterEqual(ticker.stop_retry_calls, 1)
        events = [e["event"] for e in runner._lifecycle_events]
        self.assertIn(EVENT_RECONNECT_EXHAUSTED, events)

        lifecycle.shutdown(reason="operator_stop")
        self.assertTrue(feed.stopped)
        self.assertIn(EVENT_SHUTDOWN, [e["event"] for e in runner._lifecycle_events])
        ticker.fire_connect()
        self.assertFalse(feed.connected)

    def test_subscription_generation_protections_retained(self):
        feed = _feed()
        runner = KiteOptionsSmokeRunner(feed=feed, clock=lambda: NOW)
        stop = threading.Event()
        ticker = FakeTicker()
        attach_ticker_to_runner(runner, ticker, feed, stop=stop)
        ticker.fire_connect()
        gen1 = feed._subscription_generation
        ticker.fire_ticks(_full_window_packets(feed, at=NOW))
        self.assertTrue(feed.health(NOW).data_healthy)
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_connect()
        gen2 = feed._subscription_generation
        self.assertGreater(gen2, gen1)
        # Retained quotes must not restore data_healthy without new packets.
        self.assertFalse(feed.health(NOW).data_healthy)

    def test_smoke_report_includes_instrumentation_fields(self):
        feed = _feed()
        folder = tempfile.TemporaryDirectory(prefix="reconnect_ev_")
        try:
            root = Path(folder.name)
            report = run_mocked_smoke(
                feed,
                _full_window_packets(feed),
                duration_seconds=MIN_DURATION_SECONDS,
                clock=lambda: NOW,
                persist_evidence=True,
                evidence_root=root,
            )
            lines = "\n".join(report.format_lines())
            self.assertIn("reconnect_attempts=", lines)
            self.assertIn("disconnect_events=", lines)
            self.assertIn("post_reconnect_ce_accepted=", lines)
            self.assertIn("lifecycle_events=", lines)
            self.assertIn("final_data_healthy=", lines)
            payload = report.to_evidence_dict()
            self.assertIn("lifecycle_events", payload)
            self.assertIn("health_snapshots", payload)
            self.assertIn("final_reliability", payload)
            self.assertTrue(report.evidence_path)
        finally:
            folder.cleanup()

    def test_on_noreconnect_records_exhaustion(self):
        feed = _feed()
        events: list[str] = []
        ticker = FakeTicker()
        attach_options_ticker_lifecycle(
            feed,
            ticker,
            on_event=lambda name, _detail: events.append(name),
        )
        ticker.fire_connect()
        ticker.fire_close()
        ticker.fire_reconnect(1)
        ticker.fire_noreconnect()
        self.assertIn(EVENT_RECONNECT_EXHAUSTED, events)
        self.assertEqual(feed._connection_state, CONN_EXHAUSTED)


class ZzInstrumentationCleanupTests(unittest.TestCase):
    def test_unload(self):
        gc.collect()
        _unload_kite_modules()
        self.assertNotIn("src.integrations.kite", sys.modules)


if __name__ == "__main__":
    unittest.main()
