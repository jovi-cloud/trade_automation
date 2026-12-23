"""Mocked unit tests for Stage L4.2 LiveCandlePersistenceWorker and collector integration."""

import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import threading
import time
import unittest

from src.integrations.kite import (
    KiteAuthConfig,
    KiteInstrumentCache,
    KiteInstrumentService,
    KiteSession,
    LiveCandle,
    LiveCandleBuilder,
    LiveCandlePersistenceWorker,
    LiveTick,
    LocalTokenStore,
    NiftyLiveCollector,
    TIMEFRAME_1M,
    TIMEFRAME_5M,
    VOLUME_UNAVAILABLE,
)
from src.market_data.models import VOLUME_UNAVAILABLE as MODEL_VOLUME_UNAVAILABLE
from src.market_data.session import IST
from tests.test_kite_live_collector import (
    FAKE_ACCESS_TOKEN,
    FAKE_API_KEY,
    FAKE_API_SECRET,
    SpyRestClient,
    SpyTicker,
)


def _make_candle(
    minute_offset,
    *,
    timeframe=TIMEFRAME_1M,
    price="24500.50",
    volume=None,
    volume_status=VOLUME_UNAVAILABLE,
    is_complete=True,
):
    ts = datetime(2026, 12, 4, 9, 15, tzinfo=IST) + timedelta(minutes=minute_offset)
    p = Decimal(price)
    return LiveCandle(
        symbol="NIFTY",
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=p,
        high=p + Decimal("2"),
        low=p - Decimal("1"),
        close=p + Decimal("1"),
        volume=volume,
        volume_status=volume_status,
        source="kite_websocket",
        is_complete=is_complete,
        tick_count=3,
    )


class FakeDbConnection:
    def __init__(self, *, on_commit=None, on_rollback=None, on_close=None):
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self._on_commit = on_commit
        self._on_rollback = on_rollback
        self._on_close = on_close

    def commit(self):
        self.commits += 1
        if self._on_commit is not None:
            self._on_commit()

    def rollback(self):
        self.rollbacks += 1
        if self._on_rollback is not None:
            self._on_rollback()

    def close(self):
        self.closed = True
        if self._on_close is not None:
            self._on_close()


class FakeBarRepository:
    def __init__(self, conn, *, fail_times=0, block_event=None, secret_in_error=None):
        self.conn = conn
        self.fail_times = fail_times
        self.block_event = block_event
        self.secret_in_error = secret_in_error
        self.registered = []
        self.saved_batches = []
        self.saved_bars = []
        self.save_calls = 0

    def register_instrument(
        self, symbol, *, exchange, instrument_type, is_fno=False, is_active=True
    ):
        self.registered.append((symbol, exchange, instrument_type, is_fno, is_active))

    def save_bars(self, bars):
        self.save_calls += 1
        if self.block_event is not None:
            self.block_event.wait(timeout=5.0)
        if self.save_calls <= self.fail_times:
            secret = self.secret_in_error or ""
            raise RuntimeError(f"db write failed {secret}".strip())
        batch = list(bars)
        self.saved_batches.append(batch)
        self.saved_bars.extend(batch)
        return len(batch)


def _make_collector_with_persistence(tmp, *, persistence_worker=None, clock=None):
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
    cache = KiteInstrumentCache(Path(tmp) / ".kite" / "instruments_nse.json")
    now_ist = datetime(2026, 12, 4, 9, 15, tzinfo=IST)
    inst_svc = KiteInstrumentService(
        config,
        token_store=store,
        cache=cache,
        kite_factory=lambda _k: SpyRestClient(),
        clock=lambda: now_ist,
    )
    tickers = []

    def _factory(api_key, access_token):
        ticker = SpyTicker(api_key, access_token)
        tickers.append(ticker)
        return ticker

    collector = NiftyLiveCollector(
        config,
        token_store=store,
        instrument_service=inst_svc,
        ticker_factory=_factory,
        persistence_worker=persistence_worker,
        persist_shutdown_timeout_seconds=0.2,
        clock=clock,
    )
    return collector, tickers


class LiveCandlePersistenceWorkerTests(unittest.TestCase):
    def test_persists_completed_1m_and_5m_candles_with_unavailable_volume_and_nifty_registration(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn)
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            batch_size=10,
        )
        worker.start()
        try:
            self.assertTrue(worker.enqueue(_make_candle(0, timeframe=TIMEFRAME_1M)))
            self.assertTrue(worker.enqueue(_make_candle(0, timeframe=TIMEFRAME_5M)))
            status = worker.stop(timeout_seconds=2.0)
        finally:
            if worker.is_writer_alive():
                worker.stop(timeout_seconds=0.5)

        self.assertTrue(status.persistence_shutdown_clean)
        self.assertTrue(status.persistence_healthy)
        self.assertEqual(status.persisted_candles, 2)
        self.assertEqual(status.unpersisted_candles, 0)
        self.assertEqual(repo.registered, [("NIFTY", "NSE", "INDEX", False, True)])
        self.assertEqual(len(repo.saved_bars), 2)
        self.assertEqual({b.timeframe for b in repo.saved_bars}, {"1m", "5m"})
        for bar in repo.saved_bars:
            self.assertEqual(bar.volume, 0)
            self.assertEqual(bar.volume_status, MODEL_VOLUME_UNAVAILABLE)
            self.assertEqual(bar.source, "kite_websocket")
        self.assertGreaterEqual(conn.commits, 1)
        self.assertTrue(conn.closed)

    def test_batch_commits_respect_batch_size(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn)
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            batch_size=2,
        )
        for i in range(5):
            worker.enqueue(_make_candle(i, timeframe=TIMEFRAME_1M))

        worker.flush_pending_once()
        self.assertEqual([len(b) for b in repo.saved_batches], [2, 2, 1])
        self.assertEqual(conn.commits, 3)
        self.assertEqual(worker.status().persisted_candles, 5)
        self.assertEqual(worker.status().unpersisted_candles, 0)

    def test_rollback_retry_and_redacted_error_then_recovery(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn, fail_times=1, secret_in_error="SECRET_DB_PASS")
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            backoff_base_seconds=0.0,
            backoff_max_seconds=30.0,
            secrets=("SECRET_DB_PASS",),
        )
        c0 = _make_candle(0, timeframe=TIMEFRAME_1M)
        worker.enqueue(c0)

        ok_first = worker.flush_pending_once()
        self.assertFalse(ok_first)
        self.assertEqual(conn.rollbacks, 1)
        status_after_fail = worker.status()
        self.assertFalse(status_after_fail.persistence_healthy)
        self.assertEqual(status_after_fail.unpersisted_candles, 1)
        self.assertEqual(status_after_fail.persisted_candles, 0)
        self.assertNotIn("SECRET_DB_PASS", status_after_fail.last_persistence_error)
        self.assertIn("[REDACTED]", status_after_fail.last_persistence_error)

        ok_second = worker.flush_pending_once()
        self.assertTrue(ok_second)
        status_recovered = worker.status()
        self.assertTrue(status_recovered.persistence_healthy)
        self.assertEqual(status_recovered.persisted_candles, 1)
        self.assertEqual(status_recovered.unpersisted_candles, 0)
        self.assertEqual(worker.consecutive_failures, 0)
        self.assertEqual(status_recovered.persistence_errors, 1)

    def test_exponential_backoff_capped_at_30_seconds(self):
        worker = LiveCandlePersistenceWorker(
            backoff_base_seconds=1.0,
            backoff_max_seconds=30.0,
        )
        delays = [
            worker._handle_batch_failure([], RuntimeError("db down"))
            for _ in range(7)
        ]
        self.assertEqual(delays, [1.0, 2.0, 4.0, 8.0, 16.0, 30.0, 30.0])

    def test_overflow_retains_complete_ohlcv_payload_without_silent_loss(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn, fail_times=10)
        exhausted_calls = []
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            max_pending_candles=3,
            backoff_base_seconds=0.0,
            on_capacity_exhausted=lambda: exhausted_calls.append(True),
        )
        c0 = _make_candle(0, timeframe=TIMEFRAME_1M)
        c1 = _make_candle(1, timeframe=TIMEFRAME_1M)
        c2 = _make_candle(2, timeframe=TIMEFRAME_1M, price="24510.25")

        self.assertTrue(worker.enqueue(c0))
        # Fail once so c0 stays in retry buffer (counts toward combined capacity).
        self.assertFalse(worker.flush_pending_once())
        self.assertTrue(worker.enqueue(c1))
        # Now retry_buffer=1, queue=1 -> soft_limit=2 reached; c2 retained in _overflow_buffer within max_pending_candles=3.
        accepted = worker.enqueue(c2)
        self.assertFalse(accepted)
        self.assertEqual(len(exhausted_calls), 1)
        self.assertEqual(len(worker._overflow_buffer), 1)
        retained_bar = worker._overflow_buffer[0]
        self.assertEqual(retained_bar.open, Decimal("24510.25"))
        self.assertEqual(retained_bar.high, Decimal("24512.25"))
        self.assertEqual(retained_bar.low, Decimal("24509.25"))
        self.assertEqual(retained_bar.close, Decimal("24511.25"))
        self.assertEqual(retained_bar.volume, 0)

        status = worker.status()
        self.assertTrue(status.capacity_exhausted)
        self.assertFalse(status.persistence_healthy)
        self.assertEqual(status.overflow_events, 1)
        self.assertEqual(status.unpersisted_candles, 3)
        self.assertEqual(len(status.pending_timestamps), 3)
        self.assertIn((c2.timeframe, c2.timestamp.isoformat()), status.pending_timestamps)

        # Shutdown while candles remain unpersisted cannot report clean.
        stop_status = worker.stop(timeout_seconds=0.2)
        self.assertFalse(stop_status.persistence_shutdown_clean)
        self.assertEqual(stop_status.unpersisted_candles, 3)

    def test_overflow_candle_recovered_and_committed_exactly_once(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn, fail_times=1)
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            max_pending_candles=3,
            batch_size=2,
            backoff_base_seconds=0.0,
        )
        c0 = _make_candle(0, timeframe=TIMEFRAME_1M, price="24500.00")
        c1 = _make_candle(1, timeframe=TIMEFRAME_1M, price="24505.00")
        c2 = _make_candle(2, timeframe=TIMEFRAME_1M, price="24510.50")

        self.assertTrue(worker.enqueue(c0))
        self.assertFalse(worker.flush_pending_once())
        self.assertTrue(worker.enqueue(c1))
        self.assertFalse(worker.enqueue(c2))
        self.assertEqual(len(worker._overflow_buffer), 1)

        # DB recovers: flush_pending_once commits c0, c1, and recovered c2 exactly once.
        self.assertTrue(worker.flush_pending_once())
        status = worker.status()
        self.assertTrue(status.persistence_healthy)
        self.assertFalse(status.capacity_exhausted)
        self.assertEqual(status.persisted_candles, 3)
        self.assertEqual(status.unpersisted_candles, 0)
        self.assertEqual(len(worker._overflow_buffer), 0)
        saved_keys = [(b.timeframe, b.timestamp) for b in repo.saved_bars]
        self.assertEqual(len(saved_keys), 3)
        self.assertEqual(len(set(saved_keys)), 3)
        c2_bar = [b for b in repo.saved_bars if b.timestamp == c2.timestamp][0]
        self.assertEqual(c2_bar.open, Decimal("24510.50"))
        self.assertEqual(c2_bar.close, Decimal("24511.50"))

    def test_combined_capacity_includes_builder_held_overflow_and_bounded_structure(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn, fail_times=1)
        builder = LiveCandleBuilder(allowed_symbols=("NIFTY",))
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            max_pending_candles=3,
            batch_size=2,
            backoff_base_seconds=0.0,
            candle_source=builder,
        )
        t0 = datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST)

        def _tick(offset, price):
            return builder.process_tick(
                LiveTick(
                    symbol="NIFTY",
                    instrument_token=256265,
                    mode="full",
                    tradable=False,
                    last_price=Decimal(price),
                    volume_traded=None,
                    exchange_timestamp=t0 + timedelta(minutes=offset),
                    received_at=t0 + timedelta(minutes=offset),
                )
            )

        self.assertEqual(_tick(0, "24500"), ())
        c0 = _tick(1, "24501")[0]
        self.assertTrue(worker.enqueue(c0))
        self.assertFalse(worker.flush_pending_once())

        c1 = _tick(2, "24502")[0]
        self.assertTrue(worker.enqueue(c1))

        # Produce c2 in builder without enqueuing it yet: combined capacity already counts it!
        _c2 = _tick(3, "24503")[0]
        self.assertEqual(worker.status().unpersisted_candles, 3)
        self.assertEqual(worker.available_capacity(), 0)

        # Attempting to enqueue a 4th candle beyond max_pending_candles=3 does NOT grow an unbounded buffer.
        extra = _make_candle(9, timeframe=TIMEFRAME_1M)
        self.assertFalse(worker.enqueue(extra))
        self.assertEqual(len(worker._overflow_buffer), 0)

        # Once DB recovers, builder-held c2 is recovered and committed exactly once.
        self.assertTrue(worker.flush_pending_once())
        status = worker.status()
        self.assertEqual(status.persisted_candles, 3)
        self.assertEqual(status.unpersisted_candles, 0)
        self.assertTrue(status.persistence_healthy)
        saved_keys = [(b.timeframe, b.timestamp) for b in repo.saved_bars]
        self.assertEqual(len(saved_keys), 3)
        self.assertEqual(len(set(saved_keys)), 3)

    def test_shutdown_timeout_reports_unclean_when_writer_blocked(self):
        block_event = threading.Event()
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn, block_event=block_event)
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
        )
        worker.start()
        worker.enqueue(_make_candle(0, timeframe=TIMEFRAME_1M))
        time.sleep(0.05)  # Allow writer thread to enter blocked save_bars.
        try:
            status = worker.stop(timeout_seconds=0.05)
            self.assertTrue(worker.is_writer_alive())
            self.assertFalse(status.persistence_shutdown_clean)
            self.assertGreater(status.unpersisted_candles, 0)
        finally:
            block_event.set()
            worker.stop(timeout_seconds=1.0)


class CollectorPersistenceIntegrationTests(unittest.TestCase):
    def test_collector_persists_only_completed_candles_and_excludes_forming(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn)
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
        )
        current_time = [datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST)]
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _make_collector_with_persistence(
                tmp,
                persistence_worker=worker,
                clock=lambda: current_time[0],
            )
            collector.start(threaded_ticker=True)
            ticker = tickers[0]

            # Tick at 09:15:10 -> forming 1m and forming 5m only.
            ticker.on_ticks(
                ticker,
                [
                    {
                        "instrument_token": 256265,
                        "last_price": 24500.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST),
                    }
                ],
            )
            collector.process_pending(now=datetime(2026, 12, 4, 9, 15, 15, tzinfo=IST))
            time.sleep(0.05)
            self.assertEqual(len(repo.saved_bars), 0)

            # Tick at 09:16:05 -> finalizes 09:15 1m candle, 5m still forming.
            current_time[0] = datetime(2026, 12, 4, 9, 16, 5, tzinfo=IST)
            ticker.on_ticks(
                ticker,
                [
                    {
                        "instrument_token": 256265,
                        "last_price": 24505.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 16, 5, tzinfo=IST),
                    }
                ],
            )
            collector.stop()

            summary = collector.status_summary()
            self.assertTrue(summary["persistence_enabled"])
            self.assertTrue(summary["persistence_healthy"])
            self.assertTrue(summary["persistence_shutdown_clean"])
            self.assertTrue(summary["shutdown_clean"])
            self.assertEqual(summary["alive_threads"], [])
            self.assertEqual(summary["persisted_candles"], 1)
            self.assertEqual(summary["unpersisted_candles"], 0)
            self.assertEqual(len(repo.saved_bars), 1)
            self.assertEqual(repo.saved_bars[0].timeframe, "1m")

    def test_collector_without_persistence_preserves_disabled_behaviour(self):
        with tempfile.TemporaryDirectory() as tmp:
            collector, _tickers = _make_collector_with_persistence(
                tmp,
                persistence_worker=None,
                clock=lambda: datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST),
            )
            collector.start(threaded_ticker=True)
            collector.stop()
            summary = collector.status_summary()
            self.assertFalse(summary["persistence_enabled"])
            self.assertNotIn("persisted_candles", summary)
            self.assertTrue(summary["shutdown_clean"])

    def test_multiple_completed_candles_during_shutdown_are_accounted_for_and_persisted(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn)
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            max_pending_candles=10,
        )
        current_time = [datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST)]
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _make_collector_with_persistence(
                tmp,
                persistence_worker=worker,
                clock=lambda: current_time[0],
            )
            collector.start(threaded_ticker=True)
            ticker = tickers[0]

            # Tick at 09:15:10, then flush at 09:20:05 during stop() -> closes both 1m and 5m.
            ticker.on_ticks(
                ticker,
                [
                    {
                        "instrument_token": 256265,
                        "last_price": 24500.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST),
                    }
                ],
            )
            current_time[0] = datetime(2026, 12, 4, 9, 20, 5, tzinfo=IST)
            collector.stop()

            summary = collector.status_summary()
            self.assertEqual(summary["persisted_candles"], 2)
            self.assertEqual(summary["unpersisted_candles"], 0)
            self.assertTrue(summary["persistence_shutdown_clean"])
            self.assertEqual({b.timeframe for b in repo.saved_bars}, {"1m", "5m"})

    def test_collector_backpressure_stops_tick_processing_when_capacity_exhausted(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn, fail_times=100)
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            max_pending_candles=2,
            backoff_base_seconds=5.0,
        )
        current_time = [datetime(2026, 12, 4, 9, 15, 5, tzinfo=IST)]
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _make_collector_with_persistence(
                tmp,
                persistence_worker=worker,
                clock=lambda: current_time[0],
            )
            collector.start(threaded_ticker=True)
            ticker = tickers[0]

            # Enqueue ticks spanning multiple minutes; backpressure must halt tick processing
            # once capacity is exhausted instead of creating unbounded overflow.
            for minute in range(6):
                ticker.on_ticks(
                    ticker,
                    [
                        {
                            "instrument_token": 256265,
                            "last_price": 24500.0 + minute,
                            "exchange_timestamp": datetime(2026, 12, 4, 9, 15 + minute, 10, tzinfo=IST),
                        }
                    ],
                )
            time.sleep(0.15)
            # Exhaustion must not stop the collector by itself (P0.4 D3); only the explicit stop below does.
            self.assertFalse(collector._stop_event.is_set())
            collector.stop()

            summary = collector.status_summary()
            self.assertTrue(collector._stop_event.is_set())
            self.assertFalse(summary["persistence_healthy"])
            self.assertFalse(summary["persistence_shutdown_clean"])
            self.assertLess(summary["accepted_ticks"], 6)
            self.assertGreater(summary["unpersisted_candles"], 0)
            self.assertLessEqual(summary["unpersisted_candles"], worker.max_pending_candles)

    def test_process_pending_skips_flush_under_backpressure_and_recovers_later(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn, fail_times=1)
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            max_pending_candles=2,
            backoff_base_seconds=0.0,
        )
        current_time = [datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST)]
        with tempfile.TemporaryDirectory() as tmp:
            collector, _tickers = _make_collector_with_persistence(
                tmp,
                persistence_worker=worker,
                clock=lambda: current_time[0],
            )
            # Pre-fill 1 candle in worker so remaining capacity = 1 < required headroom (2).
            self.assertTrue(worker.enqueue(_make_candle(0, timeframe=TIMEFRAME_1M)))
            self.assertEqual(worker.available_capacity(), 1)

            # Feed a 09:16 tick directly into collector queue; because headroom < 2,
            # process_pending() must NOT flush forming candles even when now is far ahead.
            collector._queue.put(
                (
                    datetime(2026, 12, 4, 9, 16, 10, tzinfo=IST),
                    {
                        "instrument_token": 256265,
                        "last_price": 24501.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 16, 10, tzinfo=IST),
                    },
                )
            )
            processed = collector.process_pending(
                now=datetime(2026, 12, 4, 9, 25, 0, tzinfo=IST)
            )
            self.assertEqual(processed, 0)
            self.assertEqual(collector.candle_builder.completed_candles("1m", "NIFTY"), ())
            self.assertLessEqual(worker.status().unpersisted_candles, worker.max_pending_candles)

            # First flush fails (09:15 stays in retry); second flush succeeds -> capacity freed!
            self.assertFalse(worker.flush_pending_once())
            self.assertTrue(worker.flush_pending_once())
            self.assertEqual(worker.available_capacity(), 2)

            # Now process_pending() can process the queued 09:16 tick and flush elapsed candles.
            collector._stop_event.clear()
            processed_after = collector.process_pending(
                now=datetime(2026, 12, 4, 9, 25, 0, tzinfo=IST)
            )
            self.assertEqual(processed_after, 1)
            self.assertEqual(len(collector.candle_builder.completed_candles("1m", "NIFTY")), 1)
            self.assertEqual(len(collector.candle_builder.completed_candles("5m", "NIFTY")), 1)
            self.assertTrue(worker.flush_pending_once())
            self.assertEqual(worker.status().persisted_candles, 3)

    def test_simultaneous_1m_5m_boundary_and_shutdown_never_exceed_capacity(self):
        conn = FakeDbConnection()
        repo = FakeBarRepository(conn, fail_times=100)
        worker = LiveCandlePersistenceWorker(
            connect=lambda: conn,
            repository_factory=lambda c: repo,
            max_pending_candles=2,
            backoff_base_seconds=5.0,
        )
        current_time = [datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST)]
        with tempfile.TemporaryDirectory() as tmp:
            collector, tickers = _make_collector_with_persistence(
                tmp,
                persistence_worker=worker,
                clock=lambda: current_time[0],
            )
            collector.start(threaded_ticker=True)
            ticker = tickers[0]

            # 09:15:10 tick -> forming 1m and 5m.
            ticker.on_ticks(
                ticker,
                [
                    {
                        "instrument_token": 256265,
                        "last_price": 24500.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 15, 10, tzinfo=IST),
                    }
                ],
            )
            # 09:20:10 tick -> closes BOTH 1m (09:15) and 5m (09:15) simultaneously (2 <= max_pending_candles=2).
            ticker.on_ticks(
                ticker,
                [
                    {
                        "instrument_token": 256265,
                        "last_price": 24510.0,
                        "exchange_timestamp": datetime(2026, 12, 4, 9, 20, 10, tzinfo=IST),
                    }
                ],
            )
            time.sleep(0.1)
            # Advance clock far ahead during stop() so 09:20 forming candles would flush if not guarded.
            current_time[0] = datetime(2026, 12, 4, 9, 30, 0, tzinfo=IST)
            collector.stop()

            summary = collector.status_summary()
            self.assertEqual(summary["unpersisted_candles"], 2)
            self.assertLessEqual(summary["unpersisted_candles"], worker.max_pending_candles)
            self.assertEqual(summary["completed_1m"], 1)
            self.assertEqual(summary["completed_5m"], 1)
            # Forming 09:20 candles were retained as forming, not falsely completed/persisted.
            self.assertEqual(summary["forming_1m"], 1)
            self.assertEqual(summary["forming_5m"], 1)
            self.assertFalse(summary["persistence_shutdown_clean"])

    def test_persistence_module_has_no_order_or_live_ws_endpoints(self):
        source = Path("src/integrations/kite/persistence.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        forbidden = {"place_order", "modify_order", "cancel_order", "KiteTicker"}
        names = {
            node.id for node in ast.walk(tree) if isinstance(node, ast.Name)
        } | {
            node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
        }
        self.assertEqual(names & forbidden, set())


if __name__ == "__main__":
    unittest.main()
