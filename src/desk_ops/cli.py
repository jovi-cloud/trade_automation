"""Offline NIFTY options desk commands.

    python -m src.desk_ops --once --synthetic-test
    python -m src.desk_ops --session --synthetic-test
    python -m src.desk_ops --replay --synthetic-test
    python -m src.desk_ops --replay --recorded-quotes
    python -m src.desk_ops --replay --dataset <path>
    python -m src.desk_ops --analytics --paper-journal <path>
    python -m src.desk_ops --continuous --synthetic-test --paper-journal <path>
    python -m src.desk_ops --continuous --kite-live --paper-journal <path>
    python -m src.desk_ops --continuous-status --paper-journal <path>
    python -m src.desk_ops --continuous-stop --paper-journal <path>
    python -B -m src.desk_ops --kite-options-smoke --confirm-live-market-data --duration-seconds 30

Trading commands run DeskRuntime on synthetic feeds and an in-memory or SQLite
paper ledger. --analytics and --continuous-status are read-only over an existing
SQLite journal. --continuous runs an operator-controlled PAPER session.
Neither opens PostgreSQL, loads Kite credentials, constructs a Kite options
feed, nor places a broker order. SYNTHETIC_TEST values are not owner-approved
limits and are not live recommendations. Autonomous execution stays disabled.

Exit codes: 0 completed, 2 rejected arguments, 3 startup refused, 1 unexpected.
"""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable
from zoneinfo import ZoneInfo

from src.desk_ops.analytics import (
    AnalyticsError,
    analyze_sqlite_journal,
    format_performance_report,
)
from src.desk_ops.config import DeskConfig, synthetic_test_config
from src.desk_ops.continuous import (
    ContinuousSession,
    clear_control_signals,
    clear_pause_signal,
    format_continuous,
    pause_signal_path,
    stop_signal_path,
    write_pause_signal,
    write_stop_signal,
)
from src.desk_ops.feeds import (
    OptionsChainSnapshot,
    SyntheticOptionsFeed,
    SyntheticUnderlyingFeed,
)
from src.desk_ops.health import CollectorStatusSource
from src.desk_ops.monitoring import build_dashboard
from src.desk_ops.dataset import ALIGNMENT_POLICY, PairedDataset
from src.desk_ops.recorded_quotes import RecordedQuoteSource
from src.desk_ops.replay import (
    ReplayClock,
    StoredObservationSource,
    entry_stop,
    entry_target,
    format_replay,
    open_runtime,
    prepare_runtime,
    run_timed_session,
)
from src.desk_ops.runtime import DeskRuntime, StartupRefused
from src.market_data.data_policy import KITE_DATA_IN_SIMULATION_ENABLED, KITE_PAPER_PROHIBITED
from src.market_data.models import VOLUME_AVAILABLE, MarketBar
from src.operational_risk import option_sizing as sizing
from src.options_engine.engine import ChainRow
from src.options_paper.repository import InMemoryOptionsPaperRepository
from src.options_paper.sqlite_repository import (
    PaperJournalError,
    PaperRecovery,
    SqliteOptionsPaperRepository,
)
from src.options_paper.service import ManualStop, OptionsPaperService, TargetInput

IST = ZoneInfo("Asia/Kolkata")
SYNTHETIC_NOW = datetime(2030, 1, 4, 10, 0, tzinfo=IST)
EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_REJECTED = 2
EXIT_REFUSED = 3

_NOTICE = (
    "SYNTHETIC_TEST result. Not a live recommendation. "
    "No broker order is placed."
)


class CommandError(Exception):
    """The command line cannot be run."""


class MemoryStore:
    """In-memory snapshot store. It never writes a database or a file."""

    def __init__(self) -> None:
        self.state: dict[str, Any] | None = None

    def save(self, state: dict[str, Any]) -> None:
        self.state = state

    def load(self) -> dict[str, Any] | None:
        return self.state


class _SyntheticReconciliation:
    """Status object for the existing reconciliation view. It does not call Kite."""

    def status(self) -> SimpleNamespace:
        return SimpleNamespace(
            reconcile_healthy=True,
            session_expired=False,
            capacity_exhausted=False,
            pending_windows=0,
            retry_pending_windows=0,
            in_flight_windows=0,
            failed_windows=0,
            reconcile_errors=0,
            historical_api_calls_failed=0,
            caught_up=True,
            startup_scan_pending=False,
            unresolved_gap_windows=0,
            unresolved_missing_bars=0,
            exhausted_gap_windows=0,
            calendar_coverage_unknown=False,
        )


def main(
    argv: list[str] | None = None,
    *,
    config: DeskConfig | None = None,
    database_ping: Callable[[], bool] | None = None,
    store: MemoryStore | None = None,
    now: datetime | None = None,
    stop: ManualStop | None = None,
    target: TargetInput | None = None,
    options: Any = None,
    live_paper_deps: Any | None = None,
    live_paper_harness: Any | None = None,
    live_paper_bundle: Any | None = None,
    live_paper_factories: Any | None = None,
    live_paper_compose_context: Any | None = None,
) -> int:
    """Run one synthetic desk pass and return a process exit code."""
    try:
        args_preview = list(sys.argv[1:] if argv is None else argv)
        if "--kite-options-smoke" in args_preview:
            return _run_kite_options_smoke(argv)
        command, dataset_path, journal_path, crash_after, confirm_live_paper = _parse(argv)
        if crash_after is not None and command not in ("replay", "continuous"):
            raise CommandError(
                "--paper-crash-after is only valid with --replay/--continuous "
                "--synthetic-test and --paper-journal"
            )
        if command == "analytics":
            return _run_analytics(journal_path)
        if command == "continuous-status":
            return _run_continuous_status(journal_path)
        if command == "continuous-stop":
            return _run_continuous_stop(journal_path)
        if command == "continuous-pause":
            return _run_continuous_pause(journal_path)
        if command == "continuous-resume":
            return _run_continuous_resume(journal_path)
        if command == "continuous-kite-live":
            return _run_continuous_kite_live(
                journal_path,
                confirm=confirm_live_paper,
                config=config,
                live_paper_deps=live_paper_deps,
                live_paper_harness=live_paper_harness,
                live_paper_bundle=live_paper_bundle,
                live_paper_factories=live_paper_factories,
                live_paper_compose_context=live_paper_compose_context,
                database_ping=database_ping,
                stop=stop,
                target=target,
                now=now,
            )
        chosen = synthetic_test_config() if config is None else config
        _reject_live_config(chosen)
    except CommandError as error:
        print(f"status=REJECTED reason={error}")
        return EXIT_REJECTED

    moment = SYNTHETIC_NOW if now is None else now
    if moment.tzinfo is None:
        print("status=REJECTED reason=as-of must be timezone-aware")
        return EXIT_REJECTED
    if command == "continuous":
        return _run_continuous(
            chosen,
            database_ping,
            store,
            stop,
            target,
            journal_path,
            crash_after,
        )
    if command == "replay":
        return _run_replay_command(
            chosen,
            database_ping,
            store,
            stop,
            target,
            journal_path,
            crash_after,
        )
    if command == "replay-recorded":
        return _run_recorded_replay(
            chosen,
            database_ping,
            store,
            stop,
            target,
            journal_path,
        )
    if command == "replay-dataset":
        return _run_dataset_replay(
            chosen,
            database_ping,
            store,
            stop,
            target,
            dataset_path,
            journal_path,
        )

    journal = _open_journal(journal_path)
    if journal is False:
        print("shutdown=complete")
        return EXIT_REFUSED
    repository = InMemoryOptionsPaperRepository() if journal is None else journal[0]
    ledger = OptionsPaperService(repository)
    if database_ping is not None:
        ping = database_ping
    elif journal is not None:
        ping = lambda: bool(repository.ping())
    else:
        ping = _memory_ping(repository)
    held = None if journal is not None else (store if store is not None else MemoryStore())
    runtime = DeskRuntime(
        config=chosen,
        underlying=SyntheticUnderlyingFeed(_bars(moment)),
        options=options if options is not None else _options_feed(moment),
        ledger=ledger,
        database_ping=ping,
        store=held,
        collector=None,
        reconciliation=_SyntheticReconciliation(),
    )
    code = EXIT_OK
    with tempfile.TemporaryDirectory(prefix="desk_ops_synthetic_") as folder:
        runtime.collector = _prime_collector(Path(folder), moment)
        try:
            print(_NOTICE)
            print(f"command={command}")
            print("operating_mode=SYNTHETIC_TEST")
            print("autonomous_execution=disabled")
            print(f"as_of={moment.isoformat()}")
            print("database_target=sqlite-paper-journal" if journal is not None else "database_target=in-memory")
            if journal is not None:
                _print_journal(journal[1])
            print("kite=not-loaded")
            print("orders_placed=0")
            try:
                state = runtime.start(moment)
            except StartupRefused as error:
                _print_checks(runtime)
                print(f"runtime_state={runtime.state}")
                print("trace_status=NOT_RUN")
                print("admission_count=0")
                print(f"status=REFUSED reason={error}")
                code = EXIT_REFUSED
            else:
                print(f"runtime_state={state}")
                _print_checks(runtime)
                supplied_stop = _stop(moment) if stop is None else stop
                supplied_target = _target() if target is None else target
                try:
                    trace = runtime.evaluate(
                        now=moment,
                        stop=supplied_stop,
                        target=supplied_target,
                    )
                except Exception as error:  # noqa: BLE001 - class name only, then shut down
                    print(f"trace_status=EVALUATION_FAILED reason={type(error).__name__}")
                    print(f"admission_count={ledger.trade_count}")
                    code = EXIT_UNEXPECTED
                else:
                    _print_trace(trace, supplied_stop, supplied_target, ledger.trade_count)
                if command == "session" and code == EXIT_OK:
                    try:
                        _run_session_marks(runtime, moment)
                    except Exception as error:  # noqa: BLE001 - class name only, then shut down
                        print(f"session_status=FAILED reason={type(error).__name__}")
                        code = EXIT_UNEXPECTED
                _print_dashboard(runtime, moment)
        finally:
            runtime.shutdown()
            _close_journal(journal)
            print("shutdown=complete")
    return code


_USAGE = (
    "usage: python -m src.desk_ops --once, --session, or --replay "
    "with --synthetic-test, --replay --recorded-quotes, or --replay --dataset <path>. "
    "Optional --paper-journal <path> stores the paper ledger in a local SQLite file. "
    "Optional --paper-crash-after N stops a synthetic journal replay after N observations "
    "without closing the paper session. "
    "Continuous PAPER (synthetic): --continuous --synthetic-test --paper-journal <path>. "
    "Continuous live-data PAPER (wired; operator confirm required): "
    "--continuous --kite-live --confirm-live-market-data-paper --paper-journal <path>. "
    "Without confirm, --continuous --kite-live refuses. "
    "Read-only: --analytics|--continuous-status --paper-journal <path>. "
    "Stop signal: --continuous-stop --paper-journal <path>. "
    "Pause/resume signals: --continuous-pause|--continuous-resume --paper-journal <path>. "
    "Market-data smoke: --kite-options-smoke --confirm-live-market-data "
    "[--duration-seconds N]. "
    "Broker LIVE execution is not available."
)


def _parse(argv: list[str] | None) -> tuple[str, Path | None, Path | None, int | None, bool]:
    args = list(sys.argv[1:] if argv is None else argv)
    journal_path = _take_value(args, "--paper-journal")
    crash_after = _take_int_value(args, "--paper-crash-after")
    confirm_live_paper = False
    if "--confirm-live-market-data-paper" in args:
        if args.count("--confirm-live-market-data-paper") != 1:
            raise CommandError(_USAGE)
        args.remove("--confirm-live-market-data-paper")
        confirm_live_paper = True
    if crash_after is not None and journal_path is None:
        raise CommandError(
            "--paper-crash-after requires --paper-journal and a synthetic journal command"
        )
    if "--analytics" in args:
        if confirm_live_paper:
            raise CommandError("--confirm-live-market-data-paper is only valid with --continuous --kite-live")
        if args.count("--analytics") != 1 or set(args) != {"--analytics"}:
            raise CommandError(_USAGE)
        if journal_path is None:
            raise CommandError("--analytics requires --paper-journal <path>")
        if crash_after is not None:
            raise CommandError("--paper-crash-after is not valid with --analytics")
        return "analytics", None, journal_path, None, False
    if "--continuous-status" in args:
        if confirm_live_paper:
            raise CommandError("--confirm-live-market-data-paper is only valid with --continuous --kite-live")
        if args.count("--continuous-status") != 1 or set(args) != {"--continuous-status"}:
            raise CommandError(_USAGE)
        if journal_path is None:
            raise CommandError("--continuous-status requires --paper-journal <path>")
        if crash_after is not None:
            raise CommandError("--paper-crash-after is not valid with --continuous-status")
        return "continuous-status", None, journal_path, None, False
    if "--continuous-stop" in args:
        if confirm_live_paper:
            raise CommandError("--confirm-live-market-data-paper is only valid with --continuous --kite-live")
        if args.count("--continuous-stop") != 1 or set(args) != {"--continuous-stop"}:
            raise CommandError(_USAGE)
        if journal_path is None:
            raise CommandError("--continuous-stop requires --paper-journal <path>")
        if crash_after is not None:
            raise CommandError("--paper-crash-after is not valid with --continuous-stop")
        return "continuous-stop", None, journal_path, None, False
    if "--continuous-pause" in args:
        if confirm_live_paper:
            raise CommandError("--confirm-live-market-data-paper is only valid with --continuous --kite-live")
        if args.count("--continuous-pause") != 1 or set(args) != {"--continuous-pause"}:
            raise CommandError(_USAGE)
        if journal_path is None:
            raise CommandError("--continuous-pause requires --paper-journal <path>")
        if crash_after is not None:
            raise CommandError("--paper-crash-after is not valid with --continuous-pause")
        return "continuous-pause", None, journal_path, None, False
    if "--continuous-resume" in args:
        if confirm_live_paper:
            raise CommandError("--confirm-live-market-data-paper is only valid with --continuous --kite-live")
        if args.count("--continuous-resume") != 1 or set(args) != {"--continuous-resume"}:
            raise CommandError(_USAGE)
        if journal_path is None:
            raise CommandError("--continuous-resume requires --paper-journal <path>")
        if crash_after is not None:
            raise CommandError("--paper-crash-after is not valid with --continuous-resume")
        return "continuous-resume", None, journal_path, None, False
    if "--continuous" in args:
        if args.count("--continuous") != 1:
            raise CommandError(_USAGE)
        flags = set(args)
        if flags == {"--continuous", "--kite-live"}:
            if journal_path is None:
                raise CommandError("--continuous --kite-live requires --paper-journal <path>")
            if crash_after is not None:
                raise CommandError("--paper-crash-after is not valid with --kite-live")
            return "continuous-kite-live", None, journal_path, None, confirm_live_paper
        if confirm_live_paper:
            raise CommandError("--confirm-live-market-data-paper requires --continuous --kite-live")
        if flags != {"--continuous", "--synthetic-test"}:
            raise CommandError(_USAGE)
        if journal_path is None:
            raise CommandError("--continuous requires --paper-journal <path>")
        return "continuous", None, journal_path, crash_after, False
    if confirm_live_paper:
        raise CommandError("--confirm-live-market-data-paper requires --continuous --kite-live")
    if "--dataset" in args:
        command, dataset_path = _parse_dataset(args)
        return command, dataset_path, journal_path, crash_after, False
    flags = set(args)
    modes = {"--once": "once", "--session": "session", "--replay": "replay"}
    chosen = flags & set(modes)
    if len(args) != len(flags) or len(chosen) != 1:
        raise CommandError(_USAGE)
    if flags == {"--replay", "--recorded-quotes"}:
        return "replay-recorded", None, journal_path, crash_after, False
    if flags != chosen | {"--synthetic-test"}:
        raise CommandError(_USAGE)
    return modes[chosen.pop()], None, journal_path, crash_after, False


def _take_value(args: list[str], flag: str) -> Path | None:
    if flag not in args:
        return None
    if args.count(flag) != 1:
        raise CommandError(_USAGE)
    index = args.index(flag)
    if index + 1 >= len(args) or args[index + 1].startswith("--") or not args[index + 1].strip():
        raise CommandError(_USAGE)
    path = Path(args[index + 1])
    del args[index:index + 2]
    _reject_secret_dataset(path)
    return path


def _take_int_value(args: list[str], flag: str) -> int | None:
    if flag not in args:
        return None
    if args.count(flag) != 1:
        raise CommandError(_USAGE)
    index = args.index(flag)
    if index + 1 >= len(args) or args[index + 1].startswith("--") or not args[index + 1].strip():
        raise CommandError(_USAGE)
    raw = args[index + 1]
    del args[index:index + 2]
    try:
        value = int(raw)
    except ValueError as error:
        raise CommandError(_USAGE) from error
    if value < 1:
        raise CommandError("--paper-crash-after must be a positive observation count")
    return value


def _parse_dataset(args: list[str]) -> tuple[str, Path]:
    if args.count("--dataset") != 1:
        raise CommandError(_USAGE)
    index = args.index("--dataset")
    if index + 1 >= len(args) or args[index + 1].startswith("--") or not args[index + 1].strip():
        raise CommandError(_USAGE)
    path = Path(args[index + 1])
    remaining = args[:index] + args[index + 2:]
    if len(remaining) != len(set(remaining)) or set(remaining) != {"--replay"}:
        raise CommandError(_USAGE)
    _reject_secret_dataset(path)
    return "replay-dataset", path


def _reject_secret_dataset(path: Path) -> None:
    try:
        resolved = path.resolve()
    except OSError as error:
        raise CommandError("dataset path is not available") from error
    blocked = {".kite", ".env", "session.json", "credentials.json"}
    parts = {part.lower() for part in resolved.parts}
    if parts & blocked or resolved.name.lower() in blocked or ".env" in resolved.name.lower():
        raise CommandError("dataset path is not a market dataset")


def _reject_live_config(config: DeskConfig) -> None:
    if not isinstance(config, DeskConfig):
        raise CommandError("configuration must be a DeskConfig")
    if config.environment.strip().upper() == "LIVE":
        raise CommandError("LIVE mode is not available")
    if config.environment not in ("SYNTHETIC_TEST", "UNSPECIFIED"):
        raise CommandError("only a SYNTHETIC_TEST configuration is accepted")


def _run_analytics(journal_path: Path | None) -> int:
    """Read-only PAPER performance report. Does not open a trading session or write."""
    if journal_path is None:
        print("status=REJECTED reason=--analytics requires --paper-journal <path>")
        return EXIT_REJECTED
    print("SYNTHETIC_TEST / PAPER analytics. Not a live recommendation. No broker order is placed.")
    print("command=analytics")
    print(f"paper_journal={journal_path}")
    print("execution_mode=PAPER")
    print("autonomous_execution=disabled")
    print("orders_placed=0")
    try:
        report = analyze_sqlite_journal(journal_path)
    except PaperJournalError as error:
        print(f"status=REFUSED reason={error}")
        return EXIT_REFUSED
    except AnalyticsError as error:
        print(f"status=REFUSED reason={error}")
        return EXIT_REFUSED
    for line in format_performance_report(report):
        print(line)
    print("shutdown=complete")
    return EXIT_OK


def _run_kite_options_smoke(argv: list[str] | None) -> int:
    """Operator-controlled NIFTY options market-data smoke. No PAPER, no orders."""
    from src.desk_ops.kite_options_smoke import (
        DEFAULT_DURATION_SECONDS,
        MAX_DURATION_SECONDS,
        MIN_DURATION_SECONDS,
        SmokeConfigError,
        validate_duration,
    )

    args = list(sys.argv[1:] if argv is None else argv)
    if args.count("--kite-options-smoke") != 1:
        print(f"status=REJECTED reason={_USAGE}")
        return EXIT_REJECTED
    args.remove("--kite-options-smoke")
    confirm = "--confirm-live-market-data" in args
    if confirm:
        if args.count("--confirm-live-market-data") != 1:
            print("status=REJECTED reason=--confirm-live-market-data may appear once")
            return EXIT_REJECTED
        args.remove("--confirm-live-market-data")
    duration = DEFAULT_DURATION_SECONDS
    if "--duration-seconds" in args:
        if args.count("--duration-seconds") != 1:
            print("status=REJECTED reason=--duration-seconds may appear once")
            return EXIT_REJECTED
        index = args.index("--duration-seconds")
        if index + 1 >= len(args) or args[index + 1].startswith("--"):
            print("status=REJECTED reason=--duration-seconds requires an integer")
            return EXIT_REJECTED
        raw = args[index + 1]
        del args[index:index + 2]
        try:
            duration = validate_duration(int(raw))
        except (ValueError, SmokeConfigError) as error:
            print(f"status=REJECTED reason={error}")
            return EXIT_REJECTED
    else:
        try:
            duration = validate_duration(duration)
        except SmokeConfigError as error:
            print(f"status=REJECTED reason={error}")
            return EXIT_REJECTED
    if args:
        print(f"status=REJECTED reason=unrecognised smoke arguments: {' '.join(args)}")
        return EXIT_REJECTED

    print("NIFTY options market-data smoke. No PAPER trades. No broker orders.")
    print(f"duration_bounds={MIN_DURATION_SECONDS}-{MAX_DURATION_SECONDS}")
    if not confirm:
        print("status=REJECTED reason=--confirm-live-market-data is required")
        print("command=kite-options-smoke")
        print("market_data_only=true")
        print("paper_trades=disabled")
        print("paper_journal=not_used")
        print("orders_placed=0")
        print("autonomous_execution=disabled")
        print(f"duration_seconds={duration}")
        print("live_websocket_attempted=false")
        print("live_options_data_validated=false")
        print("evidence_mode=not_run")
        print("shutdown=complete")
        return EXIT_REJECTED

    from src.desk_ops.kite_options_smoke import run_live_smoke
    from src.integrations.kite.errors import KiteConfigError, KiteSessionExpiredError
    from src.integrations.kite.nfo_instruments import InstrumentSelectionError

    try:
        report = run_live_smoke(
            duration_seconds=duration,
            confirmed_live=True,
        )
    except KeyboardInterrupt:
        print("status=REFUSED reason=keyboard_interrupt")
        print("command=kite-options-smoke")
        print("market_data_only=true")
        print("orders_placed=0")
        print("paper_journal=not_used")
        print("live_websocket_attempted=true")
        print("live_options_data_validated=false")
        print("clean_shutdown=true")
        print("shutdown=complete")
        return EXIT_REFUSED
    except SmokeConfigError as error:
        print(f"status=REJECTED reason={error}")
        return EXIT_REJECTED
    except (KiteConfigError, KiteSessionExpiredError, InstrumentSelectionError) as error:
        print(f"status=REFUSED reason={type(error).__name__}")
        print("command=kite-options-smoke")
        print("market_data_only=true")
        print("orders_placed=0")
        print("paper_journal=not_used")
        print("live_websocket_attempted=false")
        print("live_options_data_validated=false")
        print("shutdown=complete")
        return EXIT_REFUSED
    except Exception as error:  # noqa: BLE001 - type name only; never secrets
        print(f"status=UNEXPECTED reason={type(error).__name__}")
        print("orders_placed=0")
        print("paper_journal=not_used")
        print("live_options_data_validated=false")
        print("shutdown=complete")
        return EXIT_UNEXPECTED

    for line in report.format_lines():
        print(line)
    if report.clean_shutdown:
        print("shutdown=complete")
    else:
        print("shutdown=incomplete")
    if report.live_websocket_observed and report.genuine_option_packets_observed:
        return EXIT_OK
    return EXIT_REFUSED


def _run_continuous_kite_live(
    journal_path: Path | None,
    *,
    confirm: bool = False,
    config: DeskConfig | None = None,
    live_paper_deps: Any | None = None,
    live_paper_harness: Any | None = None,
    live_paper_bundle: Any | None = None,
    live_paper_factories: Any | None = None,
    live_paper_compose_context: Any | None = None,
    database_ping: Callable[[], bool] | None = None,
    stop: ManualStop | None = None,
    target: TargetInput | None = None,
    now: datetime | None = None,
) -> int:
    """Continuous LIVE-MARKET-DATA / PAPER-EXECUTION path (M16 / M16.1 / M16.2).

    Without ``--confirm-live-market-data-paper``: refuse (explicit approval required).
    With confirm: compose via ``live_paper_factories`` (M16.2) or use injected
    harness/bundle/deps (M16.1). Plain argv without factories refuses without
    loading secrets. Never places broker orders.

    Refused unconditionally: Kite live data must not be used for paper or simulated trading.
    """
    if not KITE_DATA_IN_SIMULATION_ENABLED:
        print("command=continuous-kite-live")
        print(f"status=REJECTED reason={KITE_PAPER_PROHIBITED}")
        print("kite=not-loaded")
        print("orders_placed=0")
        return EXIT_REJECTED
    if journal_path is None:
        print("status=REJECTED reason=--continuous --kite-live requires --paper-journal <path>")
        return EXIT_REJECTED
    print("PAPER continuous + Kite live market-data path. No broker order is placed.")
    print("command=continuous-kite-live")
    print(f"paper_journal={journal_path}")
    print("execution_mode=PAPER")
    print("autonomous_execution=disabled")
    print("orders_placed=0")
    print("data_origin=KITE_LIVE")
    print("live_market_data_requested=true")
    print(f"confirm_live_market_data_paper={str(confirm).lower()}")
    print("broker_order_apis=not_invoked")
    print("broker_live_execution=disabled")
    print("operator_harness=m16_1")
    print("operator_composition=m16_2")

    session_present = False
    try:
        from src.integrations.kite.config import DEFAULT_TOKEN_STORE_PATH
        from src.integrations.kite.storage import LocalTokenStore

        store = LocalTokenStore(DEFAULT_TOKEN_STORE_PATH)
        # Path existence only. Do not read session contents into this command.
        session_present = store.path.is_file()
    except Exception as error:  # noqa: BLE001 - class name only, never secret text
        print(f"kite_session_check=failed:{type(error).__name__}")
        session_present = False
    print(f"kite_session_present={str(session_present).lower()}")

    if not confirm:
        print("live_websocket_tested=false")
        print("live_quotes_reached_paper=false")
        print(
            "status=REFUSED reason="
            "confirm_live_market_data_paper_required: "
            "pass --confirm-live-market-data-paper after owner approval"
        )
        print("admission_count=0")
        print("shutdown=complete")
        return EXIT_REFUSED

    from dataclasses import replace

    from src.desk_ops.live_paper_harness import (
        LivePaperComponentBundle,
        LivePaperHarnessError,
        LivePaperOperatorHarness,
        build_harness,
        summarize_harness_startup,
    )
    from src.desk_ops.live_paper_provider import (
        LivePaperComposeContext,
        LivePaperComposeError,
        compose_live_paper_bundle,
    )
    from src.desk_ops.live_paper_runtime import (
        LivePaperAssemblyError,
        LivePaperDeps,
        assemble_live_continuous_paper,
        redacted_runtime_config,
        run_live_continuous_steps,
        validate_paper_live_config,
    )

    # M16.2: compose bundle from provider factories (no manual LivePaperDeps).
    if (
        live_paper_harness is None
        and live_paper_bundle is None
        and live_paper_deps is None
        and live_paper_factories is not None
    ):
        print("composition=running")
        clock = now
        if live_paper_compose_context is not None:
            ctx = live_paper_compose_context
        else:
            if clock is None or clock.tzinfo is None:
                print("live_quotes_reached_paper=false")
                print("status=REFUSED reason=timezone_aware_clock_required_for_composition")
                print("admission_count=0")
                print("shutdown=complete")
                return EXIT_REFUSED
            ctx = LivePaperComposeContext(
                clock_start=clock,
                config=config,
                stop=stop,
                target=target,
            )
        try:
            composed = compose_live_paper_bundle(ctx, live_paper_factories)
        except LivePaperComposeError as error:
            print("live_quotes_reached_paper=false")
            print(f"status=REFUSED reason={error}")
            print("admission_count=0")
            print("shutdown=complete")
            return EXIT_REFUSED
        print("composition=ok")
        print("bundle_constructed=true")
        live_paper_bundle = composed.bundle
        if config is None:
            config = composed.config

    if (
        live_paper_harness is None
        and live_paper_bundle is None
        and live_paper_deps is None
    ):
        print("live_runtime_wired=true")
        print("operator_harness_available=true")
        print("operator_composition_available=true")
        print("live_websocket_auto_started=false")
        print("live_websocket_tested=false")
        print("live_quotes_reached_paper=false")
        print(
            "status=REFUSED reason="
            "live_paper_provider_required: "
            "confirm accepted; use src.desk_ops.live_paper_operator or pass "
            "live_paper_factories / LivePaperComponentBundle "
            "(plain CLI does not load secrets or open KiteConnect)"
        )
        print("admission_count=0")
        print("shutdown=complete")
        return EXIT_REFUSED

    if config is None:
        print("live_quotes_reached_paper=false")
        print("status=REFUSED reason=owner_desk_config_required")
        print("admission_count=0")
        print("shutdown=complete")
        return EXIT_REFUSED
    try:
        validate_paper_live_config(config)
    except LivePaperAssemblyError as error:
        print("live_quotes_reached_paper=false")
        print(f"status=REFUSED reason={error}")
        print("admission_count=0")
        print("shutdown=complete")
        return EXIT_REFUSED

    harness = live_paper_harness
    if harness is None and live_paper_bundle is not None:
        try:
            bundle = live_paper_bundle
            if isinstance(bundle, LivePaperComponentBundle) and (
                stop is not None or target is not None
            ):
                bundle = replace(
                    bundle,
                    stop=stop if stop is not None else bundle.stop,
                    target=target if target is not None else bundle.target,
                )
            harness = build_harness(config=config, bundle=bundle)
        except (LivePaperAssemblyError, LivePaperHarnessError, TypeError, ValueError) as error:
            print("live_quotes_reached_paper=false")
            print(f"status=REFUSED reason={error}")
            print("admission_count=0")
            print("shutdown=complete")
            return EXIT_REFUSED

    for line in summarize_harness_startup(confirm=confirm, mode="PAPER_LIVE_DATA"):
        print(line)

    journal = _open_journal(journal_path)
    if journal is False:
        print("live_quotes_reached_paper=false")
        print("shutdown=complete")
        return EXIT_REFUSED
    repo, recovery = journal
    _print_journal(recovery)
    for key, value in redacted_runtime_config(config).items():
        print(f"config_{key}={value}")

    code = EXIT_OK
    assembly = None
    harness_used = isinstance(harness, LivePaperOperatorHarness)
    deps = live_paper_deps
    try:
        if harness_used:
            print("preflight=running")
            clock = harness.bundle.clock_start
            preflight = harness.preflight(clock)
            for line in preflight.to_status_lines():
                print(line)
            if not preflight.ok:
                print(f"status=REFUSED reason={preflight.reason or 'preflight_failed'}")
                print("admission_count=0")
                print("shutdown=complete")
                code = EXIT_REFUSED
                return code
            print("ownership=establishing")
            assembly, preflight = harness.start(
                journal=repo,
                recovery=recovery,
                now=clock,
                database_ping=database_ping,
                stop_flag=lambda: stop_signal_path(journal_path).exists(),
                pause_flag=lambda: pause_signal_path(journal_path).exists(),
            )
            print("ownership=established")
            deps = harness.build_deps()
        else:
            if stop is not None or target is not None:
                if isinstance(deps, LivePaperDeps):
                    deps = replace(
                        deps,
                        stop=stop if stop is not None else deps.stop,
                        target=target if target is not None else deps.target,
                    )
            assembly = assemble_live_continuous_paper(
                config=config,
                deps=deps,
                journal=repo,
                recovery=recovery,
                database_ping=database_ping,
                stop_flag=lambda: stop_signal_path(journal_path).exists(),
                pause_flag=lambda: pause_signal_path(journal_path).exists(),
            )
            # Never auto-connect real Kite from this CLI entry (start_connect=False).
            assembly.controller.start(deps.clock_start)

        for line in assembly.controller.status_lines():
            print(line)
        print(f"engine_ready={str(assembly.controller.state == 'RUNNING').lower()}")
        step_report = run_live_continuous_steps(
            assembly,
            session_end=getattr(deps, "session_end", None) if deps is not None else None,
            start_connect=False,
        )
        for line in format_continuous(step_report):
            print(line)
        print(
            f"live_quotes_reached_paper="
            f"{str(assembly.controller.live_quotes_reached_paper).lower()}"
        )
        print(f"admission_count={assembly.runtime.ledger.trade_count}")
        print("orders_placed=0")
        if step_report.state == "FAILED":
            code = EXIT_UNEXPECTED
        if harness_used:
            harness.shutdown(crashed=False)
        else:
            assembly.feed_session.shutdown()
        clear_control_signals(journal_path)
        print("shutdown=complete")
        return code
    except (LivePaperAssemblyError, LivePaperHarnessError, StartupRefused) as error:
        print("live_quotes_reached_paper=false")
        print(f"status=REFUSED reason={error}")
        print("admission_count=0")
        code = EXIT_REFUSED
    except Exception as error:  # noqa: BLE001 - class name only
        print("live_quotes_reached_paper=false")
        print(f"status=FAILED reason={type(error).__name__}")
        print("admission_count=0")
        code = EXIT_UNEXPECTED
    finally:
        if harness_used:
            try:
                harness.shutdown(crashed=code != EXIT_OK)
            except Exception:  # noqa: BLE001
                pass
            if assembly is None:
                _finish_journal(journal, crashed=False)
        elif assembly is not None:
            try:
                assembly.feed_session.shutdown()
            except Exception:  # noqa: BLE001
                pass
            if assembly.controller.state not in ("STOPPED", "FAILED"):
                try:
                    assembly.controller.shutdown(crashed=False)
                except Exception:  # noqa: BLE001
                    pass
        else:
            _finish_journal(journal, crashed=False)
        clear_control_signals(journal_path)
    print("shutdown=complete")
    return code


def _run_continuous_status(journal_path: Path | None) -> int:
    """Read-only continuous session status. Does not create a journal session."""
    if journal_path is None:
        print("status=REJECTED reason=--continuous-status requires --paper-journal <path>")
        return EXIT_REJECTED
    print("PAPER continuous status. Not a live recommendation. No broker order is placed.")
    print("command=continuous-status")
    print(f"paper_journal={journal_path}")
    print("execution_mode=PAPER")
    print("autonomous_execution=disabled")
    print("orders_placed=0")
    if not journal_path.exists():
        print("status=REFUSED reason=paper journal file is missing")
        return EXIT_REFUSED
    repo = None
    try:
        repo = SqliteOptionsPaperRepository(journal_path)
        recovery = repo.inspect_session()
    except PaperJournalError as error:
        if repo is not None:
            repo.close()
        print(f"status=REFUSED reason={error}")
        return EXIT_REFUSED
    print(f"journal_session={recovery.session_id or 'none'}")
    print(f"journal_session_open={str(bool(recovery.session_id)).lower()}")
    print(f"journal_resumed={str(recovery.resumed).lower()}")
    print(f"journal_trades={recovery.trade_count}")
    print(f"journal_open_positions={recovery.open_positions}")
    print(f"journal_last_observation={recovery.last_observation_at or 'none'}")
    if recovery.open_trade_id is not None:
        print(f"journal_open_trade={recovery.open_trade_id}")
        print("journal_open_exit=none")
        print("journal_open_net_pnl=none")
    print(f"stop_signal={str(stop_signal_path(journal_path).exists()).lower()}")
    print(f"pause_signal={str(pause_signal_path(journal_path).exists()).lower()}")
    repo.close()
    print("shutdown=complete")
    return EXIT_OK


def _run_continuous_stop(journal_path: Path | None) -> int:
    """Request graceful stop of a running continuous PAPER session."""
    if journal_path is None:
        print("status=REJECTED reason=--continuous-stop requires --paper-journal <path>")
        return EXIT_REJECTED
    print("PAPER continuous stop signal. Not a live recommendation. No broker order is placed.")
    print("command=continuous-stop")
    print(f"paper_journal={journal_path}")
    print("execution_mode=PAPER")
    print("autonomous_execution=disabled")
    print("orders_placed=0")
    path = write_stop_signal(journal_path)
    print(f"stop_signal={path}")
    print("stop_requested=true")
    print("shutdown=complete")
    return EXIT_OK


def _run_continuous_pause(journal_path: Path | None) -> int:
    """Request pause (block new PAPER admits; keep marking open positions)."""
    if journal_path is None:
        print("status=REJECTED reason=--continuous-pause requires --paper-journal <path>")
        return EXIT_REJECTED
    print("PAPER continuous pause signal. Not a live recommendation. No broker order is placed.")
    print("command=continuous-pause")
    print(f"paper_journal={journal_path}")
    print("execution_mode=PAPER")
    print("orders_placed=0")
    path = write_pause_signal(journal_path)
    print(f"pause_signal={path}")
    print("pause_requested=true")
    print("shutdown=complete")
    return EXIT_OK


def _run_continuous_resume(journal_path: Path | None) -> int:
    """Clear pause signal so the running session may resume admissions when healthy."""
    if journal_path is None:
        print("status=REJECTED reason=--continuous-resume requires --paper-journal <path>")
        return EXIT_REJECTED
    print("PAPER continuous resume signal. Not a live recommendation. No broker order is placed.")
    print("command=continuous-resume")
    print(f"paper_journal={journal_path}")
    print("execution_mode=PAPER")
    print("orders_placed=0")
    clear_pause_signal(journal_path)
    print(f"pause_signal_cleared={pause_signal_path(journal_path)}")
    print("resume_requested=true")
    print("shutdown=complete")
    return EXIT_OK


def _run_continuous(config, database_ping, store, stop, target, journal_path, crash_after) -> int:
    """Operator-controlled continuous PAPER session over the SQLite journal."""
    if journal_path is None:
        print("status=REJECTED reason=--continuous requires --paper-journal <path>")
        return EXIT_REJECTED
    source = StoredObservationSource()
    try:
        observations = source.load()
    except ValueError as error:
        print(f"status=REJECTED reason={error}")
        return EXIT_REJECTED
    journal = _open_journal(journal_path)
    if journal is False:
        print("shutdown=complete")
        return EXIT_REFUSED
    recovery = journal[1]
    resume_after = _resume_after(recovery)
    clock_start = observations[0].at if resume_after is None else resume_after
    clear_control_signals(journal_path)
    print(_NOTICE)
    print("command=continuous")
    print("operating_mode=SYNTHETIC_TEST")
    print("observation_source=stored-fixture")
    print(f"fixture={source.path.name}")
    print("data_label=SYNTHETIC_TEST")
    print("live_market_data=false")
    print("replay_timing=accelerated")
    print("replay_step_seconds=20")
    print(f"session_start={observations[0].at.isoformat()}")
    print(f"session_end={observations[-1].at.isoformat()}")
    print("autonomous_execution=disabled")
    print(f"as_of={clock_start.isoformat()}")
    if resume_after is not None:
        print(f"replay_resume_after={resume_after.isoformat()}")
    print("database_target=sqlite-paper-journal")
    _print_journal(recovery)
    print("kite=not-loaded")
    print("orders_placed=0")
    code = EXIT_OK
    try:
        with prepare_runtime(
            observations,
            config=config,
            database_ping=database_ping,
            store=None,
            repository=journal[0],
        ) as runtime:
            controller = ContinuousSession(
                runtime=runtime,
                source=source,
                clock=ReplayClock(clock_start, timedelta(seconds=20)),
                stop=entry_stop(observations) if stop is None else stop,
                target=entry_target() if target is None else target,
                journal=journal[0],
                recovery=recovery,
                expected_origin="SYNTHETIC_TEST",
                stop_flag=lambda: stop_signal_path(journal_path).exists(),
                pause_flag=lambda: pause_signal_path(journal_path).exists(),
            )
            try:
                controller.start(clock_start)
            except StartupRefused as error:
                print(f"status=REFUSED reason={error}")
                print("admission_count=0")
                code = EXIT_REFUSED
                controller.shutdown(crashed=False)
                clear_control_signals(journal_path)
                print("shutdown=complete")
                return code
            for line in controller.status_lines():
                print(line)
            report = controller.run(
                session_end=observations[-1].at,
                crash_after=crash_after,
            )
            for line in format_continuous(report):
                print(line)
            if crash_after is not None and len(report.steps) >= crash_after:
                open_trade = report.open_trade_id
                print("status=CRASHED")
                print(f"paper_crash_after={crash_after}")
                print(f"crash_position={'OPEN' if open_trade is not None else 'FLAT'}")
                if open_trade is not None:
                    print(f"crash_trade={open_trade}")
                    print("crash_exit=none")
                    print("crash_net_pnl=none")
                print("orders_placed=0")
                print("execution_mode=PAPER")
                print("autonomous_execution=disabled")
                print("shutdown=incomplete")
                clear_control_signals(journal_path)
                return EXIT_UNEXPECTED
            if report.state == "FAILED":
                code = EXIT_UNEXPECTED
            print("shutdown=complete")
            clear_control_signals(journal_path)
            return code
    except StartupRefused as error:
        print(f"status=REFUSED reason={error}")
        print("admission_count=0")
        code = EXIT_REFUSED
    _finish_journal(journal, crashed=False)
    clear_control_signals(journal_path)
    print("shutdown=complete")
    return code


def _open_journal(path: Path | None):
    if path is None:
        return None
    repo = None
    try:
        repo = SqliteOptionsPaperRepository(path)
        recovery = repo.open_session()
    except PaperJournalError as error:
        if repo is not None:
            repo.close()
        print(f"status=REFUSED reason={error}")
        print("admission_count=0")
        print("orders_placed=0")
        print("execution_mode=PAPER")
        print("autonomous_execution=disabled")
        return False
    return repo, recovery


def _close_journal(journal) -> None:
    if not journal:
        return
    repo = journal[0]
    try:
        repo.close_session()
    finally:
        repo.close()


def _print_journal(recovery: PaperRecovery) -> None:
    print("journal=sqlite")
    print(f"journal_session={recovery.session_id}")
    print(f"journal_resumed={str(recovery.resumed).lower()}")
    print(f"journal_trades={recovery.trade_count}")
    print(f"journal_open_positions={recovery.open_positions}")
    if recovery.last_observation_at is None:
        print("journal_last_observation=none")
    else:
        print(f"journal_last_observation={recovery.last_observation_at}")
    if recovery.open_trade_id is not None:
        print(f"journal_open_trade={recovery.open_trade_id}")
        print("journal_open_exit=none")
        print("journal_open_net_pnl=none")


def _resume_after(recovery: PaperRecovery | None) -> datetime | None:
    if recovery is None or recovery.last_observation_at is None:
        return None
    return datetime.fromisoformat(recovery.last_observation_at)


def _note_observation(journal) -> Callable[[Any], None] | None:
    if journal is None:
        return None

    def note(observation) -> None:
        journal[0].record_observation(observation.at)

    return note


def _finish_journal(journal, *, crashed: bool) -> None:
    if not journal:
        return
    if crashed:
        journal[0].close()
        return
    _close_journal(journal)


def _memory_ping(repository: InMemoryOptionsPaperRepository) -> Callable[[], bool]:
    def ping() -> bool:
        repository.list_events()
        return True

    return ping


def _bars(now: datetime) -> list[MarketBar]:
    closes = (22000, 22010, 22020, 22030, 22045, 22060, 22080, 22100, 22120, 22140, 22160, 22180)
    step = 5
    count = len(closes)
    bars: list[MarketBar] = []
    previous = Decimal(closes[0])
    for index, close_value in enumerate(closes):
        close = Decimal(close_value)
        opened = now - timedelta(minutes=step * (count - index))
        bars.append(
            MarketBar(
                symbol="NIFTY 50",
                exchange="NSE",
                timeframe="5m",
                timestamp=opened,
                open=previous,
                high=max(previous, close) + Decimal("0.5"),
                low=min(previous, close) - Decimal("0.5"),
                close=close,
                volume=1000,
                source="synthetic",
                is_complete=True,
                volume_status=VOLUME_AVAILABLE,
            )
        )
        previous = close
    return bars


def _contract(now: datetime) -> sizing.ContractMetadata:
    expiry = date(2030, 1, 9)
    return sizing.ContractMetadata(
        symbol=f"SYNTH_CE_{expiry.isoformat()}_22100",
        underlying="NIFTY",
        option_type="CE",
        expiry=expiry,
        strike=Decimal("22100"),
        lot_size=10,
        multiplier=Decimal("1"),
        tick_size=Decimal("0.05"),
        as_of=now - timedelta(days=1),
    )


def _options_feed(now: datetime) -> SyntheticOptionsFeed:
    contract = _contract(now)
    row = ChainRow(
        contract,
        sizing.OptionQuote(
            symbol=contract.symbol,
            bid=Decimal("50.00"),
            ask=Decimal("50.10"),
            quote_time=now - timedelta(seconds=2),
            volume=5000,
            open_interest=None,
        ),
    )
    snapshot = OptionsChainSnapshot(as_of=now, spot=Decimal("22180"), rows=(row,))
    return SyntheticOptionsFeed((snapshot,))


def _stop(now: datetime) -> ManualStop:
    return ManualStop(Decimal("45"), "SYNTHETIC_TEST", now, _contract(now).symbol)


def _target() -> TargetInput:
    return TargetInput(Decimal("60"), "SYNTHETIC_TEST")


def _prime_collector(folder: Path, now: datetime) -> CollectorStatusSource:
    path = folder / "collector_status.jsonl"
    source = CollectorStatusSource(status_log_path=path, process_alive=lambda: True)
    source.observe(now, max_age_seconds=120)
    record = {
        "persistence_enabled": True,
        "persistence_healthy": True,
        "unpersisted_candles": 0,
        "capacity_exhausted": False,
        "overflow_events": 0,
        "backpressure_active": False,
        "dropped_ticks": 0,
        "backpressure_dropped_ticks": 0,
        "connected": True,
        "shutdown_clean": True,
    }
    path.write_text(json.dumps({"event": "status", "status": record}) + "\n", encoding="utf-8")
    return source


def _run_replay_command(config, database_ping, store, stop, target, journal_path, crash_after) -> int:
    source = StoredObservationSource()
    try:
        observations = source.load()
    except ValueError as error:
        print(f"status=REJECTED reason={error}")
        return EXIT_REJECTED
    journal = _open_journal(journal_path)
    if journal is False:
        print("shutdown=complete")
        return EXIT_REFUSED
    recovery = None if journal is None else journal[1]
    resume_after = _resume_after(recovery)
    clock_start = observations[0].at if resume_after is None else resume_after
    print(_NOTICE)
    print("command=replay")
    print("operating_mode=SYNTHETIC_TEST")
    print("observation_source=stored-fixture")
    print(f"fixture={source.path.name}")
    print("replay_timing=accelerated")
    print("replay_step_seconds=20")
    print(f"session_start={observations[0].at.isoformat()}")
    print(f"session_end={observations[-1].at.isoformat()}")
    print("autonomous_execution=disabled")
    print(f"as_of={clock_start.isoformat()}")
    if resume_after is not None:
        print(f"replay_resume_after={resume_after.isoformat()}")
    print("database_target=sqlite-paper-journal" if journal is not None else "database_target=in-memory")
    if journal is not None:
        _print_journal(recovery)
    print("kite=not-loaded")
    print("orders_placed=0")
    code = EXIT_OK
    crashed = False
    try:
        with open_runtime(
            observations,
            config=config,
            database_ping=database_ping,
            store=None if journal is not None else store,
            repository=None if journal is None else journal[0],
        ) as runtime:
            print(f"runtime_state={runtime.state}")
            _print_checks(runtime)
            try:
                timed = run_timed_session(
                    runtime,
                    source,
                    clock=ReplayClock(clock_start, timedelta(seconds=20)),
                    session_end=observations[-1].at,
                    stop=entry_stop(observations) if stop is None else stop,
                    target=entry_target() if target is None else target,
                    resume_after=resume_after,
                    stop_after=crash_after,
                    on_observation=_note_observation(journal),
                )
                report = timed.report
            except Exception as error:  # noqa: BLE001 - class name only, then shut down
                print(f"replay_status=FAILED reason={type(error).__name__}")
                code = EXIT_UNEXPECTED
            else:
                print(f"replay_skipped={timed.skipped}")
                for line in format_replay(report):
                    print(line)
                if crash_after is not None and len(report.steps) >= crash_after:
                    crashed = True
                    open_trade = runtime.ledger.open
                    print("status=CRASHED")
                    print(f"paper_crash_after={crash_after}")
                    print(f"crash_position={'OPEN' if open_trade is not None else 'FLAT'}")
                    if open_trade is not None:
                        print(f"crash_trade={open_trade.trade_id}")
                        print("crash_exit=none")
                        print("crash_net_pnl=none")
                    print("orders_placed=0")
                    print("execution_mode=PAPER")
                    print("autonomous_execution=disabled")
                    code = EXIT_UNEXPECTED
    except StartupRefused as error:
        print(f"status=REFUSED reason={error}")
        print("admission_count=0")
        code = EXIT_REFUSED
    _finish_journal(journal, crashed=crashed)
    print("shutdown=incomplete" if crashed else "shutdown=complete")
    return code


def _run_recorded_replay(config, database_ping, store, stop, target, journal_path) -> int:
    source = RecordedQuoteSource()
    try:
        observations = source.load()
    except ValueError as error:
        print(f"status=REJECTED reason={error}")
        return EXIT_REJECTED
    journal = _open_journal(journal_path)
    if journal is False:
        print("shutdown=complete")
        return EXIT_REFUSED
    recovery = None if journal is None else journal[1]
    resume_after = _resume_after(recovery)
    clock_start = observations[0].at if resume_after is None else resume_after
    market = "present" if source.recorded_market_data else "absent"
    print(_NOTICE)
    print("command=replay")
    print("operating_mode=SYNTHETIC_TEST")
    print("observation_source=recorded-quotes")
    print(f"data_origin={source.origin}")
    print(f"recorded_market_data={market}")
    print(f"fixture={source.path.name}")
    print("replay_timing=accelerated")
    print("replay_step_seconds=20")
    print(f"session_start={observations[0].at.isoformat()}")
    print(f"session_end={observations[-1].at.isoformat()}")
    print("autonomous_execution=disabled")
    print(f"as_of={clock_start.isoformat()}")
    if resume_after is not None:
        print(f"replay_resume_after={resume_after.isoformat()}")
    print("database_target=sqlite-paper-journal" if journal is not None else "database_target=in-memory")
    if journal is not None:
        _print_journal(recovery)
    print("kite=not-loaded")
    print("orders_placed=0")
    code = EXIT_OK
    try:
        with open_runtime(
            observations,
            config=config,
            database_ping=database_ping,
            store=None if journal is not None else store,
            repository=None if journal is None else journal[0],
        ) as runtime:
            print(f"runtime_state={runtime.state}")
            _print_checks(runtime)
            try:
                timed = run_timed_session(
                    runtime,
                    source,
                    clock=ReplayClock(clock_start, timedelta(seconds=20)),
                    session_end=observations[-1].at,
                    stop=entry_stop(observations) if stop is None else stop,
                    target=entry_target() if target is None else target,
                    resume_after=resume_after,
                    on_observation=_note_observation(journal),
                )
                report = timed.report
            except Exception as error:  # noqa: BLE001 - class name only, then shut down
                print(f"replay_status=FAILED reason={type(error).__name__}")
                code = EXIT_UNEXPECTED
            else:
                print(f"replay_skipped={timed.skipped}")
                for line in format_replay(report):
                    print(line)
    except StartupRefused as error:
        print(f"status=REFUSED reason={error}")
        print("admission_count=0")
        code = EXIT_REFUSED
    _close_journal(journal)
    print("shutdown=complete")
    return code


def _run_dataset_replay(config, database_ping, store, stop, target, dataset_path: Path | None, journal_path) -> int:
    if dataset_path is None:
        print("status=REJECTED reason=dataset path is required")
        return EXIT_REJECTED
    try:
        session = PairedDataset(dataset_path).load()
    except ValueError as error:
        print(f"status=REJECTED reason={error}")
        return EXIT_REJECTED
    journal = _open_journal(journal_path)
    if journal is False:
        print("shutdown=complete")
        return EXIT_REFUSED
    observations = session.observations
    recovery = None if journal is None else journal[1]
    resume_after = _resume_after(recovery)
    clock_start = observations[0].at if resume_after is None else resume_after
    step = observations[1].at - observations[0].at if len(observations) > 1 else timedelta(seconds=20)
    step_seconds = step.total_seconds()
    shown_step = int(step_seconds) if step_seconds == int(step_seconds) else step_seconds
    market = "present" if session.recorded_market_data else "absent"
    print(_NOTICE)
    print("command=replay")
    print("operating_mode=SYNTHETIC_TEST")
    print("observation_source=paired-dataset")
    print(f"data_origin={session.origin}")
    print(f"recorded_market_data={market}")
    print(f"dataset={dataset_path.name}")
    print(f"alignment={ALIGNMENT_POLICY}")
    print(f"underlying_bars={len(session.bars)}")
    print(f"aligned_quotes={len(session.alignments)}")
    print(f"session_date={session.session_date.isoformat()}")
    print(f"session_start={session.session_start.isoformat()}")
    print(f"session_end={session.session_end.isoformat()}")
    print("replay_timing=accelerated")
    print(f"replay_step_seconds={shown_step}")
    print(f"replay_start={observations[0].at.isoformat()}")
    print(f"replay_end={observations[-1].at.isoformat()}")
    print("autonomous_execution=disabled")
    print(f"as_of={clock_start.isoformat()}")
    if resume_after is not None:
        print(f"replay_resume_after={resume_after.isoformat()}")
    print("database_target=sqlite-paper-journal" if journal is not None else "database_target=in-memory")
    if journal is not None:
        _print_journal(recovery)
    print("kite=not-loaded")
    print("orders_placed=0")
    code = EXIT_OK
    try:
        with open_runtime(
            observations,
            config=config,
            database_ping=database_ping,
            store=None if journal is not None else store,
            bars=session.bars,
            repository=None if journal is None else journal[0],
        ) as runtime:
            print(f"runtime_state={runtime.state}")
            _print_checks(runtime)
            try:
                timed = run_timed_session(
                    runtime,
                    session.source,
                    clock=ReplayClock(clock_start, step),
                    session_end=observations[-1].at,
                    stop=entry_stop(observations) if stop is None else stop,
                    target=entry_target() if target is None else target,
                    resume_after=resume_after,
                    on_observation=_note_observation(journal),
                )
                report = timed.report
            except Exception as error:  # noqa: BLE001 - class name only, then shut down
                print(f"replay_status=FAILED reason={type(error).__name__}")
                code = EXIT_UNEXPECTED
            else:
                print(f"replay_skipped={timed.skipped}")
                for line in format_replay(report):
                    print(line)
    except StartupRefused as error:
        print(f"status=REFUSED reason={error}")
        print("admission_count=0")
        code = EXIT_REFUSED
    _close_journal(journal)
    print("shutdown=complete")
    return code


def _run_session_marks(runtime: DeskRuntime, start: datetime) -> None:
    """Hold, then exit at the synthetic target. Marks go through DeskRuntime.on_mark."""
    print("session=SYNTHETIC_TEST")
    print("execution_mode=PAPER")
    hold_at = start + timedelta(seconds=60)
    exit_at = start + timedelta(seconds=120)
    held = runtime.on_mark(Decimal("52"), hold_at)
    held_exit = held.exit_reason if held is not None else "none"
    held_position = "OPEN" if runtime.ledger.open is not None else "FLAT"
    print(f"step=2 action=MARK premium=52 position={held_position} exit={held_exit}")
    closed = runtime.on_mark(Decimal("60"), exit_at)
    if closed is None:
        position = "OPEN" if runtime.ledger.open is not None else "FLAT"
        print(f"step=3 action=MARK premium=60 position={position} exit=none")
    else:
        print(
            f"step=3 action=MARK premium=60 position=CLOSED "
            f"exit={closed.exit_reason} net_pnl={closed.net_pnl}"
        )
    print(f"session_closed={len(runtime.ledger.closed)}")
    print(f"session_open={0 if runtime.ledger.open is None else 1}")
    print("orders_placed=0")


def _print_checks(runtime: DeskRuntime) -> None:
    for check in runtime.startup_checks:
        print(f"check {check.name} ok={str(check.ok).lower()} detail={check.detail}")


def _print_trace(trace: Any, stop: ManualStop, target: TargetInput | None, admissions: int) -> None:
    print(f"trace_status={trace.status}")
    print(f"trace_reason={trace.reason_code or 'none'}")
    print(f"sizing_status={trace.sizing_status or 'none'}")
    print(f"sizing_reason={trace.sizing_reason or 'none'}")
    print(f"selected_symbol={trace.selected_symbol or 'none'}")
    print(f"stop_premium={stop.stop_premium if stop.stop_premium is not None else 'none'}")
    print(f"target_premium={target.target_premium if target is not None and target.target_premium is not None else 'none'}")
    print(f"lots={trace.lots}")
    print(f"quantity={trace.quantity}")
    print(f"admission_count={admissions}")
    print("paper_only=true")


def _print_dashboard(runtime: DeskRuntime, now: datetime) -> None:
    try:
        board = build_dashboard(runtime, now)
    except Exception as error:  # noqa: BLE001 - report the class, then continue to shutdown
        print(f"dashboard_overall=UNAVAILABLE reason={type(error).__name__}")
        return
    alerts = ",".join(alert.code for alert in board.alerts) or "none"
    print(f"dashboard_overall={board.overall}")
    print(f"dashboard_mode={board.mode}")
    print(f"dashboard_alerts={alerts}")
    print(f"underlying_feed={board.underlying_state}")
    print(f"options_feed={board.options_state}")
