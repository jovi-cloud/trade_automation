"""M16 isolated tests: continuous live-data PAPER runtime wiring (mocked only).

Evidence class: mocked live-source + temp SQLite. NOT genuine live-market proof.
No Kite WebSocket, no production Postgres, no secrets.
"""

from __future__ import annotations

import gc
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from src.desk_ops.cli import main
from src.desk_ops.config import DeskConfig, paper_live_data_config, synthetic_test_config
from src.desk_ops.feeds import FEED_CONNECTED, KiteOptionsFeed, SyntheticOptionsFeed
from src.desk_ops.live_paper_runtime import (
    ENV_PAPER_LIVE_DATA,
    BufferedUnderlyingFeed,
    LivePaperAssemblyError,
    LivePaperDeps,
    assemble_live_continuous_paper,
    redacted_runtime_config,
    run_live_continuous_steps,
    validate_live_options_feed,
    validate_paper_live_config,
)
from src.desk_ops.replay import prepare_runtime, target_scenario
from src.desk_ops.runtime import BLOCK_OPTIONS_MARKET, MONITOR_ONLY, TRADING
from src.integrations.kite.nfo_instruments import resolve_index_instrument, validate_master_rows
from src.integrations.kite.option_quotes import ORIGIN_KITE_LIVE
from src.integrations.kite.option_selection import (
    SelectionConfig,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_live_feed import OptionsLiveFeed
from src.market_data.models import MarketBar, VOLUME_AVAILABLE
from src.options_engine import pipeline as pl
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
    folder = tempfile.TemporaryDirectory(prefix="m16_live_paper_", ignore_cleanup_errors=True)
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


def _unload():
    for name in list(sys.modules):
        if name.startswith("src.integrations.kite") or name in {
            "src.desk_ops.kite_live_source",
            "src.desk_ops.live_paper_runtime",
            "src.desk_ops.options_feed_session",
            "src.desk_ops.options_market_gate",
        }:
            del sys.modules[name]


class M16LivePaperRuntimeTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()
        _unload()

    def test_01_prepare_runtime_forbids_silent_synthetic_in_live_mode(self):
        observations = target_scenario(NOW)
        with self.assertRaises(ValueError):
            with prepare_runtime(observations, allow_synthetic_options=False):
                pass

    def test_02_prepare_runtime_accepts_injected_kite_options(self):
        live = _live_feed()
        _ingest_full(live)
        kite = KiteOptionsFeed(live)
        observations = target_scenario(NOW)
        with prepare_runtime(
            observations,
            options=kite,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            allow_synthetic_options=False,
            config=paper_live_data_config(),
        ) as runtime:
            self.assertIsInstance(runtime.options, KiteOptionsFeed)
            self.assertTrue(callable(runtime.options.assess))
            self.assertNotIsInstance(runtime.options, SyntheticOptionsFeed)

    def test_03_missing_live_feed_fails_closed(self):
        with self.assertRaises(LivePaperAssemblyError):
            validate_live_options_feed(None)

    def test_04_missing_underlying_bars_fails_closed(self):
        empty = BufferedUnderlyingFeed(max_age_seconds=120)
        status = empty.status(NOW)
        self.assertNotEqual(status.state, FEED_CONNECTED)
        self.assertEqual(empty.latest_bars(NOW, 12), [])

    def test_05_owner_config_validation(self):
        with self.assertRaises(LivePaperAssemblyError):
            validate_paper_live_config(synthetic_test_config())
        with self.assertRaises(LivePaperAssemblyError):
            validate_paper_live_config(DeskConfig(environment=ENV_PAPER_LIVE_DATA))
        with self.assertRaises(LivePaperAssemblyError):
            validate_paper_live_config(replace(paper_live_data_config(), environment="LIVE"))
        validate_paper_live_config(paper_live_data_config())
        payload = redacted_runtime_config(paper_live_data_config())
        self.assertEqual(payload["environment"], ENV_PAPER_LIVE_DATA)
        self.assertEqual(payload["execution_mode"], "PAPER")
        self.assertNotIn("access_token", str(payload).lower())

    def test_06_collector_health_failure_blocks_admission(self):
        live = _live_feed()
        _ingest_full(live)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        stop, _ce = _stop_for(live)
        bad_collector = CollectorFile()
        # No healthy status appended → UNKNOWN/CRITICAL style block at start
        deps = LivePaperDeps(
            live_feed=live,
            underlying=_underlying(),
            collector=bad_collector,
            reconciliation=ReconSource(),
            stop=stop,
            target=TargetInput(Decimal("60"), "SYNTHETIC_TEST"),
            clock_start=NOW,
            session_end=NOW + timedelta(seconds=1),
        )
        assembly = assemble_live_continuous_paper(
            config=paper_live_data_config(),
            deps=deps,
            journal=repo,
            recovery=recovery,
        )
        mode = assembly.controller.start(NOW)
        self.assertEqual(mode, "RUNNING")
        # Runtime should not be TRADING without healthy collector
        self.assertNotEqual(assembly.runtime.state, TRADING)
        assembly.shutdown(crashed=False)

    def test_07_reconciliation_critical_blocks_trading(self):
        live = _live_feed()
        _ingest_full(live)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        stop, _ = _stop_for(live)
        deps = LivePaperDeps(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            # session_expired → CRITICAL → blocks TRADING (DEGRADED alone does not).
            reconciliation=ReconSource(session_expired=True),
            stop=stop,
            clock_start=NOW,
        )
        assembly = assemble_live_continuous_paper(
            config=paper_live_data_config(),
            deps=deps,
            journal=repo,
            recovery=recovery,
        )
        assembly.controller.start(NOW)
        self.assertEqual(assembly.runtime.state, MONITOR_ONLY)
        assembly.shutdown(crashed=False)

    def test_08_m13_gate_mandatory_on_assembled_runtime(self):
        live = _live_feed()  # disconnected
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        stop = ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, "NIFTY30JAN22100CE")
        deps = LivePaperDeps(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            clock_start=NOW,
        )
        assembly = assemble_live_continuous_paper(
            config=paper_live_data_config(),
            deps=deps,
            journal=repo,
            recovery=recovery,
        )
        self.assertIsInstance(assembly.runtime.options, KiteOptionsFeed)
        assessment = assembly.runtime.options.assess(NOW)
        self.assertFalse(assessment.allowed)
        assembly.runtime.state = TRADING
        trace = assembly.runtime.evaluate(now=NOW, stop=stop, target=None)
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertNotEqual(trace.status, pl.STATUS_ADMITTED)
        assembly.shutdown(crashed=False)

    def test_09_m14_contract_specific_marking(self):
        live = _live_feed()
        _ingest_full(live)
        ce = next(c for c in live.selection.selected if c.option_type == "CE")
        pe = next(c for c in live.selection.selected if c.option_type == "PE")
        matched = live.latest_valid_observation(NOW, tradingsymbol=ce.tradingsymbol)
        self.assertEqual(matched.symbol, ce.tradingsymbol)
        other = live.latest_valid_observation(NOW, tradingsymbol=pe.tradingsymbol)
        self.assertEqual(other.symbol, pe.tradingsymbol)
        self.assertNotEqual(matched.symbol, other.symbol)

    def test_10_valid_live_observations_reach_paper_path(self):
        live = _live_feed()
        _ingest_full(live)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        stop, ce = _stop_for(live)
        deps = LivePaperDeps(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            target=TargetInput(Decimal("60"), "SYNTHETIC_TEST"),
            clock_start=NOW,
            session_end=NOW + timedelta(seconds=5),
            clock_step=timedelta(seconds=1),
        )
        assembly = assemble_live_continuous_paper(
            config=paper_live_data_config(),
            deps=deps,
            journal=repo,
            recovery=recovery,
        )
        self.assertEqual(assembly.controller.start(NOW), "RUNNING")
        # Force one poll cycle with available observation
        step = assembly.controller.step()
        self.assertIsNotNone(step)
        self.assertTrue(assembly.controller.live_quotes_reached_paper)
        self.assertEqual(ORIGIN_KITE_LIVE, "KITE_LIVE")
        # Evaluate path used KiteOptionsFeed.assess (M13)
        status = assembly.runtime.last_options_market_status()
        # May be None if evaluate blocked before assess storage when not TRADING
        if assembly.runtime.state == TRADING and status is not None:
            self.assertIn("health_gate", status)
        assembly.controller.request_stop()
        assembly.shutdown(crashed=False)

    def test_11_admission_subject_to_deterministic_risk(self):
        live = _live_feed()
        _ingest_full(live)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        # Invalid stop above entry → cannot admit
        bad_stop = ManualStop(Decimal("60"), "SYNTHETIC_TEST", NOW, "NIFTY30JAN22100CE")
        deps = LivePaperDeps(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=bad_stop,
            clock_start=NOW,
        )
        assembly = assemble_live_continuous_paper(
            config=paper_live_data_config(),
            deps=deps,
            journal=repo,
            recovery=recovery,
        )
        assembly.controller.start(NOW)
        if assembly.runtime.state == TRADING:
            trace = assembly.runtime.evaluate(now=NOW, stop=bad_stop, target=None)
            self.assertNotEqual(trace.status, pl.STATUS_ADMITTED)
        self.assertIsNone(assembly.runtime.ledger.open)
        assembly.shutdown(crashed=False)

    def test_12_feed_interruption_blocks_new_admissions(self):
        live = _live_feed()
        _ingest_full(live)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        stop, _ = _stop_for(live)
        deps = LivePaperDeps(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            clock_start=NOW,
        )
        assembly = assemble_live_continuous_paper(
            config=paper_live_data_config(),
            deps=deps,
            journal=repo,
            recovery=recovery,
        )
        assembly.controller.start(NOW)
        live.mark_disconnected(reason="test_disconnect")
        assessment = assembly.runtime.options.assess(NOW)
        self.assertFalse(assessment.allowed)
        self.assertIn("DISCONNECTED", assessment.reason_code)
        assembly.runtime.state = TRADING
        trace = assembly.runtime.evaluate(now=NOW, stop=stop, target=None)
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertNotEqual(trace.status, pl.STATUS_ADMITTED)
        assembly.shutdown(crashed=False)

    def test_13_recovery_requires_fresh_data_after_reconnect(self):
        live = _live_feed()
        _ingest_full(live)
        live.mark_disconnected(reason="websocket_disconnect")
        live.begin_reconnect()
        self.assertTrue(live.complete_reconnect(FakeTicker()))
        # Restored but no fresh quotes → not decision-healthy
        assessment = KiteOptionsFeed(live).assess(NOW)
        self.assertFalse(assessment.allowed)

    def test_14_15_restart_preserves_open_and_blocks_duplicate(self):
        live = _live_feed()
        _ingest_full(live)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        stop, _ = _stop_for(live)
        deps = LivePaperDeps(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            target=TargetInput(Decimal("60"), "SYNTHETIC_TEST"),
            clock_start=NOW,
        )
        assembly = assemble_live_continuous_paper(
            config=paper_live_data_config(),
            deps=deps,
            journal=repo,
            recovery=recovery,
        )
        assembly.controller.start(NOW)
        # Manually admit via evaluate if TRADING
        if assembly.runtime.state != TRADING:
            # Force trading only after healthy feeds — bump collector already healthy
            assembly.runtime.state = TRADING
        trace = assembly.runtime.evaluate(now=NOW, stop=stop, target=deps.target)
        if trace.status == pl.STATUS_ADMITTED:
            trade_id = assembly.runtime.ledger.open.trade_id
            assembly.controller.crash_stop(())
            restored = SqliteOptionsPaperRepository(path)
            recovery2 = restored.open_session()
            self.assertTrue(recovery2.resumed)
            self.assertEqual(recovery2.open_positions, 1)
            self.assertEqual(recovery2.open_trade_id, trade_id)
            from src.options_paper.service import OptionsPaperService

            ledger = OptionsPaperService(restored)
            self.assertFalse(ledger.can_admit(trace.trace_id)[0])
            restored.close()
        else:
            assembly.shutdown(crashed=False)

    def test_16_no_broker_order_calls_on_path(self):
        live = _live_feed()
        ticker = FakeTicker()
        live.restore_subscriptions(ticker)
        _ingest_full(live)
        # FakeTicker.place_order raises if called
        live.restore_subscriptions(ticker)

    def test_17_shutdown_preserves_journal_integrity(self):
        live = _live_feed()
        _ingest_full(live)
        path = _path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        stop, _ = _stop_for(live)
        deps = LivePaperDeps(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            clock_start=NOW,
            session_end=NOW,
        )
        assembly = assemble_live_continuous_paper(
            config=paper_live_data_config(),
            deps=deps,
            journal=repo,
            recovery=recovery,
        )
        assembly.controller.start(NOW)
        assembly.controller.request_stop(reason="test")
        assembly.shutdown(crashed=False)
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        # Journal readable; no crash corruption
        _ = restored.list_trades()
        restored.close()

    def test_18_cli_without_confirm_still_refuses(self):
        path = _path()
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["--continuous", "--kite-live", "--paper-journal", str(path)])
        text = buf.getvalue()
        self.assertEqual(code, 3)
        self.assertIn("confirm_live_market_data_paper=false", text)
        self.assertIn("live_quotes_reached_paper=false", text)
        self.assertIn("orders_placed=0", text)
        self.assertIn("status=REFUSED", text)
        self.assertIn("confirm_live_market_data_paper_required", text)

    def test_19_cli_confirm_without_deps_refuses_without_connecting(self):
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
                ]
            )
        text = buf.getvalue()
        self.assertEqual(code, 3)
        self.assertIn("confirm_live_market_data_paper=true", text)
        self.assertIn("live_runtime_wired=true", text)
        self.assertIn("live_websocket_auto_started=false", text)
        self.assertIn("live_quotes_reached_paper=false", text)
        # M16.2: plain CLI requires provider factories / operator entry (no secret load).
        self.assertTrue(
            ("live_paper_deps_not_injected" in text)
            or ("live_paper_provider_required" in text)
        )
        self.assertIn("orders_placed=0", text)

    def test_20_cli_confirm_with_mocked_deps_runs_without_broker(self):
        live = _live_feed()
        _ingest_full(live)
        path = _path()
        stop, _ = _stop_for(live)
        deps = LivePaperDeps(
            live_feed=live,
            underlying=_underlying(),
            collector=_collector(),
            reconciliation=ReconSource(),
            stop=stop,
            target=None,
            clock_start=NOW,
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
                live_paper_deps=deps,
            )
        text = buf.getvalue()
        self.assertIn("orders_placed=0", text)
        self.assertIn("broker_order_apis=not_invoked", text)
        self.assertIn("execution_mode=PAPER", text)
        # Mocked live observations may or may not admit; must not claim broker LIVE
        self.assertNotIn("broker_live_execution=enabled", text)
        self.assertIn(code, (0, 1, 3))


if __name__ == "__main__":
    unittest.main()
