"""Dedicated long-running CLI for the Stage L3 NIFTY 50 live WebSocket collector."""

import argparse
import json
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
from src.market_data.errors import MarketDataError
from src.market_data.session import IST


def _append_status_jsonl(path_str, event_type, summary, *, secrets=()):
    """Append one redacted JSONL status record without terminating the collector."""
    if not path_str:
        return
    try:
        target = Path(path_str)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"event": event_type, "status": summary}, default=str)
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
        default=30,
        help="Seconds between periodic status lines (default: 30).",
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
        help="Persist completed 1m and 5m NIFTY candles to PostgreSQL.",
    )
    parser.add_argument(
        "--reconcile",
        action="store_true",
        help="Run startup and reconnect-triggered historical NIFTY gap reconciliation.",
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

    try:
        config = load_kite_config()
        secrets = tuple(s for s in (config.api_key, config.api_secret) if s)
        calendar = load_runtime_calendar(args.calendar_path)
        monitor = LiveFeedHealthMonitor(
            stale_after=timedelta(seconds=args.stale_seconds)
        )
        persistence_worker = (
            LiveCandlePersistenceWorker(
                secrets=secrets,
                on_status=lambda msg: print(f"[NIFTY-LIVE] {msg}", flush=True),
            )
            if args.persist
            else None
        )
        reconciler = (
            NiftyHistoricalReconciler(
                KiteMarketDataProvider(config),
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
                summary = collector.status_summary()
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
        return 1
    finally:
        collector.stop()
        final_summary = collector.status_summary()
        session_info = calendar.get_session(datetime.now(IST).date())
        final_summary["calendar_configured"] = True
        final_summary["calendar_path"] = str(args.calendar_path)
        final_summary["calendar_session_type"] = session_info.session_type
        final_summary["calendar_verification_status"] = session_info.verification_status
        print(f"[NIFTY-LIVE] final_status={final_summary}", flush=True)
        _append_status_jsonl(
            args.status_log_path, "final_status", final_summary, secrets=secrets
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
