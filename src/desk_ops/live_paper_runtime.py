"""Assemble continuous LIVE-MARKET-DATA / PAPER-EXECUTION runtime (M16).

Wires existing M12–M14 components into one ContinuousSession without a second
engine, risk module, journal, or ticker lifecycle.

This module does not open Kite WebSockets, load secrets, or place broker orders.
Callers inject live feed + underlying + health sources. CLI connect remains an
operator-approved step outside automated tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable

from src.desk_ops.config import DeskConfig
from src.desk_ops.continuous import ContinuousSession
from src.desk_ops.feeds import FEED_CONNECTED, FEED_DISCONNECTED, FEED_UNKNOWN, FeedStatus, KiteOptionsFeed
from src.desk_ops.kite_live_source import KiteLiveObservationSource
from src.desk_ops.options_feed_session import OptionsFeedSession
from src.desk_ops.replay import ReplayClock
from src.desk_ops.runtime import DeskRuntime
from src.integrations.kite.option_quotes import ORIGIN_KITE_LIVE
from src.market_data.data_policy import KITE_DATA_IN_SIMULATION_ENABLED, KITE_PAPER_PROHIBITED
from src.market_data.models import MarketBar
from src.options_paper.service import ManualStop, OptionsPaperService, TargetInput
from src.options_paper.sqlite_repository import PaperRecovery, SqliteOptionsPaperRepository

# DeskConfig.environment for live-data PAPER (not broker LIVE).
ENV_PAPER_LIVE_DATA = "PAPER_LIVE_DATA"
ENV_SYNTHETIC = "SYNTHETIC_TEST"

_FORBIDDEN_OPTIONS_TYPES = ("SyntheticOptionsFeed",)


class LivePaperAssemblyError(ValueError):
    """Fail-closed assembly / preflight error with an explicit reason."""


@dataclass
class BufferedUnderlyingFeed:
    """Underlying feed of completed bars only. Never invents candles.

    Live connect harness / tests push completed bars. Missing or stale bars fail
    closed via status() and empty latest_bars().
    """

    name: str = "buffered_live_underlying"
    max_age_seconds: int | None = None
    _bars: list[MarketBar] = field(default_factory=list, init=False, repr=False)
    _connected: bool = field(default=True, init=False, repr=False)

    def interrupt(self) -> None:
        self._connected = False

    def restore(self) -> None:
        self._connected = True

    def push_completed_bars(self, bars: list[MarketBar] | tuple[MarketBar, ...]) -> None:
        for bar in bars:
            if not bar.is_complete:
                raise LivePaperAssemblyError("underlying bar must be complete")
            if bar.timestamp.tzinfo is None:
                raise LivePaperAssemblyError("underlying bar timestamp must be timezone-aware")
        self._bars.extend(bars)
        self._bars.sort(key=lambda b: b.timestamp)

    def latest_bars(self, now: datetime, count: int) -> list[MarketBar]:
        if not self._connected or now.tzinfo is None:
            return []
        visible = [b for b in self._bars if b.timestamp <= now and b.is_complete]
        return visible[-count:]

    def status(self, now: datetime) -> FeedStatus:
        if not self._connected:
            return FeedStatus(self.name, FEED_DISCONNECTED, None, "interrupted")
        bars = self.latest_bars(now, 1)
        if not bars:
            return FeedStatus(self.name, FEED_UNKNOWN, None, "no_completed_bars")
        last = bars[-1]
        # Freshness from candle completion (matches DeskRuntime.is_fresh_bars), not open time.
        from src.desk_ops.runtime import bar_end

        completed = bar_end(last) or last.timestamp
        if self.max_age_seconds is not None and now.tzinfo is not None and completed.tzinfo is not None:
            age = (now - completed).total_seconds()
            if age > self.max_age_seconds:
                return FeedStatus(self.name, FEED_UNKNOWN, completed, "underlying_stale")
        return FeedStatus(self.name, FEED_CONNECTED, completed, "")


@dataclass(frozen=True)
class LivePaperDeps:
    """Injected dependencies for continuous live-data PAPER (no secret material)."""

    live_feed: Any
    underlying: Any
    collector: Any
    reconciliation: Any
    stop: ManualStop
    target: TargetInput | None = None
    clock_start: datetime | None = None
    clock_step: timedelta = field(default_factory=lambda: timedelta(seconds=1))
    connect: Callable[[], None] | None = None
    session_end: datetime | None = None
    max_observation_lag: timedelta = field(default_factory=lambda: timedelta(minutes=5))
    # M2 live feed health gate (CollectorFeedHealthSource-like); optional for legacy callers.
    feed_health: Any | None = None


@dataclass
class LiveContinuousPaperAssembly:
    """Wired continuous live-data PAPER engine (PAPER execution only)."""

    runtime: DeskRuntime
    controller: ContinuousSession
    feed_session: OptionsFeedSession
    observation_source: KiteLiveObservationSource
    underlying: Any
    config: DeskConfig
    live_quotes_reached_paper: bool = False
    connect: Callable[[], None] | None = None

    def note_live_quote_reached(self) -> None:
        self.live_quotes_reached_paper = True

    def shutdown(self, *, crashed: bool = False) -> None:
        self.controller.shutdown(crashed=crashed)
        self.feed_session.shutdown()


def validate_paper_live_config(config: DeskConfig) -> None:
    """Fail closed unless owner config is complete and marked PAPER_LIVE_DATA."""
    if not isinstance(config, DeskConfig):
        raise LivePaperAssemblyError("configuration must be a DeskConfig")
    env = (config.environment or "").strip().upper()
    if env == "LIVE":
        raise LivePaperAssemblyError("LIVE broker mode is not available")
    if env != ENV_PAPER_LIVE_DATA:
        raise LivePaperAssemblyError(
            f"live-data PAPER requires environment={ENV_PAPER_LIVE_DATA!r}; got {config.environment!r}"
        )
    if not config.is_complete():
        blockers = "; ".join(config.admission_blockers()) or "incomplete owner configuration"
        raise LivePaperAssemblyError(blockers)


def validate_live_options_feed(options: Any) -> None:
    """Refuse synthetic options adapters on the live continuous path."""
    if options is None:
        raise LivePaperAssemblyError("options feed is required")
    name = type(options).__name__
    if name in _FORBIDDEN_OPTIONS_TYPES:
        raise LivePaperAssemblyError("synthetic options feed cannot enter live-data PAPER mode")
    if not callable(getattr(options, "assess", None)):
        raise LivePaperAssemblyError("live-data PAPER options feed must expose assess() (M13 gate)")


def assemble_live_continuous_paper(
    *,
    config: DeskConfig,
    deps: LivePaperDeps,
    journal: SqliteOptionsPaperRepository,
    recovery: PaperRecovery,
    database_ping: Callable[[], bool] | None = None,
    stop_flag: Callable[[], bool] | None = None,
    pause_flag: Callable[[], bool] | None = None,
) -> LiveContinuousPaperAssembly:
    """Wire DeskRuntime + ContinuousSession for live-data PAPER.

    Does not connect transport. Does not read secrets. Does not place orders.

    Refused unconditionally: Kite live data must not be used for paper or simulated trading.
    """
    if not KITE_DATA_IN_SIMULATION_ENABLED:
        raise LivePaperAssemblyError(KITE_PAPER_PROHIBITED)
    validate_paper_live_config(config)
    if deps.live_feed is None:
        raise LivePaperAssemblyError("live options feed is required")
    if deps.underlying is None:
        raise LivePaperAssemblyError("live underlying feed is required")
    if deps.collector is None:
        raise LivePaperAssemblyError("collector health source is required")
    if deps.reconciliation is None:
        raise LivePaperAssemblyError("reconciliation source is required")
    if deps.stop is None:
        raise LivePaperAssemblyError("manual stop is required for PAPER admits")

    feed_session = OptionsFeedSession(live_feed=deps.live_feed)
    options = feed_session.desk_options_feed()
    validate_live_options_feed(options)

    ledger = OptionsPaperService(journal)
    ping = database_ping if database_ping is not None else (lambda: bool(journal.ping()))
    runtime = DeskRuntime(
        config=config,
        underlying=deps.underlying,
        options=options,
        ledger=ledger,
        database_ping=ping,
        store=None,
        collector=deps.collector,
        reconciliation=deps.reconciliation,
        feed_health=deps.feed_health,
    )
    source = KiteLiveObservationSource(deps.live_feed)
    clock_start = deps.clock_start
    if clock_start is None:
        raise LivePaperAssemblyError("clock_start is required")
    if clock_start.tzinfo is None:
        raise LivePaperAssemblyError("clock_start must be timezone-aware")
    controller = ContinuousSession(
        runtime=runtime,
        source=source,
        clock=ReplayClock(clock_start, deps.clock_step),
        stop=deps.stop,
        target=deps.target,
        journal=journal,
        recovery=recovery,
        expected_origin=ORIGIN_KITE_LIVE,
        max_observation_lag=deps.max_observation_lag,
        stop_flag=stop_flag,
        pause_flag=pause_flag,
    )
    return LiveContinuousPaperAssembly(
        runtime=runtime,
        controller=controller,
        feed_session=feed_session,
        observation_source=source,
        underlying=deps.underlying,
        config=config,
        connect=deps.connect,
    )


def run_live_continuous_steps(
    assembly: LiveContinuousPaperAssembly,
    *,
    session_end: datetime | None = None,
    stop_after: int | None = None,
    crash_after: int | None = None,
    start_connect: bool = False,
):
    """Start controller and process until stop. Optionally invoke injected connect hook.

    ``start_connect=True`` calls the injected connect callable only — it must not be
    used by automated M16 tests against a real Kite endpoint.
    """
    if start_connect:
        if assembly.connect is None:
            raise LivePaperAssemblyError("connect hook not provided")
        assembly.connect()
    report = assembly.controller.run(
        session_end=session_end,
        stop_after=stop_after,
        crash_after=crash_after,
    )
    # Validated live observations applied to the PAPER path.
    for step in report.steps:
        if step.premium is not None:
            assembly.note_live_quote_reached()
            break
    return report


def redacted_runtime_config(config: DeskConfig) -> dict[str, Any]:
    """Non-secret effective configuration for dashboards/reports."""
    settings = config.risk_settings
    return {
        "environment": config.environment,
        "config_complete": config.is_complete(),
        "missing_owner_parameters": list(config.missing_owner_parameters()),
        "stop_freshness_seconds": config.stop_freshness_seconds,
        "max_underlying_age_seconds": config.max_underlying_age_seconds,
        "max_quote_age_seconds": config.max_quote_age_seconds,
        "max_collector_evidence_age_seconds": config.max_collector_evidence_age_seconds,
        "max_trades_per_day": None if settings is None else settings.max_trades_per_day,
        "max_open_positions": None if settings is None else settings.max_open_positions,
        "execution_mode": "PAPER",
        "broker_execution": "disabled",
    }
