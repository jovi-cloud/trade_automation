"""P0.4 Deliverable 2: explicit accounting of rejected candles and shutdown data.

Fake connection, repository, builder and worker objects only. No database, no ticker, no live feed."""

from __future__ import annotations

import queue
import threading
import unittest
from types import SimpleNamespace

from src.integrations.kite import collector_cli
from src.integrations.kite.persistence import LiveCandlePersistenceWorker
from tests.test_kite_live_collector import _setup_collector
from tests.test_kite_persistence import FakeBarRepository, FakeDbConnection, _make_candle


class _CandleSource:
    """Stands in for the builder's completed-candle list (the real recovery source)."""

    def __init__(self):
        self.candles = []

    def completed_candles(self, timeframe=None, symbol=None):
        return tuple(self.candles)


def _worker(source, max_pending):
    conn = FakeDbConnection()
    repo = FakeBarRepository(conn)
    return LiveCandlePersistenceWorker(
        connect=lambda: conn,
        repository_factory=lambda _c: repo,
        max_pending_candles=max_pending,
        batch_size=10,
        candle_source=source,
    )


class _FakeBuilder:
    """Records every access so tests can prove the builder was (or was not) touched."""

    timeframes = ("1m", "5m")
    late_ticks = 0
    late_ticks_by_timeframe = {}

    def __init__(self, forming=()):
        self._forming = list(forming)
        self.calls = []

    def process_tick(self, tick):
        self.calls.append("process_tick")
        return []

    def flush(self, now):
        self.calls.append("flush")
        return []

    def forming_candles(self, symbol=None, timeframe=None):
        self.calls.append("forming_candles")
        return list(self._forming)

    def completed_candles(self, timeframe=None, symbol=None):
        self.calls.append("completed_candles")
        return ()


class _ExhaustedPersistence:
    """Persistence with no headroom, so process_pending() leaves raw ticks queued."""

    max_pending_candles = 1
    _on_capacity_exhausted = None

    def is_capacity_exhausted(self):
        return True

    def available_capacity(self):
        return 0

    def is_writer_alive(self):
        return False

    def stop(self, *, timeout_seconds=0, builder_safe=True):
        return SimpleNamespace(persistence_shutdown_clean=True, persistence_errors=0)

    def status(self):
        return SimpleNamespace(
            persistence_healthy=True, persisted_candles=0, unpersisted_candles=0,
            max_pending_candles=1, capacity_exhausted=True, overflow_events=0,
            persistence_errors=0, last_persistence_error=None, pending_timestamps=(),
            persistence_shutdown_clean=True, rejected_enqueues=0, builder_pending_unknown=False,
            capacity_episodes=0, capacity_recoveries=0,
        )


def _raw(n):
    return {"instrument_token": 1, "last_price": 24500 + n}


class RejectedEnqueueTests(unittest.TestCase):
    def test_rejected_enqueues_are_counted_and_candles_stay_recoverable(self):
        source = _CandleSource()
        worker = _worker(source, max_pending=2)  # soft limit 1, so the second candle overflows
        a, b, c = _make_candle(0), _make_candle(1), _make_candle(2)

        source.candles.append(a)
        self.assertTrue(worker.enqueue(a))          # queued
        source.candles.append(b)
        self.assertFalse(worker.enqueue(b))         # soft limit: rejected, held in overflow
        source.candles.append(c)
        self.assertFalse(worker.enqueue(c))         # hard capacity: rejected, held only by the builder

        status = worker.status()
        self.assertEqual(status.rejected_enqueues, 2)
        self.assertEqual(status.unpersisted_candles, 3)  # all three still accounted for, none lost

    def test_recovered_candles_persist_and_are_not_counted_as_new_rejections(self):
        source = _CandleSource()
        worker = _worker(source, max_pending=2)
        a, b, c = _make_candle(0), _make_candle(1), _make_candle(2)
        for candle in (a, b, c):
            source.candles.append(candle)
            worker.enqueue(candle)
        self.assertEqual(worker.status().rejected_enqueues, 2)

        worker.flush_pending_once()

        status = worker.status()
        self.assertEqual(status.persisted_candles, 3)
        self.assertEqual(status.unpersisted_candles, 0)
        self.assertEqual(status.rejected_enqueues, 2)  # recovery did not add rejections

    def test_collector_counts_only_false_enqueue_returns(self):
        with _tmp() as tmp:
            collector, _ = _setup_collector(tmp)
            source = _CandleSource()
            worker = _worker(source, max_pending=2)
            collector.persistence_worker = worker
            # A real builder appends a candle to its completed list just before it is submitted.
            for i in range(3):
                candle = _make_candle(i)
                source.candles.append(candle)
                collector._submit_completed_candles([candle])
                expected = 0 if i == 0 else i  # first accepted; second (soft) and third (hard) rejected
                self.assertEqual(collector.rejected_candle_enqueues, expected)
            self.assertEqual(worker.status().rejected_enqueues, collector.rejected_candle_enqueues)


class ShutdownAccountingTests(unittest.TestCase):
    def test_raw_ticks_left_queued_at_shutdown_are_counted_and_make_shutdown_unclean(self):
        with _tmp() as tmp:
            collector, _ = _setup_collector(tmp)
            collector.persistence_worker = _ExhaustedPersistence()
            for i in range(3):
                collector._queue.put_nowait((None, _raw(i)))
            collector.stop()
            self.assertEqual(collector.unprocessed_ticks_at_shutdown, 3)
            self.assertFalse(collector.shutdown_clean)

    def test_queue_full_drops_and_shutdown_unprocessed_ticks_are_distinct(self):
        with _tmp() as tmp:
            collector, _ = _setup_collector(tmp, max_queue_size=2)
            collector.persistence_worker = _ExhaustedPersistence()
            collector._enqueue_raw_ticks([_raw(i) for i in range(5)])  # 2 queued, 3 dropped at entry
            collector.stop()
            self.assertEqual(collector.dropped_ticks, 3)
            self.assertEqual(collector.unprocessed_ticks_at_shutdown, 2)
            summary = collector.status_summary()
            self.assertEqual(summary["dropped_ticks"], 3)
            self.assertEqual(summary["unprocessed_ticks_at_shutdown"], 2)

    def test_forming_candle_skipped_at_shutdown_is_reported_without_failing_shutdown(self):
        with _tmp() as tmp:
            collector, _ = _setup_collector(tmp)
            collector.candle_builder = _FakeBuilder(forming=[object()])
            collector.stop()
            self.assertEqual(collector.forming_candles_skipped_at_shutdown, 1)
            self.assertEqual(collector.unprocessed_ticks_at_shutdown, 0)
            self.assertTrue(collector.shutdown_clean)  # forming candles are never persisted by design
            self.assertEqual(collector.status_summary()["forming_candles_skipped_at_shutdown"], 1)

    def test_stop_with_live_worker_does_not_invoke_builder_or_process_pending(self):
        with _tmp() as tmp:
            collector, _ = _setup_collector(tmp)
            builder = _FakeBuilder(forming=[object()])
            collector.candle_builder = builder
            collector.join_timeout_seconds = 0.05
            release = threading.Event()
            worker = threading.Thread(target=release.wait, name="nifty-live-worker", daemon=True)
            worker.start()
            collector._worker_thread = worker
            calls = []
            collector.process_pending = lambda **_kw: calls.append("process_pending") or 0
            try:
                collector.stop()
                self.assertEqual(calls, [])
                self.assertEqual(builder.calls, [])
                self.assertIsNone(collector.forming_candles_skipped_at_shutdown)
                self.assertIn("nifty-live-worker", collector.alive_threads_after_shutdown)
                self.assertFalse(collector.shutdown_clean)
            finally:
                release.set()
                worker.join(timeout=2)

    def test_clean_shutdown_with_empty_queue_and_no_worker_is_unchanged(self):
        with _tmp() as tmp:
            collector, _ = _setup_collector(tmp)
            collector.candle_builder = _FakeBuilder()
            collector.stop()
            self.assertTrue(collector.shutdown_clean)
            self.assertEqual(collector.unprocessed_ticks_at_shutdown, 0)
            self.assertEqual(collector.forming_candles_skipped_at_shutdown, 0)
            self.assertEqual(collector.alive_threads_after_shutdown, ())
            code, reasons = collector_cli.evaluate_exit_outcome(
                runtime_auth_error=False, capacity_triggered=False, capacity_exhausted=False,
                shutdown_clean=collector.shutdown_clean, final_flush_errors=0,
                alive_threads=(), unpersisted_candles=0,
                unprocessed_ticks=collector.unprocessed_ticks_at_shutdown,
            )
            self.assertEqual((code, reasons), (0, ()))


class ExitReasonTests(unittest.TestCase):
    def test_unprocessed_ticks_map_to_code_11_with_reason(self):
        code, reasons = collector_cli.evaluate_exit_outcome(
            runtime_auth_error=False, capacity_triggered=False, capacity_exhausted=False,
            shutdown_clean=False, final_flush_errors=0, alive_threads=(),
            unpersisted_candles=0, unprocessed_ticks=2,
        )
        self.assertEqual(code, 11)
        self.assertEqual(reasons, ("shutdown_unclean", "unprocessed_ticks_at_shutdown"))

    def test_unpersisted_candles_still_take_code_12_over_unprocessed_ticks(self):
        code, reasons = collector_cli.evaluate_exit_outcome(
            runtime_auth_error=False, capacity_triggered=False, capacity_exhausted=False,
            shutdown_clean=False, final_flush_errors=0, alive_threads=(),
            unpersisted_candles=1, unprocessed_ticks=2,
        )
        self.assertEqual(code, 12)
        self.assertIn("unprocessed_ticks_at_shutdown", reasons)
        self.assertIn("unpersisted_candles", reasons)


class _RecordingBuilder(_FakeBuilder):
    """Builder that also exposes its completed list to persistence, and records every read."""

    def __init__(self, completed=()):
        super().__init__()
        self._completed = list(completed)

    def completed_candles(self, timeframe=None, symbol=None):
        self.calls.append("completed_candles")
        return tuple(self._completed)


class BuilderOwnershipTests(unittest.TestCase):
    def test_persistence_shutdown_with_builder_unsafe_never_reads_the_builder(self):
        builder = _RecordingBuilder(completed=[_make_candle(5), _make_candle(6)])
        worker = _worker(builder, max_pending=10)
        worker.enqueue(_make_candle(0))  # queued persistence work, must still be drained
        builder.calls.clear()

        status = worker.stop(timeout_seconds=0.1, builder_safe=False)

        self.assertEqual(builder.calls, [])
        self.assertTrue(status.builder_pending_unknown)
        self.assertFalse(status.persistence_shutdown_clean)
        self.assertEqual(status.persisted_candles, 1)      # queued work persisted
        self.assertEqual(status.unpersisted_candles, 0)    # lower bound only: builder candles not counted
        self.assertEqual(worker.status().builder_pending_unknown, True)
        self.assertEqual(builder.calls, [])                # status() also stays off the builder

    def test_normal_persistence_shutdown_recovers_builder_pending_candles_after_worker_stopped(self):
        builder = _RecordingBuilder()
        worker = _worker(builder, max_pending=2)
        a, b, c = _make_candle(0), _make_candle(1), _make_candle(2)
        for candle in (a, b, c):
            builder._completed.append(candle)
            worker.enqueue(candle)
        self.assertEqual(worker.status().rejected_enqueues, 2)

        status = worker.stop(timeout_seconds=0.1)

        self.assertFalse(status.builder_pending_unknown)
        self.assertEqual(status.persisted_candles, 3)
        self.assertEqual(status.unpersisted_candles, 0)
        self.assertTrue(status.persistence_shutdown_clean)
        self.assertEqual(status.rejected_enqueues, 2)      # exactly-once: recovery adds no rejection

    def test_collector_worker_terminating_in_time_follows_normal_shutdown(self):
        with _tmp() as tmp:
            collector, _ = _setup_collector(tmp)
            builder = _RecordingBuilder(completed=[_make_candle(0), _make_candle(1)])
            collector.candle_builder = builder
            worker = _worker(builder, max_pending=10)
            collector.persistence_worker = worker
            done = threading.Thread(target=lambda: None, name="nifty-live-worker")
            done.start()
            done.join()
            collector._worker_thread = done
            builder.calls.clear()

            collector.stop()

            self.assertIn("flush", builder.calls)              # normal drain path ran
            self.assertTrue(collector.shutdown_clean)
            self.assertEqual(collector.alive_threads_after_shutdown, ())
            self.assertEqual(worker.status().persisted_candles, 2)
            self.assertEqual(worker.status().unpersisted_candles, 0)
            self.assertFalse(worker.status().builder_pending_unknown)

    def test_collector_live_worker_gives_unclean_shutdown_without_concurrent_builder_access(self):
        with _tmp() as tmp:
            collector, _ = _setup_collector(tmp, statuses=[])
            builder = _RecordingBuilder(
                completed=[_make_candle(0), _make_candle(1), _make_candle(2)],
                # _make_candle(0) is queued below, so the builder holds only the two later candles pending.
            )
            collector.candle_builder = builder
            worker = _worker(builder, max_pending=10)
            collector.persistence_worker = worker
            queued = _make_candle(0)
            worker.enqueue(queued)  # persistence queue, no writer thread (drained by the shutdown path)
            collector.join_timeout_seconds = 0.05
            release = threading.Event()
            live = threading.Thread(target=release.wait, name="nifty-live-worker", daemon=True)
            live.start()
            collector._worker_thread = live
            builder.calls.clear()
            try:
                collector.stop()
                self.assertEqual(builder.calls, [])                     # no builder access at all
                self.assertFalse(collector.shutdown_clean)
                self.assertIn("nifty-live-worker", collector.alive_threads_after_shutdown)
                self.assertIsNone(collector.forming_candles_skipped_at_shutdown)
                persist = worker.status()
                self.assertTrue(persist.builder_pending_unknown)        # unknown, not zero
                self.assertEqual(persist.persisted_candles, 1)          # queued work preserved and written
                self.assertEqual(persist.unpersisted_candles, 0)        # lower bound: builder candles uninspected
                summary = collector.status_summary()
                self.assertTrue(summary["builder_pending_unknown"])
            finally:
                release.set()
                live.join(timeout=2)


def _tmp():
    import tempfile

    return tempfile.TemporaryDirectory()


if __name__ == "__main__":
    unittest.main()
