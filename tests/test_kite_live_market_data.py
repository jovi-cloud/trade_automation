"""Isolated mocked tests for Kite live NIFTY options market-data (no credentials)."""

from __future__ import annotations

import gc
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.cli import main
from src.desk_ops.continuous import ContinuousSession, DEGRADED, RUNNING, STOPPED
from src.desk_ops.kite_live_source import KiteLiveObservationSource
from src.desk_ops.replay import ReplayClock, entry_stop, entry_target, prepare_runtime
from src.integrations.kite.nfo_instruments import (
    InstrumentSelectionError,
    resolve_index_instrument,
    token_to_contract_map,
    validate_master_rows,
)
from src.integrations.kite.option_quotes import (
    ORIGIN_KITE_LIVE,
    book_verdict,
    extract_index_observation,
    extract_option_quote,
    freshness_verdict,
    to_market_observation,
)
from src.integrations.kite.option_selection import (
    STATUS_FAILED_CLOSED,
    SelectionConfig,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_live_feed import (
    FEED_CONNECTED,
    FEED_DEGRADED,
    FEED_DISCONNECTED,
    OptionsLiveFeed,
)
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2030, 1, 4, 10, 0, tzinfo=IST)
_FOLDERS: list[tempfile.TemporaryDirectory] = []


def _path() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="kite_live_", ignore_cleanup_errors=True)
    _FOLDERS.append(folder)
    return Path(folder.name) / "paper.sqlite"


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
            rows.append(
                _option_row(
                    token,
                    f"NIFTY30JAN{strike}{opt}",
                    opt,
                    strike,
                )
            )
    rows.append(
        _option_row(999001, "BANKNIFTY30JAN50000CE", "CE", 50000)
        | {"name": "BANKNIFTY"}
    )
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


def _feed(anchor=Decimal("22180")):
    master = validate_master_rows(_nfo_rows())
    index = resolve_index_instrument(_nse_rows())
    expiry = resolve_expiry(master.contracts, date(2030, 1, 4))
    interval = derive_strike_interval(master.contracts, expiry)
    selection = select_window(
        master.contracts,
        expiry=expiry,
        anchor=anchor,
        interval=interval,
    )
    return OptionsLiveFeed(
        index=index,
        contracts=master.contracts,
        selection=selection,
        config=SelectionConfig(),
    )


def _unload_kite_modules() -> None:
    """Keep subsequent desk_ops isolation checks free of kite imports from this file."""
    for name in list(sys.modules):
        if name == "src.desk_ops.kite_live_source" or name.startswith("src.integrations.kite"):
            del sys.modules[name]


class InstrumentMasterTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()

    def test_instrument_master_parsing_and_nifty_filter(self):
        master = validate_master_rows(_nfo_rows())
        self.assertGreater(master.nifty_option_rows, 0)
        self.assertEqual(master.other_underlying_option_rows, 1)
        self.assertTrue(all(c.tradingsymbol.startswith("NIFTY") for c in master.contracts))
        self.assertTrue(all(c.option_type in ("CE", "PE") for c in master.contracts))
        self.assertTrue(all(c.exchange == "NFO" for c in master.contracts))

    def test_nifty_index_identification(self):
        index = resolve_index_instrument(_nse_rows())
        self.assertEqual(index.tradingsymbol, "NIFTY 50")
        self.assertEqual(index.exchange, "NSE")
        self.assertEqual(index.instrument_token, 256265)
        self.assertEqual(index.contract_id, "NSE:NIFTY 50")

    def test_expiry_and_strike_selection(self):
        master = validate_master_rows(_nfo_rows())
        expiry = resolve_expiry(master.contracts, date(2030, 1, 4))
        self.assertEqual(expiry, date(2030, 1, 9))
        interval = derive_strike_interval(master.contracts, expiry)
        self.assertEqual(interval, Decimal("50"))
        window = select_window(
            master.contracts,
            expiry=expiry,
            anchor=Decimal("22180"),
            interval=interval,
        )
        self.assertEqual(window.atm_strike, Decimal("22200"))
        self.assertEqual(len(window.selected), 42)
        self.assertEqual({c.option_type for c in window.selected}, {"CE", "PE"})

    def test_contract_identity_and_token_mapping(self):
        master = validate_master_rows(_nfo_rows())
        mapping = token_to_contract_map(master.contracts[:4])
        for token, contract in mapping.items():
            self.assertEqual(contract.instrument_token, token)
            self.assertTrue(contract.contract_id.startswith("NFO:"))
            self.assertIn(contract.tradingsymbol, contract.contract_id)

    def test_atm_missing_fails_closed(self):
        rows = [
            _option_row(1, "NIFTY30JAN22100CE", "CE", 22100),
            # PE missing at ATM
            _option_row(2, "NIFTY30JAN22050CE", "CE", 22050),
            _option_row(3, "NIFTY30JAN22050PE", "PE", 22050),
            _option_row(4, "NIFTY30JAN22150CE", "CE", 22150),
            _option_row(5, "NIFTY30JAN22150PE", "PE", 22150),
        ]
        master = validate_master_rows(rows)
        expiry = resolve_expiry(master.contracts, date(2030, 1, 4))
        interval = derive_strike_interval(master.contracts, expiry)
        window = select_window(
            master.contracts,
            expiry=expiry,
            anchor=Decimal("22100"),
            interval=interval,
            config=SelectionConfig(strike_steps_each_side=1),
        )
        self.assertEqual(window.status, STATUS_FAILED_CLOSED)
        self.assertIn("ATM_CONTRACT_MISSING", window.reason or "")


class QuoteNormalizationTests(unittest.TestCase):
    def test_index_and_option_packet_normalization(self):
        index = extract_index_observation(
            _index_packet(256265, 22180, NOW),
            received_at=NOW,
            expected_token=256265,
        )
        self.assertEqual(index.last_price, Decimal("22180"))
        self.assertEqual(index.exchange_timestamp, NOW)
        self.assertEqual(index.received_at, NOW)

        quote = extract_option_quote(
            _option_packet(100001, "50.00", "50.10", 50.07, NOW),
            received_at=NOW + timedelta(seconds=1),
        )
        self.assertEqual(quote.bid, Decimal("50.00"))
        self.assertEqual(quote.ask, Decimal("50.10"))
        self.assertEqual(quote.last_price, Decimal("50.07"))
        self.assertNotEqual(quote.last_price, (quote.bid + quote.ask) / 2)
        self.assertEqual(quote.exchange_timestamp, NOW)
        self.assertEqual(quote.received_at, NOW + timedelta(seconds=1))
        self.assertEqual(quote.open_interest, 1200)
        self.assertIsNone(book_verdict(quote.bid, quote.ask))

    def test_bid_ask_ltp_separation_and_book_rules(self):
        self.assertEqual(book_verdict(None, Decimal("1")), "BID_MISSING")
        self.assertEqual(book_verdict(Decimal("1"), None), "ASK_MISSING")
        self.assertEqual(book_verdict(Decimal("0"), Decimal("1")), "BID_NON_POSITIVE")
        self.assertEqual(book_verdict(Decimal("2"), Decimal("1")), "CROSSED_BOOK")

    def test_stale_and_invalid_observations_rejected(self):
        self.assertEqual(
            freshness_verdict(NOW - timedelta(seconds=20), NOW, NOW, 15),
            "STALE_EXCHANGE_TIME",
        )
        self.assertEqual(
            freshness_verdict(None, NOW, NOW, 15),
            "EXCHANGE_TIMESTAMP_MISSING",
        )

    def test_market_observation_origin_is_kite_live(self):
        feed = _feed()
        contract = feed.selection.selected[0]
        quote = extract_option_quote(
            _option_packet(contract.instrument_token, "50.00", "50.10", 50.05, NOW),
            received_at=NOW,
        )
        observation = to_market_observation(
            contract=contract,
            quote=quote,
            spot=Decimal("22180"),
            index=feed.index,
        )
        self.assertEqual(observation.origin, ORIGIN_KITE_LIVE)
        self.assertEqual(observation.bid, Decimal("50.00"))
        self.assertEqual(observation.ask, Decimal("50.10"))
        self.assertEqual(observation.last_price, Decimal("50.05"))
        self.assertEqual(observation.premium, Decimal("50.05"))


class LiveFeedBehaviourTests(unittest.TestCase):
    def test_duplicate_and_out_of_order_rejected(self):
        feed = _feed()
        contract = next(c for c in feed.selection.selected if c.option_type == "CE")
        first = _option_packet(contract.instrument_token, "50.00", "50.10", 50.05, NOW)
        second = _option_packet(
            contract.instrument_token, "51.00", "51.10", 51.05, NOW - timedelta(seconds=1)
        )
        feed.mark_connected(subscribed=feed.subscription_tokens())
        rejected = feed.ingest_packets([_index_packet(256265, 22180, NOW), first], received_at=NOW)
        self.assertEqual(rejected, [])
        rejected = feed.ingest_packets([second], received_at=NOW + timedelta(seconds=1))
        self.assertIn("OUT_OF_ORDER", rejected)
        rejected = feed.ingest_packets([first], received_at=NOW + timedelta(seconds=2))
        self.assertIn("EXACT_DUPLICATE", rejected)

    def test_disconnect_and_subscription_restoration(self):
        class FakeTicker:
            MODE_FULL = "full"

            def __init__(self):
                self.subscribed = None
                self.mode = None

            def subscribe(self, tokens):
                self.subscribed = list(tokens)

            def set_mode(self, mode, tokens):
                self.mode = (mode, list(tokens))

        feed = _feed()
        ticker = FakeTicker()
        tokens = feed.restore_subscriptions(ticker)
        self.assertTrue(feed.connected)
        self.assertEqual(ticker.subscribed[0], 256265)
        self.assertEqual(len(tokens), 43)
        self.assertEqual(ticker.mode[0], "full")
        feed.mark_disconnected(reason="websocket_disconnect")
        self.assertEqual(feed.health(NOW).state, FEED_DISCONNECTED)
        feed.restore_subscriptions(ticker)
        self.assertEqual(feed.health(NOW).state, FEED_DEGRADED)  # connected but no index yet

    def test_expiry_token_refresh_handling(self):
        feed = _feed(anchor=Decimal("22180"))
        before = set(feed.selection.option_tokens())
        feed.refresh_selection(today=date(2030, 1, 4), anchor=Decimal("22300"))
        after = set(feed.selection.option_tokens())
        self.assertNotEqual(before, after)
        self.assertEqual(feed.selection.atm_strike, Decimal("22300"))

    @unittest.skip("M3 data compliance: Kite live observations may not enter a PAPER ContinuousSession; "
                   "refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation")
    def test_feed_failure_blocks_new_admissions_in_continuous(self):
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        feed = _feed()
        source = KiteLiveObservationSource(feed)
        # Build a tiny observation stream shape for runtime bars/options using synthetic contract fields.
        from src.desk_ops.replay import MarketObservation

        seed = MarketObservation(
            at=NOW,
            spot=Decimal("22180"),
            underlying_close=Decimal("22180"),
            bid=Decimal("50.00"),
            ask=Decimal("50.10"),
            premium=Decimal("50.05"),
            origin=ORIGIN_KITE_LIVE,
            symbol="NIFTY30JAN22100CE",
            option_type="CE",
            expiry=date(2030, 1, 9),
            strike=Decimal("22100"),
            lot_size=65,
            multiplier=Decimal("1"),
            tick_size=Decimal("0.05"),
            metadata_as_of=NOW,
            volume=5000,
        )
        with prepare_runtime((seed,), repository=repo, store=None) as runtime:
            controller = ContinuousSession(
                runtime=runtime,
                source=source,
                clock=ReplayClock(NOW, timedelta(seconds=1)),
                stop=entry_stop((seed,)),
                target=entry_target(),
                journal=repo,
                recovery=recovery,
                expected_origin=ORIGIN_KITE_LIVE,
            )
            controller.start(NOW)
            self.assertEqual(controller.state, RUNNING)
            # Disconnected feed: no admission.
            step = controller.step()
            self.assertIsNone(step)
            self.assertEqual(runtime.ledger.trade_count, 0)
            # Connect and ingest, then admit.
            feed.mark_connected(subscribed=feed.subscription_tokens())
            contract = next(
                c for c in feed.selection.selected if c.strike == Decimal("22200") and c.option_type == "CE"
            )
            feed.ingest_packets(
                [
                    _index_packet(256265, 22180, NOW),
                    _option_packet(contract.instrument_token, "50.00", "50.10", 50.05, NOW),
                ],
                received_at=NOW,
            )
            # Force observation emission through source
            admitted = None
            for _ in range(5):
                admitted = controller.step()
                if admitted is not None:
                    break
            self.assertIsNotNone(admitted)
            self.assertEqual(admitted.trace_status, "ADMITTED")
            open_id = runtime.ledger.open.trade_id
            feed.mark_disconnected(reason="websocket_disconnect")
            controller.degrade(reason="source_failure:disconnected")
            self.assertEqual(controller.state, DEGRADED)
            self.assertFalse(controller.admits_allowed)
            trade = repo.get_trade(open_id)
            self.assertEqual(trade["status"], "OPEN")
            self.assertIsNone(trade["exit_reason"])
            controller.request_stop()
            controller.shutdown(crashed=False)

    def test_no_broker_order_methods_invoked(self):
        feed = _feed()
        calls = []

        class OrderHuntingTicker:
            MODE_FULL = "full"

            def subscribe(self, tokens):
                calls.append(("subscribe", len(tokens)))

            def set_mode(self, mode, tokens):
                calls.append(("set_mode", mode))

            def place_order(self, *args, **kwargs):
                raise AssertionError("place_order must never be called")

        feed.restore_subscriptions(OrderHuntingTicker())
        feed.ingest_packets([_index_packet(256265, 22180, NOW)], received_at=NOW)
        self.assertEqual([name for name, *_ in calls], ["subscribe", "set_mode"])
        self.assertNotIn("place_order", [name for name, *_ in calls])

    def test_kite_live_cli_gate_does_not_claim_live_success(self):
        path = _path()
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["--continuous", "--kite-live", "--paper-journal", str(path)])
        text = buffer.getvalue()
        self.assertEqual(code, 2)
        self.assertIn("orders_placed=0", text)
        self.assertIn("kite=not-loaded", text)
        self.assertIn("status=REJECTED reason=kite_live_data_paper_prohibited", text)


class ZzKiteImportCleanupTests(unittest.TestCase):
    """Runs last so later desk_ops isolation checks do not see kite imports."""

    def test_unload_kite_modules_after_suite(self):
        _unload_kite_modules()
        self.assertNotIn("src.integrations.kite", sys.modules)
        self.assertNotIn("src.desk_ops.kite_live_source", sys.modules)


if __name__ == "__main__":
    unittest.main()
