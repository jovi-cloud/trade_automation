"""Production startup composition for the NIFTY index-point paper runner (L10.4.4 completion).

This is the single path that assembles the paper runner for production. It builds:

- the Kite configuration (``load_kite_config``), which fails if the API key or secret is missing;
- the production NSE calendar (``config/nse_calendar.json``), which fails if it cannot be loaded;
- the Kite auth service and a bounded, cached auth probe (no network call at construction);
- the database connection, from an explicitly supplied ``connection_factory``, in autocommit mode as
  the runner requires. P0.1: there is no default factory. No operational database target is approved,
  so an omitted factory refuses before any configuration or database access;
- the production feed gate (``build_paper_feed_gate``): collector status provider, auth probe,
  database probe and the production calendar;
- the paper runner, wired to that gate.

It then runs one health assessment at startup. Any unhealthy result refuses startup by raising
``StartupRefused``. Nothing is started here: no collector process, no signal registration, no
observation processing, no broker call and no write to the paper tables.

Exception text from configuration, the database and Kite is never copied into the refusal message.
Only exception class names and fixed reason codes are reported, because the text may contain
secrets or connection details.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from src.backtest.costs import PointCostModel
from src.market_data.calendar import DEFAULT_CALENDAR_PATH
from src.market_data.session import IST
from src.monitoring.alerts import AlertManager
from src.monitoring.paper_collector_supervision import (
    DEFAULT_COLLECTOR_LOCK_PATH,
    verify_supervisor_ownership,
)
from src.monitoring.paper_health_providers import (
    KITE_AUTH_PROBE_TIMEOUT_SECONDS,
    build_paper_feed_gate,
)
from src.paper_trading.feed_gate import FeedGateDecision
from src.paper_trading.runner import PostgresPaperRunner

DEFAULT_STATUS_LOG_PATH = Path("logs/nifty_collector_status.jsonl")

# Refusal categories, used as exit-code keys by the CLI.
REFUSED_CONFIG = "CONFIG"
REFUSED_CALENDAR = "CALENDAR"
REFUSED_DATABASE = "DATABASE"
REFUSED_HEALTH = "HEALTH"


class StartupRefused(Exception):
    """Startup is refused. ``category`` is one of the REFUSED_* constants; ``reason`` is fixed text."""

    def __init__(self, category: str, reason: str) -> None:
        super().__init__(f"{category}: {reason}")
        self.category = category
        self.reason = reason


@dataclass(frozen=True)
class StartupReport:
    """What startup verified. Contains no secret and no connection detail."""

    observed_at: datetime
    healthy: bool
    feed_state: str
    reason_code: str | None
    calendar_path: str
    status_log_path: str
    auth_probe_timeout_seconds: float


@dataclass
class PaperRunnerSession:
    """An assembled, healthy-at-startup paper runner. Holds the connection until closed."""

    runner: PostgresPaperRunner
    gate: Any
    connection: Any
    report: StartupReport

    def close(self) -> None:
        self.connection.close()


def _default_config_loader():
    from src.integrations.kite.config import load_kite_config

    return load_kite_config()


def _default_auth_factory(config):
    from src.integrations.kite.auth import KiteAuthService

    return KiteAuthService(config)


from src.monitoring.paper_db import DEFAULT_CONNECT_TIMEOUT_SECONDS as DEFAULT_DB_CONNECT_TIMEOUT_SECONDS  # noqa: E402


NO_APPROVED_OPERATIONAL_TARGET = (
    "operational paper trading is blocked: no database target has been approved. This CLI will not "
    "connect to any database, including paper_test and trading_desk. The owner must approve an "
    "operational target and connection policy before this command can run."
)


def build_paper_runner_session(
    *,
    config_loader: Callable[[], Any] | None = None,
    connection_factory: Callable[[], Any] | None = None,
    auth_service_factory: Callable[[Any], Any] | None = None,
    calendar_path: str | Path = DEFAULT_CALENDAR_PATH,
    status_log_path: str | Path = DEFAULT_STATUS_LOG_PATH,
    collector_lock_path: str | Path = DEFAULT_COLLECTOR_LOCK_PATH,
    stale_seconds: int = 15,
    auth_probe_timeout_seconds: float = KITE_AUTH_PROBE_TIMEOUT_SECONDS,
    db_connect_timeout_seconds: int = DEFAULT_DB_CONNECT_TIMEOUT_SECONDS,
    clock: Callable[[], datetime] | None = None,
    alert_manager: AlertManager | None = None,
) -> PaperRunnerSession:
    """Assemble the paper runner through the production path and refuse startup when unhealthy.

    The optional injection points exist so that tests can supply labelled test doubles. The CLI
    calls this function with no overrides, so production uses the real loaders.
    """
    # P0.1: refuse before any configuration read, file read, lock check or database access.
    if connection_factory is None:
        raise StartupRefused(REFUSED_CONFIG, NO_APPROVED_OPERATIONAL_TARGET)

    now_fn = clock or (lambda: datetime.now(IST))

    try:
        config = (config_loader or _default_config_loader)()
    except Exception as error:
        raise StartupRefused(REFUSED_CONFIG, f"Kite configuration unavailable ({type(error).__name__})") from None

    calendar_file = Path(calendar_path)
    if not calendar_file.is_file():
        raise StartupRefused(REFUSED_CALENDAR, "NSE calendar file is missing")

    # B1: the collector must be owned by a live supervisor holding the single-instance lock.
    # Read-only; the paper runner never starts or adopts a collector.
    verdict = verify_supervisor_ownership(collector_lock_path)
    if not verdict.supervised:
        raise StartupRefused(REFUSED_HEALTH, f"collector not owned by a live supervisor ({verdict.reason_code})")

    try:
        auth_service = (auth_service_factory or _default_auth_factory)(config)
    except Exception as error:
        raise StartupRefused(REFUSED_CONFIG, f"Kite auth service unavailable ({type(error).__name__})") from None

    try:
        connection = connection_factory()
    except Exception as error:
        raise StartupRefused(REFUSED_DATABASE, f"database connection unavailable ({type(error).__name__})") from None
    try:
        connection.autocommit = True
    except Exception:
        connection.close()
        raise StartupRefused(REFUSED_DATABASE, "database connection could not be set to autocommit") from None

    try:
        gate = build_paper_feed_gate(
            connection=connection,
            status_log_path=status_log_path,
            auth_service=auth_service,
            calendar_path=calendar_file,
            stale_seconds=stale_seconds,
            alert_manager=alert_manager or AlertManager(),
            auth_probe_timeout_seconds=auth_probe_timeout_seconds,
        )
    except Exception as error:
        connection.close()
        raise StartupRefused(REFUSED_CALENDAR, f"feed gate could not be built ({type(error).__name__})") from None

    runner = PostgresPaperRunner(connection, cost_model=PointCostModel(), feed_gate=gate, clock=now_fn)

    observed_at = now_fn()
    decision: FeedGateDecision = gate.assess(observation_time=observed_at, now=observed_at)
    report = StartupReport(
        observed_at=observed_at,
        healthy=decision.healthy,
        feed_state=decision.feed_state,
        reason_code=decision.reason_code,
        calendar_path=str(calendar_file),
        status_log_path=str(status_log_path),
        auth_probe_timeout_seconds=float(auth_probe_timeout_seconds),
    )
    if not decision.healthy:
        connection.close()
        category = REFUSED_DATABASE if decision.incident_type == "DATABASE_UNAVAILABLE" else REFUSED_HEALTH
        raise StartupRefused(category, f"health check failed: {decision.reason_code}")
    return PaperRunnerSession(runner=runner, gate=gate, connection=connection, report=report)
