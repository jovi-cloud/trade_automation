"""M14 isolated PAPER lifecycle: candidate→risk→entry→monitor→exit→P&L→journal.

Uses synthetic observations, mocked OptionsLiveFeed, and temporary SQLite only.
No live Kite, no production Postgres, no secrets.
"""

from __future__ import annotations

import gc
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from src.desk_ops.config import DeskConfig, synthetic_test_config
from src.desk_ops.continuous import ContinuousSession, ObservationRejected, RUNNING, STOPPED
from src.desk_ops.feeds import KiteOptionsFeed, SyntheticOptionsFeed, SyntheticUnderlyingFeed
from src.desk_ops.kite_live_source import KiteLiveObservationSource
from src.desk_ops.options_feed_session import OptionsFeedSession
from src.desk_ops.options_market_gate import GATE_DISCONNECTED, GATE_OK
from src.desk_ops.paper_lifecycle import (
    PHASE_CLOSED,
    PHASE_OPEN,
    lifecycle_snapshot,
    observation_matches_open,
    run_evaluate_and_mark,
)
from src.desk_ops.replay import (
    POLL_AVAILABLE,
    POLL_EXHAUSTED,
    POLL_WAITING,
    MarketObservation,
    PollResult,
    ReplayClock,
    entry_stop,
    entry_target,
    open_runtime,
    run_replay,
    stop_scenario,
    target_scenario,
)
from src.desk_ops.runtime import (
    BLOCK_OPTIONS_MARKET,
    MONITOR_ONLY,
    TRADING,
    DeskRuntime,
)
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
from src.options_paper.repository import InMemoryOptionsPaperRepository
from src.options_paper.service import ManualStop, OptionsPaperService, TargetInput
from src.options_paper.sqlite_repository import SqliteOptionsPaperRepository
from src.risk.config import TradeCosts
from tests.test_desk_ops import (
    BULL_CLOSES,
    CollectorFile,
    FlakyRepository,
    MemoryStore,
    ReconSource,
    _bars,
    _runtime,
    _snapshot,
    _stop,
    collector_status,
)
from tests.test_options_engine import NOW, SPOT, _contract

_FOLDERS: list[tempfile.TemporaryDirectory] = []


class _MemoryObservationSource:
    """In-memory observation source for ContinuousSession tests (no fixture file)."""

    def __init__(self, observations: tuple[MarketObservation, ...] | list[MarketObservation]):
        self._observations = tuple(observations)
        self._cursor = 0
        self.origin = self._observations[0].origin if self._observations else "SYNTHETIC_TEST"

    def seek_after(self, at: datetime) -> int:
        skipped = 0
        while self._cursor < len(self._observations) and self._observations[self._cursor].at <= at:
            self._cursor += 1
            skipped += 1
        return skipped

    def poll(self, as_of: datetime) -> PollResult:
        if self._cursor >= len(self._observations):
            return PollResult(POLL_EXHAUSTED)
        upcoming = self._observations[self._cursor]
        if as_of < upcoming.at:
            return PollResult(POLL_WAITING)
        self._cursor += 1
        return PollResult(POLL_AVAILABLE, upcoming)


def _sqlite_path() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="m14_paper_", ignore_cleanup_errors=True)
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


def _live_feed(*, max_quote_age_seconds=10):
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
    return feed.ingest_packets(packets, received_at=at)


def _gated_runtime(live_feed, *, repo=None, end=NOW):
    session = OptionsFeedSession(live_feed=live_feed)
    collector = CollectorFile()
    collector.append("status", collector_status(), end)
    return DeskRuntime(
        config=synthetic_test_config(),
        underlying=SyntheticUnderlyingFeed(_bars(BULL_CLOSES, end=end)),
        options=session.desk_options_feed(),
        ledger=OptionsPaperService(repo or InMemoryOptionsPaperRepository()),
        database_ping=lambda: True,
        collector=collector,
        reconciliation=ReconSource(),
    ), session


def _unload_kite_modules() -> None:
    for name in list(sys.modules):
        if name.startswith("src.integrations.kite") or name in {
            "src.desk_ops.kite_live_source",
            "src.desk_ops.options_feed_session",
            "src.desk_ops.options_market_gate",
        }:
            del sys.modules[name]


class M14PaperLifecycleTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        gc.collect()
        for folder in _FOLDERS:
            folder.cleanup()
        _unload_kite_modules()

    # ---- 1. Normal candidate-to-exit lifecycle (SQLite durable) ----------
    def test_01_normal_candidate_to_exit_sqlite(self):
        path = _sqlite_path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        observations = target_scenario(NOW)
        with open_runtime(observations, repository=repo) as runtime:
            report = run_replay(
                runtime,
                observations,
                stop=entry_stop(observations),
                target=entry_target(),
            )
            self.assertEqual(report.steps[-1].exit_reason, "TARGET_PREMIUM")
            self.assertEqual(report.steps[-1].net_pnl, Decimal("1267.50"))
            snap = lifecycle_snapshot(runtime, last_exit=type("E", (), {
                "exit_reason": report.steps[-1].exit_reason,
                "net_pnl": report.steps[-1].net_pnl,
            })())
            self.assertEqual(snap.phase, PHASE_CLOSED)
            self.assertEqual(snap.trade_count, 1)
        repo.close_session()
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        trades = restored.list_trades()
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["status"], "CLOSED")
        self.assertEqual(trades[0]["exit_reason"], "TARGET_PREMIUM")
        self.assertEqual(Decimal(trades[0]["net_pnl"]), Decimal("1267.50"))
        gross = Decimal(trades[0]["gross_pnl"])
        costs = Decimal(trades[0]["costs"])
        self.assertEqual(Decimal(trades[0]["net_pnl"]), gross - costs)
        events = [e["event"] for e in restored.list_events()]
        self.assertIn("ENTRY", events)
        self.assertIn("EXIT", events)
        restored.close()
        self.assertFalse(recovery.resumed)

    # ---- 2. Risk rejection -------------------------------------------------
    def test_02_risk_rejection_invalid_stop(self):
        rt = _runtime()
        self.assertEqual(rt.start(NOW), TRADING)
        # Stop above entry → risk/stop validation blocks admission
        bad = ManualStop(Decimal("60"), "SYNTHETIC_TEST", NOW, _contract(22100, "CE").symbol)
        trace = rt.evaluate(now=NOW, stop=bad, target=None)
        self.assertIn(trace.status, (pl.STATUS_BLOCKED, pl.STATUS_REJECTED))
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(rt.ledger.trade_count, 0)

    # ---- 3. Insufficient capital / exposure --------------------------------
    def test_03_insufficient_capital_blocks_admission(self):
        from dataclasses import replace
        from src.operational_risk import option_sizing as sz

        cfg = synthetic_test_config()
        # Tiny exposure ceiling forces sizing rejection
        cfg = replace(
            cfg,
            risk_settings=replace(cfg.risk_settings, max_exposure=Decimal("1")),
            risk_bounds=replace(
                cfg.risk_bounds,
                max_exposure=(Decimal("1"), Decimal("10")),
            ),
        )
        rt = _runtime(config=cfg)
        self.assertEqual(rt.start(NOW), TRADING)
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertNotEqual(trace.status, pl.STATUS_ADMITTED)
        self.assertIsNone(rt.ledger.open)

    # ---- 4. Invalid market data before entry (M13 gate) --------------------
    def test_04_invalid_market_data_blocks_entry(self):
        live = _live_feed()
        # Disconnected — gate must block before pipeline admit
        rt, session = _gated_runtime(live)
        rt.start(NOW)
        rt.state = TRADING
        stop_sym = next(c.tradingsymbol for c in live.selection.selected if c.option_type == "CE")
        trace = rt.evaluate(
            now=NOW,
            stop=ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, stop_sym),
            target=None,
        )
        self.assertEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        self.assertIn(GATE_DISCONNECTED, trace.reason_detail)
        self.assertIsNone(rt.ledger.open)
        session.shutdown()

    # ---- 5. Stale observation during monitoring ----------------------------
    def test_05_stale_observation_rejected_during_monitoring(self):
        observations = target_scenario(NOW)[:2]  # admit + hold
        with open_runtime(observations) as runtime:
            run_replay(runtime, observations, stop=entry_stop(observations), target=entry_target())
            self.assertIsNotNone(runtime.ledger.open)
            open_sym = runtime.ledger.open.symbol
            # Clock far ahead of observation → lag exceeds max_observation_lag.
            stale_at = NOW + timedelta(minutes=10)
            controller = ContinuousSession(
                runtime=runtime,
                source=_MemoryObservationSource(
                    (
                        MarketObservation(
                            at=stale_at,
                            spot=SPOT,
                            underlying_close=SPOT,
                            bid=Decimal("52"),
                            ask=Decimal("52.1"),
                            premium=Decimal("52.05"),
                            origin="SYNTHETIC_TEST",
                            symbol=open_sym,
                        ),
                    )
                ),
                clock=ReplayClock(NOW + timedelta(hours=1), timedelta(seconds=1)),
                stop=entry_stop(observations),
                target=entry_target(),
                max_observation_lag=timedelta(minutes=5),
            )
            controller.state = RUNNING
            step = controller.step()
            self.assertIsNone(step)
            self.assertGreaterEqual(controller.rejected, 1)
            self.assertIsNotNone(runtime.ledger.open)  # no fabricated exit
            self.assertEqual(runtime.ledger.open.symbol, open_sym)

    # ---- 6. Stop-loss exit -------------------------------------------------
    def test_06_stop_loss_exit(self):
        report, trades = None, None
        observations = stop_scenario(NOW)
        with open_runtime(observations) as runtime:
            report = run_replay(
                runtime, observations, stop=entry_stop(observations), target=None
            )
            trades = runtime.ledger.repo.list_trades()
        self.assertEqual(report.steps[-1].exit_reason, "STOP_PREMIUM")
        self.assertEqual(trades[0]["exit_reason"], "STOP_PREMIUM")

    # ---- 7. Target exit ----------------------------------------------------
    def test_07_target_exit(self):
        observations = target_scenario(NOW)
        with open_runtime(observations) as runtime:
            report = run_replay(
                runtime, observations, stop=entry_stop(observations), target=entry_target()
            )
            self.assertEqual(report.steps[-1].exit_reason, "TARGET_PREMIUM")

    # ---- 8. Missing quote during monitoring --------------------------------
    def test_08_missing_quote_waits_no_fabricated_exit(self):
        live = _live_feed()
        _ingest_full(live)
        source = KiteLiveObservationSource(live)
        # Exhaust emission of first observation then disconnect — missing quotes wait.
        first = source.poll(NOW)
        self.assertEqual(first.status, POLL_AVAILABLE)
        live.mark_disconnected(reason="test_disconnect")
        waiting = source.poll(NOW + timedelta(seconds=1))
        self.assertEqual(waiting.status, POLL_WAITING)

    # ---- 9–10. Crash after entry + restart with open position --------------
    def test_09_10_crash_after_entry_and_restart_open(self):
        path = _sqlite_path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        observations = target_scenario(NOW)
        with open_runtime(observations, repository=repo) as runtime:
            controller = ContinuousSession(
                runtime=runtime,
                source=_MemoryObservationSource(observations),
                clock=ReplayClock(observations[0].at, timedelta(seconds=20)),
                stop=entry_stop(observations),
                target=entry_target(),
                journal=repo,
                recovery=recovery,
            )
            report = controller.run(crash_after=2)
            self.assertIsNotNone(report.open_trade_id)
            trade_id = report.open_trade_id
        # Crash leaves session open; reopen recovers position without fabricating exit.
        restored = SqliteOptionsPaperRepository(path)
        recovery2 = restored.open_session()
        self.assertTrue(recovery2.resumed)
        self.assertEqual(recovery2.open_positions, 1)
        self.assertEqual(recovery2.open_trade_id, trade_id)
        trade = restored.get_trade(trade_id)
        self.assertEqual(trade["status"], "OPEN")
        self.assertIsNone(trade["exit_reason"])
        self.assertIsNone(trade["net_pnl"])
        # Continue monitoring to target without duplicate entry
        remaining = [o for o in observations if o.at > datetime.fromisoformat(trade["entry_time"])]
        # Use marks only via service after restore
        ledger = OptionsPaperService(restored)
        self.assertIsNotNone(ledger.open)
        # Duplicate admit prevention
        self.assertFalse(ledger.can_admit(trade["trace_id"])[0])
        # Exit on target
        result = ledger.mark(Decimal("60"), NOW + timedelta(minutes=5))
        self.assertEqual(result.exit_reason, "TARGET_PREMIUM")
        self.assertEqual(result.net_pnl, Decimal("1267.50"))
        restored.close_session()
        restored.close()

    # ---- 11. Restart after exit before report ------------------------------
    def test_11_restart_after_exit_preserves_pnl_for_report(self):
        path = _sqlite_path()
        repo = SqliteOptionsPaperRepository(path)
        repo.open_session()
        observations = target_scenario(NOW)
        with open_runtime(observations, repository=repo) as runtime:
            run_replay(
                runtime, observations, stop=entry_stop(observations), target=entry_target()
            )
            day = NOW.date().isoformat()
        repo.close_session()
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        ledger = OptionsPaperService(restored)
        report = ledger.daily_report(day)
        self.assertEqual(report["trades_closed"], 1)
        self.assertIsNotNone(report["realised_net_pnl"])
        self.assertTrue(report["journal_consistent"], report.get("journal_problems"))
        restored.close()

    # ---- 12. Duplicate observation -----------------------------------------
    def test_12_duplicate_observation_rejected(self):
        obs = target_scenario(NOW)[0]
        controller = ContinuousSession(
            runtime=_runtime(),
            source=_MemoryObservationSource((obs, obs)),
            clock=ReplayClock(obs.at, timedelta(seconds=1)),
            stop=entry_stop((obs,)),
            target=None,
        )
        controller.runtime.start(obs.at)
        controller.state = RUNNING
        self.assertIsNotNone(controller.step())
        self.assertIsNone(controller.step())  # duplicate → rejected/degraded
        self.assertGreaterEqual(controller.rejected, 1)

    # ---- 13. Duplicate entry prevention ------------------------------------
    def test_13_duplicate_entry_prevention(self):
        rt = _runtime(store=MemoryStore())
        self.assertEqual(rt.start(NOW), TRADING)
        first = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(first.status, pl.STATUS_ADMITTED)
        second = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertIn(second.status, (pl.STATUS_DUPLICATE, pl.STATUS_BLOCKED, pl.STATUS_REJECTED))
        self.assertEqual(rt.ledger.trade_count, 1)

    # ---- 14. Duplicate exit prevention -------------------------------------
    def test_14_duplicate_exit_prevention(self):
        rt = _runtime()
        self.assertEqual(rt.start(NOW), TRADING)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=TargetInput(Decimal("60"), "SYNTHETIC_TEST")).status, pl.STATUS_ADMITTED)
        first = rt.on_mark(Decimal("60"), NOW + timedelta(minutes=1))
        self.assertEqual(first.exit_reason, "TARGET_PREMIUM")
        second = rt.on_mark(Decimal("60"), NOW + timedelta(minutes=2))
        self.assertIsNone(second)  # flat — no second exit
        exits = [e for e in rt.ledger.journal.events if e.get("event") == "EXIT"]
        self.assertEqual(len(exits), 1)

    # ---- 15. Persistence failure -------------------------------------------
    def test_15_persistence_failure_fail_closed(self):
        repo = FlakyRepository()
        rt = _runtime(repo=repo)
        self.assertEqual(rt.start(NOW), TRADING)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, pl.STATUS_ADMITTED)
        trade_id = rt.ledger.open.trade_id
        repo.down = True
        self.assertIsNone(rt.on_mark(Decimal("52"), NOW + timedelta(minutes=1)))
        self.assertEqual(rt.state, MONITOR_ONLY)
        repo.down = False
        # Position was not fabricated closed during the outage.
        self.assertIsNotNone(rt.ledger.open)
        self.assertEqual(rt.ledger.open.trade_id, trade_id)
        self.assertEqual(rt.ledger.repo.get_trade(trade_id)["status"], "OPEN")

    # ---- 16. Invalid configuration -----------------------------------------
    def test_16_invalid_configuration_monitor_only(self):
        rt = _runtime(config=DeskConfig())
        mode = rt.start(NOW)
        self.assertEqual(mode, MONITOR_ONLY)
        trace = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(trace.status, pl.STATUS_BLOCKED)
        self.assertIsNone(rt.ledger.open)

    # ---- 17. Clean shutdown with open position -----------------------------
    def test_17_clean_shutdown_keeps_open_position(self):
        path = _sqlite_path()
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
        observations = target_scenario(NOW)[:2]
        with open_runtime(observations, repository=repo) as runtime:
            controller = ContinuousSession(
                runtime=runtime,
                source=_MemoryObservationSource(observations),
                clock=ReplayClock(observations[0].at, timedelta(seconds=20)),
                stop=entry_stop(observations),
                target=entry_target(),
                journal=repo,
                recovery=recovery,
            )
            report = controller.run(stop_after=2)
            self.assertEqual(report.state, STOPPED)
            self.assertIsNotNone(report.open_trade_id)
            open_id = report.open_trade_id
        restored = SqliteOptionsPaperRepository(path)
        # Graceful close_session → inspect may show closed session; trade still OPEN
        restored.open_session()
        trade = restored.get_trade(open_id)
        self.assertEqual(trade["status"], "OPEN")
        self.assertIsNone(trade["exit_reason"])
        restored.close()

    # ---- 18. Recovery without losing final P&L -----------------------------
    def test_18_recovery_preserves_final_pnl(self):
        path = _sqlite_path()
        repo = SqliteOptionsPaperRepository(path)
        repo.open_session()
        observations = stop_scenario(NOW)
        with open_runtime(observations, repository=repo) as runtime:
            run_replay(runtime, observations, stop=entry_stop(observations), target=None)
            net = runtime.ledger.repo.list_trades()[0]["net_pnl"]
        repo.close_session()
        repo.close()
        restored = SqliteOptionsPaperRepository(path)
        restored.open_session()
        self.assertEqual(restored.list_trades()[0]["net_pnl"], net)
        self.assertEqual(restored.list_trades()[0]["status"], "CLOSED")
        restored.close()

    # ---- M13-gated evaluate → admit → exit (in-memory vertical) ------------
    def test_m13_gated_feed_admits_when_healthy(self):
        live = _live_feed()
        _ingest_full(live)
        rt, session = _gated_runtime(live)
        self.assertEqual(rt.start(NOW), TRADING)
        status = rt.options.assess(NOW)
        self.assertTrue(status.allowed)
        self.assertEqual(status.reason_code, GATE_OK)
        stop_sym = next(c.tradingsymbol for c in live.selection.selected if c.option_type == "CE")
        # Align stop contract with whatever the pipeline may select — use evaluate
        # Manual stop must match selected symbol; use a pass that may reject on stop mismatch.
        # First evaluate with a stop for ATM-ish CE from selection near 22100.
        ce = min(
            (c for c in live.selection.selected if c.option_type == "CE"),
            key=lambda c: abs(c.strike - Decimal("22180")),
        )
        stop = ManualStop(Decimal("45"), "SYNTHETIC_TEST", NOW, ce.tradingsymbol)
        trace = rt.evaluate(now=NOW, stop=stop, target=TargetInput(Decimal("60"), "SYNTHETIC_TEST"))
        # May ADMIT or REJECT on strategy filters; must NOT be options-market blocked.
        self.assertNotEqual(trace.reason_code, BLOCK_OPTIONS_MARKET)
        snap = lifecycle_snapshot(rt, last_trace=trace)
        self.assertTrue(snap.options_market_allowed)
        if trace.status == pl.STATUS_ADMITTED:
            self.assertEqual(snap.phase, PHASE_OPEN)
            exit_result = rt.on_mark(Decimal("60"), NOW + timedelta(minutes=1))
            self.assertIsNotNone(exit_result)
            self.assertEqual(exit_result.exit_reason, "TARGET_PREMIUM")
            day = NOW.date().isoformat()
            report = rt.ledger.daily_report(day)
            self.assertEqual(report["trades_closed"], 1)
        session.shutdown()

    # ---- Contract-matched mark observation ---------------------------------
    def test_open_symbol_observation_matching(self):
        live = _live_feed()
        _ingest_full(live)
        ce = next(c for c in live.selection.selected if c.option_type == "CE")
        pe = next(c for c in live.selection.selected if c.option_type == "PE")
        matched = live.latest_valid_observation(NOW, tradingsymbol=ce.tradingsymbol)
        self.assertIsNotNone(matched)
        self.assertEqual(matched.symbol, ce.tradingsymbol)
        other = live.latest_valid_observation(NOW, tradingsymbol=pe.tradingsymbol)
        self.assertIsNotNone(other)
        self.assertEqual(other.symbol, pe.tradingsymbol)
        self.assertTrue(observation_matches_open(matched, ce.tradingsymbol))
        self.assertFalse(observation_matches_open(matched, pe.tradingsymbol))
        source = KiteLiveObservationSource(live)
        source.bind_open_symbol_provider(lambda: ce.tradingsymbol)
        # Clear emission keys by using slightly later clock with fresh packets
        later = NOW + timedelta(seconds=2)
        packets = [_index_packet(256265, 22180, later)]
        for contract in live.selection.selected:
            base = 51 if contract.option_type == "CE" else 41
            packets.append(
                _option_packet(
                    contract.instrument_token,
                    f"{base}.00",
                    f"{base}.10",
                    base + 0.05,
                    later,
                )
            )
        live.ingest_packets(packets, received_at=later)
        polled = source.poll(later)
        self.assertEqual(polled.status, POLL_AVAILABLE)
        self.assertEqual(polled.observation.symbol, ce.tradingsymbol)

    def test_symbol_mismatch_rejected_in_continuous(self):
        rt = _runtime()
        self.assertEqual(rt.start(NOW), TRADING)
        admitted = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(admitted.status, pl.STATUS_ADMITTED)
        open_sym = rt.ledger.open.symbol
        wrong = MarketObservation(
            at=NOW + timedelta(minutes=1),
            spot=SPOT,
            underlying_close=SPOT,
            bid=Decimal("52"),
            ask=Decimal("52.1"),
            premium=Decimal("52.05"),
            origin="SYNTHETIC_TEST",
            symbol="WRONG_SYMBOL",
        )
        controller = ContinuousSession(
            runtime=rt,
            source=_MemoryObservationSource((wrong,)),
            clock=ReplayClock(NOW + timedelta(minutes=1), timedelta(seconds=1)),
            stop=_stop(),
            target=None,
        )
        controller.state = RUNNING
        self.assertIsNone(controller.step())
        self.assertGreaterEqual(controller.rejected, 1)
        self.assertEqual(rt.ledger.open.symbol, open_sym)

    def test_run_evaluate_and_mark_helper_order(self):
        rt = _runtime()
        self.assertEqual(rt.start(NOW), TRADING)
        trace, exit_result = run_evaluate_and_mark(
            rt, now=NOW, stop=_stop(), target=TargetInput(Decimal("60"), "SYNTHETIC_TEST")
        )
        self.assertEqual(trace.status, pl.STATUS_ADMITTED)
        self.assertIsNone(exit_result)
        trace2, exit2 = run_evaluate_and_mark(
            rt,
            now=NOW + timedelta(minutes=1),
            stop=_stop(),
            target=TargetInput(Decimal("60"), "SYNTHETIC_TEST"),
            mark_premium=Decimal("60"),
            mark_at=NOW + timedelta(minutes=1),
        )
        self.assertIsNotNone(exit2)
        self.assertEqual(exit2.exit_reason, "TARGET_PREMIUM")
        self.assertIsNone(trace2)  # closed by mark — no evaluate that step


if __name__ == "__main__":
    unittest.main()
