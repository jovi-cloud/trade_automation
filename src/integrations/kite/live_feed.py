"""Stage L3: Dedicated long-running KiteTicker WebSocket collector for NIFTY 50.

Subscribes exclusively to NSE:NIFTY 50, normalises ticks via Stage L1,
maintains LiveMarketState and LiveFeedHealthMonitor, and constructs 1m and 5m
candles via Stage L2 LiveCandleBuilder.

No PostgreSQL writes, historical reconciliation, order endpoints, or trading
strategies are implemented in this module.
"""

from datetime import datetime, timedelta
import queue
import threading

from kiteconnect import KiteTicker

from src.integrations.kite.candle_builder import (
    TIMEFRAME_1M,
    TIMEFRAME_5M,
    LiveCandleBuilder,
    candle_open_for,
)
from src.integrations.kite.config import KiteAuthConfig
from src.integrations.kite.errors import KiteAuthError, KiteSessionExpiredError
from src.integrations.kite.instruments import KiteInstrumentService
from src.integrations.kite.live_quality import LiveFeedHealthMonitor
from src.integrations.kite.redact import redact_text, safe_error_text
from src.integrations.kite.storage import LocalTokenStore
from src.integrations.kite.ticks import LiveMarketState
from src.market_data.session import IST

DEFAULT_QUEUE_MAXSIZE = 1000
DEFAULT_POLL_INTERVAL_SECONDS = 0.5


def _default_ticker_factory(api_key, access_token):
    return KiteTicker(api_key=api_key, access_token=access_token)


class NiftyLiveCollector:
    """Dedicated single-instrument (NSE:NIFTY 50) KiteTicker collector.

    Respects Twisted's single-use reactor lifecycle: once stopped, a collector
    instance cannot be restarted in the same process.
    """

    SYMBOL = "NIFTY"

    def __init__(
        self,
        config,
        *,
        token_store=None,
        instrument_service=None,
        ticker_factory=None,
        monitor=None,
        market_state=None,
        candle_builder=None,
        max_queue_size=DEFAULT_QUEUE_MAXSIZE,
        poll_interval_seconds=DEFAULT_POLL_INTERVAL_SECONDS,
        close_timeout_seconds=2.0,
        join_timeout_seconds=3.0,
        persistence_worker=None,
        persist_shutdown_timeout_seconds=5.0,
        reconciler=None,
        reconcile_shutdown_timeout_seconds=5.0,
        on_completed_candle=None,
        on_status=None,
        clock=None,
    ):
        if not isinstance(config, KiteAuthConfig):
            raise TypeError("config must be a KiteAuthConfig")
        if isinstance(max_queue_size, bool) or not isinstance(max_queue_size, int) or max_queue_size < 1:
            raise ValueError("max_queue_size must be a positive int")

        self.config = config
        self.token_store = (
            token_store
            if token_store is not None
            else LocalTokenStore(config.token_store_path)
        )
        self.instrument_service = (
            instrument_service
            if instrument_service is not None
            else KiteInstrumentService(config, token_store=self.token_store)
        )
        self._ticker_factory = (
            ticker_factory if ticker_factory is not None else _default_ticker_factory
        )
        self.monitor = monitor if monitor is not None else LiveFeedHealthMonitor()
        self.market_state = (
            market_state if market_state is not None else LiveMarketState()
        )
        self.candle_builder = (
            candle_builder
            if candle_builder is not None
            else LiveCandleBuilder(
                allowed_symbols=(self.SYMBOL,),
                on_late_tick=self._record_late_tick_event,
            )
        )
        # Guards every candle-builder operation. Never held while calling into the persistence worker.
        self._builder_lock = threading.RLock()
        # Late-tick events recorded by the builder callback under _builder_lock; dispatched after release.
        self._pending_late_ticks = []
        # Callback of an injected LiveCandleBuilder, taken over so it runs deferred, outside _builder_lock.
        self._injected_late_callback = None
        if candle_builder is not None:
            if not isinstance(candle_builder, LiveCandleBuilder):
                raise ValueError(
                    "injected candle_builder must be a LiveCandleBuilder so its late-tick callback "
                    "can be deferred outside the builder lock"
                )
            injected_callback = candle_builder._on_late_tick
            if injected_callback is not None:
                self._injected_late_callback = injected_callback
                candle_builder._on_late_tick = self._record_late_tick_event
        self.max_queue_size = max_queue_size
        self.poll_interval_seconds = float(poll_interval_seconds)
        self.close_timeout_seconds = float(close_timeout_seconds)
        self.join_timeout_seconds = float(join_timeout_seconds)
        self.persistence_worker = persistence_worker
        self.persist_shutdown_timeout_seconds = float(persist_shutdown_timeout_seconds)
        self.reconciler = reconciler
        self.reconcile_shutdown_timeout_seconds = float(reconcile_shutdown_timeout_seconds)
        if self.persistence_worker is not None:
            if getattr(self.persistence_worker, "_on_capacity_exhausted", None) is None:
                self.persistence_worker._on_capacity_exhausted = self._handle_capacity_exhausted
            # Shared builder ownership: refuse a worker bound to a different builder rather than leave it
            # with its own lock (P0.4 D2 acceptance). Unset sources are bound to this collector's builder.
            if getattr(self.persistence_worker, "_candle_source", None) is None:
                self.persistence_worker._candle_source = self.candle_builder
            elif self.persistence_worker._candle_source is not self.candle_builder:
                raise ValueError(
                    "persistence worker reads a different candle builder than this collector; "
                    "builder synchronization cannot be guaranteed"
                )
            self.persistence_worker._builder_lock = self._builder_lock
        self._on_completed_candle = on_completed_candle
        self._on_status = on_status
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))

        self._queue = queue.Queue(maxsize=self.max_queue_size)
        self._stop_event = threading.Event()
        self._close_event = threading.Event()
        self._state_lock = threading.Lock()
        self._disconnect_lock = threading.Lock()
        self._disconnect_started_at = None
        self._worker_thread = None
        self._ticker = None
        self._started = False
        self._stopped = False

        self.nifty_instrument = None
        self.dropped_ticks = 0
        self.reconnect_attempts = 0
        self.noreconnect_triggered = False
        self.shutdown_clean = True
        self.alive_threads_after_shutdown = ()
        # Sticky: set when persistence capacity exhaustion stops the collector (P0.4 exit status).
        self.capacity_stop_triggered = False
        # P0.4 D2 accounting. rejected_candle_enqueues: completed candles whose persistence enqueue returned False
        # (they stay in the builder/overflow for recovery). unprocessed_ticks_at_shutdown: raw ticks still queued
        # when shutdown ended. forming_candles_skipped_at_shutdown: None when not safely readable.
        self.rejected_candle_enqueues = 0
        # Backpressure state (P0.4 D3). Explicit, observable, and resumes only on genuine persistence recovery.
        self._backpressure_active = False
        self.backpressure_episodes = 0
        self.backpressure_recoveries = 0
        self.backpressure_dropped_ticks = 0
        self.unprocessed_ticks_at_shutdown = 0
        self.forming_candles_skipped_at_shutdown = None
        self._secrets = (self.config.api_secret,)

    def _locked_forming_count(self):
        with self._builder_lock:
            return len(self.candle_builder.forming_candles(self.SYMBOL))

    def _emit_status(self, message):
        if self._on_status is not None:
            self._on_status(redact_text(message, secrets=self._secrets))

    def _record_late_tick_event(self, tick, late_buckets):
        """Builder callback. Runs while _builder_lock is held, so it only records the event."""
        self._pending_late_ticks.append((tick, late_buckets))

    def _dispatch_late_ticks(self):
        """Run late-tick handling (which may reach user callbacks) with no builder lock held, in recorded order.

        An exception leaves any later events pending for the next dispatch.
        """
        while True:
            with self._builder_lock:
                if not self._pending_late_ticks:
                    return
                tick, late_buckets = self._pending_late_ticks.pop(0)
            if self._injected_late_callback is not None:
                self._injected_late_callback(tick, late_buckets)
            else:
                self._handle_late_tick(tick, late_buckets)

    def _handle_late_tick(self, tick, late_buckets):
        detail = ", ".join(
            f"{tf}@{bucket.isoformat()}" for tf, bucket in late_buckets
        )
        self.monitor.record_late_tick(
            tick.symbol,
            timestamp=tick.received_at,
            message=f"Late tick for finalised bucket(s): {detail}",
            from_validated=True,
        )

    def _resolve_nifty(self):
        catalog = self.instrument_service.get_catalog((), benchmark_symbol=self.SYMBOL)
        return catalog.get(self.SYMBOL)

    def _load_access_token(self):
        session = self.token_store.load()
        if session is None:
            raise KiteSessionExpiredError(
                "No stored Kite session found. Run `python -m src.integrations.kite` first."
            )
        self._secrets = (self.config.api_secret, session.access_token)
        return session.access_token

    def _enqueue_raw_ticks(self, raw_ticks):
        received_at = self._clock().astimezone(IST)
        for raw in raw_ticks:
            if not isinstance(raw, dict):
                continue
            token = raw.get("instrument_token")
            if self.nifty_instrument is not None and token != self.nifty_instrument.instrument_token:
                continue
            try:
                self._queue.put_nowait((received_at, raw))
            except queue.Full:
                self.dropped_ticks += 1
                if self._backpressure_active:
                    self.backpressure_dropped_ticks += 1

    def _wire_callbacks(self, ticker):
        nifty_token = self.nifty_instrument.instrument_token

        def on_connect(ws, _response):
            self._close_event.clear()
            mode = getattr(ws, "MODE_FULL", "full")
            ws.subscribe([nifty_token])
            ws.set_mode(mode, [nifty_token])
            now_ist = self._clock().astimezone(IST)
            self.monitor.record_connect(at=now_ist)
            with self._disconnect_lock:
                disconnect_at = self._disconnect_started_at
                self._disconnect_started_at = None
            if disconnect_at is not None and self.reconciler is not None and not self._stop_event.is_set():
                step_map = {
                    TIMEFRAME_1M: timedelta(minutes=1),
                    TIMEFRAME_5M: timedelta(minutes=5),
                }
                for tf in getattr(self.reconciler, "timeframes", (TIMEFRAME_1M, TIMEFRAME_5M)):
                    step = step_map.get(tf, timedelta(minutes=1))
                    win_start = candle_open_for(disconnect_at, tf)
                    win_end = candle_open_for(now_ist, tf) + step
                    if win_end > win_start:
                        self.reconciler.submit_window(
                            tf,
                            win_start,
                            win_end,
                            reason="reconnect",
                        )
            self._emit_status(
                f"Connected and subscribed exclusively to {self.SYMBOL} "
                f"(token={nifty_token}, mode={mode})"
            )

        def on_ticks(_ws, ticks):
            if ticks and not self._stop_event.is_set():
                self._enqueue_raw_ticks(ticks)

        def on_close(_ws, code, reason):
            self._close_event.set()
            if self._stop_event.is_set():
                return
            now_ist = self._clock().astimezone(IST)
            with self._disconnect_lock:
                if self._disconnect_started_at is None:
                    self._disconnect_started_at = now_ist
            self.monitor.record_disconnect(
                f"code={code} reason={reason}",
                at=now_ist,
                secrets=self._secrets,
            )
            self._emit_status(
                f"WebSocket closed (code={code}, reason={reason})"
            )

        def on_error(_ws, code, reason):
            if self._stop_event.is_set():
                return
            self.monitor.record_error(
                RuntimeError(f"WebSocket error code={code} reason={reason}"),
                at=self._clock(),
                secrets=self._secrets,
            )
            self._emit_status(
                f"WebSocket error (code={code}, reason={reason})"
            )

        def on_reconnect(_ws, attempts_count):
            self.reconnect_attempts = int(attempts_count)
            self._emit_status(f"WebSocket reconnecting (attempt={attempts_count})")

        def on_noreconnect(_ws):
            self.noreconnect_triggered = True
            self.monitor.record_disconnect(
                "max_reconnect_attempts_exhausted",
                at=self._clock(),
                secrets=self._secrets,
            )
            self._emit_status("WebSocket reconnect exhausted; collector stopping.")
            self._stop_event.set()

        ticker.on_connect = on_connect
        ticker.on_ticks = on_ticks
        ticker.on_close = on_close
        ticker.on_error = on_error
        ticker.on_reconnect = on_reconnect
        ticker.on_noreconnect = on_noreconnect

    def _has_persistence_headroom(self):
        if self.persistence_worker is None:
            return True
        if self.persistence_worker.is_capacity_exhausted():
            return False
        required = min(
            len(self.candle_builder.timeframes),
            self.persistence_worker.max_pending_candles,
        )
        return self.persistence_worker.available_capacity() >= required

    def _handle_capacity_exhausted(self):
        """Persistence capacity reached: record evidence and enter backpressure. Does not stop the collector."""
        self.capacity_stop_triggered = True
        self._update_backpressure()

    def _update_backpressure(self):
        """Sync the explicit backpressure state with live persistence headroom; emit only on transitions.

        Returns True while backpressure is active. Recovery is taken from live persistence state, so a stale
        status, a failed writer, or an unknown builder state cannot clear it.
        """
        active = not self._has_persistence_headroom()
        if active and not self._backpressure_active:
            self._backpressure_active = True
            self.backpressure_episodes += 1
            self._emit_status(
                "WARNING: persistence backpressure engaged; tick processing paused, collector still running."
            )
        elif not active and self._backpressure_active:
            self._backpressure_active = False
            self.backpressure_recoveries += 1
            self._emit_status(
                "NOTICE: persistence capacity recovered; tick processing resumed. "
                "Feed recovery is not complete until reconciliation confirms catch-up."
            )
        return active

    def _submit_completed_candles(self, candles):
        for candle in candles:
            if self.persistence_worker is not None:
                accepted = self.persistence_worker.enqueue(candle)
                if not accepted:
                    # Rejected: the candle stays in the builder (and any overflow buffer) for recovery.
                    # Recovery does not call enqueue(), so a later persisted candle is not counted again.
                    self.rejected_candle_enqueues += 1
            if self._on_completed_candle is not None:
                self._on_completed_candle(candle)

    def process_pending(self, *, now=None):
        """Drain queued ticks through L1 and L2; flush elapsed candles."""
        self._update_backpressure()
        processed = 0
        backpressure_active = False
        while True:
            if not self._has_persistence_headroom():
                backpressure_active = True
                self._handle_capacity_exhausted()
                break
            try:
                received_at, raw_tick = self._queue.get_nowait()
            except queue.Empty:
                break
            processed += 1
            tick = self.monitor.process_raw_tick(
                raw_tick,
                self.SYMBOL,
                received_at=received_at,
                secrets=self._secrets,
            )
            if tick is None:
                continue
            self.market_state.update(tick)
            with self._builder_lock:
                completed = self.candle_builder.process_tick(tick)
            try:
                self._dispatch_late_ticks()
            finally:
                self._submit_completed_candles(completed)

        check_time = self._clock() if now is None else now
        if not backpressure_active and self._has_persistence_headroom():
            with self._builder_lock:
                flushed = self.candle_builder.flush(check_time)
            self._submit_completed_candles(flushed)
        self.monitor.check_staleness(self.SYMBOL, now=check_time)
        return processed

    def _worker_loop(self):
        while not self._stop_event.is_set():
            if self._update_backpressure():
                # Backpressure: pause tick consumption so the raw queue stays bounded, and poll for recovery.
                self._stop_event.wait(self.poll_interval_seconds)
                continue
            try:
                received_at, raw_tick = self._queue.get(
                    timeout=self.poll_interval_seconds
                )
                tick = self.monitor.process_raw_tick(
                    raw_tick,
                    self.SYMBOL,
                    received_at=received_at,
                    secrets=self._secrets,
                )
                if tick is not None:
                    self.market_state.update(tick)
                    with self._builder_lock:
                        completed = self.candle_builder.process_tick(tick)
                    try:
                        self._dispatch_late_ticks()
                    finally:
                        self._submit_completed_candles(completed)
            except queue.Empty:
                pass
            self.process_pending()

    def start(self, *, threaded_ticker=True):
        """Resolve NIFTY, start worker thread, and connect KiteTicker."""
        with self._state_lock:
            if self._stopped:
                raise KiteAuthError(
                    "Collector cannot be restarted after shutdown in the same process"
                )
            if self._started:
                return
            self._started = True

        access_token = self._load_access_token()
        self.nifty_instrument = self._resolve_nifty()
        self._emit_status(
            f"Resolved {self.SYMBOL} -> {self.nifty_instrument.exchange}:"
            f"{self.nifty_instrument.tradingsymbol} "
            f"(token={self.nifty_instrument.instrument_token})"
        )

        ticker = self._ticker_factory(self.config.api_key, access_token)
        self._ticker = ticker
        self._wire_callbacks(ticker)

        if self.persistence_worker is not None:
            self.persistence_worker.start()
        if self.reconciler is not None:
            self.reconciler.request_startup_scan()
            self.reconciler.start()

        self._worker_thread = threading.Thread(
            target=self._worker_loop,
            name="nifty-live-worker",
            daemon=True,
        )
        self._worker_thread.start()
        try:
            ticker.connect(threaded=threaded_ticker)
        except Exception as error:
            self.stop()
            raise KiteAuthError(
                f"Failed to start KiteTicker: {safe_error_text(error, self._secrets)}"
            ) from error

    def _invoke_ticker_action(self, ticker, action):
        ws_thread = getattr(ticker, "websocket_thread", None)
        if ws_thread is not None and ws_thread.is_alive():
            try:
                from twisted.internet import reactor

                if reactor.running:
                    reactor.callFromThread(action)
                    return
            except Exception:
                pass
        action()

    def stop(self):
        """Sequentially close WebSocket, stop reactor, and join background threads."""
        with self._state_lock:
            if self._stopped:
                return
            self._stopped = True
            self._stop_event.set()
            ticker = self._ticker
            worker = self._worker_thread

        self.monitor.record_clean_shutdown()

        ws_thread = getattr(ticker, "websocket_thread", None) if ticker is not None else None
        if ticker is not None:
            close_fn = getattr(ticker, "close", None)
            if callable(close_fn):
                try:
                    self._invoke_ticker_action(
                        ticker,
                        lambda: close_fn(1000, "Normal shutdown"),
                    )
                except TypeError:
                    try:
                        self._invoke_ticker_action(ticker, close_fn)
                    except Exception:
                        pass
                except Exception:
                    pass
                self._close_event.wait(timeout=self.close_timeout_seconds)

            stop_fn = getattr(ticker, "stop", None)
            if callable(stop_fn):
                try:
                    self._invoke_ticker_action(ticker, stop_fn)
                except Exception:
                    pass

        alive = []
        if ws_thread is not None and ws_thread.is_alive():
            ws_thread.join(timeout=self.join_timeout_seconds)
            if ws_thread.is_alive():
                alive.append(ws_thread.name or "websocket_thread")

        if worker is not None and worker.is_alive():
            worker.join(timeout=self.join_timeout_seconds)
            if worker.is_alive():
                alive.append(worker.name or "nifty-live-worker")
        worker_still_alive = worker is not None and worker.is_alive()

        if worker_still_alive:
            # Never run process_pending() or touch the candle builder while a worker thread may still use it.
            self._emit_status(
                "WARNING: live worker still alive after join; skipping final drain to avoid concurrent builder access."
            )
        else:
            self.process_pending()
        if self.persistence_worker is not None:
            persist_status = self.persistence_worker.stop(
                timeout_seconds=self.persist_shutdown_timeout_seconds,
                builder_safe=not worker_still_alive,
            )
            if self.persistence_worker.is_writer_alive():
                alive.append("kite-bar-persister")
            self.alive_threads_after_shutdown = tuple(alive)
            if not persist_status.persistence_shutdown_clean or alive:
                self.shutdown_clean = False
        else:
            self.alive_threads_after_shutdown = tuple(alive)
            self.shutdown_clean = len(alive) == 0

        if self.reconciler is not None:
            rec_status = self.reconciler.stop(
                timeout_seconds=self.reconcile_shutdown_timeout_seconds
            )
            if self.reconciler.is_alive():
                alive.append("nifty-reconciler")
            self.alive_threads_after_shutdown = tuple(alive)
            if not rec_status.reconcile_shutdown_clean or alive:
                self.shutdown_clean = False

        # Shutdown accounting (P0.4 D2). Forming candles are never persisted by design; they are reported here.
        self.unprocessed_ticks_at_shutdown = self._queue.qsize()
        if worker_still_alive:
            self.forming_candles_skipped_at_shutdown = None
        else:
            self.forming_candles_skipped_at_shutdown = self._locked_forming_count()
        if self.unprocessed_ticks_at_shutdown > 0:
            self.shutdown_clean = False

        if not self.shutdown_clean:
            self._emit_status(
                f"WARNING: NIFTY live collector shutdown incomplete; "
                f"threads still alive={list(self.alive_threads_after_shutdown)}"
            )
        else:
            self._emit_status("NIFTY live collector stopped.")

    def status_summary(self):
        """Return a non-sensitive status dictionary (no secrets or tokens)."""
        health = self.monitor.snapshot()
        latest = self.market_state.get(self.SYMBOL)
        with self._builder_lock:
            completed_1m = self.candle_builder.completed_candles("1m", self.SYMBOL)
            completed_5m = self.candle_builder.completed_candles("5m", self.SYMBOL)
            late_ticks = self.candle_builder.late_ticks
            late_by_tf = dict(self.candle_builder.late_ticks_by_timeframe)
            forming_1m = len(self.candle_builder.forming_candles(self.SYMBOL, "1m"))
            forming_5m = len(self.candle_builder.forming_candles(self.SYMBOL, "5m"))
        # Heartbeat for supervisor JSONL assessment. Never invent "now" when no tick exists.
        last_tick_at = self.monitor.last_received_at(self.SYMBOL)
        summary = {
            "symbol": self.SYMBOL,
            "connected": health.connected,
            "validated_ticks": health.validated_ticks,
            "accepted_ticks": health.accepted_ticks,
            "rejected_ticks": health.rejected_ticks,
            "duplicate_ticks": health.duplicate_ticks,
            "issue_counts": health.issue_counts,
            "late_ticks": late_ticks,
            "late_ticks_by_timeframe": late_by_tf,
            "dropped_ticks": self.dropped_ticks,
            "rejected_candle_enqueues": self.rejected_candle_enqueues,
            "unprocessed_ticks_at_shutdown": self.unprocessed_ticks_at_shutdown,
            "forming_candles_skipped_at_shutdown": self.forming_candles_skipped_at_shutdown,
            "backpressure_active": self._backpressure_active,
            "backpressure_episodes": self.backpressure_episodes,
            "backpressure_recoveries": self.backpressure_recoveries,
            "backpressure_dropped_ticks": self.backpressure_dropped_ticks,
            "disconnect_count": health.disconnect_count,
            "reconnect_attempts": self.reconnect_attempts,
            "last_tick_at": None if last_tick_at is None else last_tick_at.isoformat(),
            "latest_price": str(latest.last_price) if latest is not None else None,
            "forming_1m": forming_1m,
            "forming_5m": forming_5m,
            "completed_1m": len(completed_1m),
            "completed_5m": len(completed_5m),
            "latest_1m_timestamp": completed_1m[-1].timestamp.isoformat() if completed_1m else None,
            "latest_5m_timestamp": completed_5m[-1].timestamp.isoformat() if completed_5m else None,
            "shutdown_clean": self.shutdown_clean,
            "alive_threads": list(self.alive_threads_after_shutdown),
            "persistence_enabled": self.persistence_worker is not None,
            "reconciliation_enabled": self.reconciler is not None,
        }
        if self.persistence_worker is not None:
            persist = self.persistence_worker.status()
            summary.update(
                {
                    "persistence_healthy": persist.persistence_healthy,
                    "persisted_candles": persist.persisted_candles,
                    "unpersisted_candles": persist.unpersisted_candles,
                    "rejected_enqueues": persist.rejected_enqueues,
                    "persistence_capacity_episodes": persist.capacity_episodes,
                    "persistence_capacity_recoveries": persist.capacity_recoveries,
                    "builder_pending_unknown": persist.builder_pending_unknown,
                    "max_pending_candles": persist.max_pending_candles,
                    "capacity_exhausted": persist.capacity_exhausted,
                    "overflow_events": persist.overflow_events,
                    "pending_timestamps": list(persist.pending_timestamps),
                    "persistence_shutdown_clean": persist.persistence_shutdown_clean,
                    "last_persistence_error": persist.last_persistence_error,
                }
            )
        if self.reconciler is not None:
            rec = self.reconciler.status()
            summary.update(
                {
                    "reconcile_healthy": rec.reconcile_healthy,
                    "reconcile_runs": rec.reconcile_runs,
                    "sweep_runs": rec.sweep_runs,
                    "last_sweep_at": rec.last_sweep_at,
                    "gaps_detected_1m": rec.gaps_detected_1m,
                    "gaps_detected_5m": rec.gaps_detected_5m,
                    "bars_reconciled_1m": rec.bars_reconciled_1m,
                    "bars_reconciled_5m": rec.bars_reconciled_5m,
                    "reconcile_errors": rec.reconcile_errors,
                    "pending_windows": rec.pending_windows,
                    "failed_windows": rec.failed_windows,
                    "capacity_exhausted": bool(
                        summary.get("capacity_exhausted", False) or rec.capacity_exhausted
                    ),
                    "session_expired": rec.session_expired,
                    "reconcile_shutdown_clean": rec.reconcile_shutdown_clean,
                    "historical_api_calls_total": rec.historical_api_calls_total,
                    "historical_api_calls_succeeded": rec.historical_api_calls_succeeded,
                    "historical_api_calls_failed": rec.historical_api_calls_failed,
                    "caught_up": rec.caught_up,
                    "calendar_coverage_unknown": rec.calendar_coverage_unknown,
                    "retry_pending_windows": rec.retry_pending_windows,
                    "in_flight_windows": rec.in_flight_windows,
                    "unresolved_gap_windows": rec.unresolved_gap_windows,
                    "unresolved_missing_bars": rec.unresolved_missing_bars,
                    "exhausted_gap_windows": rec.exhausted_gap_windows,
                    "bars_inserted_1m": rec.bars_inserted_1m,
                    "bars_inserted_5m": rec.bars_inserted_5m,
                    "bars_upgraded_1m": rec.bars_upgraded_1m,
                    "bars_upgraded_5m": rec.bars_upgraded_5m,
                    "bars_skipped_1m": rec.bars_skipped_1m,
                    "bars_skipped_5m": rec.bars_skipped_5m,
                    "bars_failed_1m": rec.bars_failed_1m,
                    "bars_failed_5m": rec.bars_failed_5m,
                    "api_calls_by_reason": dict(rec.api_calls_by_reason or {}),
                    "sweep_history": list(rec.sweep_history),
                }
            )
        return summary
