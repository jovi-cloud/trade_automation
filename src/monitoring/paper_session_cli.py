"""Controlled NIFTY shadow paper-session CLI (L10.4.5 C1-C4).

    python -m src.monitoring.paper_session_cli --run --session-date YYYY-MM-DD

Startup uses the accepted composition (``build_paper_runner_session``): Kite session, supervisor
lock ownership, collector freshness, database probe and calendar are checked, and refusals exit
as before. Then the session polls completed NIFTY 1m bars and stops on SIGINT or SIGTERM. A stop
leaves the session ACTIVE and resumable; it never finalises. Monitor and reconcile only: no
signals, no broker orders, no options, no collector start.

Exit codes:
  0  session finalised (report generated where FINAL)
  2  startup configuration or calendar refused
  3  startup health refused, or the session refused (see reason code)
  4  startup database refused
  5  stopped gracefully; session left resumable
  6  halted on a database failure; cursor preserved
  7  halted on an integrity or runner refusal; needs review
  1  unexpected error (class name only)
"""

from __future__ import annotations

import argparse
import contextlib
import io
import signal
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.market_data.session import IST
from src.monitoring.paper_collector_supervision import DEFAULT_COLLECTOR_LOCK_PATH
from src.monitoring.paper_db import validate_connect_timeout
from src.monitoring.paper_health_providers import KITE_AUTH_PROBE_TIMEOUT_SECONDS
from src.monitoring.paper_runner_startup import (
    DEFAULT_DB_CONNECT_TIMEOUT_SECONDS,
    DEFAULT_STATUS_LOG_PATH,
    REFUSED_CALENDAR,
    REFUSED_CONFIG,
    REFUSED_DATABASE,
    REFUSED_HEALTH,
    StartupRefused,
    build_paper_runner_session,
)
from src.monitoring.db_target import ApprovedTarget
from src.monitoring.paper_session import (
    STATUS_FINALISED,
    STATUS_HALTED_DATABASE,
    STATUS_HALTED_INTEGRITY,
    STATUS_STOPPED_RESUMABLE,
    PaperSession,
    SessionRefused,
    resolve_session_window,
)

EXIT_FINALISED = 0
EXIT_CONFIG = 2
EXIT_HEALTH_OR_REFUSED = 3
EXIT_DATABASE = 4
EXIT_STOPPED = 5
EXIT_HALTED_DATABASE = 6
EXIT_HALTED_INTEGRITY = 7
EXIT_UNEXPECTED = 1

_STARTUP_EXIT = {
    REFUSED_CONFIG: EXIT_CONFIG,
    REFUSED_CALENDAR: EXIT_CONFIG,
    REFUSED_HEALTH: EXIT_HEALTH_OR_REFUSED,
    REFUSED_DATABASE: EXIT_DATABASE,
}
_RUN_EXIT = {
    STATUS_FINALISED: EXIT_FINALISED,
    STATUS_STOPPED_RESUMABLE: EXIT_STOPPED,
    STATUS_HALTED_DATABASE: EXIT_HALTED_DATABASE,
    STATUS_HALTED_INTEGRITY: EXIT_HALTED_INTEGRITY,
}


def _connect_timeout_arg(text: str) -> int:
    try:
        return validate_connect_timeout(int(text))
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.monitoring.paper_session_cli",
        description="NIFTY index-point shadow paper session. Monitor and reconcile only.",
    )
    parser.add_argument("--run", action="store_true", required=True,
                        help="start the session (required)")
    parser.add_argument("--session-date", required=True, type=date.fromisoformat,
                        help="the session's IST date (YYYY-MM-DD); live sessions must be today")
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    parser.add_argument("--max-runtime-seconds", type=float, default=None,
                        help="optional bound on polling, for operator dry runs")
    parser.add_argument("--calendar-path", default=str(DEFAULT_CALENDAR_PATH))
    parser.add_argument("--status-log-path", default=str(DEFAULT_STATUS_LOG_PATH))
    parser.add_argument("--collector-lock-path", default=str(DEFAULT_COLLECTOR_LOCK_PATH))
    parser.add_argument("--stale-seconds", type=int, default=15)
    parser.add_argument("--auth-probe-timeout-seconds", type=float, default=KITE_AUTH_PROBE_TIMEOUT_SECONDS)
    parser.add_argument("--db-connect-timeout-seconds", type=_connect_timeout_arg,
                        default=DEFAULT_DB_CONNECT_TIMEOUT_SECONDS)
    return parser


def main(
    argv: list[str] | None = None,
    *,
    config_loader: Callable[[], Any] | None = None,
    connection_factory: Callable[..., Any] | None = None,
    auth_service_factory: Callable[[Any], Any] | None = None,
    clock: Callable[[], datetime] | None = None,
    sleep: Callable[[float], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    target: ApprovedTarget | None = None,
) -> int:
    """Run one controlled session. Keyword arguments are test seams; the CLI passes none."""
    args = _parser().parse_args(argv)
    now_fn = clock or (lambda: datetime.now(IST))
    stop_flag = {"requested": False}

    def _request_stop(_signum, _frame):
        stop_flag["requested"] = True

    stop = should_stop or (lambda: stop_flag["requested"])

    try:
        calendar = NseMarketCalendar.from_json_file(args.calendar_path)
    except Exception:
        print("session REFUSED [CONFIG]: calendar could not be loaded")
        return EXIT_CONFIG

    try:
        window = resolve_session_window(
            calendar, args.session_date, today=now_fn().astimezone(IST).date()
        )
    except SessionRefused as refused:
        print(f"session REFUSED [{refused.reason_code}]")
        return EXIT_HEALTH_OR_REFUSED

    try:
        startup = build_paper_runner_session(
            config_loader=config_loader,
            connection_factory=connection_factory,
            auth_service_factory=auth_service_factory,
            calendar_path=args.calendar_path,
            status_log_path=args.status_log_path,
            collector_lock_path=args.collector_lock_path,
            stale_seconds=args.stale_seconds,
            auth_probe_timeout_seconds=args.auth_probe_timeout_seconds,
            db_connect_timeout_seconds=args.db_connect_timeout_seconds,
            clock=now_fn,
        )
    except StartupRefused as refused:
        print(f"startup REFUSED [{refused.category}]: {refused.reason}")
        print("no session started; no collector started; no orders; index points only")
        return _STARTUP_EXIT.get(refused.category, EXIT_UNEXPECTED)
    except Exception as error:  # noqa: BLE001 - report class name only
        print(f"startup REFUSED [UNEXPECTED]: {type(error).__name__}")
        return EXIT_UNEXPECTED

    try:
        if target is None:
            print("session REFUSED [NO_APPROVED_TARGET]: no operational database target is approved")
            print("no session started; no orders; index points only")
            return EXIT_CONFIG
        session = PaperSession(
            connection=startup.connection, runner=startup.runner, window=window, clock=now_fn, target=target,
        )
        try:
            session.preflight()
        except SessionRefused as refused:
            print(f"session REFUSED [{refused.reason_code}]")
            print("no session started; any other session's position is preserved for review")
            return EXIT_HEALTH_OR_REFUSED

        if sleep is None:
            sleep = time.sleep
        previous_handlers = []
        if should_stop is None:
            for name in ("SIGINT", "SIGTERM"):
                sig = getattr(signal, name, None)
                if sig is not None:
                    previous_handlers.append((sig, signal.signal(sig, _request_stop)))
        started = time.monotonic()

        def _stop_now() -> bool:
            if stop():
                return True
            limit = args.max_runtime_seconds
            return limit is not None and (time.monotonic() - started) >= limit

        try:
            status = session.run(should_stop=_stop_now, poll_seconds=args.poll_seconds, sleep=sleep)
        finally:
            for sig, handler in previous_handlers:
                signal.signal(sig, handler)

        print(f"session {status} date={args.session_date.isoformat()} cursor={session.cursor()}")
        return _RUN_EXIT.get(status, EXIT_UNEXPECTED)
    except Exception as error:  # noqa: BLE001 - class name only; no secrets printed
        print(f"session ERROR [UNEXPECTED]: {type(error).__name__}")
        return EXIT_UNEXPECTED
    finally:
        startup.close()


if __name__ == "__main__":
    raise SystemExit(main())
