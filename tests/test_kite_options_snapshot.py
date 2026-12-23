"""Focused mocked tests for O4-approved multiplier and KiteOptionsFeed.snapshot (S7)."""

from __future__ import annotations

import gc
import sys
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from src.desk_ops.feeds import FEED_CONNECTED, FEED_UNKNOWN, KiteOptionsFeed
from src.integrations.kite.nfo_instruments import (
    InstrumentSelectionError,
    resolve_index_instrument,
    validate_master_rows,
)
from src.integrations.kite.option_selection import (
    APPROVED_NIFTY_OPTIONS_MULTIPLIER,
    SelectionConfig,
    derive_strike_interval,
    require_approved_nifty_multiplier,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_chain_snapshot import (
    build_options_chain_snapshot,
    contract_metadata_for,
)
from src.integrations.kite.options_live_feed import OptionsLiveFeed
from src.operational_risk import option_sizing as sizing
from src.risk.config import TradeCosts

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


def _option_row(token, symbol, opt, strike, expiry="2030-01-09", lot_size=65):
    return {
        "instrument_token": token,
        "tradingsymbol": symbol,
        "name": "NIFTY",
        "instrument_type": opt,
        "exchange": "NFO",
        "segment": "NFO-OPT",
        "expiry": expiry,
        "strike": strike,
        "lot_size": lot_size,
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


def _feed(anchor=Decimal("22180"), config=None):
    master = validate_master_rows(_nfo_rows())
    index = resolve_index_instrument(_nse_rows())
    expiry = resolve_expiry(master.contracts, date(2030, 1, 4))
    interval = derive_strike_interval(master.contracts, expiry)
    selection = select_window(
        master.contracts,
        expiry=expiry,
        anchor=anchor,
        interval=interval,
        config=config or SelectionConfig(),
    )
    return OptionsLiveFeed(
        index=index,
        contracts=master.contracts,
        selection=selection,
        config=config or SelectionConfig(),
    )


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
    rejected = feed.ingest_packets(packets, received_at=at)
    return rejected


def _unload_kite_modules() -> None:
    for name in list(sys.modules):
        if name.startswith("src.integrations.kite") or name == "src.desk_ops.kite_live_source":
            del sys.modules[name]


class ApprovedMultiplierTests(unittest.TestCase):
    def test_approved_multiplier_is_one(self):
        self.assertEqual(APPROVED_NIFTY_OPTIONS_MULTIPLIER, Decimal("1"))
        self.assertEqual(SelectionConfig().paper_multiplier, Decimal("1"))
        self.assertEqual(require_approved_nifty_multiplier(Decimal("1")), Decimal("1"))

    def test_invalid_multiplier_rejected(self):
        with self.assertRaises(ValueError):
            require_approved_nifty_multiplier(Decimal("65"))
        with self.assertRaises(ValueError):
            SelectionConfig(paper_multiplier=Decimal("65"))
        with self.assertRaises(ValueError):
            SelectionConfig(paper_multiplier=Decimal("0"))

    def test_quantity_is_lots_times_lot_size_not_double_counted(self):
        contract = sizing.ContractMetadata(
            symbol="NIFTY30JAN22200CE",
            underlying="NIFTY",
            option_type="CE",
            expiry=date(2030, 1, 9),
            strike=Decimal("22200"),
            lot_size=65,
            multiplier=APPROVED_NIFTY_OPTIONS_MULTIPLIER,
            tick_size=Decimal("0.05"),
            as_of=NOW,
        )
        quote = sizing.OptionQuote(
            symbol=contract.symbol,
            bid=Decimal("50.00"),
            ask=Decimal("50.10"),
            quote_time=NOW - timedelta(seconds=1),
            volume=5000,
            open_interest=1000,
        )
        decision = sizing.size_option_trade(
            candidate_id="c1",
            contract=contract,
            quote=quote,
            entry_premium=Decimal("50.05"),
            stop_premium=Decimal("45.00"),
            settings=sizing.RiskSettings(
                per_trade_risk=Decimal("5000.00"),
                daily_loss_ceiling=Decimal("15000.00"),
                max_trades_per_day=3,
                max_open_positions=1,
                max_exposure=Decimal("500000.00"),
                max_spread_pct=Decimal("2.00"),
                min_volume=100,
                max_quote_age_seconds=10,
                max_metadata_age_days=7,
            ),
            bounds=sizing.RiskSettingBounds(
                per_trade_risk=(Decimal("100"), Decimal("20000")),
                daily_loss_ceiling=(Decimal("100"), Decimal("50000")),
                max_trades_per_day=(1, 10),
                max_open_positions=(1, 5),
                max_exposure=(Decimal("1000"), Decimal("1000000")),
                max_spread_pct=(Decimal("0.1"), Decimal("5")),
                min_volume=(0, 100000),
                max_quote_age_seconds=(1, 60),
                max_metadata_age_days=(1, 30),
            ),
            now=NOW,
            trades_today=0,
            open_positions=0,
            daily_realized_loss=Decimal("0"),
            open_exposure=Decimal("0"),
            cost_per_lot=TradeCosts(Decimal("10"), Decimal("5")),
        )
        self.assertTrue(decision.approved, decision.reason_detail)
        self.assertEqual(decision.quantity, decision.lots * contract.lot_size)
        # P&L/exposure use quantity * multiplier once — not lot_size again via multiplier.
        delta = Decimal("50.05") - Decimal("45.00")
        expected_per_lot = (delta * Decimal(contract.lot_size) * Decimal("1")).quantize(Decimal("0.01"))
        self.assertEqual(
            decision.per_lot_worst_loss,
            (expected_per_lot + Decimal("15.00")).quantize(Decimal("0.01")),
        )
        doubled = (delta * Decimal(contract.lot_size) * Decimal(contract.lot_size)).quantize(
            Decimal("0.01")
        )
        self.assertNotEqual(expected_per_lot, doubled)


class SnapshotAdapterTests(unittest.TestCase):
    def test_snapshot_succeeds_with_full_mocked_window(self):
        feed = _feed()
        rejected = _ingest_full_window(feed)
        self.assertEqual(rejected, [])
        adapter = KiteOptionsFeed(feed)
        snap = adapter.snapshot(NOW)
        self.assertIsNotNone(snap.as_of)
        self.assertEqual(snap.spot, Decimal("22180"))
        self.assertEqual(len(snap.rows), 42)
        ce = [r for r in snap.rows if r.contract and r.contract.option_type == "CE"]
        pe = [r for r in snap.rows if r.contract and r.contract.option_type == "PE"]
        self.assertEqual(len(ce), 21)
        self.assertEqual(len(pe), 21)
        for row in snap.rows:
            self.assertEqual(row.contract.multiplier, Decimal("1"))
            self.assertEqual(row.contract.lot_size, 65)
            self.assertEqual(row.contract.underlying, "NIFTY")
            self.assertEqual(row.contract.expiry, date(2030, 1, 9))
            self.assertIsNotNone(row.quote)
            self.assertEqual(row.contract.symbol, row.quote.symbol)
        self.assertEqual(adapter.status(NOW).state, FEED_CONNECTED)

    def test_missing_option_quote_fails_closed(self):
        feed = _feed()
        feed.mark_connected(subscribed=feed.subscription_tokens())
        feed.ingest_packets([_index_packet(256265, 22180, NOW)], received_at=NOW)
        # Ingest all but one contract.
        missing = feed.selection.selected[0]
        for contract in feed.selection.selected[1:]:
            feed.ingest_packets(
                [_option_packet(contract.instrument_token, "50.00", "50.10", 50.05, NOW)],
                received_at=NOW,
            )
        snap = KiteOptionsFeed(feed).snapshot(NOW)
        self.assertIsNone(snap.as_of)
        self.assertEqual(snap.rows, ())
        self.assertNotIn(missing.instrument_token, feed._quotes)

    def test_stale_quote_fails_closed(self):
        feed = _feed()
        _ingest_full_window(feed, at=NOW - timedelta(seconds=60))
        snap = KiteOptionsFeed(feed).snapshot(NOW)
        self.assertIsNone(snap.as_of)
        self.assertEqual(snap.rows, ())
        self.assertEqual(KiteOptionsFeed(feed).status(NOW).state, FEED_UNKNOWN)

    def test_invalid_lot_size_and_multiplier_fail_closed(self):
        feed = _feed()
        good = feed.selection.selected[0]
        with self.assertRaises(InstrumentSelectionError):
            contract_metadata_for(
                type(good)(
                    instrument_token=good.instrument_token,
                    tradingsymbol=good.tradingsymbol,
                    option_type=good.option_type,
                    expiry=good.expiry,
                    strike=good.strike,
                    lot_size=0,
                    tick_size=good.tick_size,
                    exchange=good.exchange,
                    segment=good.segment,
                ),
                as_of=NOW,
            )
        with self.assertRaises(InstrumentSelectionError):
            contract_metadata_for(good, as_of=NOW, multiplier=Decimal(good.lot_size))
        # Crossed / missing book via incomplete ingest fails closed at snapshot.
        feed.mark_connected(subscribed=feed.subscription_tokens())
        feed.ingest_packets([_index_packet(256265, 22180, NOW)], received_at=NOW)
        for contract in feed.selection.selected:
            feed.ingest_packets(
                [
                    {
                        "instrument_token": contract.instrument_token,
                        "last_price": 50.05,
                        "exchange_timestamp": NOW,
                        "mode": "full",
                        "depth": {"buy": [], "sell": []},
                    }
                ],
                received_at=NOW,
            )
        snap = KiteOptionsFeed(feed).snapshot(NOW)
        self.assertIsNone(snap.as_of)
        self.assertEqual(snap.rows, ())

    def test_ce_pe_identity_preserved(self):
        feed = _feed()
        _ingest_full_window(feed)
        snap = build_options_chain_snapshot(feed, NOW)
        for row in snap.rows:
            self.assertIn(row.contract.option_type, ("CE", "PE"))
            self.assertTrue(row.contract.symbol.endswith(row.contract.option_type))

    def test_unbound_and_disconnected_fail_closed(self):
        from src.desk_ops.feeds import FEED_DISCONNECTED

        unbound = KiteOptionsFeed()
        self.assertIsNone(unbound.snapshot(NOW).as_of)
        self.assertEqual(unbound.status(NOW).state, FEED_UNKNOWN)
        feed = _feed()
        adapter = KiteOptionsFeed(feed)
        self.assertIsNone(adapter.snapshot(NOW).as_of)
        # Bound but never connected: live health is DISCONNECTED; snapshot empty.
        self.assertEqual(adapter.status(NOW).state, FEED_DISCONNECTED)
        self.assertIsNone(adapter.snapshot(NOW).as_of)

    def test_snapshot_does_not_invoke_paper_or_orders(self):
        feed = _feed()
        _ingest_full_window(feed)
        with mock.patch("src.options_paper.service.OptionsPaperService") as paper:
            with mock.patch(
                "src.options_paper.sqlite_repository.SqliteOptionsPaperRepository"
            ) as journal:
                class OrderProbe:
                    def place_order(self, *a, **k):
                        raise AssertionError("place_order")

                    def orders(self, *a, **k):
                        raise AssertionError("orders")

                feed._ticker = OrderProbe()
                snap = KiteOptionsFeed(feed).snapshot(NOW)
        self.assertEqual(len(snap.rows), 42)
        paper.assert_not_called()
        journal.assert_not_called()


class ZzSnapshotImportCleanupTests(unittest.TestCase):
    def test_unload(self):
        _unload_kite_modules()
        gc.collect()
        self.assertNotIn("src.integrations.kite.options_chain_snapshot", sys.modules)


if __name__ == "__main__":
    unittest.main()
