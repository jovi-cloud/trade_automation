"""CLI entrypoint for supervised NIFTY 50 collector monitoring and recovery (L10.3)."""

from __future__ import annotations

import argparse
from pathlib import Path

from src.integrations.kite.auth import KiteAuthService
from src.integrations.kite.config import load_kite_config
from src.integrations.kite.storage import LocalTokenStore
from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.monitoring.alerts import AlertManager, JsonlAlertSink, StructuredLogAlertSink
from src.monitoring.errors import DuplicateCollectorError
from src.monitoring.health import OperationalFeedMonitor, OperationalHealthThresholds
from src.monitoring.lock import SingleInstanceCollectorLock
from src.monitoring.recovery import (
    CollectorRecoverySupervisor,
    RecoveryPolicy,
    SubprocessCollectorRunner,
    SupervisorStartRefused,
)
from src.monitoring.nifty_ops_connection import (
    NIFTY_OPS_DSN_ENV,
    NiftyOpsTargetError,
    nifty_ops_connect_factory,
    require_nifty_ops_dsn,
)
from src.monitoring.supervisor_readiness import (
    DEFAULT_PROBE_TIMEOUT_SECONDS,
    REASON_MISSING_OPS_DSN,
    DatabaseReadiness,
    operational_target,
)


EXIT_OK = 0
EXIT_DUPLICATE = 1
EXIT_NOT_READY = 3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.monitoring.supervisor_cli",
        description="Supervise NSE:NIFTY 50 live collector with bounded recovery.",
    )
    parser.add_argument("--calendar-path", default=str(DEFAULT_CALENDAR_PATH))
    parser.add_argument("--status-log-path", default="logs/nifty_collector_status.jsonl")
    parser.add_argument("--alert-log-path", default="logs/nifty_monitoring_alerts.jsonl")
    parser.add_argument("--lock-path", default="logs/nifty_collector_supervisor.lock")
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    parser.add_argument("--max-restarts", type=int, default=5)
    parser.add_argument("--stale-seconds", type=int, default=15)
    parser.add_argument("--status-interval-seconds", type=int, default=5)
    parser.add_argument("--db-probe-timeout-seconds", type=float, default=DEFAULT_PROBE_TIMEOUT_SECONDS)
    args = parser.parse_args(argv)

    # Fail closed before any configuration is read: no owner-approved operational target, no collector.
    target = operational_target()
    if target is None:
        print("[SUPERVISOR] REFUSED NO_APPROVED_TARGET: no owner-approved operational database target "
              "is configured; no collector launched", flush=True)
        return EXIT_NOT_READY

    # Fail closed if the dedicated ops DSN is absent. Never print the DSN value.
    try:
        require_nifty_ops_dsn()
    except NiftyOpsTargetError:
        print(
            f"[SUPERVISOR] REFUSED {REASON_MISSING_OPS_DSN}: {NIFTY_OPS_DSN_ENV} is not set; "
            "no collector launched",
            flush=True,
        )
        return EXIT_NOT_READY

    config = load_kite_config()
    secrets = tuple(s for s in (config.api_key, config.api_secret) if s)
    calendar = NseMarketCalendar.from_json_file(Path(args.calendar_path))
    token_store = LocalTokenStore(config.token_store_path)
    auth_service = KiteAuthService(config, token_store=token_store)

    def _auth_probe() -> bool:
        try:
            auth_service.verify_stored_session()
            return True
        except Exception:
            return False

    alerts = AlertManager(
        sinks=(
            StructuredLogAlertSink(secrets=secrets),
            JsonlAlertSink(args.alert_log_path, secrets=secrets),
        )
    )
    # Readiness probe uses the same verified ops connector (autocommit ok for SELECT 1).
    readiness = DatabaseReadiness(
        target=target,
        connect=nifty_ops_connect_factory(autocommit=True),
        timeout_seconds=args.db_probe_timeout_seconds,
    )
    monitor = OperationalFeedMonitor(
        calendar=calendar,
        thresholds=OperationalHealthThresholds(tick_stale_after_seconds=args.stale_seconds),
        alert_manager=alerts,
        db_probe=lambda: readiness.check().ready,
        auth_probe=_auth_probe,
    )
    runner = SubprocessCollectorRunner(
        status_log_path=args.status_log_path,
        calendar_path=args.calendar_path,
        stale_seconds=args.stale_seconds,
        status_interval_seconds=args.status_interval_seconds,
    )
    lock = SingleInstanceCollectorLock(args.lock_path)
    supervisor = CollectorRecoverySupervisor(
        runner=runner,
        monitor=monitor,
        lock=lock,
        alert_manager=alerts,
        policy=RecoveryPolicy(max_restart_attempts=args.max_restarts),
        readiness=readiness.check,
    )

    try:
        supervisor.run_forever(poll_interval_seconds=args.poll_seconds)
    except SupervisorStartRefused as exc:
        print(f"[SUPERVISOR] REFUSED {exc.reason_code}: no collector launched", flush=True)
        return EXIT_NOT_READY
    except DuplicateCollectorError as exc:
        print(f"[SUPERVISOR] Refusing duplicate instance: {exc}", flush=True)
        return EXIT_DUPLICATE
    except KeyboardInterrupt:
        print("[SUPERVISOR] Interrupted; clean shutdown complete.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
