"""P0.4 Deliverable 2 concurrency correction: shared candle-builder synchronization.

Instrumented fake builder and fake connection only. No database, no ticker, no live feed."""

from __future__ import annotations

import tempfile
import threading
import time
import unittest

from src.integrations.kite.persistence import LiveCandlePersistenceWorker
from tests.test_kite_live_collector import _setup_collector
from tests.test_kite_persistence import FakeBarRepository, FakeDbConnection, _make_candle


class _InstrumentedBuilder:
    """Counts entries; records an overlap whenever two threads are inside the builder at once."""

    timeframes = ("1m", "5m")
    late_ticks = 0
    late_ticks_by_timeframe = {}

    def __init__(self, completed=(), delay=0.0):
        self._completed = list(completed)
        self._delay = delay
        self._guard = threading.Lock()  # only for counting; not the synchronization under test
        self._active = 0
        self.overlaps = 0
        self.calls = []
        self.entered = threading.Event()

    def _enter(self, name):
        with self._guard:
            self._active += 1
            if self._active > 1:
                self.overlaps += 1
            self.calls.append(name)
        self.entered.set()
        if self._delay:
            time.sleep(self._delay)

    def _exit(self):
        with self._guard:
            self._active -= 1

    def process_tick(self, tick):
        self._enter("process_tick")
        try:
            return []
        finally:
            self._exit()

    def flush(self, now):
        self._enter("flush")
        try:
            return []
        finally:
            self._exit()

    def forming_candles(self, symbol=None, timeframe=None):
        self._enter("forming_candles")
        try:
            return []
        finally:
            self._exit()

    def completed_candles(self, timeframe=None, symbol=None):
        self._enter("completed_candles")
        try:
            return tuple(self._completed)
        finally:
            self._exit()


def _worker(builder, max_pending, lock=None):
    conn = FakeDbConnection()
    repo = FakeBarRepository(conn)
    worker = LiveCandlePersistenceWorker(
        connect=lambda: conn,
        repository_factory=lambda _c: repo,
        max_pending_candles=max_pending,
        batch_size=10,
        candle_source=builder,
    )
    if lock is not None:
        worker._builder_lock = lock
    return worker, repo


class BuilderSynchronizationTests(unittest.TestCase):
    def test_live_feed_and_persistence_builder_access_is_synchronized(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, _ = _setup_collector(tmp)
            builder = _InstrumentedBuilder(completed=[_make_candle(0)], delay=0.0005)
            collector.candle_builder = builder
            worker, _repo = _worker(builder, max_pending=50, lock=collector._builder_lock)
            collector.persistence_worker = worker
            errors = []

            def live():
                try:
                    for _ in range(40):
                        collector.process_pending()
                        collector.status_summary()
                except Exception as exc:  # pragma: no cover - surfaced by assertion below
                    errors.append(exc)

            def writer():
                try:
                    for i in range(40):
                        worker.status()
                        worker.flush_pending_once()
                        worker.enqueue(_make_candle(100 + i))
                except Exception as exc:  # pragma: no cover
                    errors.append(exc)

            threads = [threading.Thread(target=live), threading.Thread(target=writer)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=20)
            self.assertFalse(any(t.is_alive() for t in threads), "deadlock or hang")
            self.assertEqual(errors, [])
            self.assertEqual(builder.overlaps, 0)
            self.assertIn("flush", builder.calls)
            self.assertIn("completed_candles", builder.calls)

    def test_overflow_recovery_and_rejected_candles_persist_exactly_once(self):
        builder = _InstrumentedBuilder()
        worker, repo = _worker(builder, max_pending=2)
        a, b, c = _make_candle(0), _make_candle(1), _make_candle(2)
        for candle in (a, b, c):
            builder._completed.append(candle)   # the builder holds each candle before it is submitted
            worker.enqueue(candle)
        self.assertEqual(worker.status().rejected_enqueues, 2)

        worker.flush_pending_once()

        keys = [worker._bar_key(bar) for bar in repo.saved_bars]
        self.assertEqual(len(keys), 3)
        self.assertEqual(len(set(keys)), 3)                  # no duplicate persistence
        status = worker.status()
        self.assertEqual(status.persisted_candles, 3)
        self.assertEqual(status.unpersisted_candles, 0)
        self.assertEqual(status.rejected_enqueues, 2)        # recovery added no rejection

    def test_unsafe_shutdown_performs_no_new_builder_access(self):
        builder = _InstrumentedBuilder(completed=[_make_candle(5)])
        worker, _repo = _worker(builder, max_pending=10)
        worker.enqueue(_make_candle(0))
        worker.stop(timeout_seconds=0.1, builder_safe=False)
        builder.calls.clear()

        worker.status()
        worker.flush_pending_once()
        worker.enqueue(_make_candle(9))
        worker.stop(timeout_seconds=0.1, builder_safe=True)  # sticky: a later normal stop still may not read

        self.assertEqual(builder.calls, [])
        self.assertTrue(worker.status().builder_pending_unknown)

    def test_running_builder_operation_completes_before_shutdown_disables_access(self):
        builder = _InstrumentedBuilder(completed=[_make_candle(0)], delay=0.3)
        worker, _repo = _worker(builder, max_pending=10)
        results = {}

        def writer():
            results["status"] = worker.status()

        t = threading.Thread(target=writer)
        t.start()
        self.assertTrue(builder.entered.wait(timeout=5))     # builder read is now in progress
        worker.stop(timeout_seconds=0.1, builder_safe=False)  # must wait for the in-progress read
        t.join(timeout=5)

        self.assertFalse(t.is_alive())
        self.assertEqual(builder.overlaps, 0)
        self.assertFalse(results["status"].builder_pending_unknown)   # read completed before the switch
        calls_after_switch = len(builder.calls)
        worker.status()
        self.assertEqual(len(builder.calls), calls_after_switch)      # no new access after the switch
        self.assertTrue(worker.status().builder_pending_unknown)


def _collector_with_persistence(tmp, persistence, candle_builder=None):
    """Build a real NiftyLiveCollector with a persistence worker (no network; SpyTicker and SpyRestClient)."""
    from datetime import datetime, timezone
    from pathlib import Path

    from src.integrations.kite import (
        KiteAuthConfig,
        KiteInstrumentCache,
        KiteInstrumentService,
        KiteSession,
        LocalTokenStore,
        NiftyLiveCollector,
    )
    from src.market_data.session import IST
    from tests.test_kite_live_collector import (
        FAKE_ACCESS_TOKEN,
        FAKE_API_KEY,
        FAKE_API_SECRET,
        SpyRestClient,
        SpyTicker,
    )

    config = KiteAuthConfig(
        api_key=FAKE_API_KEY,
        api_secret=FAKE_API_SECRET,
        token_store_path=Path(tmp) / ".kite" / "session.json",
    )
    store = LocalTokenStore(config.token_store_path)
    store.save(
        KiteSession(
            access_token=FAKE_ACCESS_TOKEN,
            user_id="AB1234",
            user_shortname="Test",
            broker="ZERODHA",
            created_at=datetime.now(timezone.utc),
        )
    )
    now_ist = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
    inst = KiteInstrumentService(
        config,
        token_store=store,
        cache=KiteInstrumentCache(Path(tmp) / ".kite" / "instruments_nse.json"),
        kite_factory=lambda _k: SpyRestClient(),
        clock=lambda: now_ist,
    )
    return NiftyLiveCollector(
        config,
        token_store=store,
        instrument_service=inst,
        ticker_factory=lambda k, a: SpyTicker(k, a),
        persistence_worker=persistence,
        candle_builder=candle_builder,
        poll_interval_seconds=0.05,
        clock=lambda: now_ist,
    )


class WiringAndRefusalTests(unittest.TestCase):
    def test_collector_rejects_persistence_worker_bound_to_a_different_builder(self):
        with tempfile.TemporaryDirectory() as tmp:
            other = _InstrumentedBuilder()
            worker, _repo = _worker(other, max_pending=10)  # its own, different builder
            original_lock = worker._builder_lock
            with self.assertRaises(ValueError):
                _collector_with_persistence(tmp, worker)
            self.assertIs(worker._candle_source, other)        # not silently rewired
            self.assertIs(worker._builder_lock, original_lock) # not silently given the collector's lock

    def test_collector_binds_unset_persistence_source_and_shares_its_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            worker = LiveCandlePersistenceWorker(
                connect=lambda: FakeDbConnection(),
                repository_factory=lambda c: FakeBarRepository(c),
                max_pending_candles=10,
                batch_size=10,
            )
            collector = _collector_with_persistence(tmp, worker)
            self.assertIs(worker._candle_source, collector.candle_builder)
            self.assertIs(worker._builder_lock, collector._builder_lock)

    def test_enqueue_after_unsafe_shutdown_is_refused_and_never_exceeds_capacity(self):
        builder = _InstrumentedBuilder(completed=[])
        worker, _repo = _worker(builder, max_pending=10)
        worker.stop(timeout_seconds=0.1, builder_safe=False)

        accepted = worker.enqueue(_make_candle(0))

        status = worker.status()
        self.assertFalse(accepted)
        self.assertEqual(status.queued_candles, 0)
        self.assertEqual(status.rejected_enqueues, 1)
        self.assertTrue(status.builder_pending_unknown)


class _LateTickBuilder(_InstrumentedBuilder):
    """Builder whose process_tick fires the late-tick callback inside the builder call, as the real builder does."""

    def __init__(self, on_late, completed):
        super().__init__()
        self._on_late = on_late
        self._pending_completed = list(completed)

    def process_tick(self, tick):
        self._enter("process_tick")
        try:
            self._on_late(tick, (("1m", "bucket"),))
            out = list(self._pending_completed)
            self._pending_completed.clear()
            return out
        finally:
            self._exit()


class LateTickCallbackTests(unittest.TestCase):
    def _drive_one_tick(self, collector):
        collector._queue.put_nowait((None, {"raw": 1}))
        collector.monitor.process_raw_tick = lambda raw, sym, received_at, secrets: "TICK"
        collector.market_state.update = lambda _t: None

    def test_default_builder_routes_late_ticks_to_the_recording_callback(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, _ = _setup_collector(tmp)
            self.assertEqual(collector.candle_builder._on_late_tick, collector._record_late_tick_event)

    def test_late_tick_callback_runs_without_builder_lock_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, _ = _setup_collector(tmp)
            seen = []
            collector._handle_late_tick = lambda tick, late: seen.append(
                (tick, late, collector._builder_lock._is_owned())
            )
            collector.candle_builder = _LateTickBuilder(collector._record_late_tick_event, completed=())
            self._drive_one_tick(collector)

            collector.process_pending()

            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0][0], "TICK")
            self.assertEqual(seen[0][1], (("1m", "bucket"),))
            self.assertFalse(seen[0][2], "external late-tick handling ran while the builder lock was held")

    def test_late_tick_callback_exception_propagates_and_completed_candles_are_still_submitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            sink = []
            collector, _ = _setup_collector(tmp, completed_sink=sink)
            candle = _make_candle(0)
            collector.candle_builder = _LateTickBuilder(collector._record_late_tick_event, completed=[candle])

            def boom(_tick, _late):
                raise RuntimeError("callback failure")

            collector._handle_late_tick = boom
            self._drive_one_tick(collector)

            with self.assertRaises(RuntimeError):
                collector.process_pending()
            self.assertEqual(sink, [candle])   # the completed candle was not lost to the callback failure


class InjectedBuilderLateTickTests(unittest.TestCase):
    def _collector_with_builder_callback(self, tmp, user_cb):
        from src.integrations.kite.candle_builder import LiveCandleBuilder

        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",), on_late_tick=user_cb)
        collector = _collector_with_persistence(tmp, None, candle_builder=builder)
        return collector, builder

    def _drive(self, collector, builder, completed=()):
        def fake_process(tick):
            builder._on_late_tick(tick, (("1m", "B1"),))  # the real builder fires this inside process_tick
            return list(completed)

        builder.process_tick = fake_process
        collector._queue.put_nowait((None, {"raw": 1}))
        collector.monitor.process_raw_tick = lambda raw, sym, received_at, secrets: "TICK"
        collector.market_state.update = lambda _t: None

    def test_injected_builder_late_tick_callback_runs_outside_builder_lock_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            holder, seen = {}, []

            def user_cb(tick, late):
                seen.append((tick, late, holder["c"]._builder_lock._is_owned()))

            collector, builder = self._collector_with_builder_callback(tmp, user_cb)
            holder["c"] = collector
            self.assertEqual(builder._on_late_tick, collector._record_late_tick_event)
            self.assertIs(collector._injected_late_callback, user_cb)
            self._drive(collector, builder)

            collector.process_pending()

            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0][0], "TICK")
            self.assertEqual(seen[0][1], (("1m", "B1"),))
            self.assertFalse(seen[0][2], "injected late-tick callback ran while the builder lock was held")

    def test_injected_builder_callback_exception_propagates_and_completed_candles_are_submitted(self):
        with tempfile.TemporaryDirectory() as tmp:
            def user_cb(_tick, _late):
                raise RuntimeError("injected callback failure")

            collector, builder = self._collector_with_builder_callback(tmp, user_cb)
            sink = []
            collector._on_completed_candle = sink.append
            candle = _make_candle(0)
            self._drive(collector, builder, completed=[candle])

            with self.assertRaises(RuntimeError):
                collector.process_pending()
            self.assertEqual(sink, [candle])

    def test_injected_builder_that_is_not_a_live_candle_builder_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                _collector_with_persistence(tmp, None, candle_builder=_InstrumentedBuilder())


if __name__ == "__main__":
    unittest.main()
