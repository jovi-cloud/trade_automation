"""Stage L4.4.2: Independent NIFTY historical candle reconciler.

Detects missing 1m and 5m NIFTY candles in PostgreSQL, fetches confirmed
historical candles via KiteMarketDataProvider, validates them, and upserts
them through PostgresMarketDataRepository on a dedicated DB connection.

Operates independently of NiftyLiveCollector and LiveCandlePersistenceWorker:
never shares locks or queues with live tick collection, never fabricates
missing candles, and never silently discards pending recovery windows.
"""

from collections import deque
from dataclasses import asdict, dataclass, replace
from datetime import datetime, time as dt_time, timedelta
import threading
import time

from src.database.bars import PostgresMarketDataRepository
from src.integrations.kite.errors import (
    KiteHistoricalError,
    KiteNetworkError,
    KiteSessionExpiredError,
)
from src.integrations.kite.redact import safe_error_text
from src.market_data.errors import MarketDataError
from src.market_data.models import TIMEFRAME_5M
from src.market_data.session import (
    IST,
    SESSION_CLOSE,
    SESSION_OPEN,
    TIMEFRAME_1M,
    is_weekend,
    iter_expected_bar_times,
    require_aware,
)
from src.market_data.validation import confirmed_bars, validate_bars

NIFTY_SYMBOL = "NIFTY"
NIFTY_EXCHANGE = "NSE"
SUPPORTED_RECONCILE_TIMEFRAMES = (TIMEFRAME_1M, TIMEFRAME_5M)

DEFAULT_LOOKBACK_DAYS = 5
DEFAULT_MAX_PENDING_WINDOWS = 100
DEFAULT_MAX_WINDOW_HOURS = 6
DEFAULT_BATCH_SIZE = 200
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_BASE_SECONDS = 1.0
DEFAULT_BACKOFF_MAX_SECONDS = 60.0
DEFAULT_SHUTDOWN_TIMEOUT_SECONDS = 5.0
DEFAULT_COMPLETION_GRACE_SECONDS = 2.0
DEFAULT_SWEEP_INTERVAL_SECONDS = 300.0
DEFAULT_SWEEP_LOOKBACK_MINUTES = 60
DEFAULT_MAX_SWEEP_HISTORY = 50
_POST_CLOSE_SWEEP_CUTOFF = dt_time(15, 35)
_FIRST_SWEEP_TIME = dt_time(9, 16)

_STEP_FOR_TIMEFRAME = {
    TIMEFRAME_1M: timedelta(minutes=1),
    TIMEFRAME_5M: timedelta(minutes=5),
}


@dataclass(frozen=True)
class ReconciliationWindow:
    """One bounded [start, end) reconciliation window for NIFTY."""

    timeframe: str
    start: datetime
    end: datetime
    reason: str = "gap"
    attempts: int = 0


@dataclass(frozen=True)
class SweepRecord:
    """One bounded periodic sweep execution or skip record (telemetry only)."""

    started_at: str
    completed_at: str
    window_start: str | None
    window_end: str | None
    outcome: str
    skip_reason: str | None = None
    windows_queued: int = 0
    error: str | None = None


@dataclass(frozen=True)
class ReconciliationStatus:
    """Point-in-time historical reconciliation metrics (no secrets)."""

    reconcile_healthy: bool
    session_expired: bool
    capacity_exhausted: bool
    pending_windows: int
    retry_pending_windows: int
    in_flight_windows: int
    failed_windows: int
    overflow_events: int
    reconcile_runs: int
    gaps_detected_1m: int
    gaps_detected_5m: int
    bars_reconciled_1m: int
    bars_reconciled_5m: int
    reconcile_errors: int
    last_reconcile_at: str | None
    last_reconcile_error: str | None
    reconcile_shutdown_clean: bool
    sweep_runs: int = 0
    last_sweep_at: str | None = None
    historical_api_calls_total: int = 0
    historical_api_calls_succeeded: int = 0
    historical_api_calls_failed: int = 0
    caught_up: bool = False
    bars_inserted_1m: int = 0
    bars_inserted_5m: int = 0
    bars_upgraded_1m: int = 0
    bars_upgraded_5m: int = 0
    bars_skipped_1m: int = 0
    bars_skipped_5m: int = 0
    bars_failed_1m: int = 0
    bars_failed_5m: int = 0
    api_calls_by_reason: dict = None
    sweep_history: tuple = ()
    has_checked_db: bool = False
    startup_scan_pending: bool = False
    calendar_configured: bool = False
    calendar_source: str | None = None
    calendar_verified_ranges: int = 0


def group_missing_timestamps(
    missing_timestamps,
    timeframe,
    *,
    max_window_hours=DEFAULT_MAX_WINDOW_HOURS,
    reason="gap",
):
    """Group sorted missing bar opens into bounded contiguous [start, end) windows."""
    if timeframe not in _STEP_FOR_TIMEFRAME:
        raise MarketDataError(f"Unsupported reconciliation timeframe: {timeframe}")
    ordered = sorted(set(missing_timestamps))
    if not ordered:
        return ()

    step = _STEP_FOR_TIMEFRAME[timeframe]
    max_span = timedelta(hours=max_window_hours)
    windows = []
    block_start = ordered[0]
    block_end = block_start + step

    for ts in ordered[1:]:
        candidate_end = ts + step
        if ts == block_end and (candidate_end - block_start) <= max_span:
            block_end = candidate_end
        else:
            windows.append(
                ReconciliationWindow(
                    timeframe=timeframe,
                    start=block_start,
                    end=block_end,
                    reason=reason,
                )
            )
            block_start = ts
            block_end = candidate_end

    windows.append(
        ReconciliationWindow(
            timeframe=timeframe,
            start=block_start,
            end=block_end,
            reason=reason,
        )
    )
    return tuple(windows)


class NiftyHistoricalReconciler:
    """Independent NIFTY 1m/5m historical gap detector and PostgreSQL reconciler."""

    SYMBOL = NIFTY_SYMBOL
    EXCHANGE = NIFTY_EXCHANGE

    def __init__(
        self,
        provider,
        *,
        connect=None,
        repository_factory=PostgresMarketDataRepository,
        timeframes=SUPPORTED_RECONCILE_TIMEFRAMES,
        lookback_days=DEFAULT_LOOKBACK_DAYS,
        max_pending_windows=DEFAULT_MAX_PENDING_WINDOWS,
        max_window_hours=DEFAULT_MAX_WINDOW_HOURS,
        batch_size=DEFAULT_BATCH_SIZE,
        max_retries=DEFAULT_MAX_RETRIES,
        backoff_base_seconds=DEFAULT_BACKOFF_BASE_SECONDS,
        backoff_max_seconds=DEFAULT_BACKOFF_MAX_SECONDS,
        completion_grace_seconds=DEFAULT_COMPLETION_GRACE_SECONDS,
        sweep_interval_seconds=DEFAULT_SWEEP_INTERVAL_SECONDS,
        sweep_lookback_minutes=DEFAULT_SWEEP_LOOKBACK_MINUTES,
        max_sweep_history=DEFAULT_MAX_SWEEP_HISTORY,
        holidays=(),
        calendar=None,
        replace_websocket=True,
        clock=None,
        monotonic=None,
        on_status=None,
        discrepancy_auditor=None,
        secrets=(),
    ):
        if provider is None:
            raise ValueError("provider is required")
        for tf in timeframes:
            if tf not in _STEP_FOR_TIMEFRAME:
                raise MarketDataError(f"Unsupported reconciliation timeframe: {tf}")
        if isinstance(max_pending_windows, bool) or max_pending_windows < 1:
            raise ValueError("max_pending_windows must be a positive int")
        if isinstance(batch_size, bool) or batch_size < 1:
            raise ValueError("batch_size must be a positive int")
        if backoff_base_seconds < 0 or backoff_max_seconds < backoff_base_seconds:
            raise ValueError("Invalid backoff configuration")
        if isinstance(sweep_lookback_minutes, bool) or sweep_lookback_minutes < 1:
            raise ValueError("sweep_lookback_minutes must be a positive int")
        if isinstance(max_sweep_history, bool) or max_sweep_history < 1:
            raise ValueError("max_sweep_history must be a positive int")

        self._provider = provider
        self._connect = connect
        self._repository_factory = repository_factory
        self.timeframes = tuple(timeframes)
        self.lookback_days = int(lookback_days)
        self.max_pending_windows = int(max_pending_windows)
        self.max_window_hours = float(max_window_hours)
        self._calendar = calendar
        self._discrepancy_auditor = discrepancy_auditor
        self.batch_size = int(batch_size)
        self.max_retries = int(max_retries)
        self.backoff_base_seconds = float(backoff_base_seconds)
        self.backoff_max_seconds = float(backoff_max_seconds)
        self.completion_grace = timedelta(seconds=float(completion_grace_seconds))
        self.sweep_interval_seconds = (
            None
            if sweep_interval_seconds is None or float(sweep_interval_seconds) <= 0
            else float(sweep_interval_seconds)
        )
        self.sweep_lookback_minutes = int(sweep_lookback_minutes)
        self.max_sweep_history = int(max_sweep_history)
        self.holidays = frozenset(holidays)
        self.replace_websocket = bool(replace_websocket)
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))
        self._monotonic = monotonic if monotonic is not None else time.monotonic
        self._on_status = on_status
        self._secrets = tuple(secrets)

        self._lock = threading.Lock()
        self._provider_lock = threading.Lock()
        self._condition = threading.Condition(self._lock)
        self._pending_windows = deque()
        self._retry_windows = []
        self._in_flight_window = None
        self._failed_windows = []
        self._sweep_history = deque(maxlen=self.max_sweep_history)

        self._connection = None
        self._nifty_registered = False
        self._startup_scan_requested = False
        self._stop_requested = False
        self._started = False
        self._thread = None
        self._last_sweep_monotonic = self._monotonic()
        self._final_post_close_sweep_date = None
        self._has_checked_db = False
        self._unreconciled_gaps_remain = False

        self.reconcile_healthy = True
        self.session_expired = False
        self.capacity_exhausted = False
        self.overflow_events = 0
        self.reconcile_runs = 0
        self.sweep_runs = 0
        self.gaps_detected_1m = 0
        self.gaps_detected_5m = 0
        self.bars_reconciled_1m = 0
        self.bars_reconciled_5m = 0
        self.bars_inserted_1m = 0
        self.bars_inserted_5m = 0
        self.bars_upgraded_1m = 0
        self.bars_upgraded_5m = 0
        self.bars_skipped_1m = 0
        self.bars_skipped_5m = 0
        self.bars_failed_1m = 0
        self.bars_failed_5m = 0
        self.api_calls_by_reason = {
            "startup": 0,
            "reconnect": 0,
            "sweep": 0,
            "manual": 0,
        }
        self.reconcile_errors = 0
        self.last_reconcile_at = None
        self.last_sweep_at = None
        self.last_reconcile_error = None
        self.reconcile_shutdown_clean = True

    def _emit(self, message):
        if self._on_status is not None:
            self._on_status(message)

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

    def _ensure_repo(self):
        if self._connection is None:
            self._connection = self._open_connection()
            self._nifty_registered = False
        return self._repository_factory(self._connection)

    def _window_key(self, window):
        return (window.timeframe, window.start, window.end)

    def _buffered_count_locked(self):
        return (
            len(self._pending_windows)
            + len(self._retry_windows)
            + (1 if self._in_flight_window is not None else 0)
        )

    def _known_window_keys_locked(self):
        keys = {self._window_key(w) for w in self._pending_windows}
        keys.update(self._window_key(w) for w in self._retry_windows)
        if self._in_flight_window is not None:
            keys.add(self._window_key(self._in_flight_window))
        return keys

    def _is_covered_by_existing_locked(self, timeframe, start_ist, end_ist):
        active = list(self._pending_windows) + list(self._retry_windows)
        if self._in_flight_window is not None:
            active.append(self._in_flight_window)
        return any(
            w.timeframe == timeframe and w.start <= start_ist and end_ist <= w.end
            for w in active
        )

    def submit_window(self, timeframe, start, end, *, reason="manual"):
        """Queue a bounded NIFTY reconciliation window without silent eviction."""
        if timeframe not in _STEP_FOR_TIMEFRAME:
            raise MarketDataError(f"Unsupported reconciliation timeframe: {timeframe}")
        start_ist = require_aware(start, "start")
        end_ist = require_aware(end, "end")
        if end_ist <= start_ist:
            raise MarketDataError("end must be later than start")

        window = ReconciliationWindow(
            timeframe=timeframe,
            start=start_ist,
            end=end_ist,
            reason=reason,
        )
        key = self._window_key(window)

        with self._lock:
            if key in self._known_window_keys_locked():
                return True
            if self._is_covered_by_existing_locked(timeframe, start_ist, end_ist):
                return True
            if self._buffered_count_locked() >= self.max_pending_windows:
                self.capacity_exhausted = True
                self.reconcile_healthy = False
                self.overflow_events += 1
                self._emit(
                    f"WARNING: Reconciliation pending window capacity exhausted "
                    f"(max_pending_windows={self.max_pending_windows})."
                )
                return False
            self._pending_windows.append(window)
            self._condition.notify_all()
            return True

    def detect_missing_intervals(
        self,
        timeframe,
        start,
        end,
        *,
        now=None,
        holidays=None,
    ):
        """Read PostgreSQL coverage for NIFTY and return missing/unconfirmed opens."""
        if timeframe not in _STEP_FOR_TIMEFRAME:
            raise MarketDataError(f"Unsupported reconciliation timeframe: {timeframe}")
        start_ist = require_aware(start, "start")
        end_ist = require_aware(end, "end")
        if end_ist <= start_ist:
            raise MarketDataError("end must be later than start")

        now_ist = require_aware(self._clock() if now is None else now, "now")
        safe_end = min(end_ist, now_ist - self.completion_grace)
        step = _STEP_FOR_TIMEFRAME[timeframe]
        if safe_end <= start_ist:
            return ()

        effective_holidays = self.holidays if holidays is None else frozenset(holidays)
        repo = self._ensure_repo()
        existing = repo.get_historical_bars(self.SYMBOL, timeframe, start_ist, safe_end)
        by_ts = {bar.timestamp: bar for bar in existing}

        expected_slots = self._expected_bar_times_for_range(
            start_ist,
            safe_end,
            timeframe=timeframe,
            holidays=effective_holidays,
        )
        missing = []
        for bar_time in expected_slots:
            if (bar_time + step) > safe_end:
                continue
            existing_bar = by_ts.get(bar_time)
            if existing_bar is None:
                missing.append(bar_time)
            elif not existing_bar.is_complete:
                missing.append(bar_time)
            elif self.replace_websocket and existing_bar.source != "kite_historical":
                missing.append(bar_time)

        return tuple(missing)

    def _expected_bar_times_for_range(self, start_ist, safe_end, *, timeframe, holidays):
        if self._calendar is None:
            return iter_expected_bar_times(
                start_ist,
                safe_end,
                holidays=holidays,
                timeframe=timeframe,
            )
        step = _STEP_FOR_TIMEFRAME[timeframe]
        slots = []
        cursor_date = start_ist.date()
        end_date = safe_end.date()
        while cursor_date <= end_date:
            session = self._calendar.get_session(cursor_date)
            if session.is_verified and session.is_trading_day:
                for slot in session.expected_bar_times(timeframe):
                    if slot >= start_ist and (slot + step) <= safe_end:
                        slots.append(slot)
            cursor_date += timedelta(days=1)
        return tuple(slots)

    def scan_gaps(
        self,
        *,
        start=None,
        end=None,
        now=None,
        holidays=None,
        reason="scan",
    ):
        """Inspect PostgreSQL for missing 1m/5m NIFTY candles and enqueue windows."""
        now_ist = require_aware(self._clock() if now is None else now, "now")
        end_ist = now_ist if end is None else require_aware(end, "end")
        if start is None:
            start_day = (end_ist - timedelta(days=self.lookback_days)).date()
            start_ist = datetime.combine(start_day, SESSION_OPEN, tzinfo=IST)
        else:
            start_ist = require_aware(start, "start")

        if end_ist <= start_ist:
            return ()

        queued_windows = []
        total_missing = 0
        for tf in self.timeframes:
            missing = self.detect_missing_intervals(
                tf,
                start_ist,
                end_ist,
                now=now_ist,
                holidays=holidays,
            )
            total_missing += len(missing)
            with self._lock:
                if tf == TIMEFRAME_1M:
                    self.gaps_detected_1m += len(missing)
                elif tf == TIMEFRAME_5M:
                    self.gaps_detected_5m += len(missing)
            windows = group_missing_timestamps(
                missing,
                tf,
                max_window_hours=self.max_window_hours,
                reason=reason,
            )
            for window in windows:
                if self.submit_window(
                    window.timeframe,
                    window.start,
                    window.end,
                    reason=window.reason,
                ):
                    queued_windows.append(window)
        with self._lock:
            self._has_checked_db = True
            if total_missing > 0:
                self._unreconciled_gaps_remain = True
            elif (
                not self._pending_windows
                and not self._retry_windows
                and self._in_flight_window is None
                and not self._failed_windows
            ):
                self._unreconciled_gaps_remain = False
        return tuple(queued_windows)

    def _next_window_locked(self):
        if self._retry_windows:
            window = self._retry_windows.pop(0)
        elif self._pending_windows:
            window = self._pending_windows.popleft()
        else:
            return None
        self._in_flight_window = window
        return window

    def _compute_backoff_seconds(self, attempts):
        if attempts <= 1:
            return self.backoff_base_seconds
        return min(
            self.backoff_max_seconds,
            self.backoff_base_seconds * (2 ** (attempts - 1)),
        )

    def _persist_confirmed_bars(self, bars):
        if not bars:
            return 0, {"inserted": 0, "upgraded": 0, "skipped": 0}
        repo = self._ensure_repo()
        total_saved = 0
        outcomes = {"inserted": 0, "upgraded": 0, "skipped": 0}
        pending_comparisons = []
        on_upgrade = (
            (lambda ws_bar, hist_bar: pending_comparisons.append((ws_bar, hist_bar)))
            if self._discrepancy_auditor is not None
            else None
        )
        try:
            if not self._nifty_registered:
                repo.register_instrument(
                    self.SYMBOL,
                    exchange=self.EXCHANGE,
                    instrument_type="INDEX",
                    is_fno=False,
                    is_active=True,
                )
                self._nifty_registered = True
            for idx in range(0, len(bars), self.batch_size):
                batch = bars[idx : idx + self.batch_size]
                if hasattr(repo, "save_bars_with_outcomes"):
                    if on_upgrade is not None:
                        batch_outcomes = repo.save_bars_with_outcomes(
                            batch,
                            on_upgrade_comparison=on_upgrade,
                        )
                    else:
                        batch_outcomes = repo.save_bars_with_outcomes(batch)
                    outcomes["inserted"] += batch_outcomes["inserted"]
                    outcomes["upgraded"] += batch_outcomes["upgraded"]
                    outcomes["skipped"] += batch_outcomes["skipped"]
                    total_saved += (
                        batch_outcomes["inserted"]
                        + batch_outcomes["upgraded"]
                        + batch_outcomes["skipped"]
                    )
                else:
                    saved = repo.save_bars(batch)
                    outcomes["inserted"] += saved
                    total_saved += saved
            self._connection.commit()
        except Exception:
            pending_comparisons.clear()
            try:
                self._connection.rollback()
            except Exception:
                pass
            self._close_connection()
            raise
        if self._discrepancy_auditor is not None and pending_comparisons:
            for ws_bar, hist_bar in pending_comparisons:
                try:
                    self._discrepancy_auditor.record_upgrade(ws_bar, hist_bar)
                except Exception:
                    pass
        return total_saved, outcomes

    def _reconcile_window(self, window, *, now_ist):
        safe_ref = now_ist - self.completion_grace
        step = _STEP_FOR_TIMEFRAME[window.timeframe]
        raw_bars = self._provider.get_historical_bars(
            self.SYMBOL,
            window.timeframe,
            window.start,
            window.end,
            reference_time=safe_ref,
        )
        confirmed = tuple(
            bar
            for bar in confirmed_bars(raw_bars)
            if (bar.timestamp + step) <= safe_ref
        )
        expected_end = min(window.end, safe_ref)
        expected_count = (
            len(
                list(
                    iter_expected_bar_times(
                        window.start,
                        expected_end,
                        holidays=self.holidays,
                        timeframe=window.timeframe,
                    )
                )
            )
            if expected_end > window.start
            else 0
        )
        if confirmed:
            validation = validate_bars(confirmed, timeframe=window.timeframe)
            if not validation.is_valid:
                raise MarketDataError(validation.issues)
            try:
                saved, outcomes = self._persist_confirmed_bars(confirmed)
            except Exception:
                with self._lock:
                    if window.timeframe == TIMEFRAME_1M:
                        self.bars_failed_1m += len(confirmed)
                    elif window.timeframe == TIMEFRAME_5M:
                        self.bars_failed_5m += len(confirmed)
                raise
        else:
            saved = 0
            outcomes = {"inserted": 0, "upgraded": 0, "skipped": 0}
        fully_covered = len(confirmed) >= expected_count
        return saved, outcomes, fully_covered

    def process_next_window(self, *, now=None):
        """Process one pending or retry window; returns (processed, backoff_seconds)."""
        with self._lock:
            if self.session_expired:
                return False, 0.0
            window = self._next_window_locked()
        if window is None:
            return False, 0.0

        now_ist = require_aware(self._clock() if now is None else now, "now")
        try:
            with self._provider_lock:
                calls_before = int(getattr(self._provider, "total_historical_calls", 0))
                try:
                    saved, outcomes, fully_covered = self._reconcile_window(
                        window, now_ist=now_ist
                    )
                finally:
                    calls_after = int(getattr(self._provider, "total_historical_calls", 0))
                    calls_delta = max(0, calls_after - calls_before)
                    if calls_delta:
                        with self._lock:
                            self.api_calls_by_reason[window.reason] = (
                                self.api_calls_by_reason.get(window.reason, 0)
                                + calls_delta
                            )
            with self._lock:
                self._in_flight_window = None
                self._has_checked_db = True
                self.reconcile_runs += 1
                self.last_reconcile_at = now_ist.isoformat()
                if window.timeframe == TIMEFRAME_1M:
                    self.bars_reconciled_1m += saved
                    self.bars_inserted_1m += outcomes["inserted"]
                    self.bars_upgraded_1m += outcomes["upgraded"]
                    self.bars_skipped_1m += outcomes["skipped"]
                elif window.timeframe == TIMEFRAME_5M:
                    self.bars_reconciled_5m += saved
                    self.bars_inserted_5m += outcomes["inserted"]
                    self.bars_upgraded_5m += outcomes["upgraded"]
                    self.bars_skipped_5m += outcomes["skipped"]
                if not fully_covered:
                    self._unreconciled_gaps_remain = True
                elif (
                    not self._pending_windows
                    and not self._retry_windows
                    and not self._failed_windows
                ):
                    self._unreconciled_gaps_remain = False
                if self._buffered_count_locked() < self.max_pending_windows:
                    self.capacity_exhausted = False
                if not self._retry_windows and not self._failed_windows and not self.session_expired:
                    self.reconcile_healthy = True
            return True, 0.0
        except KiteSessionExpiredError as error:
            err_text = safe_error_text(error, secrets=self._secrets)
            with self._lock:
                self._in_flight_window = None
                self._failed_windows.append(replace(window, attempts=window.attempts + 1))
                self.session_expired = True
                self.reconcile_healthy = False
                self.reconcile_errors += 1
                self.last_reconcile_error = err_text
            self._emit(f"ERROR: Kite session expired during reconciliation ({err_text})")
            return False, 0.0
        except Exception as error:
            err_text = safe_error_text(error, secrets=self._secrets)
            attempts = window.attempts + 1
            backoff = self._compute_backoff_seconds(attempts)
            with self._lock:
                self._in_flight_window = None
                self.reconcile_healthy = False
                self.reconcile_errors += 1
                self.last_reconcile_error = err_text
                updated = replace(window, attempts=attempts)
                if attempts <= self.max_retries:
                    self._retry_windows.append(updated)
                else:
                    self._failed_windows.append(updated)
            self._emit(f"WARNING: Historical reconciliation failed ({err_text})")
            return False, backoff

    def reconcile_once(
        self,
        *,
        start=None,
        end=None,
        now=None,
        holidays=None,
        reason="manual",
    ):
        """Run one gap scan and process all currently queued windows once."""
        now_ist = require_aware(self._clock() if now is None else now, "now")
        self.scan_gaps(
            start=start,
            end=end,
            now=now_ist,
            holidays=holidays,
            reason=reason,
        )
        while True:
            with self._lock:
                has_pending = bool(self._pending_windows or self._retry_windows)
                expired = self.session_expired
            if not has_pending or expired:
                break
            ok, _backoff = self.process_next_window(now=now_ist)
            if not ok:
                break
        return self.status()

    def request_startup_scan(self):
        """Non-blocking signal for background worker to run a startup gap scan."""
        with self._lock:
            self._startup_scan_requested = True
            self._condition.notify_all()

    def _sweep_skip_reason(self, now_ist):
        day = now_ist.date()
        if is_weekend(day) or day in self.holidays:
            return "market_closed"
        clock_time = now_ist.time()
        if clock_time < _FIRST_SWEEP_TIME or clock_time > _POST_CLOSE_SWEEP_CUTOFF:
            return "market_closed"
        if clock_time >= SESSION_CLOSE and self._final_post_close_sweep_date == day:
            return "post_close_already_done"
        return None

    def _is_sweep_session_eligible(self, now_ist):
        return self._sweep_skip_reason(now_ist) is None

    def _record_sweep_locked(
        self,
        *,
        started_at,
        completed_at,
        window_start,
        window_end,
        outcome,
        skip_reason=None,
        windows_queued=0,
        error=None,
    ):
        self._sweep_history.append(
            SweepRecord(
                started_at=started_at,
                completed_at=completed_at,
                window_start=window_start,
                window_end=window_end,
                outcome=outcome,
                skip_reason=skip_reason,
                windows_queued=windows_queued,
                error=error,
            )
        )

    def _sweep_wait_timeout_locked(self):
        if (
            self.sweep_interval_seconds is None
            or self.session_expired
            or self._stop_requested
        ):
            return 0.5
        elapsed = self._monotonic() - self._last_sweep_monotonic
        remaining = max(0.01, self.sweep_interval_seconds - elapsed)
        return min(0.5, remaining)

    def _maybe_run_periodic_sweep(self):
        if self.sweep_interval_seconds is None:
            return False
        now_mono = self._monotonic()
        with self._lock:
            if self._stop_requested:
                return False
            if (now_mono - self._last_sweep_monotonic) < self.sweep_interval_seconds:
                return False
            if self.session_expired:
                now_iso = require_aware(self._clock(), "now").isoformat()
                self._last_sweep_monotonic = now_mono
                self._record_sweep_locked(
                    started_at=now_iso,
                    completed_at=now_iso,
                    window_start=None,
                    window_end=None,
                    outcome="skipped",
                    skip_reason="session_expired",
                )
                return False
            if self.capacity_exhausted or self._buffered_count_locked() >= self.max_pending_windows:
                now_iso = require_aware(self._clock(), "now").isoformat()
                self._last_sweep_monotonic = now_mono
                self._record_sweep_locked(
                    started_at=now_iso,
                    completed_at=now_iso,
                    window_start=None,
                    window_end=None,
                    outcome="skipped",
                    skip_reason="capacity_exhausted",
                )
                return False

        now_ist = require_aware(self._clock(), "now")
        skip_reason = self._sweep_skip_reason(now_ist)
        if skip_reason is not None:
            with self._lock:
                self._last_sweep_monotonic = now_mono
                self._record_sweep_locked(
                    started_at=now_ist.isoformat(),
                    completed_at=now_ist.isoformat(),
                    window_start=None,
                    window_end=None,
                    outcome="skipped",
                    skip_reason=skip_reason,
                )
            return False

        session_open = datetime.combine(now_ist.date(), SESSION_OPEN, tzinfo=IST)
        sweep_start = max(
            session_open,
            now_ist - timedelta(minutes=self.sweep_lookback_minutes),
        )
        started_iso = now_ist.isoformat()
        try:
            queued = self.scan_gaps(
                start=sweep_start,
                end=now_ist,
                now=now_ist,
                reason="sweep",
            )
            completed_ist = require_aware(self._clock(), "now")
            completed_iso = completed_ist.isoformat()
            outcome = "caught_up" if len(queued) == 0 else "completed"
            with self._lock:
                self.sweep_runs += 1
                self.last_sweep_at = completed_iso
                self._last_sweep_monotonic = now_mono
                if now_ist.time() >= SESSION_CLOSE:
                    self._final_post_close_sweep_date = now_ist.date()
                self._record_sweep_locked(
                    started_at=started_iso,
                    completed_at=completed_iso,
                    window_start=sweep_start.isoformat(),
                    window_end=now_ist.isoformat(),
                    outcome=outcome,
                    windows_queued=len(queued),
                )
            return True
        except Exception as error:
            err_text = safe_error_text(error, secrets=self._secrets)
            completed_iso = require_aware(self._clock(), "now").isoformat()
            with self._lock:
                self.reconcile_healthy = False
                self.reconcile_errors += 1
                self.last_reconcile_error = err_text
                self._last_sweep_monotonic = now_mono
                self._unreconciled_gaps_remain = True
                self._record_sweep_locked(
                    started_at=started_iso,
                    completed_at=completed_iso,
                    window_start=sweep_start.isoformat(),
                    window_end=now_ist.isoformat(),
                    outcome="failed",
                    error=err_text,
                )
            self._emit(f"WARNING: Periodic gap sweep failed ({err_text})")
            with self._lock:
                if not self._stop_requested and self.backoff_base_seconds > 0:
                    self._condition.wait(timeout=self.backoff_base_seconds)
            return False

    def _run_loop(self):
        while True:
            run_startup = False
            run_sweep = False
            with self._lock:
                while (
                    self.session_expired
                    or (
                        not self._startup_scan_requested
                        and not self._pending_windows
                        and not self._retry_windows
                        and not (
                            self.sweep_interval_seconds is not None
                            and (self._monotonic() - self._last_sweep_monotonic)
                            >= self.sweep_interval_seconds
                        )
                    )
                ) and not self._stop_requested:
                    self._condition.wait(timeout=self._sweep_wait_timeout_locked())
                if (
                    self._stop_requested
                    and not self._pending_windows
                    and not self._retry_windows
                ):
                    break
                if self.session_expired and self._stop_requested:
                    break
                if self._startup_scan_requested and not self._stop_requested:
                    self._startup_scan_requested = False
                    run_startup = True
                elif (
                    self.sweep_interval_seconds is not None
                    and not self._stop_requested
                    and not self.session_expired
                    and (self._monotonic() - self._last_sweep_monotonic)
                    >= self.sweep_interval_seconds
                ):
                    run_sweep = True

            if run_startup:
                try:
                    self.scan_gaps(reason="startup")
                except Exception as error:
                    err_text = safe_error_text(error, secrets=self._secrets)
                    with self._lock:
                        self.reconcile_healthy = False
                        self.reconcile_errors += 1
                        self.last_reconcile_error = err_text
                    self._emit(f"WARNING: Startup gap scan failed ({err_text})")
                    with self._lock:
                        if not self._stop_requested and self.backoff_base_seconds > 0:
                            self._condition.wait(timeout=self.backoff_base_seconds)
                    continue

            if run_sweep:
                self._maybe_run_periodic_sweep()

            ok, backoff = self.process_next_window()
            with self._lock:
                if self._stop_requested:
                    break
                if not ok and backoff > 0:
                    self._condition.wait(timeout=backoff)
        self._close_connection()

    def notify_session_renewed(self, *, trigger_scan=True):
        """Clear session_expired state after Kite re-authentication and wake worker."""
        with self._lock:
            was_expired = self.session_expired
            has_failed = bool(self._failed_windows)
            if not was_expired and not has_failed:
                return False
            self.session_expired = False
            known = self._known_window_keys_locked()
            while self._failed_windows:
                failed = self._failed_windows.pop(0)
                reset_win = replace(failed, attempts=0)
                key = self._window_key(reset_win)
                if key not in known and not self._is_covered_by_existing_locked(
                    reset_win.timeframe, reset_win.start, reset_win.end
                ):
                    self._pending_windows.append(reset_win)
                    known.add(key)
            self.reconcile_healthy = True
            if trigger_scan:
                self._startup_scan_requested = True
            self._condition.notify_all()
            return True

    def start(self):
        with self._lock:
            if self._started:
                return
            self._started = True
            self._stop_requested = False
            self._thread = threading.Thread(
                target=self._run_loop,
                name="nifty-reconciler",
                daemon=True,
            )
            self._thread.start()

    def stop(self, *, timeout_seconds=DEFAULT_SHUTDOWN_TIMEOUT_SECONDS):
        with self._lock:
            self._stop_requested = True
            self._condition.notify_all()
            thread = self._thread

        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout_seconds)

        thread_alive = thread is not None and thread.is_alive()
        if not thread_alive:
            self._close_connection()

        with self._lock:
            remaining = self._buffered_count_locked()
            self.reconcile_shutdown_clean = (not thread_alive) and (remaining == 0)
        return self.status()

    def is_alive(self):
        return self._thread is not None and self._thread.is_alive()

    def status(self):
        total_calls = int(getattr(self._provider, "total_historical_calls", 0))
        succeeded_calls = int(getattr(self._provider, "succeeded_historical_calls", 0))
        failed_calls = int(getattr(self._provider, "failed_historical_calls", 0))
        with self._lock:
            caught_up = (
                self._has_checked_db
                and not self._unreconciled_gaps_remain
                and not self.session_expired
                and not self._pending_windows
                and not self._retry_windows
                and self._in_flight_window is None
                and not self._failed_windows
            )
            return ReconciliationStatus(
                reconcile_healthy=self.reconcile_healthy,
                session_expired=self.session_expired,
                capacity_exhausted=self.capacity_exhausted,
                pending_windows=len(self._pending_windows),
                retry_pending_windows=len(self._retry_windows),
                in_flight_windows=1 if self._in_flight_window is not None else 0,
                failed_windows=len(self._failed_windows),
                overflow_events=self.overflow_events,
                reconcile_runs=self.reconcile_runs,
                gaps_detected_1m=self.gaps_detected_1m,
                gaps_detected_5m=self.gaps_detected_5m,
                bars_reconciled_1m=self.bars_reconciled_1m,
                bars_reconciled_5m=self.bars_reconciled_5m,
                reconcile_errors=self.reconcile_errors,
                last_reconcile_at=self.last_reconcile_at,
                last_reconcile_error=self.last_reconcile_error,
                reconcile_shutdown_clean=self.reconcile_shutdown_clean,
                sweep_runs=self.sweep_runs,
                last_sweep_at=self.last_sweep_at,
                historical_api_calls_total=total_calls,
                historical_api_calls_succeeded=succeeded_calls,
                historical_api_calls_failed=failed_calls,
                caught_up=caught_up,
                bars_inserted_1m=self.bars_inserted_1m,
                bars_inserted_5m=self.bars_inserted_5m,
                bars_upgraded_1m=self.bars_upgraded_1m,
                bars_upgraded_5m=self.bars_upgraded_5m,
                bars_skipped_1m=self.bars_skipped_1m,
                bars_skipped_5m=self.bars_skipped_5m,
                bars_failed_1m=self.bars_failed_1m,
                bars_failed_5m=self.bars_failed_5m,
                api_calls_by_reason=dict(self.api_calls_by_reason),
                sweep_history=tuple(asdict(r) for r in self._sweep_history),
                has_checked_db=self._has_checked_db,
                startup_scan_pending=self._startup_scan_requested,
                calendar_configured=self._calendar is not None,
                calendar_source=(
                    getattr(self._calendar, "_default_source", None)
                    if self._calendar is not None
                    else None
                ),
                calendar_verified_ranges=(
                    len(getattr(self._calendar, "_verified_ranges", ()))
                    if self._calendar is not None
                    else 0
                ),
            )
