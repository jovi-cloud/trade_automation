"""P0.4 Deliverable 3: recoverable queue exhaustion.

Deterministic fakes only: a fake connection and repository, synchronous writer steps, and bounded
condition waits. No database, no live feed, no real ticker."""

from __future__ import annotations

import queue
import tempfile
import threading
import time
import unittest

from datetime import datetime
from types import SimpleNamespace

from src.integrations.kite import collector_cli
from src.integrations.kite.feed_health import HEALTH_HEALTHY, OperationalFeedHealthMonitor
from src.market_data.session import IST
from src.integrations.kite.persistence import LiveCandlePersistenceWorker
from tests.test_builder_synchronization import _collector_with_persistence
from tests.test_feed_health_monitoring import _build_test_calendar
from tests.test_kite_persistence import FakeDbConnection, _make_candle


class _Repo:
    """Writes succeed unless state['fail'] is set. An optional gate holds a write open (bounded)."""

    def __init__(self, state):
        self.state = state
        self.saved = []

    def register_instrument(self, *_a, **_k):
        pass

    def save_bars(self, bars):
        gate = self.state.get("gate")
        if gate is not None:
            gate.wait(timeout=10)
        if self.state.get("fail"):
            raise RuntimeError("write failed")
        self.saved.extend(bars)


class _ListSource:
    def __init__(self):
        self.candles = []

    def add(self, candle):
        self.candles.append(candle)

    def completed_candles(self, timeframe=None, symbol=None):
        return tuple(self.candles)


def _persistence(state, max_pending=2):
    conn = FakeDbConnection()
    repo = _Repo(state)
    worker = LiveCandlePersistenceWorker(
        connect=lambda: conn,
        repository_factory=lambda _c: repo,
        max_pending_candles=max_pending,
        batch_size=10,
        backoff_base_seconds=0.0,
        backoff_max_seconds=0.0,
    )
    return worker, repo


def _wait_until(predicate, timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


class QueueExhaustionRecoveryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _setup(self, *, fail=False, max_pending=2, max_queue_size=100):
        state = {"fail": fail}
        worker, repo = _persistence(state, max_pending)
        collector = _collector_with_persistence(self._tmp.name, worker)
        collector._queue = queue.Queue(maxsize=max_queue_size)
        collector.monitor.process_raw_tick = lambda *_a, **_k: None
        return collector, worker, repo, state

    def _offer(self, collector, candles):
        for candle in candles:
            collector.candle_builder._completed[candle.timeframe].append(candle)  # builder holds it first
            collector._submit_completed_candles([candle])

    def _raw(self, n):
        return [{"instrument_token": 1, "n": i} for i in range(n)]

    def test_queue_capacity_reached_enters_observable_backpressure_without_stopping(self):
        collector, worker, _repo, _state = self._setup()
        self._offer(collector, [_make_candle(0), _make_candle(1), _make_candle(2)])

        self.assertTrue(collector._backpressure_active)
        self.assertEqual(collector.backpressure_episodes, 1)
        self.assertFalse(collector._stop_event.is_set())    # exhaustion no longer stops the collector
        summary = collector.status_summary()
        self.assertTrue(summary["backpressure_active"])
        self.assertEqual(summary["backpressure_episodes"], 1)
        status = worker.status()
        self.assertTrue(status.capacity_exhausted)
        self.assertFalse(status.persistence_healthy)
        self.assertEqual(status.capacity_episodes, 1)
        self.assertEqual(collector.rejected_candle_enqueues, 2)
        self.assertEqual(status.unpersisted_candles, 3)      # rejected candles remain accounted for

    def test_rejected_candles_recovered_automatically_without_duplicate_persistence(self):
        collector, worker, repo, _state = self._setup()
        self._offer(collector, [_make_candle(0), _make_candle(1), _make_candle(2)])

        self.assertTrue(worker.flush_pending_once())         # writer succeeds: capacity genuinely returns
        collector.process_pending()                           # observes the recovered live state

        self.assertFalse(collector._backpressure_active)
        self.assertEqual(collector.backpressure_recoveries, 1)
        self.assertFalse(worker.status().capacity_exhausted)
        self.assertEqual(worker.status().capacity_recoveries, 1)
        keys = [worker._bar_key(bar) for bar in repo.saved]
        self.assertEqual(len(keys), 3)
        self.assertEqual(len(set(keys)), 3)                  # exactly once
        self.assertEqual(worker.status().unpersisted_candles, 0)
        self.assertEqual(collector.rejected_candle_enqueues, 2)  # recovery added no rejection

        collector._submit_completed_candles([_make_candle(3)])   # intake resumes
        self.assertEqual(collector.rejected_candle_enqueues, 2)

    def test_repeated_exhaustion_and_recovery_cycles_keep_cumulative_evidence(self):
        collector, worker, repo, _state = self._setup()
        for cycle in range(3):
            base = cycle * 10
            self._offer(collector, [_make_candle(base), _make_candle(base + 1), _make_candle(base + 2)])
            self.assertTrue(collector._backpressure_active, f"cycle {cycle}")
            self.assertTrue(worker.flush_pending_once())
            collector.process_pending()
            self.assertFalse(collector._backpressure_active, f"cycle {cycle}")

        self.assertEqual(collector.backpressure_episodes, 3)
        self.assertEqual(collector.backpressure_recoveries, 3)
        status = worker.status()
        self.assertEqual(status.capacity_episodes, 3)        # historical counters are never erased
        self.assertEqual(status.capacity_recoveries, 3)
        keys = [worker._bar_key(bar) for bar in repo.saved]
        self.assertEqual(len(keys), 9)
        self.assertEqual(len(set(keys)), 9)
        self.assertEqual(collector.rejected_candle_enqueues, 6)

    def test_writer_failure_keeps_backpressure_and_never_resumes_on_stale_status(self):
        collector, worker, repo, state = self._setup(fail=True)
        self._offer(collector, [_make_candle(0), _make_candle(1), _make_candle(2)])

        for _ in range(3):
            self.assertFalse(worker.flush_pending_once())
            collector.process_pending()
            self.assertTrue(collector._backpressure_active)
        self.assertEqual(collector.backpressure_recoveries, 0)
        self.assertEqual(collector.backpressure_episodes, 1)  # one episode, not one per failed attempt
        self.assertTrue(worker.status().capacity_exhausted)
        self.assertFalse(worker.status().persistence_healthy)
        self.assertGreaterEqual(worker.status().persistence_errors, 3)
        self.assertFalse(collector._stop_event.is_set())
        self.assertEqual(repo.saved, [])

        state["fail"] = False                                # writer genuinely recovers
        self.assertTrue(worker.flush_pending_once())
        collector.process_pending()
        self.assertFalse(collector._backpressure_active)
        self.assertEqual(collector.backpressure_recoveries, 1)

    def test_persistent_exhaustion_remains_visibly_degraded(self):
        collector, worker, _repo, _state = self._setup(fail=True)
        self._offer(collector, [_make_candle(0), _make_candle(1), _make_candle(2)])
        for _ in range(5):
            worker.flush_pending_once()
            collector.process_pending()
        status = worker.status()
        self.assertTrue(collector._backpressure_active)
        self.assertTrue(status.capacity_exhausted)
        self.assertFalse(status.persistence_healthy)
        self.assertEqual(status.unpersisted_candles, 3)
        self.assertTrue(collector.status_summary()["backpressure_active"])

    def test_unsafe_shutdown_cannot_clear_capacity(self):
        collector, worker, _repo, _state = self._setup()
        self._offer(collector, [_make_candle(0), _make_candle(1), _make_candle(2)])
        worker.stop(timeout_seconds=0.1, builder_safe=False)

        self.assertTrue(worker.flush_pending_once())          # the queued candle is written...
        status = worker.status()
        self.assertTrue(status.capacity_exhausted)            # ...but capacity cannot be confirmed recovered
        self.assertEqual(status.capacity_recoveries, 0)
        self.assertTrue(status.builder_pending_unknown)

    def test_shutdown_during_backpressure_reports_unresolved_work_and_exits_ten(self):
        collector, worker, _repo, _state = self._setup(fail=True)
        self._offer(collector, [_make_candle(0), _make_candle(1), _make_candle(2)])
        for raw in self._raw(2):
            collector._queue.put_nowait((None, raw))
        self.assertEqual(collector.process_pending(), 0)      # backpressure: no tick consumed

        collector.stop()

        self.assertEqual(collector.unprocessed_ticks_at_shutdown, 2)
        self.assertFalse(collector.shutdown_clean)
        status = worker.status()
        self.assertTrue(status.capacity_exhausted)
        self.assertGreater(status.unpersisted_candles, 0)
        code, reasons = collector_cli.evaluate_exit_outcome(
            runtime_auth_error=False,
            capacity_triggered=False,
            capacity_exhausted=status.capacity_exhausted,
            shutdown_clean=collector.shutdown_clean,
            final_flush_errors=0,
            alive_threads=(),
            unpersisted_candles=status.unpersisted_candles,
            unprocessed_ticks=collector.unprocessed_ticks_at_shutdown,
        )
        self.assertEqual(code, collector_cli.EXIT_CAPACITY_EXHAUSTED)
        self.assertEqual(reasons[0], "persistence_capacity_exhausted")
        self.assertIn("unprocessed_ticks_at_shutdown", reasons)
        self.assertIn("unpersisted_candles", reasons)

    def test_raw_ticks_dropped_during_backpressure_are_counted_and_queue_stays_bounded(self):
        collector, worker, _repo, _state = self._setup(max_queue_size=3)
        self._offer(collector, [_make_candle(0), _make_candle(1), _make_candle(2)])

        collector._enqueue_raw_ticks(self._raw(5))            # 3 accepted, 2 dropped at entry
        self.assertEqual(collector._queue.qsize(), 3)         # bounded
        self.assertEqual(collector.dropped_ticks, 2)
        self.assertEqual(collector.backpressure_dropped_ticks, 2)

        worker.flush_pending_once()
        processed = collector.process_pending()               # recovery resumes consuming the queue
        self.assertEqual(processed, 3)
        self.assertEqual(collector._queue.qsize(), 0)
        self.assertEqual(collector.dropped_ticks, 2)          # cumulative loss evidence retained
        self.assertEqual(collector.status_summary()["backpressure_dropped_ticks"], 2)

    def test_no_tick_consumption_or_builder_processing_during_backpressure(self):
        collector, _worker, _repo, _state = self._setup()
        self._offer(collector, [_make_candle(0), _make_candle(1), _make_candle(2)])

        def must_not_run(_tick):
            raise AssertionError("tick consumed during backpressure")

        collector.candle_builder.process_tick = must_not_run
        for raw in self._raw(2):
            collector._queue.put_nowait((None, raw))
        self.assertEqual(collector.process_pending(), 0)
        self.assertEqual(collector._queue.qsize(), 2)         # held, not consumed
        self.assertTrue(collector._update_backpressure())

    def test_writer_thread_clears_capacity_only_after_genuine_recovery(self):
        gate = threading.Event()
        state = {"fail": False, "gate": gate}
        worker, repo = _persistence(state, max_pending=2)
        source = _ListSource()
        worker._candle_source = source
        worker.start()
        try:
            a, b, c = _make_candle(0), _make_candle(1), _make_candle(2)
            source.add(a)
            worker.enqueue(a)                # writer takes it and is held at the gate
            source.add(b)
            worker.enqueue(b)                # soft limit: overflow, capacity episode
            source.add(c)
            worker.enqueue(c)                # hard capacity: rejected, held by the builder
            self.assertTrue(worker.is_capacity_exhausted())

            gate.set()                       # release the writer
            self.assertTrue(_wait_until(lambda: not worker.is_capacity_exhausted()))
            status = worker.status()
            self.assertEqual(status.persisted_candles, 3)
            self.assertEqual(status.unpersisted_candles, 0)
            self.assertEqual(status.capacity_recoveries, 1)
            self.assertEqual(len({worker._bar_key(bar) for bar in repo.saved}), 3)
        finally:
            gate.set()
            worker.stop(timeout_seconds=5)


class WriterBackoffBoundTests(unittest.TestCase):
    def test_backoff_stays_capped_after_very_long_failure_streaks(self):
        worker, _repo = _persistence({"fail": True}, max_pending=2)
        worker.backoff_base_seconds = 1.0
        worker.backoff_max_seconds = 30.0
        delay = None
        for _ in range(1100):  # previously overflowed float after ~1024 consecutive failures
            delay = worker._handle_batch_failure([], RuntimeError("write failed"))
        self.assertEqual(delay, 30.0)
        self.assertEqual(worker.consecutive_failures, 1100)


class WorkerLoopRecoveryTests(unittest.TestCase):
    """Drives the real NiftyLiveCollector._worker_loop on a thread. No ticker, no Kite, no external process_pending."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _collector(self, state):
        worker, repo = _persistence(state, max_pending=2)
        collector = _collector_with_persistence(self._tmp.name, worker)
        collector._queue = queue.Queue(maxsize=100)
        consumed = []
        collector.monitor.process_raw_tick = lambda raw, *_a, **_k: consumed.append(raw) or None
        checks = []
        real_update = collector._update_backpressure

        def observed_update():
            result = real_update()
            checks.append(result)
            return result

        collector._update_backpressure = observed_update
        return collector, worker, repo, consumed, checks

    def _exhaust(self, collector):
        for candle in (_make_candle(0), _make_candle(1), _make_candle(2)):
            collector.candle_builder._completed[candle.timeframe].append(candle)
            collector._submit_completed_candles([candle])

    def _start_loop(self, collector):
        thread = threading.Thread(target=collector._worker_loop, name="nifty-live-worker", daemon=True)
        thread.start()
        return thread

    def _stop_loop(self, collector, thread):
        collector._stop_event.set()
        thread.join(timeout=10)
        self.assertFalse(thread.is_alive())

    def test_worker_loop_detects_writer_recovery_and_resumes_consumption_automatically(self):
        gate = threading.Event()
        state = {"fail": False, "gate": gate}
        collector, worker, _repo, consumed, checks = self._collector(state)
        worker.start()
        try:
            self._exhaust(collector)                          # writer is held at the gate
            self.assertTrue(collector._backpressure_active)
            collector._queue.put_nowait((None, {"n": 1}))
            collector._queue.put_nowait((None, {"n": 2}))

            thread = self._start_loop(collector)
            self.assertTrue(_wait_until(lambda: len(checks) >= 2))   # loop is polling under backpressure
            self.assertEqual(consumed, [])                             # no tick consumed while backpressured
            self.assertEqual(collector._queue.qsize(), 2)

            gate.set()                                                 # writer genuinely recovers
            self.assertTrue(_wait_until(lambda: len(consumed) == 2))   # loop resumes without any external call
            self.assertTrue(_wait_until(lambda: collector.backpressure_recoveries == 1))
            self.assertFalse(collector._backpressure_active)
            self.assertFalse(worker.status().capacity_exhausted)
            self._stop_loop(collector, thread)
        finally:
            gate.set()
            worker.stop(timeout_seconds=5)

    def test_worker_loop_does_not_recover_when_writer_keeps_failing(self):
        state = {"fail": True}
        collector, worker, _repo, consumed, checks = self._collector(state)
        self._exhaust(collector)
        collector._queue.put_nowait((None, {"n": 1}))
        worker.start()
        thread = self._start_loop(collector)
        try:
            self.assertTrue(_wait_until(lambda: worker.status().persistence_errors >= 2))
            self.assertTrue(_wait_until(lambda: len(checks) >= 2))
            self.assertTrue(collector._backpressure_active)
            self.assertEqual(collector.backpressure_recoveries, 0)
            self.assertEqual(consumed, [])
            self.assertTrue(worker.status().capacity_exhausted)
        finally:
            self._stop_loop(collector, thread)
            worker.stop(timeout_seconds=5)

    def test_worker_loop_does_not_recover_when_writer_is_dead(self):
        collector, worker, _repo, consumed, checks = self._collector({"fail": False})
        self._exhaust(collector)                                  # the writer thread is never started
        collector._queue.put_nowait((None, {"n": 1}))
        thread = self._start_loop(collector)
        try:
            self.assertTrue(_wait_until(lambda: len(checks) >= 2))
            self.assertFalse(worker.is_writer_alive())
            self.assertTrue(collector._backpressure_active)
            self.assertEqual(collector.backpressure_recoveries, 0)
            self.assertEqual(consumed, [])
            self.assertTrue(worker.status().capacity_exhausted)
        finally:
            self._stop_loop(collector, thread)


class FeedHealthAfterBackpressureTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _reconciler(self, *, caught_up):
        stub = SimpleNamespace(
            reconcile_healthy=True,
            session_expired=False,
            capacity_exhausted=False,
            failed_windows=0,
            reconcile_errors=0,
            historical_api_calls_failed=0,
            pending_windows=0 if caught_up else 3,
            last_reconcile_at=None,
            caught_up=caught_up,
            retry_pending_windows=0,
            unresolved_gap_windows=0,
            unresolved_missing_bars=0,
            exhausted_gap_windows=0,
            calendar_coverage_unknown=False,
            reconcile_runs=1,
            last_reconcile_error=None,
            has_checked_db=True,
            startup_scan_pending=False,
        )
        stub.status = lambda: stub
        return stub

    def _run_backpressure_then_recover(self, *, drop_ticks):
        state = {"fail": False}
        worker, _repo = _persistence(state, max_pending=2)
        collector = _collector_with_persistence(self._tmp.name, worker)
        collector._queue = queue.Queue(maxsize=2)
        collector.monitor.process_raw_tick = lambda *_a, **_k: None
        for candle in (_make_candle(0), _make_candle(1), _make_candle(2)):
            collector.candle_builder._completed[candle.timeframe].append(candle)
            collector._submit_completed_candles([candle])
        if drop_ticks:
            collector._enqueue_raw_ticks([{"instrument_token": 1, "n": i} for i in range(5)])
        self.assertTrue(worker.flush_pending_once())          # writer genuinely recovers
        collector.process_pending()
        self.assertFalse(collector._backpressure_active)
        return collector, worker

    def _assess(self, collector, worker, reconciler):
        return OperationalFeedHealthMonitor(_build_test_calendar()).assess(
            as_of=datetime(2030, 1, 4, 9, 20, 15, tzinfo=IST),
            monitor=collector.monitor,
            candle_builder=collector.candle_builder,
            persistence_worker=worker,
            reconciler=reconciler,
            collector_summary=collector.status_summary(),
            dropped_ticks=collector.dropped_ticks,
        )

    def test_raw_ticks_dropped_during_backpressure_remain_counted_and_visible_to_feed_health(self):
        collector, worker = self._run_backpressure_then_recover(drop_ticks=True)
        report = self._assess(collector, worker, self._reconciler(caught_up=True))
        self.assertEqual(collector.dropped_ticks, 3)              # 5 offered, 2 queued, 3 dropped
        self.assertEqual(collector.backpressure_dropped_ticks, 3)
        self.assertEqual(report.data_quality_health.dropped_ticks, 3)
        self.assertTrue(report.data_quality_health.degraded)

    def test_persistence_recovery_alone_does_not_declare_feed_fully_recovered(self):
        collector, worker = self._run_backpressure_then_recover(drop_ticks=True)
        report = self._assess(collector, worker, self._reconciler(caught_up=False))
        self.assertTrue(report.persistence_health.healthy)
        self.assertFalse(report.persistence_health.capacity_exhausted)
        self.assertTrue(report.data_quality_health.degraded)
        self.assertNotEqual(report.overall_state, HEALTH_HEALTHY)

    def test_reconciliation_catch_up_remains_an_independent_requirement(self):
        collector, worker = self._run_backpressure_then_recover(drop_ticks=False)
        behind = self._assess(collector, worker, self._reconciler(caught_up=False))
        self.assertTrue(behind.persistence_health.healthy)        # persistence has recovered
        self.assertFalse(behind.reconciliation_health.caught_up)  # catch-up is still outstanding
        self.assertNotEqual(behind.overall_state, HEALTH_HEALTHY)
        # Persistence recovery must not flip the reconciler's own signal either way.
        ahead = self._assess(collector, worker, self._reconciler(caught_up=True))
        self.assertTrue(ahead.reconciliation_health.caught_up)
        self.assertTrue(ahead.persistence_health.healthy)


if __name__ == "__main__":
    unittest.main()
