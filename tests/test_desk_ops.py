"""Offline operational tests for the NIFTY desk: feeds, config, lifecycle, recovery,
monitoring, and an end-to-end synthetic session.

SYNTHETIC_TEST only. The configuration comes from synthetic_test_config(), which is not
an owner-approved operational limit. No live Kite, collector, database, or broker is used.
"""

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from src.desk_ops import monitoring as mon
from src.desk_ops.health import CollectorStatusSource
from src.integrations.kite.reconciler import ReconciliationStatus
from src.desk_ops.config import DeskConfig, OWNER_PARAMETERS, synthetic_test_config
from src.desk_ops.feeds import (
    FEED_CONNECTED, FEED_DISCONNECTED, HistoricalUnderlyingFeed, KiteOptionsFeed,
    OptionsChainSnapshot, SyntheticOptionsFeed, SyntheticUnderlyingFeed, age_seconds, is_fresh,
)
from src.desk_ops.runtime import (
    BLOCK_DATABASE, BLOCK_FEED, BLOCK_NOT_TRADING, BLOCK_STALE, DeskRuntime, MONITOR_ONLY, STOPPED,
    StartupRefused, TRADING,
)
from src.market_data.models import MarketBar, VOLUME_AVAILABLE
from src.options_engine import engine as eng
from src.options_paper.postgres_repository import DatabaseUnavailable
from src.options_paper.repository import InMemoryOptionsPaperRepository
from src.options_paper.service import ManualStop, OptionsPaperService
from src.options_engine import pipeline as pl
from tests.test_options_engine import NOW, SPOT, _contract, _quote

CE = _contract(22100, "CE")
BULL_CLOSES = [22000, 22010, 22020, 22030, 22045, 22060, 22080, 22100, 22120, 22140, 22160, 22180]


def _bars(closes, end=NOW, step=5):
    """Bars whose last candle completes at `end` (so freshness is measured from completion)."""
    n = len(closes)
    out = []
    prev = Decimal(closes[0])
    for i, c in enumerate(closes):
        close = Decimal(c)
        opened = end - timedelta(minutes=step * (n - i))
        high = max(prev, close) + Decimal("0.5")
        low = min(prev, close) - Decimal("0.5")
        out.append(MarketBar(symbol="NIFTY 50", exchange="NSE", timeframe="5m", timestamp=opened,
                             open=prev, high=high, low=low, close=close, volume=1000, source="synthetic",
                             is_complete=True, volume_status=VOLUME_AVAILABLE))
        prev = close
    return out


def _snapshot(as_of=NOW, quote_age=2):
    row = eng.ChainRow(CE, _quote(CE, "50.00", "50.10", age=quote_age))
    return OptionsChainSnapshot(as_of=as_of, spot=SPOT, rows=(row,))


def _stop(price="45", set_at=NOW):
    return ManualStop(Decimal(price), "SYNTHETIC_TEST", set_at, CE.symbol)


class FlakyRepository(InMemoryOptionsPaperRepository):
    """In-memory repository that raises DatabaseUnavailable on every call while `down` is True."""

    down = False

    def _check(self):
        if self.down:
            raise DatabaseUnavailable("simulated database outage")

    def put_candidate(self, *a, **k):
        self._check()
        return super().put_candidate(*a, **k)

    def get_candidate(self, *a, **k):
        self._check()
        return super().get_candidate(*a, **k)

    def list_candidates(self, *a, **k):
        self._check()
        return super().list_candidates(*a, **k)

    def put_trade(self, *a, **k):
        self._check()
        return super().put_trade(*a, **k)

    def get_trade(self, *a, **k):
        self._check()
        return super().get_trade(*a, **k)

    def list_trades(self, *a, **k):
        self._check()
        return super().list_trades(*a, **k)

    def open_trade(self, *a, **k):
        self._check()
        return super().open_trade(*a, **k)

    def append_event(self, *a, **k):
        self._check()
        return super().append_event(*a, **k)

    def list_events(self, *a, **k):
        self._check()
        return super().list_events(*a, **k)

    def next_trade_number(self, *a, **k):
        self._check()
        return super().next_trade_number(*a, **k)

    def _uow_guard(self):
        # An outage during an admission transaction (begin, any write, or commit) must also fail closed.
        self._check()


class MemoryStore:
    def __init__(self):
        self.state = None

    def save(self, state):
        self.state = state

    def load(self):
        return self.state


_RECON_HEALTHY = dict(
    reconcile_healthy=True, session_expired=False, capacity_exhausted=False, pending_windows=0,
    retry_pending_windows=0, in_flight_windows=0, failed_windows=0, overflow_events=0, reconcile_runs=1,
    gaps_detected_1m=0, gaps_detected_5m=0, bars_reconciled_1m=0, bars_reconciled_5m=0, reconcile_errors=0,
    last_reconcile_at="2030-01-04T09:55:00+05:30", last_reconcile_error=None, reconcile_shutdown_clean=True,
    caught_up=True, has_checked_db=True,
)


def recon_status(**overrides):
    """A real ReconciliationStatus, healthy unless overridden."""
    return ReconciliationStatus(**{**_RECON_HEALTHY, **overrides})


class ReconSource:
    """Reconciler stand-in: status() returns a real ReconciliationStatus built from overrides."""

    def __init__(self, **overrides):
        self.overrides = dict(overrides)
        self.error = None

    def set(self, **overrides):
        self.overrides.update(overrides)

    def status(self):
        if self.error is not None:
            raise self.error
        return recon_status(**self.overrides)


_HEALTHY_COLLECTOR = dict(
    persistence_enabled=True, persistence_healthy=True, unpersisted_candles=0, capacity_exhausted=False,
    overflow_events=0, backpressure_active=False, dropped_ticks=0, backpressure_dropped_ticks=0,
    last_persistence_error=None, connected=True, shutdown_clean=True,
)


def collector_status(**overrides):
    return {**_HEALTHY_COLLECTOR, **overrides}


_OWN_BOUND = object()


class CollectorFile:
    """A collector status JSONL file on disk, read through the real CollectorStatusSource."""

    def __init__(self, *, process_alive=True, max_age=120):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "collector_status.jsonl"
        self.process_alive = process_alive
        self.source = CollectorStatusSource(
            status_log_path=self.path,
            process_alive=lambda: self.process_alive,
        )
        self.max_age = max_age
        self.source.observe(NOW - timedelta(minutes=1), max_age_seconds=max_age)  # baseline: no file yet

    def append(self, event, status, at):
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"event": event, "status": status}) + "\n")
        return self.source.observe(at, max_age_seconds=self.max_age)

    def observe(self, at, max_age_seconds=_OWN_BOUND):
        # The runtime passes the owner-controlled bound, including an explicit None (not configured).
        # Only a direct call that omits the argument uses this file's own bound.
        bound = self.max_age if max_age_seconds is _OWN_BOUND else max_age_seconds
        return self.source.observe(at, max_age_seconds=bound)


def _runtime(*, config=None, repo=None, db_ok=True, collector=None, store=None, reconciliation=None,
             underlying=None, options=None):
    repo = repo or FlakyRepository()
    ledger = OptionsPaperService(repo)
    underlying = underlying or SyntheticUnderlyingFeed(_bars(BULL_CLOSES))
    options = options or SyntheticOptionsFeed([_snapshot()])
    if collector is None:
        collector = CollectorFile()
        collector.append("status", collector_status(), NOW)
    if reconciliation is None:
        reconciliation = ReconSource()
    return DeskRuntime(
        config=config or synthetic_test_config(),
        underlying=underlying,
        options=options,
        ledger=ledger,
        database_ping=lambda: db_ok and not repo.down,
        store=store,
        collector=collector,
        reconciliation=reconciliation,
    )


class FeedTests(unittest.TestCase):
    def test_freshness_unknown_is_none_not_fresh(self):
        self.assertIsNone(is_fresh(None, NOW, 10))
        self.assertIsNone(is_fresh(NOW, NOW, None))
        self.assertTrue(is_fresh(NOW - timedelta(seconds=5), NOW, 10))
        self.assertFalse(is_fresh(NOW - timedelta(seconds=50), NOW, 10))

    def test_age_is_none_for_naive_timestamps(self):
        self.assertIsNone(age_seconds(datetime(2030, 1, 1), NOW))

    def test_underlying_feed_never_returns_future_bars(self):
        feed = SyntheticUnderlyingFeed(_bars(BULL_CLOSES))
        early = NOW - timedelta(minutes=20)
        visible = feed.latest_bars(early, 12)
        self.assertTrue(all(b.timestamp <= early for b in visible))

    def test_interruption_and_restore(self):
        feed = SyntheticUnderlyingFeed(_bars(BULL_CLOSES))
        feed.interrupt()
        self.assertEqual(feed.status(NOW).state, FEED_DISCONNECTED)
        self.assertEqual(feed.latest_bars(NOW, 12), [])
        feed.restore()
        self.assertEqual(feed.status(NOW).state, FEED_CONNECTED)

    def test_options_snapshot_interruption(self):
        feed = SyntheticOptionsFeed([_snapshot()])
        feed.interrupt()
        self.assertIsNone(feed.snapshot(NOW).as_of)
        self.assertEqual(feed.status(NOW).state, FEED_DISCONNECTED)

    def test_historical_adapter_wraps_provider(self):
        class Provider:
            def get_historical_bars(self, symbol, timeframe, start, end):
                return _bars(BULL_CLOSES, end=end)

        feed = HistoricalUnderlyingFeed(Provider(), "NIFTY 50", "5m")
        bars = feed.latest_bars(NOW, 3)
        self.assertEqual(len(bars), 3)
        self.assertLessEqual(bars[-1].timestamp, NOW)

    def test_historical_adapter_rejects_unsupported_timeframe(self):
        with self.assertRaises(ValueError):
            HistoricalUnderlyingFeed(object(), "NIFTY 50", "15m").latest_bars(NOW, 3)

    def test_kite_feed_unbound_fails_closed(self):
        kite = KiteOptionsFeed()
        snap = kite.snapshot(NOW)
        self.assertIsNone(snap.as_of)
        self.assertEqual(snap.rows, ())
        self.assertEqual(kite.status(NOW).state, "UNKNOWN")


class ConfigTests(unittest.TestCase):
    def test_empty_config_reports_every_owner_parameter_missing(self):
        cfg = DeskConfig()
        self.assertEqual(cfg.missing_owner_parameters(), list(OWNER_PARAMETERS))
        self.assertFalse(cfg.is_complete())
        self.assertEqual(len(cfg.admission_blockers()), len(OWNER_PARAMETERS))

    def test_synthetic_config_is_complete_and_labelled(self):
        cfg = synthetic_test_config()
        self.assertTrue(cfg.is_complete())
        self.assertEqual(cfg.environment, "SYNTHETIC_TEST")

    def test_invalid_stop_freshness_is_rejected(self):
        with self.assertRaises(ValueError):
            DeskConfig(stop_freshness_seconds=0)


class LifecycleTests(unittest.TestCase):
    def test_database_unreachable_refuses_startup(self):
        rt = _runtime(db_ok=False)
        with self.assertRaises(StartupRefused):
            rt.start(NOW)
        self.assertEqual(rt.state, STOPPED)

    def test_incomplete_owner_config_starts_monitor_only_and_blocks_admission(self):
        rt = _runtime(config=DeskConfig())
        self.assertEqual(rt.start(NOW), MONITOR_ONLY)
        t = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(t.status, pl.STATUS_BLOCKED)
        self.assertEqual(t.reason_code, BLOCK_NOT_TRADING)
        self.assertIsNone(rt.ledger.open)
        self.assertEqual(rt.ledger.repo.get_candidate(t.trace_id)["status"], pl.STATUS_BLOCKED)

    def test_complete_config_and_healthy_feeds_start_trading(self):
        rt = _runtime()
        self.assertEqual(rt.start(NOW), TRADING)
        t = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(t.status, pl.STATUS_ADMITTED, t.reason_detail)
        self.assertIsNotNone(rt.ledger.open)

    def test_collector_down_keeps_desk_in_monitor_only(self):
        rt = _runtime(collector=CollectorFile(process_alive=False))
        self.assertEqual(rt.start(NOW), MONITOR_ONLY)
        self.assertIsNone(rt.evaluate(now=NOW, stop=_stop(), target=None).paper_trade_id)

    def test_startup_checks_are_recorded_in_order(self):
        rt = _runtime()
        rt.start(NOW)
        self.assertEqual([c.name for c in rt.startup_checks],
                         ["config", "database", "underlying_feed", "options_feed", "collector", "reconciliation", "owner_config"])

    def test_stale_options_snapshot_is_blocked(self):
        rt = _runtime(options=SyntheticOptionsFeed([_snapshot(as_of=NOW - timedelta(minutes=10))]))
        rt.start(NOW)
        t = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(t.reason_code, BLOCK_STALE)
        self.assertIsNone(rt.ledger.open)

    def test_stale_underlying_bars_are_blocked(self):
        rt = _runtime(underlying=SyntheticUnderlyingFeed(_bars(BULL_CLOSES, end=NOW - timedelta(minutes=30))))
        rt.start(NOW)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).reason_code, BLOCK_STALE)


class RecoveryTests(unittest.TestCase):
    def test_restart_restores_position_and_prevents_duplicate_entry(self):
        store = MemoryStore()
        rt = _runtime(store=store)
        rt.start(NOW)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, pl.STATUS_ADMITTED)
        rt.shutdown()
        self.assertEqual(rt.state, STOPPED)
        self.assertIsNotNone(store.state)

        restarted = _runtime(store=store)
        self.assertEqual(restarted.start(NOW), TRADING)
        self.assertIsNotNone(restarted.ledger.open)
        again = restarted.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(again.status, pl.STATUS_DUPLICATE)
        self.assertEqual(restarted.ledger.trade_count, 1)

    def test_restart_with_unrestorable_state_refuses_to_start(self):
        class BadStore(MemoryStore):
            def load(self):
                return {"not": "a valid snapshot"}

        rt = _runtime(store=BadStore())
        with self.assertRaises(StartupRefused):
            rt.start(NOW)

    def test_database_outage_during_evaluation_blocks_and_creates_no_position(self):
        repo = FlakyRepository()
        rt = _runtime(repo=repo)
        rt.start(NOW)
        repo.down = True
        t = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(t.status, pl.STATUS_BLOCKED)
        self.assertEqual(t.reason_code, BLOCK_DATABASE)
        self.assertEqual(rt.state, MONITOR_ONLY)
        repo.down = False
        self.assertEqual(rt.recover(NOW), TRADING)
        self.assertIsNone(rt.ledger.open)

    def test_recovery_after_database_return_does_not_duplicate_entry(self):
        repo = FlakyRepository()
        rt = _runtime(repo=repo)
        rt.start(NOW)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, pl.STATUS_ADMITTED)
        repo.down = True
        self.assertIsNone(rt.on_mark(Decimal("48"), NOW + timedelta(minutes=1)))
        repo.down = False
        rt.recover(NOW)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, pl.STATUS_DUPLICATE)
        self.assertEqual(repo.list_trades().__len__(), 1)

    def test_feed_interruption_then_recovery(self):
        underlying = SyntheticUnderlyingFeed(_bars(BULL_CLOSES))
        rt = _runtime(underlying=underlying)
        rt.start(NOW)
        underlying.interrupt()
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).reason_code, BLOCK_FEED)
        underlying.restore()
        self.assertEqual(rt.recover(NOW), TRADING)
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, pl.STATUS_ADMITTED)


class MonitoringTests(unittest.TestCase):
    def _alerts(self, dashboard):
        return {a.code: a.severity for a in dashboard.alerts}

    def test_healthy_desk_has_no_critical_alerts(self):
        rt = _runtime(reconciliation=ReconSource())
        rt.start(NOW)
        d = mon.build_dashboard(rt, NOW)
        self.assertFalse(d.has_critical)
        self.assertEqual(d.missing_candles, 0)

    def test_feed_disconnect_is_critical_and_recovery_clears_it(self):
        underlying = SyntheticUnderlyingFeed(_bars(BULL_CLOSES))
        rt = _runtime(underlying=underlying, reconciliation=ReconSource())
        rt.start(NOW)
        underlying.interrupt()
        self.assertEqual(self._alerts(mon.build_dashboard(rt, NOW))["UNDERLYING_FEED_DISCONNECTED"], mon.CRITICAL)
        underlying.restore()
        self.assertNotIn("UNDERLYING_FEED_DISCONNECTED", self._alerts(mon.build_dashboard(rt, NOW)))

    def test_missing_candles_detected(self):
        bars = _bars(BULL_CLOSES)
        del bars[5]
        rt = _runtime(underlying=SyntheticUnderlyingFeed(bars), reconciliation=ReconSource())
        rt.start(NOW)
        d = mon.build_dashboard(rt, NOW)
        self.assertEqual(d.missing_candles, 1)
        self.assertEqual(self._alerts(d)["MISSING_CANDLES"], mon.WARNING)

    def test_stale_quotes_counted(self):
        rt = _runtime(options=SyntheticOptionsFeed([_snapshot(quote_age=60)]), reconciliation=ReconSource())
        rt.start(NOW)
        d = mon.build_dashboard(rt, NOW)
        self.assertEqual(d.stale_quotes, 1)
        self.assertEqual(self._alerts(d)["STALE_QUOTES"], mon.WARNING)

    def test_missing_reconciliation_source_is_unknown_not_healthy(self):
        rt = _runtime()
        rt.reconciliation = None
        rt.start(NOW)
        d = mon.build_dashboard(rt, NOW)
        self.assertEqual(d.reconciliation.state, "UNKNOWN")
        self.assertEqual(self._alerts(d)["RECONCILIATION_SOURCE_MISSING"], mon.WARNING)
        self.assertNotEqual(d.overall, "HEALTHY")
        self.assertFalse(d.has_critical)

    def test_collector_down_and_database_unavailable_are_critical(self):
        rt = _runtime(collector=CollectorFile(process_alive=False), reconciliation=ReconSource())
        rt.database_ok = False  # database probe has failed
        d = mon.build_dashboard(rt, NOW)
        codes = self._alerts(d)
        self.assertEqual(codes["COLLECTOR_DOWN"], mon.CRITICAL)
        self.assertEqual(codes["DATABASE_UNAVAILABLE"], mon.CRITICAL)
        self.assertTrue(d.has_critical)

    def test_open_position_with_feed_down_is_critical(self):
        underlying = SyntheticUnderlyingFeed(_bars(BULL_CLOSES))
        rt = _runtime(underlying=underlying, reconciliation=ReconSource())
        rt.start(NOW)
        rt.evaluate(now=NOW, stop=_stop(), target=None)
        underlying.interrupt()
        self.assertEqual(self._alerts(mon.build_dashboard(rt, NOW))["OPEN_POSITION_WITHOUT_FEED"], mon.CRITICAL)

    def test_daily_loss_ceiling_is_critical_and_trade_limit_is_warning(self):
        cfg = synthetic_test_config()
        tight = DeskConfig(**{**cfg.__dict__, "risk_settings": type(cfg.risk_settings)(
            **{**cfg.risk_settings.__dict__, "daily_loss_ceiling": Decimal("1000"), "max_trades_per_day": 1})},
            )
        rt = _runtime(config=tight, reconciliation=ReconSource())
        rt.start(NOW)
        rt.evaluate(now=NOW, stop=_stop(), target=None)
        rt.ledger.mark(Decimal("44"), NOW + timedelta(minutes=5))  # losing exit
        d = mon.build_dashboard(rt, NOW + timedelta(minutes=5))
        codes = self._alerts(d)
        self.assertEqual(codes["DAILY_LOSS_CEILING_REACHED"], mon.CRITICAL)
        self.assertEqual(codes["TRADE_LIMIT_REACHED"], mon.WARNING)

    def test_rejections_are_counted(self):
        rt = _runtime(reconciliation=ReconSource())
        rt.start(NOW)
        rt.evaluate(now=NOW, stop=_stop(price="60"), target=None)  # invalid stop, blocked
        self.assertGreaterEqual(mon.build_dashboard(rt, NOW).rejections, 1)


class EndToEndSessionTests(unittest.TestCase):
    def test_synthetic_session_from_start_to_restart(self):
        store = MemoryStore()
        underlying = SyntheticUnderlyingFeed(_bars(BULL_CLOSES))
        repo = FlakyRepository()
        rt = _runtime(underlying=underlying, repo=repo, store=store, reconciliation=ReconSource())

        # 1. Start: config, database, feeds, collector.
        self.assertEqual(rt.start(NOW), TRADING)
        # 2. Intelligence → options feed → ranking → sizing → admission → paper entry.
        entry = rt.evaluate(now=NOW, stop=_stop(), target=None)
        self.assertEqual(entry.status, pl.STATUS_ADMITTED, entry.reason_detail)
        # 3. Position monitoring: a database outage does not lose the open position.
        repo.down = True
        self.assertIsNone(rt.on_mark(Decimal("47"), NOW + timedelta(minutes=1)))
        self.assertEqual(rt.state, MONITOR_ONLY)
        repo.down = False
        rt.recover(NOW + timedelta(minutes=1))
        # 4. Exit on stop premium; journal records the exit.
        exit_result = rt.on_mark(Decimal("44"), NOW + timedelta(minutes=2))
        self.assertIsNotNone(exit_result)
        self.assertEqual(exit_result.exit_reason, "STOP_PREMIUM")
        # 5. Duplicate candidate after exit is still refused.
        self.assertEqual(rt.evaluate(now=NOW, stop=_stop(), target=None).status, pl.STATUS_DUPLICATE)
        # 6. Daily report with journal consistency.
        report = rt.ledger.daily_report(NOW.date().isoformat())
        self.assertTrue(report["journal_consistent"], report["journal_problems"])
        self.assertEqual(report["trades_closed"], 1)
        self.assertIsNotNone(report["realised_net_pnl"])
        # 7. Shutdown persists state; restart reloads without duplicates.
        rt.shutdown()
        restarted = _runtime(underlying=underlying, store=store, reconciliation=ReconSource())
        self.assertEqual(restarted.start(NOW), TRADING)
        self.assertIsNone(restarted.ledger.open)
        self.assertEqual(restarted.ledger.trade_count, 1)
        self.assertEqual(restarted.evaluate(now=NOW, stop=_stop(), target=None).status, pl.STATUS_DUPLICATE)


if __name__ == "__main__":
    unittest.main()
