"""Deterministic M12.2 reliability matrix for OptionsLiveFeed (mocked transport only)."""

from __future__ import annotations

import gc
import sys
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.desk_ops.feeds import FEED_CONNECTED as DESK_FEED_CONNECTED
from src.desk_ops.feeds import FEED_UNKNOWN, KiteOptionsFeed
from src.desk_ops.kite_live_source import KiteLiveObservationSource
from src.desk_ops.replay import POLL_AVAILABLE, POLL_WAITING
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
    CONN_DISCONNECTED,
    CONN_EXHAUSTED,
    CONN_RECONNECTING,
    CONTRACT_FRESH,
    CONTRACT_MISSING,
    CONTRACT_STALE,
    FEED_CONNECTED,
    FEED_DEGRADED,
    FEED_DISCONNECTED,
    OptionsLiveFeed,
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


def _feed(*, max_reconnect_attempts=5, max_quote_age_seconds=5):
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

    def __init__(self, *, fail_subscribe=False):
        self.subscribed = None
        self.mode = None
        self.fail_subscribe = fail_subscribe
        self.subscribe_calls = 0

    def subscribe(self, tokens):
        self.subscribe_calls += 1
        if self.fail_subscribe:
            raise RuntimeError("subscribe_failed")
        self.subscribed = list(tokens)

    def set_mode(self, mode, tokens):
        self.mode = (mode, list(tokens))


def _ingest_full_window(feed: OptionsLiveFeed, at=NOW):
    packets = [_index_packet(256265, 22180, at)]
    for contract in feed.selection.selected:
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
    feed.mark_connected(subscribed=feed.subscription_tokens())
    return feed.ingest_packets(packets, received_at=at)


def _unload_kite_modules() -> None:
    for name in list(sys.modules):
        if name.startswith("src.integrations.kite") or name == "src.desk_ops.kite_live_source":
            del sys.modules[name]


class ReliabilityMatrixTests(unittest.TestCase):
    def test_initial_connection_failure(self):
        feed = _feed()
        feed.note_connection_failure(reason="connection_failed")
        health = feed.health(NOW)
        self.assertEqual(health.state, FEED_DISCONNECTED)
        self.assertEqual(health.connection_state, CONN_DISCONNECTED)
        self.assertFalse(health.connected)
        self.assertFalse(health.data_healthy)
        self.assertFalse(health.subscriptions_restored)
        self.assertIsNone(feed.latest_valid_observation(NOW))
        report = feed.reliability_report(NOW)
        self.assertEqual(report["reason"], "connection_failed")

    def test_connection_loss_after_subscription(self):
        feed = _feed()
        tokens = feed.restore_subscriptions(FakeTicker())
        self.assertEqual(len(tokens), len(feed.subscription_tokens()))
        _ingest_full_window(feed)
        health = feed.health(NOW)
        self.assertTrue(health.data_healthy)
        feed.mark_disconnected(reason="websocket_disconnect")
        health = feed.health(NOW)
        self.assertEqual(health.state, FEED_DISCONNECTED)
        self.assertFalse(health.subscriptions_restored)
        self.assertFalse(health.data_healthy)
        self.assertIsNone(feed.latest_valid_observation(NOW))

    def test_reconnection_success_restores_subscriptions(self):
        feed = _feed()
        ticker = FakeTicker()
        feed.mark_connected(subscribed=feed.subscription_tokens())
        feed.mark_disconnected(reason="websocket_disconnect")
        self.assertTrue(feed.begin_reconnect())
        self.assertEqual(feed.health(NOW).connection_state, CONN_RECONNECTING)
        self.assertFalse(feed.health(NOW).data_healthy)
        self.assertTrue(feed.complete_reconnect(ticker))
        health = feed.health(NOW)
        self.assertEqual(health.connection_state, CONN_CONNECTED)
        self.assertTrue(health.subscriptions_restored)
        self.assertEqual(set(ticker.subscribed), set(feed.subscription_tokens()))
        # Connected + restored, but no fresh quotes yet → not data-healthy.
        self.assertFalse(health.data_healthy)
        self.assertEqual(health.state, FEED_DEGRADED)

    def test_reconnection_exhaustion(self):
        feed = _feed(max_reconnect_attempts=2)
        for _ in range(2):
            self.assertTrue(feed.begin_reconnect())
            feed.note_connection_failure(reason="reconnect_failed")
        self.assertFalse(feed.begin_reconnect())
        health = feed.health(NOW)
        self.assertEqual(health.connection_state, CONN_EXHAUSTED)
        self.assertTrue(health.reconnect_exhausted)
        self.assertEqual(health.state, FEED_DISCONNECTED)
        self.assertFalse(health.data_healthy)
        self.assertFalse(feed.complete_reconnect(FakeTicker()))

    def test_reconnect_cannot_claim_healthy_without_subscriptions(self):
        feed = _feed()
        feed.begin_reconnect()
        # No ticker → restore fails closed.
        self.assertFalse(feed.complete_reconnect(None))
        health = feed.health(NOW)
        self.assertFalse(health.subscriptions_restored)
        self.assertFalse(health.data_healthy)
        self.assertNotEqual(health.state, FEED_CONNECTED)

    def test_subscription_restore_failure_does_not_become_healthy(self):
        feed = _feed(max_reconnect_attempts=1)
        feed.begin_reconnect()
        ticker = FakeTicker(fail_subscribe=True)
        self.assertFalse(feed.complete_reconnect(ticker))
        health = feed.health(NOW)
        self.assertFalse(health.data_healthy)
        self.assertTrue(health.reconnect_exhausted)
        self.assertEqual(health.connection_state, CONN_EXHAUSTED)

    def test_duplicate_packet_handling(self):
        feed = _feed()
        contract = next(c for c in feed.selection.selected if c.option_type == "CE")
        packet = _option_packet(contract.instrument_token, "50.00", "50.10", 50.05, NOW)
        feed.mark_connected(subscribed=feed.subscription_tokens())
        self.assertEqual(feed.ingest_packets([_index_packet(256265, 22180, NOW), packet], received_at=NOW), [])
        rejected = feed.ingest_packets([packet], received_at=NOW + timedelta(seconds=1))
        self.assertEqual(rejected, ["EXACT_DUPLICATE"])

    def test_out_of_order_packet_handling(self):
        feed = _feed()
        contract = next(c for c in feed.selection.selected if c.option_type == "CE")
        first = _option_packet(contract.instrument_token, "50.00", "50.10", 50.05, NOW)
        older = _option_packet(
            contract.instrument_token, "49.00", "49.10", 49.05, NOW - timedelta(seconds=2)
        )
        feed.mark_connected(subscribed=feed.subscription_tokens())
        feed.ingest_packets([_index_packet(256265, 22180, NOW), first], received_at=NOW)
        rejected = feed.ingest_packets([older], received_at=NOW + timedelta(seconds=1))
        self.assertEqual(rejected, ["OUT_OF_ORDER"])

    def test_stale_quote_detection(self):
        feed = _feed(max_quote_age_seconds=5)
        _ingest_full_window(feed, at=NOW)
        later = NOW + timedelta(seconds=30)
        health = feed.health(later)
        self.assertFalse(health.data_healthy)
        self.assertGreater(health.contracts_stale, 0)
        freshness = feed.contract_freshness(later)
        self.assertTrue(all(row.status == CONTRACT_STALE for row in freshness))
        self.assertIsNone(feed.latest_valid_observation(later))
        snap = build_options_chain_snapshot(feed, later)
        self.assertIsNone(snap.as_of)
        self.assertEqual(snap.rows, ())

    def test_missing_contract_coverage(self):
        feed = _feed()
        feed.mark_connected(subscribed=feed.subscription_tokens())
        feed.ingest_packets([_index_packet(256265, 22180, NOW)], received_at=NOW)
        health = feed.health(NOW)
        self.assertEqual(health.state, FEED_CONNECTED)  # transport + index ok
        self.assertFalse(health.data_healthy)
        self.assertEqual(health.contracts_missing, len(feed.selection.selected))
        freshness = feed.contract_freshness(NOW)
        self.assertTrue(all(row.status == CONTRACT_MISSING for row in freshness))
        snap = build_options_chain_snapshot(feed, NOW)
        self.assertEqual(snap.rows, ())

    def test_partial_ce_pe_coverage(self):
        feed = _feed()
        feed.mark_connected(subscribed=feed.subscription_tokens())
        packets = [_index_packet(256265, 22180, NOW)]
        for contract in feed.selection.selected:
            if contract.option_type != "CE":
                continue
            packets.append(
                _option_packet(contract.instrument_token, "50.00", "50.10", 50.05, NOW)
            )
        feed.ingest_packets(packets, received_at=NOW)
        health = feed.health(NOW)
        self.assertGreater(health.ce_fresh, 0)
        self.assertEqual(health.pe_fresh, 0)
        self.assertFalse(health.data_healthy)
        snap = build_options_chain_snapshot(feed, NOW)
        self.assertEqual(snap.rows, ())
        desk = KiteOptionsFeed(feed)
        status = desk.status(NOW)
        self.assertEqual(status.state, FEED_UNKNOWN)

    def test_recovery_after_temporarily_missing_packets(self):
        feed = _feed()
        _ingest_full_window(feed, at=NOW)
        self.assertTrue(feed.health(NOW).data_healthy)
        # Advance clock so quotes go stale → not healthy.
        later = NOW + timedelta(seconds=30)
        self.assertFalse(feed.health(later).data_healthy)
        # Fresh packets restore data health without claiming inventing old quotes.
        t2 = later
        packets = [_index_packet(256265, 22180, t2)]
        for contract in feed.selection.selected:
            base = 51 if contract.option_type == "CE" else 41
            packets.append(
                _option_packet(
                    contract.instrument_token,
                    f"{base}.00",
                    f"{base}.10",
                    base + 0.05,
                    t2,
                )
            )
        rejected = feed.ingest_packets(packets, received_at=t2)
        self.assertEqual(rejected, [])
        health = feed.health(t2)
        self.assertTrue(health.data_healthy)
        self.assertEqual(health.contracts_fresh, len(feed.selection.selected))
        self.assertTrue(all(row.status == CONTRACT_FRESH for row in feed.contract_freshness(t2)))
        snap = build_options_chain_snapshot(feed, t2)
        self.assertIsNotNone(snap.as_of)
        self.assertEqual(len(snap.rows), len(feed.selection.selected))

    def test_shutdown_during_reconnect(self):
        feed = _feed()
        self.assertTrue(feed.begin_reconnect())
        feed.shutdown_during_reconnect()
        health = feed.health(NOW)
        self.assertEqual(health.connection_state, CONN_DISCONNECTED)
        self.assertEqual(health.reason, "shutdown_during_reconnect")
        self.assertFalse(health.data_healthy)
        self.assertFalse(health.connected)
        report = feed.reliability_report(NOW)
        self.assertEqual(report["reason"], "shutdown_during_reconnect")

    def test_no_data_valid_after_freshness_expires(self):
        feed = _feed(max_quote_age_seconds=5)
        _ingest_full_window(feed)
        source = KiteLiveObservationSource(feed)
        first = source.poll(NOW)
        self.assertEqual(first.status, POLL_AVAILABLE)
        expired = NOW + timedelta(seconds=60)
        self.assertFalse(feed.health(expired).data_healthy)
        self.assertIsNone(feed.latest_valid_observation(expired))
        waiting = source.poll(expired)
        self.assertEqual(waiting.status, POLL_WAITING)
        desk = KiteOptionsFeed(feed)
        self.assertEqual(desk.status(expired).state, FEED_UNKNOWN)
        self.assertIsNone(desk.snapshot(expired).as_of)

    def test_connected_vs_data_healthy_distinction(self):
        feed = _feed()
        ticker = FakeTicker()
        feed.restore_subscriptions(ticker)
        feed.ingest_packets([_index_packet(256265, 22180, NOW)], received_at=NOW)
        health = feed.health(NOW)
        self.assertTrue(health.connected)
        self.assertEqual(health.state, FEED_CONNECTED)
        self.assertTrue(health.subscriptions_restored)
        self.assertFalse(health.data_healthy)
        desk = KiteOptionsFeed(feed)
        self.assertNotEqual(desk.status(NOW).state, DESK_FEED_CONNECTED)

    def test_reliability_report_fields(self):
        feed = _feed(max_reconnect_attempts=3)
        feed.begin_reconnect()
        feed.complete_reconnect(FakeTicker())
        report = feed.reliability_report(NOW)
        self.assertIn("connection_state", report)
        self.assertIn("reconnect_attempts", report)
        self.assertIn("subscriptions_restored", report)
        self.assertIn("data_healthy", report)
        self.assertIn("ce_fresh", report)
        self.assertIn("pe_fresh", report)
        self.assertIn("coverage", report)
        self.assertEqual(report["max_reconnect_attempts"], 3)
        self.assertEqual(report["reconnect_attempts"], 1)


class ZzReliabilityCleanupTests(unittest.TestCase):
    def test_unload_kite_modules_after_suite(self):
        gc.collect()
        _unload_kite_modules()
        self.assertNotIn("src.integrations.kite", sys.modules)


if __name__ == "__main__":
    unittest.main()
