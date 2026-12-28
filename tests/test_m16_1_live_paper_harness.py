"""M16.1 isolated tests: Live PAPER operator harness (mocked adapters only).

Evidence class: mocked live-source + temp SQLite. NOT genuine live-market proof.
No Kite WebSocket, no production Postgres, no secrets, no broker orders.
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
from src.desk_ops.live_paper_harness import (
    LivePaperComponentBundle,
    LivePaperHarnessError,
    LivePaperOperatorHarness,
    build_harness,
)
from src.desk_ops.live_paper_runtime import (
    BufferedUnderlyingFeed,
    LivePaperAssemblyError,
    LivePaperDeps,
)
from src.desk_ops.runtime import TRADING
from src.integrations.kite.nfo_instruments import resolve_index_instrument, validate_master_rows
from src.integrations.kite.option_selection import (
    SelectionConfig,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_live_feed import OptionsLiveFeed
from src.options_paper.service import ManualStop, TargetInput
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
    folder = tempfile.TemporaryDirectory(prefix="m16_1_harness_", ignore_cleanup_errors=True)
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
    feed = BufferedUnderlyingFeed(max_age_seconds=120)
    feed.push_completed_bars(_bars(BULL_CLOSES, end=NOW))
    return feed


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


def _healthy_bundle(**overrides) -> LivePaperComponentBundle:
    live = overrides.pop("live_feed", None)
    if live is None:
        live = _live_feed()
        _ingest_full(live)
    stop = overrides.pop("stop", None)
    if stop is None:
        stop, _ = _stop_for(live)
    base = dict(
        live_feed=live,
        underlying=overrides.pop("underlying", _underlying()),
        collector=overrides.pop("collector", _collector()),
        reconciliation=overrides.pop("reconciliation", ReconSource()),
        stop=stop,
        clock_start=overrides.pop("clock_start", NOW),
        target=overrides.pop("target", TargetInput(Decimal("60"), "SYNTHETIC_TEST")),
        session_end=overrides.pop("session_end", NOW + timedelta(seconds=2)),
        clock_step=overrides.pop("clock_step", timedelta(seconds=1)),
    )
    base.update(overrides)
    return LivePaperComponentBundle(**base)


def _unload():
    for name in list(sys.modules):
        if name.startswith("src.integrations.kite") or name in {
            "src.desk_ops.kite_live_source",
            "src.desk_ops.live_paper_runtime",
            "src.desk_ops.live_paper_harness",
            "src.desk_ops.options_feed_session",
            "src.desk_ops.options_market_gate",
        }:
            del sys.modules[name]


class M161LivePaperHarnessTests(unittest.TestCase):
    """Mocked integration only — not live Kite evidence."""

    @classmethod
    def tearDownClass(cls):
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()
        _unload()

    def test_01_successful_dependency_assembly(self):
        bundle = _healthy_bundle()
        harness = build_harness(paper_live_data_config(), bundle)
        deps = harness.build_deps()
        self.assertIsInstance(deps, LivePaperDeps)
        self.assertIs(deps.live_feed, bundle.live_feed)
        self.assertIs(deps.underlying, bundle.underlying)
        self.assertIs(deps.collector, bundle.collector)
        self.assertIs(deps.reconciliation, bundle.reconciliation)
        self.assertIs(deps.stop, bundle.stop)
        self.assertNotIsInstance(deps.live_feed, SyntheticOptionsFeed)

    def test_02_missing_kite_feed_refusal(self):
        live = _live_feed()
        stop, _ = _stop_for(live)
        with self.assertRaises((LivePaperAssemblyError, LivePaperHarnessError)):
            build_harness(
                paper_live_data_config(),
                LivePaperComponentBundle(
                    live_feed=None,  # type: ignore[arg-type]
                    underlying=_underlying(),
                    collector=_collector(),
                    reconciliation=ReconSource(),
                    stop=stop,
                    clock_start=NOW,
                ),
            )

    def test_03_missing_underlying_bars_refusal(self):
        live = _live_feed()
        _ingest_full(live)
        stop, _ = _stop_for(live)
        empty = BufferedUnderlyingFeed(max_age_seconds=120)
        harness = build_harness(
            paper_live_data_config(),
            LivePaperComponentBundle(
                live_feed=live,
                underlying=empty,
                collector=_collector(),
                reconciliation=ReconSource(),
                stop=stop,
                clock_start=NOW,
            ),
        )
        report = harness.preflight(NOW)
        self.assertFalse(report.ok)
        self.assertTrue(any(c.name == "underlying_fresh" and not c.ok for c in report.checks))
        self.assertIn("underlying_fresh", report.reason or "")

    def test_04_invalid_owner_configuration_refusal(self):
        with self.assertRaises((LivePaperAssemblyError, LivePaperHarnessError)):
            build_harness(synthetic_test_config(), _healthy_bundle())
        with self.assertRaises((LivePaperAssemblyError, LivePaperHarnessError)):
            build_harness(
                DeskConfig(environment="PAPER_LIVE_DATA"),
                _healthy_bundle(),
            )

    def test_05_unhealthy_collector_refusal(self):
        live = _live_feed()
        _ingest_full(live)
        stop, _ = _stop_for(live)
        bad = CollectorFile()  # no healthy status
        harness = build_harness(
            paper_live_data_config(),
            LivePaperComponentBundle(
                live_feed=live,
                underlying=_underlying(),
                collector=bad,
                reconciliation=ReconSource(),
                stop=stop,
                clock_start=NOW,
            ),
        )
        report = harness.preflight(NOW)
        self.assertFalse(report.ok)
        self.assertTrue(any(c.name == "collector_health" and not c.ok for c in report.checks))

    def test_06_failed_reconciliation_refusal(self):
        live = _live_feed()
        _ingest_full(live)
        stop, _ = _stop_for(live)
        harness = build_harness(
            paper_live_data_config(),
            LivePaperComponentBundle(
                live_feed=live,
                underlying=_underlying(),
                collector=_collector(),
                reconciliation=ReconSource(session_expired=True),
                stop=stop,
                clock_start=NOW,
            ),
        )
        report = harness.preflight(NOW)
        self.assertFalse(report.ok)
        self.assertTrue(
            any(c.name == "reconciliation_health" and not c.ok for c in report.checks)
        )

    @unittest.skip("M3 data compliance: Kite live data may not enter PAPER; refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation")
    def test_07_stale_options_data_refusal(self):
        live = _live_feed()
        stale_at = NOW - timedelta(minutes=30)
        _ingest_full(live, at=stale_at)
        stop, _ = _stop_for(live)
        harness = build_harness(
            paper_live_data_config(),
            LivePaperComponentBundle(
                live_feed=live,
                underlying=_underlying(),
                collector=_collector(),
                reconciliation=ReconSource(),
                stop=stop,
                clock_start=NOW,
            ),
        )
        report = harness.preflight(NOW)
        # Soft: engine may start MONITOR_ONLY; admissions must not be ready.
        gate = next(c for c in report.checks if c.name == "options_market_gate")
        self.assertFalse(gate.ok)
        self.assertEqual(gate.severity, "SOFT")
        self.assertFalse(report.admissions_ready)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        assembly, started = harness.start(journal=repo, recovery=recovery, now=NOW)
        self.assertFalse(started.admissions_ready)
        self.assertNotEqual(assembly.runtime.state, TRADING)
        harness.shutdown(crashed=False)

    def test_08_successful_preflight(self):
        harness = build_harness(paper_live_data_config(), _healthy_bundle())
        report = harness.preflight(NOW)
        self.assertTrue(report.ok)
        self.assertTrue(report.passed)
        self.assertTrue(report.admissions_ready)
        self.assertIsNone(report.reason)
        self.assertEqual(len(report.hard_failures), 0)

    def test_09_no_synthetic_fallback(self):
        with self.assertRaises((LivePaperAssemblyError, LivePaperHarnessError)):
            build_harness(
                paper_live_data_config(),
                LivePaperComponentBundle(
                    live_feed=SyntheticOptionsFeed(()),
                    underlying=_underlying(),
                    collector=_collector(),
                    reconciliation=ReconSource(),
                    stop=ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, "X"),
                    clock_start=NOW,
                ),
            )

    @unittest.skip("M3 data compliance: Kite live data may not enter PAPER; refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation")
    def test_10_runtime_startup_and_shutdown_ownership(self):
        harness = build_harness(paper_live_data_config(), _healthy_bundle())
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        self.assertFalse(harness.ownership_established)
        assembly, report = harness.start(journal=repo, recovery=recovery, now=NOW)
        self.assertTrue(report.ok)
        self.assertTrue(harness.ownership_established)
        self.assertIs(harness.assembly, assembly)
        self.assertEqual(assembly.controller.state, "RUNNING")
        harness.shutdown(crashed=False)
        self.assertFalse(harness.ownership_established)
        self.assertIsNone(harness.assembly)
        self.assertIn(assembly.controller.state, ("STOPPED", "FAILED", "RUNNING"))
        # Idempotent second shutdown
        harness.shutdown(crashed=False)

    @unittest.skip("M3 data compliance: Kite live data may not enter PAPER; refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation")
    def test_11_paper_only_execution(self):
        harness = build_harness(paper_live_data_config(), _healthy_bundle())
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        assembly, _ = harness.start(journal=repo, recovery=recovery, now=NOW)
        self.assertEqual(assembly.config.environment, "PAPER_LIVE_DATA")
        self.assertNotEqual(assembly.config.environment, "LIVE")
        harness.shutdown(crashed=False)

    @unittest.skip("M3 data compliance: Kite live data may not enter PAPER; refusal covered by tests/test_m3_kite_data_compliance.py::KiteDataNeverReachesPaperOrSimulation")
    def test_12_no_broker_order_calls(self):
        live = _live_feed()
        ticker = FakeTicker()
        live.restore_subscriptions(ticker)
        _ingest_full(live)
        stop, _ = _stop_for(live)
        bundle = LivePaperComponentBundle(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            clock_start=NOW,
            session_end=NOW + timedelta(seconds=1),
            ticker=ticker,
        )
        harness = build_harness(paper_live_data_config(), bundle)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        assembly, _ = harness.start(journal=repo, recovery=recovery, now=NOW)
        assembly.controller.step()
        harness.shutdown(crashed=False)
        # FakeTicker.place_order would raise if invoked

    def test_13_cli_harness_bundle_path(self):
        path = _path()
        bundle = _healthy_bundle()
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
                live_paper_bundle=bundle,
            )
        text = buf.getvalue()
        self.assertEqual(code, 2)
        self.assertIn("status=REJECTED reason=kite_live_data_paper_prohibited", text)
        self.assertIn("orders_placed=0", text)
        self.assertFalse(path.exists())

    def test_14_cli_confirm_without_injection_still_refuses(self):
        path = _path()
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
            )
        text = buf.getvalue()
        self.assertEqual(code, 2)
        self.assertIn("status=REJECTED reason=kite_live_data_paper_prohibited", text)
        self.assertIn("orders_placed=0", text)


if __name__ == "__main__":
    unittest.main()
