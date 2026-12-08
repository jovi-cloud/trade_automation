"""Dedicated long-running CLI for the Stage L3 NIFTY 50 live WebSocket collector."""

import argparse
import json
from pathlib import Path
import signal
import time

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
from src.integrations.kite.redact import redact_text
from datetime import timedelta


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
    args = parser.parse_args(argv)

    try:
        config = load_kite_config()
        secrets = tuple(s for s in (config.api_key, config.api_secret) if s)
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
    except (KiteAuthError, ValueError) as error:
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
                print(f"[NIFTY-LIVE] status={summary}", flush=True)
                _append_status_jsonl(
                    args.status_log_path, "status", summary, secrets=secrets
                )
                last_status = now_mono
            time.sleep(0.25)
    except KiteAuthError as error:
        print(f"[NIFTY-LIVE] Collector error: {error}", flush=True)
        return 1
    finally:
        collector.stop()
        final_summary = collector.status_summary()
        print(f"[NIFTY-LIVE] final_status={final_summary}", flush=True)
        _append_status_jsonl(
            args.status_log_path, "final_status", final_summary, secrets=secrets
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
