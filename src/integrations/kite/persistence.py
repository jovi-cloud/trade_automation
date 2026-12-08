"""Stage L4.2: Bounded PostgreSQL persistence worker for completed live candles.

Persists only completed (is_complete=True) 1m and 5m candles via
PostgresMarketDataRepository.save_bars(). Never persists forming candles,
never stores raw ticks, and never silently discards completed candles when
bounded capacity is exhausted.
"""

from collections import deque
from dataclasses import dataclass
import threading

from src.database.bars import PostgresMarketDataRepository
from src.integrations.kite.candle_builder import LiveCandle
from src.integrations.kite.errors import KiteTickError
from src.integrations.kite.redact import safe_error_text

DEFAULT_MAX_PENDING_CANDLES = 2000
DEFAULT_BATCH_SIZE = 50
DEFAULT_BACKOFF_BASE_SECONDS = 1.0
DEFAULT_BACKOFF_MAX_SECONDS = 30.0
DEFAULT_PERSIST_SHUTDOWN_TIMEOUT_SECONDS = 5.0


@dataclass(frozen=True)
class PersistenceStatus:
    """Point-in-time persistence health and queue metrics (no secrets)."""

    persistence_healthy: bool
    persisted_candles: int
    unpersisted_candles: int
    queued_candles: int
    retry_pending_candles: int
    in_flight_candles: int
    max_pending_candles: int
    capacity_exhausted: bool
    overflow_events: int
    persistence_errors: int
    last_persistence_error: str | None
    pending_timestamps: tuple
    persistence_shutdown_clean: bool


class LiveCandlePersistenceWorker:
    """Dedicated background PostgreSQL writer for completed LiveCandle objects."""

    def __init__(
        self,
        *,
        connect=None,
        repository_factory=PostgresMarketDataRepository,
        max_pending_candles=DEFAULT_MAX_PENDING_CANDLES,
        batch_size=DEFAULT_BATCH_SIZE,
        backoff_base_seconds=DEFAULT_BACKOFF_BASE_SECONDS,
        backoff_max_seconds=DEFAULT_BACKOFF_MAX_SECONDS,
        candle_source=None,
        on_capacity_exhausted=None,
        on_status=None,
        secrets=(),
    ):
        if isinstance(max_pending_candles, bool) or not isinstance(max_pending_candles, int) or max_pending_candles < 1:
            raise ValueError("max_pending_candles must be a positive int")
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError("batch_size must be a positive int")
        if backoff_base_seconds < 0 or backoff_max_seconds < backoff_base_seconds:
            raise ValueError("Invalid backoff configuration")

        self._connect = connect
        self._repository_factory = repository_factory
        self.max_pending_candles = max_pending_candles
        self.batch_size = batch_size
        self.backoff_base_seconds = float(backoff_base_seconds)
        self.backoff_max_seconds = float(backoff_max_seconds)
        self._candle_source = candle_source
        self._on_capacity_exhausted = on_capacity_exhausted
        self._on_status = on_status
        self._secrets = tuple(secrets)

        self._overflow_reserve = 1 if max_pending_candles >= 2 else 0
        self._soft_limit = max_pending_candles - self._overflow_reserve

        self._lock = threading.Lock()
        self._condition = threading.Condition(self._lock)
        self._queue = deque()
        self._retry_buffer = []
        self._in_flight = []
        self._overflow_buffer = deque()
        self._committed_keys = set()

        self._stop_requested = False
        self._started = False
        self._thread = None
        self._connection = None
        self._nifty_registered = False

        self.persistence_healthy = True
        self.capacity_exhausted = False
        self.overflow_events = 0
        self.persisted_candles = 0
        self.persistence_errors = 0
        self.consecutive_failures = 0
        self.last_persistence_error = None
        self.persistence_shutdown_clean = True

    def _open_connection(self):
        connect = self._connect
        if connect is None:
            from src.database.connection import get_connection

            connect = get_connection
        return connect()

    def _close_connection(self):
        conn = self._connection
        self._connection = None
        self._nifty_registered = False
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    def _emit(self, message):
        if self._on_status is not None:
            self._on_status(message)

    def _bar_key(self, item):
        return (item.timeframe, item.timestamp)

    def _active_keys_locked(self):
        keys = {self._bar_key(b) for b in self._in_flight}
        keys.update(self._bar_key(b) for b in self._retry_buffer)
        keys.update(self._bar_key(b) for b in self._queue)
        keys.update(self._bar_key(b) for b in self._overflow_buffer)
        return keys

    def _builder_unpersisted_locked(self):
        if self._candle_source is None:
            return []
        known = self._committed_keys | self._active_keys_locked()
        return [
            candle
            for candle in self._candle_source.completed_candles()
            if candle.is_complete and self._bar_key(candle) not in known
        ]

    def _worker_buffered_locked(self):
        return (
            len(self._queue)
            + len(self._retry_buffer)
            + len(self._in_flight)
            + len(self._overflow_buffer)
        )

    def _total_buffered_locked(self):
        return self._worker_buffered_locked() + len(self._builder_unpersisted_locked())

    def available_capacity(self):
        """Return remaining combined capacity before max_pending_candles."""
        with self._lock:
            return max(0, self.max_pending_candles - self._total_buffered_locked())

    def is_capacity_exhausted(self):
        with self._lock:
            return self.capacity_exhausted

    def start(self):
        with self._lock:
            if self._started:
                return
            self._started = True
            self._stop_requested = False
            self._thread = threading.Thread(
                target=self._run_loop,
                name="kite-bar-persister",
                daemon=True,
            )
            self._thread.start()

    def enqueue(self, candle):
        """Convert and queue a completed LiveCandle without blocking on DB I/O.

        Returns True if queued, False if combined capacity is exhausted.
        Forming candles (is_complete=False) are always rejected.
        """
        if not isinstance(candle, LiveCandle):
            raise KiteTickError("candle must be a LiveCandle")
        if not candle.is_complete:
            raise KiteTickError("Forming candles must never be persisted")

        bar = candle.to_market_bar(allow_unavailable_volume=True)
        key = self._bar_key(bar)
        trigger_callback = False
        queued = False

        with self._lock:
            if key in self._committed_keys or key in self._active_keys_locked():
                return True

            # Account for worker-held payloads; do not double-count this candle if
            # it is already present in _candle_source.completed_candles().
            builder_extra = [
                c for c in self._builder_unpersisted_locked() if self._bar_key(c) != key
            ]
            current_total = self._worker_buffered_locked() + len(builder_extra)

            if current_total >= self.max_pending_candles:
                # Combined hard capacity is already full; do not exceed max_pending_candles.
                self.capacity_exhausted = True
                self.persistence_healthy = False
                self.overflow_events += 1
                trigger_callback = True
            elif current_total >= self._soft_limit:
                # Retain full MarketBar payload in bounded _overflow_buffer within max_pending_candles.
                self._overflow_buffer.append(bar)
                self.capacity_exhausted = True
                self.persistence_healthy = False
                self.overflow_events += 1
                trigger_callback = True
                self._condition.notify_all()
            else:
                self._queue.append(bar)
                queued = True
                self._condition.notify_all()

        if trigger_callback:
            self._emit(
                f"CRITICAL: Persistence capacity exhausted "
                f"(max_pending_candles={self.max_pending_candles}, "
                f"overflow_events={self.overflow_events}); initiating controlled shutdown."
            )
            if self._on_capacity_exhausted is not None:
                self._on_capacity_exhausted()
            return False
        return queued

    def _recover_overflow_locked(self):
        """Transfer overflow payloads and recoverable builder candles into _queue."""
        while self._overflow_buffer:
            self._queue.append(self._overflow_buffer.popleft())

        if self._candle_source is not None:
            for candle in self._builder_unpersisted_locked():
                if self._worker_buffered_locked() >= self.max_pending_candles:
                    break
                bar = candle.to_market_bar(allow_unavailable_volume=True)
                self._queue.append(bar)

        if (
            not self._overflow_buffer
            and not self._builder_unpersisted_locked()
            and self._worker_buffered_locked() < self._soft_limit
        ):
            self.capacity_exhausted = False

    def _next_batch_locked(self):
        self._recover_overflow_locked()
        batch = []
        while self._retry_buffer and len(batch) < self.batch_size:
            batch.append(self._retry_buffer.pop(0))
        while self._queue and len(batch) < self.batch_size:
            batch.append(self._queue.popleft())
        self._in_flight = batch
        return list(batch)

    def _write_batch(self, batch):
        if self._connection is None:
            self._connection = self._open_connection()
            self._nifty_registered = False
        repo = self._repository_factory(self._connection)
        try:
            if not self._nifty_registered:
                repo.register_instrument(
                    "NIFTY",
                    exchange="NSE",
                    instrument_type="INDEX",
                    is_fno=False,
                    is_active=True,
                )
                self._nifty_registered = True
            repo.save_bars(batch)
            self._connection.commit()
        except Exception:
            try:
                self._connection.rollback()
            except Exception:
                pass
            self._close_connection()
            raise

    def _handle_batch_success(self, batch):
        with self._lock:
            for bar in batch:
                self._committed_keys.add(self._bar_key(bar))
            self._in_flight = []
            self.persisted_candles += len(batch)
            self.consecutive_failures = 0
            self._recover_overflow_locked()
            if not self.capacity_exhausted:
                self.persistence_healthy = True
            self._condition.notify_all()

    def _handle_batch_failure(self, batch, error):
        err_text = safe_error_text(error, secrets=self._secrets)
        with self._lock:
            self._retry_buffer = list(batch) + self._retry_buffer
            self._in_flight = []
            self.persistence_errors += 1
            self.consecutive_failures += 1
            self.persistence_healthy = False
            self.last_persistence_error = err_text
            if self.consecutive_failures == 1:
                backoff = self.backoff_base_seconds
            else:
                backoff = min(
                    self.backoff_max_seconds,
                    self.backoff_base_seconds * (2 ** (self.consecutive_failures - 1)),
                )
        self._emit(f"Persistence write failed ({err_text}); retrying in {backoff:.1f}s")
        return backoff

    def _run_loop(self):
        while True:
            with self._lock:
                self._recover_overflow_locked()
                while (
                    not self._queue
                    and not self._retry_buffer
                    and not self._overflow_buffer
                    and not self._stop_requested
                ):
                    self._condition.wait(timeout=0.5)
                if (
                    not self._queue
                    and not self._retry_buffer
                    and not self._overflow_buffer
                    and self._stop_requested
                ):
                    break
                batch = self._next_batch_locked()

            if not batch:
                continue

            try:
                self._write_batch(batch)
                self._handle_batch_success(batch)
            except Exception as error:
                backoff = self._handle_batch_failure(batch, error)
                with self._lock:
                    if self._stop_requested:
                        # On shutdown, do not sleep through backoff; attempt one
                        # final flush only if not already tried, otherwise exit bounded.
                        break
                    self._condition.wait(timeout=backoff)

        self._close_connection()

    def flush_pending_once(self):
        """Synchronously attempt to flush all queued/retry-pending bars once."""
        while True:
            with self._lock:
                self._recover_overflow_locked()
                if not self._queue and not self._retry_buffer:
                    return True
                batch = self._next_batch_locked()
            try:
                self._write_batch(batch)
                self._handle_batch_success(batch)
            except Exception as error:
                self._handle_batch_failure(batch, error)
                return False

    def stop(self, *, timeout_seconds=DEFAULT_PERSIST_SHUTDOWN_TIMEOUT_SECONDS):
        """Drain queued/retry-pending candles within timeout and report status."""
        with self._lock:
            self._stop_requested = True
            self._condition.notify_all()
            thread = self._thread

        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout_seconds)

        thread_alive = thread is not None and thread.is_alive()
        if not thread_alive:
            # If the writer exited early on a DB error during shutdown, make one
            # final synchronous flush attempt for any remaining buffered/overflow bars.
            with self._lock:
                self._recover_overflow_locked()
                has_remaining = bool(self._queue or self._retry_buffer or self._overflow_buffer)
            if has_remaining:
                self.flush_pending_once()
            self._close_connection()

        with self._lock:
            unpersisted = self._total_buffered_locked()
            self.persistence_shutdown_clean = (not thread_alive) and (unpersisted == 0)
        return self.status()

    def is_writer_alive(self):
        return self._thread is not None and self._thread.is_alive()

    def status(self):
        with self._lock:
            builder_extra = self._builder_unpersisted_locked()
            timestamps = (
                [(b.timeframe, b.timestamp.isoformat()) for b in self._in_flight]
                + [(b.timeframe, b.timestamp.isoformat()) for b in self._retry_buffer]
                + [(b.timeframe, b.timestamp.isoformat()) for b in self._queue]
                + [(b.timeframe, b.timestamp.isoformat()) for b in self._overflow_buffer]
                + [(c.timeframe, c.timestamp.isoformat()) for c in builder_extra]
            )
            unpersisted = len(timestamps)
            return PersistenceStatus(
                persistence_healthy=self.persistence_healthy,
                persisted_candles=self.persisted_candles,
                unpersisted_candles=unpersisted,
                queued_candles=len(self._queue),
                retry_pending_candles=len(self._retry_buffer),
                in_flight_candles=len(self._in_flight),
                max_pending_candles=self.max_pending_candles,
                capacity_exhausted=self.capacity_exhausted,
                overflow_events=self.overflow_events,
                persistence_errors=self.persistence_errors,
                last_persistence_error=self.last_persistence_error,
                pending_timestamps=tuple(timestamps),
                persistence_shutdown_clean=self.persistence_shutdown_clean,
            )
