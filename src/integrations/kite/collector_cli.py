"""Dedicated long-running CLI for the Stage L3 NIFTY 50 live WebSocket collector.

Completed candles (and, with --reconcile, Kite historical gap fills) are held only in a
bounded in-memory TransientBarStore and served read-only on a loopback port. Nothing is
written to PostgreSQL, and status records never contain prices.
"""

import argparse
import json
import os
from pathlib import Path
import signal
import time

from datetime import datetime, timedelta
import hashlib
from pathlib import Path
import signal
import time

from src.integrations.kite.auth import KiteAuthService
from src.integrations.kite.config import load_kite_config
from src.integrations.kite.errors import KiteAuthError
from src.integrations.kite.historical import KiteMarketDataProvider
from src.integrations.kite.live_feed import DEFAULT_QUEUE_MAXSIZE, NiftyLiveCollector
from src.integrations.kite.live_quality import LiveFeedHealthMonitor
from src.integrations.kite.persistence import LiveCandlePersistenceWorker
from src.integrations.kite.reconciler import (
    DEFAULT_SWEEP_INTERVAL_SECONDS,
    NiftyHistoricalReconciler,
)
from src.integrations.kite.redact import redact_text, safe_error_text
from src.integrations.kite.storage import LocalTokenStore
from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.market_data.data_policy import strip_market_prices
from src.market_data.errors import MarketDataError
from src.market_data.session import IST
from src.market_data.transient_bars_server import DEFAULT_PORT as DEFAULT_SERVE_BARS_PORT
from src.market_data.transient_bars_server import TransientBarsServer, default_token_file
from src.market_data.transient_store import TransientBarStore

PERSIST_REFUSED_MESSAGE = (
    "--persist is refused: permanent storage of Kite market data is prohibited; "
    "completed candles are kept in memory only"
)
# Set by scripts/run_isolated_tests.py and inherited by any child process. Under it the real
# collector never starts, so a test can never reach Zerodha or read the stored session.
ISOLATED_TEST_RUN_ENV = "QORVEX_ISOLATED_TEST_RUN"
ISOLATED_REFUSED_MESSAGE = "real Kite collector refused inside an isolated test run"
_REAL_COLLECTOR_CLASS = NiftyLiveCollector


def _append_status_jsonl(path_str, event_type, summary, *, secrets=()):
    """Append one redacted, price-free JSONL status record without terminating the collector."""
    if not path_str:
        return
    try:
        target = Path(path_str)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"event": event_type, "status": strip_market_prices(summary)}, default=str)
        safe_line = redact_text(payload, secrets=secrets)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(safe_line + "\n")
    except Exception as error:
        print(
            f"[NIFTY-LIVE] WARNING: Failed to write status log: {redact_text(str(error), secrets=secrets)}",
            flush=True,
        )


def load_runtime_calendar(calendar_path):
    """Load NseMarketCalendar explicitly; never silently fall back to None."""
    if not calendar_path:
        raise MarketDataError("calendar_path is required")
    return NseMarketCalendar.from_json_file(Path(calendar_path))


def _token_fingerprint(token_store):
    session = token_store.load()
    if session is None or not getattr(session, "access_token", None):
        return None
    digest = hashlib.sha256(session.access_token.encode("utf-8")).hexdigest()
    return digest


# ---------------------------------------------------------------------------
# Exit status (P0.4 Deliverable 1). Documented outcomes:
#   0   clean shutdown; no failure recorded
#   1   startup or authentication failure (unchanged existing behaviour)
#   10  persistence capacity exhaustion still unresolved at exit (recovered exhaustion does not count)
#   11  other unclean shutdown: shutdown not clean, final flush failed, threads alive, or raw ticks left unprocessed
#   12  candles remain unpersisted at process exit (takes precedence over 11)
#   13  terminal reconnect exhaustion: the WebSocket gave up after its configured attempts
# Precedence when several apply: 1 > 10 > 13 > 12 > 11. Every applicable reason is reported.
# Temporary disconnects and recoverable reconnect attempts are not terminal and do not change the code.
# ---------------------------------------------------------------------------
EXIT_OK = 0
EXIT_STARTUP_OR_AUTH_FAILED = 1
EXIT_CAPACITY_EXHAUSTED = 10
EXIT_SHUTDOWN_UNCLEAN = 11
EXIT_UNPERSISTED_CANDLES = 12
EXIT_RECONNECT_EXHAUSTED = 13

REASON_AUTH = "auth_session_error"
REASON_CAPACITY = "persistence_capacity_exhausted"
REASON_RECONNECT_EXHAUSTED = "reconnect_exhausted"
REASON_SHUTDOWN_UNCLEAN = "shutdown_unclean"
REASON_FINAL_FLUSH_FAILED = "final_flush_failed"
REASON_THREADS_ALIVE = "threads_alive"
REASON_UNPERSISTED = "unpersisted_candles"
REASON_UNPROCESSED_TICKS = "unprocessed_ticks_at_shutdown"


def evaluate_exit_outcome(
    *,
    runtime_auth_error,
    capacity_triggered,
    capacity_exhausted,
    shutdown_clean,
    final_flush_errors,
    alive_threads,
    unpersisted_candles,
    reconnect_exhausted=False,
    unprocessed_ticks=0,
):
    """Return (exit_code, reasons). Pure: reasons are in a fixed order, and the code follows the precedence above."""
    reasons = []
    if runtime_auth_error:
        reasons.append(REASON_AUTH)
    if capacity_triggered or capacity_exhausted:
        reasons.append(REASON_CAPACITY)
    if reconnect_exhausted:
        reasons.append(REASON_RECONNECT_EXHAUSTED)
    if not shutdown_clean:
        reasons.append(REASON_SHUTDOWN_UNCLEAN)
    if final_flush_errors > 0:
        reasons.append(REASON_FINAL_FLUSH_FAILED)
    if alive_threads:
        reasons.append(REASON_THREADS_ALIVE)
    if unprocessed_ticks > 0:
        reasons.append(REASON_UNPROCESSED_TICKS)
    if unpersisted_candles > 0:
        reasons.append(REASON_UNPERSISTED)

    if runtime_auth_error:
        code = EXIT_STARTUP_OR_AUTH_FAILED
    elif capacity_triggered or capacity_exhausted:
        code = EXIT_CAPACITY_EXHAUSTED
    elif reconnect_exhausted:
        code = EXIT_RECONNECT_EXHAUSTED
    elif unpersisted_candles > 0:
        code = EXIT_UNPERSISTED_CANDLES
    elif (not shutdown_clean) or final_flush_errors > 0 or alive_threads or unprocessed_ticks > 0:
        code = EXIT_SHUTDOWN_UNCLEAN
    else:
        code = EXIT_OK
    return code, tuple(reasons)


def _persistence_snapshot(collector):
    """Read-only persistence facts for exit evaluation. Collectors without persistence report zeros."""
    worker = getattr(collector, "persistence_worker", None)
    if worker is None:
        return {"persistence_errors": 0, "unpersisted_candles": 0, "capacity_exhausted": False}
    status = worker.status()
    return {
        "persistence_errors": int(status.persistence_errors),
        "unpersisted_candles": int(status.unpersisted_candles),
        "capacity_exhausted": bool(status.capacity_exhausted),
    }



class SessionRenewalWatcher:
    """Detects renewed Kite sessions on disk, verifies them, and wakes reconciler."""

    def __init__(
        self,
        *,
        token_store,
        auth_service,
        reconciler,
        secrets=(),
        on_status=None,
    ):
        self._token_store = token_store
        self._auth_service = auth_service
        self._reconciler = reconciler
        self._secrets = tuple(s for s in secrets if s)
        self._on_status = on_status
        self._last_checked_fingerprint = _token_fingerprint(token_store)
        self.renewal_checks = 0
        self.renewal_successes = 0
        self.renewal_failures = 0

    def poll_once(self):
        """Check for a renewed token when reconciler is parked on session expiry."""
        if self._reconciler is None:
            return False
        if not self._reconciler.status().session_expired:
            return False
        current_fp = _token_fingerprint(self._token_store)
        if current_fp is None or current_fp == self._last_checked_fingerprint:
            return False

        self._last_checked_fingerprint = current_fp
        self.renewal_checks += 1
        try:
            self._auth_service.verify_stored_session()
        except Exception as error:
            self.renewal_failures += 1
            if self._on_status is not None:
                self._on_status(
                    f"WARNING: Kite session renewal check failed ({safe_error_text(error, secrets=self._secrets)})"
                )
            return False

        self.renewal_successes += 1
        self._reconciler.notify_session_renewed(trigger_scan=True)
        if self._on_status is not None:
            self._on_status(
                "Kite session renewal verified; historical reconciliation resumed."
            )
        return True


def main(argv=None):
    """Run the dedicated NIFTY 50 WebSocket collector until stopped or timeout."""
    parser = argparse.ArgumentParser(
        prog="python -m src.integrations.kite.collector_cli",
        description="Dedicated long-running Kite WebSocket collector for NSE:NIFTY 50.",
    )
    parser.add_argument(
        "--max-runtime-seconds",
        type=int,
        default=None,
        help="Optional runtime limit in seconds (default: run until Ctrl+C).",
    )
    parser.add_argument(
        "--status-interval-seconds",
        type=int,
        default=5,
        help="Seconds between periodic status lines (default: 5).",
    )
    parser.add_argument(
        "--queue-size",
        type=int,
        default=DEFAULT_QUEUE_MAXSIZE,
        help="Bounded tick queue size (default: 1000).",
    )
    parser.add_argument(
        "--stale-seconds",
        type=int,
        default=15,
        help="Stale-feed threshold in seconds during market hours (default: 15).",
    )
    parser.add_argument(
        "--persist",
        action="store_true",
        help="Refused. Permanent storage of Kite market data is prohibited.",
    )
    parser.add_argument(
        "--reconcile",
        action="store_true",
        help="Fill gaps in the in-memory bar store from Kite historical data (never persisted).",
    )
    parser.add_argument(
        "--serve-bars-port",
        type=int,
        default=DEFAULT_SERVE_BARS_PORT,
        help="Loopback port serving in-memory completed bars read-only (default: 8766; 0 disables).",
    )
    parser.add_argument(
        "--reconcile-sweep-seconds",
        type=float,
        default=DEFAULT_SWEEP_INTERVAL_SECONDS,
        help="Periodic reconciliation sweep interval in seconds (default: 300; <= 0 disables).",
    )
    parser.add_argument(
        "--status-log-path",
        type=str,
        default=None,
        help="Optional path to append JSONL periodic and final status records.",
    )
    parser.add_argument(
        "--calendar-path",
        type=str,
        default=str(DEFAULT_CALENDAR_PATH),
        help="Path to NSE market calendar JSON (default: config/nse_calendar.json).",
    )
    args = parser.parse_args(argv)

    if args.persist:
        print(f"[NIFTY-LIVE] Startup failed: {PERSIST_REFUSED_MESSAGE}", flush=True)
        return EXIT_STARTUP_OR_AUTH_FAILED
    if os.environ.get(ISOLATED_TEST_RUN_ENV) == "1" and NiftyLiveCollector is _REAL_COLLECTOR_CLASS:
        print(f"[NIFTY-LIVE] Startup failed: {ISOLATED_REFUSED_MESSAGE}", flush=True)
        return EXIT_STARTUP_OR_AUTH_FAILED

    bar_store = TransientBarStore()
    bars_server = None
    try:
        config = load_kite_config()
        secrets = tuple(s for s in (config.api_key, config.api_secret) if s)
        calendar = load_runtime_calendar(args.calendar_path)
        monitor = LiveFeedHealthMonitor(
            stale_after=timedelta(seconds=args.stale_seconds)
        )
        persistence_worker = LiveCandlePersistenceWorker(
            connect=bar_store.connect,
            repository_factory=bar_store.repository_factory,
            secrets=secrets,
            on_status=lambda msg: print(f"[NIFTY-LIVE] {msg}", flush=True),
        )
        reconciler = (
            NiftyHistoricalReconciler(
                KiteMarketDataProvider(config),
                connect=bar_store.connect,
                repository_factory=bar_store.repository_factory,
                sweep_interval_seconds=args.reconcile_sweep_seconds,
                calendar=calendar,
                secrets=secrets,
                on_status=lambda msg: print(f"[NIFTY-LIVE] {msg}", flush=True),
            )
            if args.reconcile
            else None
        )
        collector = NiftyLiveCollector(
            config,
            monitor=monitor,
            max_queue_size=args.queue_size,
            persistence_worker=persistence_worker,
            reconciler=reconciler,
            on_status=lambda msg: print(f"[NIFTY-LIVE] {msg}", flush=True),
        )
        token_store = LocalTokenStore(config.token_store_path)
        renewal_watcher = (
            SessionRenewalWatcher(
                token_store=token_store,
                auth_service=KiteAuthService(config, token_store=token_store),
                reconciler=reconciler,
                secrets=secrets,
                on_status=lambda msg: print(f"[NIFTY-LIVE] {msg}", flush=True),
            )
            if reconciler is not None
            else None
        )
        if args.serve_bars_port and args.serve_bars_port > 0:
            bars_server = TransientBarsServer(
                bar_store,
                port=args.serve_bars_port,
                status_provider=lambda: strip_market_prices(collector.status_summary()),
                token_file=default_token_file(),
            )
            bars_server.start()
    except (KiteAuthError, MarketDataError, OSError, ValueError) as error:
        print(f"[NIFTY-LIVE] Startup failed: {error}", flush=True)
        return 1

    stop_requested = {"flag": False}

    def _handle_signal(_signum, _frame):
        stop_requested["flag"] = True

    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            signal.signal(sig, _handle_signal)

    runtime_auth_error = False
    try:
        collector.start(threaded_ticker=True)
        started_at = time.monotonic()
        last_status = started_at
        while not stop_requested["flag"]:
            if collector.noreconnect_triggered or collector._stop_event.is_set():
                break
            now_mono = time.monotonic()
            if (
                args.max_runtime_seconds is not None
                and (now_mono - started_at) >= args.max_runtime_seconds
            ):
                break
            if (now_mono - last_status) >= args.status_interval_seconds:
                summary = strip_market_prices(collector.status_summary())
                session_info = calendar.get_session(datetime.now(IST).date())
                summary["calendar_configured"] = True
                summary["calendar_path"] = str(args.calendar_path)
                summary["calendar_session_type"] = session_info.session_type
                summary["calendar_verification_status"] = session_info.verification_status
                print(f"[NIFTY-LIVE] status={summary}", flush=True)
                _append_status_jsonl(
                    args.status_log_path, "status", summary, secrets=secrets
                )
                last_status = now_mono
            if renewal_watcher is not None:
                renewal_watcher.poll_once()
            time.sleep(0.25)
    except KiteAuthError as error:
        print(f"[NIFTY-LIVE] Collector error: {error}", flush=True)
        runtime_auth_error = True
    finally:
        # Snapshot before stop so only failures that occur during shutdown count as final-flush failures.
        errors_before_stop = _persistence_snapshot(collector)["persistence_errors"]
        collector.stop()
        after_stop = _persistence_snapshot(collector)
        exit_code, exit_reasons = evaluate_exit_outcome(
            runtime_auth_error=runtime_auth_error,
            # Recovered exhaustion must not exit 10: only exhaustion still active at exit (capacity_exhausted) counts.
        capacity_triggered=False,
            capacity_exhausted=after_stop["capacity_exhausted"],
            shutdown_clean=bool(getattr(collector, "shutdown_clean", True)),
            final_flush_errors=max(0, after_stop["persistence_errors"] - errors_before_stop),
            alive_threads=tuple(getattr(collector, "alive_threads_after_shutdown", ()) or ()),
            unpersisted_candles=after_stop["unpersisted_candles"],
            reconnect_exhausted=bool(getattr(collector, "noreconnect_triggered", False)),
            unprocessed_ticks=int(getattr(collector, "unprocessed_ticks_at_shutdown", 0) or 0),
        )
        if bars_server is not None:
            bars_server.stop()
        final_summary = strip_market_prices(collector.status_summary())
        session_info = calendar.get_session(datetime.now(IST).date())
        final_summary["calendar_configured"] = True
        final_summary["calendar_path"] = str(args.calendar_path)
        final_summary["calendar_session_type"] = session_info.session_type
        final_summary["calendar_verification_status"] = session_info.verification_status
        # Added alongside the collector's own fields; existing keys (e.g. shutdown_clean) are not replaced.
        final_summary["exit_code"] = exit_code
        final_summary["exit_reasons"] = list(exit_reasons)
        print(f"[NIFTY-LIVE] final_status={final_summary}", flush=True)
        _append_status_jsonl(
            args.status_log_path, "final_status", final_summary, secrets=secrets
        )
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
