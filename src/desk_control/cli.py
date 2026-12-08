"""Command line for one desk job.

The process validates the request, records the job, calls DailyDeskService
when the slot is acquired, prints one status line, and exits. It does not
stay running.

Examples:

    python -m src.desk_control --trigger manual --as-of 2024-01-15T10:00:00+05:30 --origin historical --label "January CSV" --dataset data\\session

    python -m src.desk_control --trigger manual --as-of 2024-01-15T10:00:00+05:30 --origin synthetic --label "Impulse scenario" --dataset SYNTH_IMPULSE_UP --benchmark SYNTH_NORMAL

    python -m src.desk_control --trigger scheduled --origin synthetic --label "Morning synthetic" --dataset SYNTH_NORMAL

Exit codes are 0 for COMPLETED or SKIPPED, 2 for an invalid request,
3 when the slot is busy, and 4 when the job fails or is interrupted.
"""

import argparse
from datetime import datetime, timedelta

from src.desk_control.controller import DeskRunController
from src.desk_control.dataset import load_dataset_bundle
from src.desk_control.errors import RunRequestError, SlotBusy
from src.desk_control.jobs import DeskJobRepository
from src.desk_control.models import (
    DEFAULT_MAX_RUNTIME,
    STATUS_COMPLETED,
    STATUS_REFUSED,
    STATUS_SKIPPED,
    TRIGGER_MANUAL,
    TRIGGER_SCHEDULED,
    DeskRunOutcome,
    DeskRunRequest,
)
from src.desk_control.process import WindowsProcessInspector
from src.desk_control.window import SystemClock
from src.market_data.session import IST

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_REJECTED = 2
EXIT_REFUSED = 3
EXIT_FAILED = 4


def main(argv=None):
    """Run one command and return its process exit code."""
    try:
        request = request_from_args(argv)
    except RunRequestError as error:
        print(f"status=REJECTED reason={error}")
        return EXIT_REJECTED
    try:
        from src.database.connection import get_connection

        connection = get_connection()
    except Exception as error:
        print(f"status=REJECTED reason={type(error).__name__}")
        return EXIT_UNEXPECTED
    try:
        try:
            outcome = _execute(connection, request)
        except Exception as error:
            print(f"status=REJECTED reason={type(error).__name__}")
            return EXIT_UNEXPECTED
    finally:
        connection.close()
    print(format_outcome(outcome))
    return exit_code(outcome)


def request_from_args(argv):
    """Parse arguments and load a dataset. This does not open the database."""
    parser = argparse.ArgumentParser(
        prog="python -m src.desk_control",
        description="Run one daily desk job, record it, and exit.",
    )
    parser.add_argument(
        "--trigger",
        required=True,
        choices=("manual", "scheduled"),
        help="manual for a person, or scheduled for Task Scheduler",
    )
    parser.add_argument(
        "--as-of",
        help="timezone-aware timestamp; required for a manual run",
    )
    parser.add_argument(
        "--origin",
        help="HISTORICAL or SYNTHETIC; LIVE is not accepted",
    )
    parser.add_argument("--label", help="descriptive data label")
    parser.add_argument(
        "--dataset",
        help="CSV directory, or comma-separated SYNTH_* symbols",
    )
    parser.add_argument(
        "--benchmark",
        help="benchmark symbol inside the dataset",
    )
    parser.add_argument(
        "--max-runtime-minutes",
        type=int,
        default=int(DEFAULT_MAX_RUNTIME.total_seconds() // 60),
        help="lease used when the owner process cannot be inspected (default 30)",
    )
    args = parser.parse_args(argv)
    if args.max_runtime_minutes <= 0:
        raise RunRequestError("maximum runtime must be positive")
    trigger = TRIGGER_MANUAL if args.trigger == "manual" else TRIGGER_SCHEDULED
    as_of = _parse_as_of(args.as_of)
    origin = None if args.origin is None else args.origin.strip().upper()
    if origin == "LIVE":
        raise RunRequestError("data origin LIVE is not accepted")
    if origin not in (None, "HISTORICAL", "SYNTHETIC"):
        raise RunRequestError("data origin must be HISTORICAL or SYNTHETIC")
    instruments = None
    bars = ()
    benchmark_bars = ()
    previous_closes = None
    if args.dataset is not None:
        if origin is None:
            raise RunRequestError("a dataset requires HISTORICAL or SYNTHETIC data origin")
        if as_of is None and trigger == TRIGGER_MANUAL:
            raise RunRequestError("manual run requires an explicit as-of timestamp")
        load_as_of = as_of if as_of is not None else datetime.now(IST)
        instruments, bars, benchmark_bars, previous_closes = load_dataset_bundle(
            origin,
            args.dataset,
            load_as_of,
            args.benchmark,
        )
    return DeskRunRequest(
        trigger_kind=trigger,
        as_of=as_of,
        data_origin=origin,
        data_label=args.label,
        instruments=instruments,
        bars=bars,
        benchmark_bars=benchmark_bars,
        max_runtime=timedelta(minutes=args.max_runtime_minutes),
        previous_closes=previous_closes,
    )


def format_outcome(outcome):
    """One line. It does not include connection settings."""
    parts = []
    if outcome.job_id is not None:
        parts.append(f"job_id={outcome.job_id}")
    parts.append(f"status={outcome.status}")
    if outcome.report_id is not None:
        parts.append(f"report_id={outcome.report_id}")
    if outcome.reason:
        parts.append(f"reason={outcome.reason}")
    return " ".join(parts)


def exit_code(outcome):
    if outcome.status in (STATUS_COMPLETED, STATUS_SKIPPED):
        return EXIT_OK
    if outcome.status == STATUS_REFUSED:
        return EXIT_REFUSED
    return EXIT_FAILED


def _parse_as_of(text):
    if text is None or text.strip() == "":
        return None
    raw = text.strip()
    if raw.endswith(("Z", "z")):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as error:
        raise RunRequestError("as-of must be a timezone-aware timestamp") from error
    if parsed.tzinfo is None:
        raise RunRequestError(
            "as-of must be timezone-aware. Trading dates use Asia/Kolkata."
        )
    return parsed


def _execute(connection, request):
    from src.application import DailyDeskService
    from src.orchestration import TradeDeskOrchestrator

    jobs = DeskJobRepository(connection)
    controller = DeskRunController(
        jobs,
        DailyDeskService(TradeDeskOrchestrator()),
        WindowsProcessInspector(),
        SystemClock(),
        commit=connection.commit,
    )
    try:
        return controller.execute(request)
    except SlotBusy:
        connection.rollback()
        running = DeskJobRepository(connection).list_running()
        job_id = None if not running else running[0].job_id
        return DeskRunOutcome(
            status=STATUS_REFUSED,
            job_id=job_id,
            reason="a desk job is already running",
        )


if __name__ == "__main__":
    raise SystemExit(main())
