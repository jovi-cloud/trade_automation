"""M13 isolated tests: DeskRuntime health-gated NIFTY options market-data consumption.

Uses mocked OptionsLiveFeed state only — no live Kite WebSocket, no production DB,
no secrets. Scenarios A–O from the M13 milestone brief.
"""

from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.desk_ops import monitoring as mon
from src.desk_ops.config import synthetic_test_config
from src.desk_ops.feeds import FEED_CONNECTED, KiteOptionsFeed, SyntheticUnderlyingFeed
from src.desk_ops.options_feed_session import OptionsFeedSession
from src.desk_ops.options_market_gate import (
    GATE_CE_COVERAGE,
    GATE_CONFIG,
    GATE_DISCONNECTED,
    GATE_FEED_NOT_BOUND,
    GATE_GENERATION,
    GATE_INVALID_BOOK,
    GATE_OK,
    GATE_PE_COVERAGE,
    GATE_RECONNECTING,
    GATE_SHUTDOWN,
    GATE_STALE,
    GATE_SUBSCRIPTIONS,
    assess_live_options_market,
)
from src.desk_ops.runtime import (
    BLOCK_OPTIONS_MARKET,
    TRADING,
    DeskRuntime,
)
from src.integrations.kite.nfo_instruments import resolve_index_instrument, validate_master_rows
from src.integrations.kite.option_selection import (
    SelectionConfig,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_live_feed import (
    CONN_RECONNECTING,
    OptionsLiveFeed,
)
from src.integrations.kite.options_ticker_lifecycle import OptionsTickerLifecycle
from src.market_data.models import MarketBar, VOLUME_AVAILABLE
from src.options_paper.repository import InMemoryOptionsPaperRepository
from src.options_paper.service import ManualStop, OptionsPaperService
from tests.test_desk_ops import CollectorFile, ReconSource, collector_status

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2030, 1, 4, 10, 0, tzinfo=IST)
SPOT = Decimal("22180")
BULL_CLOSES = [22000, 22010, 22020, 22030, 22045, 22060, 22080, 22100, 22120, 22140, 22160, 22180]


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


def _feed(*, max_quote_age_seconds=10):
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
        max_reconnect_attempts=5,
    )


class FakeTicker:
    MODE_FULL = "full"

    def __init__(self, *, fail_subscribe=False):
        self.subscribed = None
        self.mode = None
        self.fail_subscribe = fail_subscribe
        self.subscribe_calls = 0
        self.stop_retry_calls = 0

    def subscribe(self, tokens):
        self.subscribe_calls += 1
        if self.fail_subscribe:
            raise RuntimeError("subscribe_failed")
        self.subscribed = list(tokens)

    def set_mode(self, mode, tokens):
        self.mode = (mode, list(tokens))

    def stop_retry(self):
        self.stop_retry_calls += 1


def _ingest_full_window(feed: OptionsLiveFeed, at=NOW, *, crossed=False, only=None):
    """only: None=all, 'CE', or 'PE'."""
    packets = [_index_packet(256265, 22180, at)]
    for contract in feed.selection.selected:
        if only is not None and contract.option_type != only:
            continue
        if crossed:
            bid, ask, last = "50.20", "50.00", 50.10
        else:
            base = 50 if contract.option_type == "CE" else 40
            bid, ask, last = f"{base}.00", f"{base}.10", base + 0.05
        packets.append(_option_packet(contract.instrument_token, bid, ask, last, at))
    feed.mark_connected(subscribed=feed.subscription_tokens())
    return feed.ingest_packets(packets, received_at=at)


def _bars(closes=BULL_CLOSES, end=NOW, step=5):
    n = len(closes)
    out = []
    prev = Decimal(closes[0])
    for i, c in enumerate(closes):
        close = Decimal(c)
        opened = end - timedelta(minutes=step * (n - i))
        high = max(prev, close) + Decimal("0.5")
        low = min(prev, close) - Decimal("0.5")
        out.append(
            MarketBar(
                symbol="NIFTY 50",
                exchange="NSE",
                timeframe="5m",
                timestamp=opened,
                open=prev,
                high=high,
                low=low,
                close=close,
                volume=1000,
                source="synthetic",
                is_complete=True,
                volume_status=VOLUME_AVAILABLE,
            )
        )
        prev = close
    return out


def _stop(symbol="NIFTY30JAN22100CE"):
    return ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, symbol)


def _runtime_with_options(options_feed, *, end=NOW):
    collector = CollectorFile()
    collector.append("status", collector_status(), end)
    return DeskRuntime(
        config=synthetic_test_config(),
        underlying=SyntheticUnderlyingFeed(_bars(end=end)),
        options=options_feed,
        ledger=OptionsPaperService(InMemoryOptionsPaperRepository()),
        database_ping=lambda: True,
        collector=collector,
        reconciliation=ReconSource(),
    )


def _healthy_session(at=NOW):
    live = _feed()
    ticker = FakeTicker()
    live.restore_subscriptions(ticker)
    _ingest_full_window(live, at=at)
    session = OptionsFeedSession(live_feed=live)
    session.attach_lifecycle(OptionsTickerLifecycle(feed=live), ticker=ticker)
    return session, live


class M13OptionsDeskRuntimeTests(unittest.TestCase):
    """A–O: fail-closed options market data must not reach decision path as valid."""

    @classmethod
    def tearDownClass(cls) -> None:
        for name in list(sys.modules):
            if name.startswith("src.integrations.kite") or name in {
                "src.desk_ops.kite_live_source",
                "src.desk_ops.options_feed_session",
                "src.desk_ops.options_market_gate",
            }:
                del sys.modules[name]

    def test_a_healthy_initial_feed_and_valid_snapshot(self):
        session, live = _healthy_session()
        assessment = assess_live_options_market(
            live, NOW, max_quote_age_seconds=10
        )
        self.assertTrue(assessment.allowed)
        self.assertEqual(assessment.reason_code, GATE_OK)
        self.assertIsNotNone(assessment.snapshot)
        self.assertGreater(assessment.selected_ce, 0)
        self.assertGreater(assessment.selected_pe, 0)
        desk = session.desk_options_feed()
        status = desk.status(NOW)
        self.assertEqual(status.state, FEED_CONNECTED)

    def test_b_feed_disconnected_before_snapshot_consumption(self):
        session, live = _healthy_session()
        rt = _runtime_with_options(session.desk_options_feed())
        self.assertEqual(rt.start(NOW), TRADING)
        live.mark_disconnected(reason="websocket_disconnect")
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.status, "BLOCKED")
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertIn(GATE_DISCONNECTED, trace.reason_detail)
        status = rt.last_options_market_status()
        self.assertFalse(status["allowed"])
        self.assertEqual(status["reason_code"], GATE_DISCONNECTED)

    def test_c_reconnecting_lifecycle(self):
        session, live = _healthy_session()
        rt = _runtime_with_options(session.desk_options_feed())
        self.assertEqual(rt.start(NOW), TRADING)
        live.begin_reconnect()
        self.assertEqual(live.health(NOW).connection_state, CONN_RECONNECTING)
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertIn(GATE_RECONNECTING, trace.reason_detail)

    def test_d_reconnection_without_restored_subscriptions(self):
        live = _feed()
        live.begin_reconnect()
        # complete_reconnect(None) fails closed without restoring subscriptions
        self.assertFalse(live.complete_reconnect(None))
        assessment = assess_live_options_market(live, NOW, max_quote_age_seconds=10)
        self.assertFalse(assessment.allowed)
        # May be disconnected or subscriptions depending on complete_reconnect outcome
        self.assertIn(
            assessment.reason_code,
            {GATE_DISCONNECTED, GATE_SUBSCRIPTIONS, GATE_RECONNECTING},
        )
        desk = KiteOptionsFeed(live)
        rt = _runtime_with_options(desk)
        # Force TRADING after unhealthy start so evaluate reaches the options gate.
        rt.start(NOW)
        rt.state = TRADING
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertNotEqual(trace.status, "ADMITTED")

    def test_e_insufficient_fresh_ce(self):
        live = _feed()
        live.restore_subscriptions(FakeTicker())
        _ingest_full_window(live, only="PE")
        assessment = assess_live_options_market(live, NOW, max_quote_age_seconds=10)
        self.assertFalse(assessment.allowed)
        self.assertEqual(assessment.reason_code, GATE_CE_COVERAGE)
        desk = KiteOptionsFeed(live)
        rt = _runtime_with_options(desk)
        rt.start(NOW)
        rt.state = TRADING
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertIn(GATE_CE_COVERAGE, trace.reason_detail)

    def test_f_insufficient_fresh_pe(self):
        live = _feed()
        live.restore_subscriptions(FakeTicker())
        _ingest_full_window(live, only="CE")
        assessment = assess_live_options_market(live, NOW, max_quote_age_seconds=10)
        self.assertFalse(assessment.allowed)
        self.assertEqual(assessment.reason_code, GATE_PE_COVERAGE)
        desk = KiteOptionsFeed(live)
        rt = _runtime_with_options(desk)
        rt.start(NOW)
        rt.state = TRADING
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertIn(GATE_PE_COVERAGE, trace.reason_detail)

    def test_g_stale_snapshot(self):
        live = _feed(max_quote_age_seconds=5)
        live.restore_subscriptions(FakeTicker())
        _ingest_full_window(live, at=NOW)
        later = NOW + timedelta(seconds=30)
        assessment = assess_live_options_market(live, later, max_quote_age_seconds=5)
        self.assertFalse(assessment.allowed)
        self.assertEqual(assessment.reason_code, GATE_STALE)
        desk = KiteOptionsFeed(live, max_quote_age_seconds=5)
        from dataclasses import replace

        cfg = replace(synthetic_test_config(), max_quote_age_seconds=5)
        collector = CollectorFile()
        collector.append("status", collector_status(), later)
        rt = DeskRuntime(
            config=cfg,
            underlying=SyntheticUnderlyingFeed(_bars(end=later)),
            options=desk,
            ledger=OptionsPaperService(InMemoryOptionsPaperRepository()),
            database_ping=lambda: True,
            collector=collector,
            reconciliation=ReconSource(),
        )
        rt.start(later)
        rt.state = TRADING
        trace = rt.evaluate(
            now=later,
            stop=ManualStop(Decimal("45"), "SYNTHETIC_TEST", later, "NIFTY30JAN22100CE"),
            target=None,
        )
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertIn(GATE_STALE, trace.reason_detail)

    def test_h_invalid_or_crossed_book(self):
        live = _feed()
        live.restore_subscriptions(FakeTicker())
        _ingest_full_window(live, crossed=True)
        assessment = assess_live_options_market(live, NOW, max_quote_age_seconds=10)
        self.assertFalse(assessment.allowed)
        self.assertEqual(assessment.reason_code, GATE_INVALID_BOOK)
        desk = KiteOptionsFeed(live)
        rt = _runtime_with_options(desk)
        rt.start(NOW)
        rt.state = TRADING
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertIn(GATE_INVALID_BOOK, trace.reason_detail)

    def test_i_snapshot_from_older_subscription_generation(self):
        live = _feed()
        ticker = FakeTicker()
        live.restore_subscriptions(ticker)
        gen1 = live.subscription_generation
        _ingest_full_window(live, at=NOW)
        self.assertTrue(live.health(NOW).data_healthy)
        live.mark_disconnected(reason="websocket_disconnect")
        live.begin_reconnect()
        self.assertTrue(live.complete_reconnect(FakeTicker()))
        gen2 = live.subscription_generation
        self.assertGreater(gen2, gen1)
        # Old quotes still buffered but ineligible for current generation.
        self.assertTrue(any(live.has_buffered_quote(c.instrument_token) for c in live.selection.selected))
        assessment = assess_live_options_market(live, NOW, max_quote_age_seconds=10)
        self.assertFalse(assessment.allowed)
        self.assertEqual(assessment.reason_code, GATE_GENERATION)
        desk = KiteOptionsFeed(live)
        rt = _runtime_with_options(desk)
        rt.start(NOW)
        rt.state = TRADING
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertIn(GATE_GENERATION, trace.reason_detail)

    def test_j_healthy_recovery_after_reconnect(self):
        live = _feed()
        live.restore_subscriptions(FakeTicker())
        _ingest_full_window(live, at=NOW)
        live.mark_disconnected(reason="websocket_disconnect")
        live.begin_reconnect()
        self.assertTrue(live.complete_reconnect(FakeTicker()))
        t2 = NOW + timedelta(seconds=1)
        _ingest_full_window(live, at=t2)
        assessment = assess_live_options_market(live, t2, max_quote_age_seconds=10)
        self.assertTrue(assessment.allowed)
        self.assertEqual(assessment.reason_code, GATE_OK)
        desk = KiteOptionsFeed(live)
        collector = CollectorFile()
        collector.append("status", collector_status(), t2)
        rt = DeskRuntime(
            config=synthetic_test_config(),
            underlying=SyntheticUnderlyingFeed(_bars(end=t2)),
            options=desk,
            ledger=OptionsPaperService(InMemoryOptionsPaperRepository()),
            database_ping=lambda: True,
            collector=collector,
            reconciliation=ReconSource(),
        )
        self.assertEqual(rt.start(t2), TRADING)
        # Decision path may still reject for risk/sentiment — but must not be market-gate blocked.
        stop_sym = next(c.tradingsymbol for c in live.selection.selected if c.option_type == "CE")
        trace = rt.evaluate(
            now=t2,
            stop=ManualStop(Decimal("45"), "SYNTHETIC_TEST", t2, stop_sym),
            target=None,
        )
        self.assertNotEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        status = rt.last_options_market_status()
        self.assertTrue(status["allowed"])
        self.assertEqual(status["health_gate"], "PASS")

    def test_k_shutdown_while_connected(self):
        session, live = _healthy_session()
        self.assertTrue(live.health(NOW).data_healthy)
        session.shutdown()
        self.assertTrue(live.stopped)
        assessment = assess_live_options_market(live, NOW, max_quote_age_seconds=10)
        self.assertFalse(assessment.allowed)
        self.assertEqual(assessment.reason_code, GATE_SHUTDOWN)
        # Idempotent
        session.shutdown()

    def test_l_late_tick_after_shutdown(self):
        session, live = _healthy_session()
        lifecycle = session.lifecycle
        ticker = FakeTicker()
        lifecycle.attach(ticker)
        session.shutdown()
        # Late connect / ticks must not revive health.
        ticker.on_connect(ticker, {})
        assessment = assess_live_options_market(live, NOW, max_quote_age_seconds=10)
        self.assertEqual(assessment.reason_code, GATE_SHUTDOWN)
        self.assertFalse(assessment.allowed)
        late = NOW + timedelta(seconds=1)
        packets = [_index_packet(256265, 22180, late)]
        for contract in live.selection.selected:
            packets.append(
                _option_packet(contract.instrument_token, "50.00", "50.10", 50.05, late)
            )
        ticker.on_ticks(ticker, packets)
        assessment2 = assess_live_options_market(live, late, max_quote_age_seconds=10)
        self.assertEqual(assessment2.reason_code, GATE_SHUTDOWN)
        self.assertFalse(live.health(late).data_healthy)

    def test_m_runtime_restart_clean_lifecycle_ownership(self):
        session1, live1 = _healthy_session()
        desk1 = session1.desk_options_feed()
        rt1 = _runtime_with_options(desk1)
        self.assertEqual(rt1.start(NOW), TRADING)
        session1.shutdown()
        rt1.shutdown()
        self.assertEqual(rt1.state, "STOPPED")
        # New session owns a new feed — no shared WebSocket revival from session1.
        session2, live2 = _healthy_session()
        self.assertIsNot(live1, live2)
        self.assertTrue(live1.stopped)
        self.assertFalse(live2.stopped)
        rt2 = _runtime_with_options(session2.desk_options_feed())
        self.assertEqual(rt2.start(NOW), TRADING)
        session2.shutdown()

    def test_n_missing_configuration_or_unbound_feed(self):
        unbound = assess_live_options_market(None, NOW, max_quote_age_seconds=10)
        self.assertEqual(unbound.reason_code, GATE_FEED_NOT_BOUND)
        live = _feed()
        no_age = assess_live_options_market(live, NOW, max_quote_age_seconds=None)
        self.assertEqual(no_age.reason_code, GATE_CONFIG)
        desk = KiteOptionsFeed()
        rt = _runtime_with_options(desk)
        rt.start(NOW)
        rt.state = TRADING
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertIn(GATE_FEED_NOT_BOUND, trace.reason_detail)

    def test_o_normal_desk_operation_with_valid_options_data(self):
        session, live = _healthy_session()
        desk = session.desk_options_feed()
        rt = _runtime_with_options(desk)
        self.assertEqual(rt.start(NOW), TRADING)
        stop_sym = next(c.tradingsymbol for c in live.selection.selected if c.option_type == "CE")
        trace = rt.evaluate(now=NOW, stop=_stop(stop_sym), target=None)
        self.assertNotEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        status = rt.last_options_market_status()
        self.assertIsNotNone(status)
        self.assertTrue(status["allowed"])
        self.assertEqual(status["data_source"], "kite_options")
        self.assertIn("subscription_generation", status)
        self.assertTrue(status["subscriptions_restored"])
        self.assertTrue(status["data_healthy"])
        dash = mon.build_dashboard(rt, NOW)
        self.assertIsNotNone(dash.options_market)
        self.assertTrue(dash.options_market["allowed"])
        # Ensure secrets are not present in status payload.
        blob = str(status)
        for forbidden in ("access_token", "api_key", "password", "api_secret"):
            self.assertNotIn(forbidden, blob.lower())
        session.shutdown()

    def test_observability_status_dict_fields(self):
        session, live = _healthy_session()
        assessment = session.desk_options_feed().assess(NOW)
        payload = assessment.to_status_dict()
        required = {
            "data_source",
            "underlying",
            "expiry",
            "selected_ce",
            "selected_pe",
            "snapshot_as_of",
            "snapshot_age_seconds",
            "subscription_generation",
            "connection_state",
            "subscriptions_restored",
            "data_healthy",
            "ce_fresh",
            "pe_fresh",
            "quote_quality_ok",
            "health_gate",
            "allowed",
            "reason_code",
            "reason_detail",
        }
        self.assertTrue(required.issubset(payload.keys()))
        session.shutdown()


if __name__ == "__main__":
    unittest.main()
