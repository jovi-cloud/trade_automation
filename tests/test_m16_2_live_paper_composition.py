"""M16.2 isolated tests: concrete live PAPER composition (mocked factories only).

Evidence class: mocked adapters + temp SQLite. NOT genuine live-market proof.
No Kite WebSocket, no secret loaders, no production Postgres, no broker orders.
"""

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

from src.desk_ops.cli import main
from src.desk_ops.config import DeskConfig, paper_live_data_config, synthetic_test_config
from src.desk_ops.feeds import SyntheticOptionsFeed
from src.desk_ops.live_paper_harness import build_harness
from src.desk_ops.live_paper_provider import (
    LivePaperComposeContext,
    LivePaperComposeError,
    LivePaperProviderFactories,
    OptionsProviderResult,
    build_collector_from_status_log,
    build_reconciliation_from_status,
    build_underlying_from_completed_bars,
    compose_live_paper_bundle,
    mocked_ready_factories,
)
from src.desk_ops.live_paper_runtime import BufferedUnderlyingFeed
from src.desk_ops.runtime import TRADING
from src.integrations.kite.nfo_instruments import resolve_index_instrument, validate_master_rows
from src.integrations.kite.option_selection import (
    SelectionConfig,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_live_feed import OptionsLiveFeed
from src.options_paper.service import ManualStop
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from tests.test_desk_ops import (
    BULL_CLOSES,
    CollectorFile,
    ReconSource,
    _bars,
    collector_status,
)
from tests.test_options_engine import NOW

_FOLDERS: list[tempfile.TemporaryDirectory] = []


def _path() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="m16_2_compose_", ignore_cleanup_errors=True)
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


class FakeTicker:
    MODE_FULL = "full"

    def subscribe(self, tokens):
        self.subscribed = list(tokens)

    def set_mode(self, mode, tokens):
        self.mode = (mode, list(tokens))

    def place_order(self, *a, **k):
        raise AssertionError("place_order must never be called")

    def connect(self, *a, **k):
        raise AssertionError("connect must not be called in M16.2 offline tests")


def _live_feed():
    master = validate_master_rows(_nfo_rows())
    index = resolve_index_instrument(_nse_rows())
    expiry = resolve_expiry(master.contracts, date(2030, 1, 4))
    interval = derive_strike_interval(master.contracts, expiry)
    config = SelectionConfig(max_quote_age_seconds=10)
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
    )


def _ingest_full(feed: OptionsLiveFeed, at=NOW):
    feed.restore_subscriptions(FakeTicker())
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
    feed.ingest_packets(packets, received_at=at)


def _underlying():
    return build_underlying_from_completed_bars(
        _bars(BULL_CLOSES, end=NOW),
        max_age_seconds=120,
    )


def _stop_for(feed: OptionsLiveFeed):
    ce = min(
        (c for c in feed.selection.selected if c.option_type == "CE"),
        key=lambda c: abs(c.strike - Decimal("22180")),
    )
    return ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, ce.tradingsymbol), ce


def _collector():
    c = CollectorFile()
    c.append("status", collector_status(), NOW)
    return c


def _ready_parts():
    live = _live_feed()
    _ingest_full(live)
    stop, _ = _stop_for(live)
    return live, stop


def _unload():
    for name in list(sys.modules):
        if name.startswith("src.integrations.kite") or name in {
            "src.desk_ops.kite_live_source",
            "src.desk_ops.live_paper_runtime",
            "src.desk_ops.live_paper_harness",
            "src.desk_ops.live_paper_provider",
            "src.desk_ops.live_paper_operator",
            "src.desk_ops.options_feed_session",
            "src.desk_ops.options_market_gate",
        }:
            del sys.modules[name]


class M162LivePaperCompositionTests(unittest.TestCase):
    """Mocked composition only — not live Kite evidence."""

    @classmethod
    def tearDownClass(cls):
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()
        _unload()

    def test_01_concrete_bundle_construction_mocked(self):
        live, stop = _ready_parts()
        factories = mocked_ready_factories(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            config=paper_live_data_config(),
        )
        result = compose_live_paper_bundle(
            LivePaperComposeContext(clock_start=NOW, config=paper_live_data_config()),
            factories,
        )
        self.assertEqual(result.config.environment, "PAPER_LIVE_DATA")
        self.assertIs(result.bundle.live_feed, live)
        self.assertIsNotNone(result.bundle.underlying)
        self.assertIsNotNone(result.bundle.collector)
        self.assertIsNotNone(result.bundle.reconciliation)

    def test_02_missing_kite_provider_refusal(self):
        stop = ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, "X")
        factories = mocked_ready_factories(
            live_feed=None,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            config=paper_live_data_config(),
        )
        with self.assertRaises(LivePaperComposeError) as ctx:
            compose_live_paper_bundle(
                LivePaperComposeContext(clock_start=NOW),
                factories,
            )
        self.assertIn("kite_options_provider_unavailable", str(ctx.exception))

    def test_03_missing_underlying_provider_refusal(self):
        live, stop = _ready_parts()
        factories = mocked_ready_factories(
            live_feed=live,
            underlying=None,
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            config=paper_live_data_config(),
        )
        with self.assertRaises(LivePaperComposeError) as ctx:
            compose_live_paper_bundle(
                LivePaperComposeContext(clock_start=NOW),
                factories,
            )
        self.assertIn("underlying_provider_unavailable", str(ctx.exception))
        with self.assertRaises(LivePaperComposeError):
            build_underlying_from_completed_bars(None, max_age_seconds=120)
        with self.assertRaises(LivePaperComposeError):
            build_underlying_from_completed_bars((), max_age_seconds=120)

    def test_04_invalid_owner_configuration_refusal(self):
        live, stop = _ready_parts()
        factories = mocked_ready_factories(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            config=synthetic_test_config(),
        )
        with self.assertRaises(LivePaperComposeError):
            compose_live_paper_bundle(
                LivePaperComposeContext(clock_start=NOW),
                factories,
            )
        factories2 = mocked_ready_factories(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            config=DeskConfig(environment="PAPER_LIVE_DATA"),
        )
        with self.assertRaises(LivePaperComposeError):
            compose_live_paper_bundle(
                LivePaperComposeContext(clock_start=NOW),
                factories2,
            )

    def test_05_missing_collector_or_reconciliation_refusal(self):
        live, stop = _ready_parts()
        for kwargs, needle in (
            (
                dict(
                    live_feed=live,
                    underlying=_underlying(),
                    collector=None,
                    reconciliation=ReconSource(),
                    stop=stop,
                    config=paper_live_data_config(),
                ),
                "collector_provider_unavailable",
            ),
            (
                dict(
                    live_feed=live,
                    underlying=_underlying(),
                    collector=_collector(),
                    reconciliation=None,
                    stop=stop,
                    config=paper_live_data_config(),
                ),
                "reconciliation_provider_unavailable",
            ),
        ):
            with self.assertRaises(LivePaperComposeError) as ctx:
                compose_live_paper_bundle(
                    LivePaperComposeContext(clock_start=NOW),
                    mocked_ready_factories(**kwargs),
                )
            self.assertIn(needle, str(ctx.exception))

    def test_06_failed_preflight_prevents_runtime_start(self):
        live, stop = _ready_parts()
        empty = BufferedUnderlyingFeed(max_age_seconds=120)
        result = compose_live_paper_bundle(
            LivePaperComposeContext(clock_start=NOW),
            mocked_ready_factories(
                live_feed=live,
                underlying=empty,
                collector=_collector(),
                reconciliation=ReconSource(),
                stop=stop,
                config=paper_live_data_config(),
            ),
        )
        harness = build_harness(result.config, result.bundle)
        report = harness.preflight(NOW)
        self.assertFalse(report.ok)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        with self.assertRaises(Exception):
            harness.start(journal=repo, recovery=recovery, now=NOW)

    @unittest.skip("M3 data compliance: Kite live data may not enter PAPER; refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation")
    def test_07_successful_preflight_starts_runtime(self):
        live, stop = _ready_parts()
        result = compose_live_paper_bundle(
            LivePaperComposeContext(clock_start=NOW, session_end=NOW + timedelta(seconds=1)),
            mocked_ready_factories(
                live_feed=live,
                underlying=_underlying(),
                collector=_collector(),
                reconciliation=ReconSource(),
                stop=stop,
                config=paper_live_data_config(),
            ),
        )
        harness = build_harness(result.config, result.bundle)
        self.assertTrue(harness.preflight(NOW).ok)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        assembly, report = harness.start(journal=repo, recovery=recovery, now=NOW)
        self.assertTrue(report.ok)
        self.assertEqual(assembly.controller.state, "RUNNING")
        harness.shutdown(crashed=False)

    def test_08_no_synthetic_data_fallback(self):
        stop = ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, "X")
        with self.assertRaises(LivePaperComposeError) as ctx:
            compose_live_paper_bundle(
                LivePaperComposeContext(clock_start=NOW),
                mocked_ready_factories(
                    live_feed=SyntheticOptionsFeed(()),
                    underlying=_underlying(),
                    collector=_collector(),
                    reconciliation=ReconSource(),
                    stop=stop,
                    config=paper_live_data_config(),
                ),
            )
        self.assertIn("synthetic", str(ctx.exception).lower())

    def test_09_subscription_and_feed_health_enforcement(self):
        live = _live_feed()  # no restore/ingest
        stop, _ = _stop_for(live)
        result = compose_live_paper_bundle(
            LivePaperComposeContext(clock_start=NOW),
            mocked_ready_factories(
                live_feed=live,
                underlying=_underlying(),
                collector=_collector(),
                reconciliation=ReconSource(),
                stop=stop,
                config=paper_live_data_config(),
            ),
        )
        harness = build_harness(result.config, result.bundle)
        report = harness.preflight(NOW)
        self.assertFalse(report.admissions_ready)
        gate = next(c for c in report.checks if c.name == "options_market_gate")
        self.assertFalse(gate.ok)

    @unittest.skip("M3 data compliance: Kite live data may not enter PAPER; refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation")
    def test_10_reconnect_requires_fresh_data_before_admissions(self):
        live, stop = _ready_parts()
        live.mark_disconnected(reason="test_disconnect")
        live.begin_reconnect()
        self.assertTrue(live.complete_reconnect(FakeTicker()))
        # Restored subscriptions but no fresh quotes after reconnect.
        result = compose_live_paper_bundle(
            LivePaperComposeContext(clock_start=NOW),
            mocked_ready_factories(
                live_feed=live,
                underlying=_underlying(),
                collector=_collector(),
                reconciliation=ReconSource(),
                stop=stop,
                config=paper_live_data_config(),
            ),
        )
        harness = build_harness(result.config, result.bundle)
        report = harness.preflight(NOW)
        self.assertFalse(report.admissions_ready)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        assembly, started = harness.start(journal=repo, recovery=recovery, now=NOW)
        self.assertNotEqual(assembly.runtime.state, TRADING)
        assessment = assembly.runtime.options.assess(NOW)
        self.assertFalse(assessment.allowed)
        harness.shutdown(crashed=False)

    @unittest.skip("M3 data compliance: Kite live data may not enter PAPER; refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation")
    def test_11_runtime_ownership_and_clean_shutdown(self):
        live, stop = _ready_parts()
        result = compose_live_paper_bundle(
            LivePaperComposeContext(clock_start=NOW),
            mocked_ready_factories(
                live_feed=live,
                underlying=_underlying(),
                collector=_collector(),
                reconciliation=ReconSource(),
                stop=stop,
                config=paper_live_data_config(),
            ),
        )
        harness = build_harness(result.config, result.bundle)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        assembly, _ = harness.start(journal=repo, recovery=recovery, now=NOW)
        self.assertTrue(harness.ownership_established)
        harness.shutdown(crashed=False)
        self.assertFalse(harness.ownership_established)
        self.assertIsNone(harness.assembly)
        harness.shutdown(crashed=False)

    def test_12_paper_only_execution(self):
        live, stop = _ready_parts()
        result = compose_live_paper_bundle(
            LivePaperComposeContext(clock_start=NOW),
            mocked_ready_factories(
                live_feed=live,
                underlying=_underlying(),
                collector=_collector(),
                reconciliation=ReconSource(),
                stop=stop,
                config=paper_live_data_config(),
            ),
        )
        self.assertEqual(result.config.environment, "PAPER_LIVE_DATA")
        self.assertNotEqual(result.config.environment, "LIVE")

    @unittest.skip("M3 data compliance: Kite live data may not enter PAPER; refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation")
    def test_13_no_broker_order_calls(self):
        live, stop = _ready_parts()
        ticker = FakeTicker()
        factories = mocked_ready_factories(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            config=paper_live_data_config(),
            ticker=ticker,
        )
        result = compose_live_paper_bundle(
            LivePaperComposeContext(clock_start=NOW, session_end=NOW),
            factories,
        )
        harness = build_harness(result.config, result.bundle)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        assembly, _ = harness.start(journal=repo, recovery=recovery, now=NOW)
        assembly.controller.step()
        harness.shutdown(crashed=False)

    def test_14_cli_startup_with_mocked_provider_factories(self):
        """Operator path: factories compose bundle — no manual LivePaperDeps injection."""
        live, stop = _ready_parts()
        factories = mocked_ready_factories(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            config=paper_live_data_config(),
            ticker=FakeTicker(),
        )
        path = _path()
        compose_ctx = LivePaperComposeContext(
            clock_start=NOW,
            config=paper_live_data_config(),
            stop=stop,
            session_end=NOW + timedelta(seconds=2),
            clock_step=timedelta(seconds=1),
        )
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(
                [
                    "--continuous",
                    "--kite-live",
                    "--confirm-live-market-data-paper",
                    "--paper-journal",
                    str(path),
                ],
                config=paper_live_data_config(),
                live_paper_factories=factories,
                live_paper_compose_context=compose_ctx,
                now=NOW,
                stop=stop,
            )
        text = buf.getvalue()
        self.assertEqual(code, 2)
        self.assertIn("status=REJECTED reason=kite_live_data_paper_prohibited", text)
        self.assertIn("orders_placed=0", text)
        self.assertNotIn("access_token", text.lower())
        self.assertFalse(path.exists())

    def test_15_status_reconciliation_and_collector_helpers(self):
        folder = tempfile.TemporaryDirectory(prefix="m16_2_collector_", ignore_cleanup_errors=True)
        _FOLDERS.append(folder)
        log = Path(folder.name) / "status.jsonl"
        # Missing log refuses in production default path; helper constructs source once present.
        c = CollectorFile()
        c.append("status", collector_status(), NOW)
        source = build_collector_from_status_log(c.path, process_alive=lambda: True)
        self.assertIsNotNone(source)
        recon = build_reconciliation_from_status(session_expired=True)
        status = recon.status()
        self.assertTrue(status.session_expired)


if __name__ == "__main__":
    unittest.main()
