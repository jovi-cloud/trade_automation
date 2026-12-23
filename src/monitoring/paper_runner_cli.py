"""Startup entry point for the NIFTY index-point paper runner (L10.4.4 completion).

    python -m src.monitoring.paper_runner_cli --check

``--check`` is the only mode in this stage. It assembles the paper runner through the production
composition (``src.monitoring.paper_runner_startup.build_paper_runner_session``), runs the startup
health check, prints one status line and exits. It does not register signals, process observations,
start a collector, place an order or write to the paper tables. There is deliberately no session
mode here: a market-hours session needs a separate, approved change.

Exit codes:
    0  startup healthy; the runner is assembled; no session started
    2  configuration or calendar unavailable (refused)
    3  health check failed, including invalid Kite session, stale or missing collector status,
       unverified or non-trading session, incomplete reconciliation (refused)
    4  database unavailable (refused)
    1  unexpected error (refused; only the exception class name is printed)
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from typing import Any, Callable

from src.market_data.calendar import DEFAULT_CALENDAR_PATH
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

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_CONFIG = 2
EXIT_HEALTH = 3
EXIT_DATABASE = 4

_EXIT_BY_CATEGORY = {
    REFUSED_CONFIG: EXIT_CONFIG,
    REFUSED_CALENDAR: EXIT_CONFIG,
    REFUSED_HEALTH: EXIT_HEALTH,
    REFUSED_DATABASE: EXIT_DATABASE,
}


def _connect_timeout_arg(text: str) -> int:
    try:
        return validate_connect_timeout(int(text))
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.monitoring.paper_runner_cli",
        description="NIFTY index-point paper runner startup check. No session is started.",
    )
    parser.add_argument("--check", action="store_true", required=True,
                        help="assemble the runner and run the startup health check, then exit")
    parser.add_argument("--calendar-path", default=str(DEFAULT_CALENDAR_PATH))
    parser.add_argument("--status-log-path", default=str(DEFAULT_STATUS_LOG_PATH))
    parser.add_argument("--collector-lock-path", default=str(DEFAULT_COLLECTOR_LOCK_PATH),
                        help="single-instance supervisor lock that must be held by a live supervisor")
    parser.add_argument("--stale-seconds", type=int, default=15)
    parser.add_argument("--auth-probe-timeout-seconds", type=float, default=KITE_AUTH_PROBE_TIMEOUT_SECONDS)
    parser.add_argument("--db-connect-timeout-seconds", type=_connect_timeout_arg, default=DEFAULT_DB_CONNECT_TIMEOUT_SECONDS,
                        help="PostgreSQL connect timeout in seconds (2-60, default 5)")
    return parser


def main(
    argv: list[str] | None = None,
    *,
    config_loader: Callable[[], Any] | None = None,
    connection_factory: Callable[[], Any] | None = None,
    auth_service_factory: Callable[[Any], Any] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> int:
    """Run the startup check. The keyword arguments are test seams; the CLI passes none."""
    args = _parser().parse_args(argv)
    try:
        session = build_paper_runner_session(
            config_loader=config_loader,
            connection_factory=connection_factory,
            auth_service_factory=auth_service_factory,
            calendar_path=args.calendar_path,
            status_log_path=args.status_log_path,
            collector_lock_path=args.collector_lock_path,
            stale_seconds=args.stale_seconds,
            auth_probe_timeout_seconds=args.auth_probe_timeout_seconds,
            db_connect_timeout_seconds=args.db_connect_timeout_seconds,
            clock=clock,
        )
    except StartupRefused as refused:
        print(f"startup REFUSED [{refused.category}]: {refused.reason}")
        print("no session started; no collector started; no orders; index points only")
        return _EXIT_BY_CATEGORY.get(refused.category, EXIT_UNEXPECTED)
    except Exception as error:  # noqa: BLE001 - report class name only
        print(f"startup REFUSED [UNEXPECTED]: {type(error).__name__}")
        return EXIT_UNEXPECTED

    report = session.report
    try:
        print(
            "startup PASSED: healthy at "
            f"{report.observed_at.isoformat()} feed_state={report.feed_state}"
        )
        print(f"calendar={report.calendar_path} status_log={report.status_log_path} "
              f"auth_probe_timeout_seconds={report.auth_probe_timeout_seconds}")
        print("runner assembled with production gate; no session started; no collector started; "
              "no orders; index points only")
        return EXIT_OK
    finally:
        session.close()


if __name__ == "__main__":
    sys.exit(main())
