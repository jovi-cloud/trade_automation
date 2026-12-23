"""Concrete composition layer for live-data PAPER (M16.2).

Builds ``LivePaperComponentBundle`` from project integrations. Keeps construction
separate from the trading engine and from M16.1 preflight/ownership.

This module does not place broker orders. Default production factories *can*
load a stored Kite session when invoked; automated M16.2 tests must inject mocked
factories and must not call ``production_live_paper_factories()`` compose paths
that touch secrets or the network.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Sequence

from src.desk_ops.config import DeskConfig
from src.desk_ops.health import CollectorStatusSource
from src.desk_ops.live_paper_harness import LivePaperComponentBundle
from src.desk_ops.live_paper_runtime import (
    BufferedUnderlyingFeed,
    LivePaperAssemblyError,
    validate_paper_live_config,
)
from src.market_data.models import MarketBar
from src.options_paper.service import ManualStop, TargetInput

DEFAULT_COLLECTOR_STATUS_LOG = Path("logs/nifty_collector_status.jsonl")


class LivePaperComposeError(ValueError):
    """Fail-closed composition error with an explicit operator-facing reason."""


@dataclass
class LivePaperComposeContext:
    """Inputs for composition. Holds no secret material."""

    clock_start: datetime
    config: DeskConfig | None = None
    collector_status_log: Path | None = None
    process_alive: Callable[[], bool] | None = None
    stop: ManualStop | None = None
    target: TargetInput | None = None
    session_end: datetime | None = None
    clock_step: timedelta = field(default_factory=lambda: timedelta(seconds=1))
    max_observation_lag: timedelta = field(default_factory=lambda: timedelta(minutes=5))
    completed_bars: Sequence[MarketBar] | None = None
    # Filled during compose for downstream factories (never secrets).
    options_feed: Any | None = field(default=None, repr=False)
    collector: Any | None = field(default=None, repr=False)
    selection_as_of: date | None = None


@dataclass(frozen=True)
class OptionsProviderResult:
    """Options stack produced by an options factory (connect deferred)."""

    live_feed: Any
    connect: Callable[[], None] | None = None
    lifecycle: Any | None = None
    ticker: Any | None = None


@dataclass(frozen=True)
class LivePaperProviderFactories:
    """Injectable provider factories. Tests supply mocks; operator entry binds production."""

    load_config: Callable[[LivePaperComposeContext], DeskConfig]
    build_options: Callable[[LivePaperComposeContext], OptionsProviderResult]
    build_underlying: Callable[[LivePaperComposeContext], Any]
    build_collector: Callable[[LivePaperComposeContext], Any]
    build_reconciliation: Callable[[LivePaperComposeContext], Any]
    build_stop: Callable[[LivePaperComposeContext], ManualStop]
    # (ctx, collector) -> M2 feed health gate. None leaves the runtime without the M2 feed gate.
    build_feed_health: Callable[[LivePaperComposeContext, Any], Any] | None = None


@dataclass(frozen=True)
class LivePaperComposeResult:
    config: DeskConfig
    bundle: LivePaperComponentBundle


def build_collector_from_status_log(
    path: str | Path,
    *,
    process_alive: Callable[[], bool] | None = None,
) -> CollectorStatusSource:
    """Desk collector health source over an existing JSONL status log (no process launch)."""
    if path is None:
        raise LivePaperComposeError("collector_status_log_required")
    return CollectorStatusSource(
        status_log_path=Path(path),
        process_alive=process_alive,
    )


def build_reconciliation_from_status(
    *,
    caught_up: bool = True,
    session_expired: bool = False,
    capacity_exhausted: bool = False,
    pending_windows: int = 0,
    retry_pending_windows: int = 0,
    in_flight_windows: int = 0,
    failed_windows: int = 0,
    reconcile_errors: int = 0,
    historical_api_calls_failed: int = 0,
    startup_scan_pending: bool = False,
    unresolved_gap_windows: int = 0,
    unresolved_missing_bars: int = 0,
    exhausted_gap_windows: int = 0,
    calendar_coverage_unknown: bool = False,
    reconcile_healthy: bool | None = None,
) -> Any:
    """Status-only reconciliation adapter (no Postgres, no Kite historical calls)."""
    healthy = (
        bool(reconcile_healthy)
        if reconcile_healthy is not None
        else (not session_expired and not capacity_exhausted and unresolved_gap_windows == 0)
    )

    class _StatusReconciliation:
        def status(self) -> SimpleNamespace:
            return SimpleNamespace(
                reconcile_healthy=healthy,
                session_expired=session_expired,
                capacity_exhausted=capacity_exhausted,
                pending_windows=pending_windows,
                retry_pending_windows=retry_pending_windows,
                in_flight_windows=in_flight_windows,
                failed_windows=failed_windows,
                reconcile_errors=reconcile_errors,
                historical_api_calls_failed=historical_api_calls_failed,
                caught_up=caught_up,
                startup_scan_pending=startup_scan_pending,
                unresolved_gap_windows=unresolved_gap_windows,
                unresolved_missing_bars=unresolved_missing_bars,
                exhausted_gap_windows=exhausted_gap_windows,
                calendar_coverage_unknown=calendar_coverage_unknown,
            )

    return _StatusReconciliation()


_COLLECTOR_RECON_FIELDS = (
    "reconcile_healthy",
    "session_expired",
    "capacity_exhausted",
    "pending_windows",
    "retry_pending_windows",
    "in_flight_windows",
    "failed_windows",
    "reconcile_errors",
    "historical_api_calls_failed",
    "caught_up",
    "unresolved_gap_windows",
    "unresolved_missing_bars",
    "exhausted_gap_windows",
    "calendar_coverage_unknown",
)


class CollectorRecordReconciliation:
    """Reconciliation ``status()`` read from the collector's own status record (M2).

    The collector embeds the reconciler's status in each status record. Values come from the
    newest record the shared ``CollectorStatusSource`` has dated. No dated record, a final exit
    record, or a missing field yields None for that data, which ``reconciliation_view`` reports
    as UNKNOWN. Nothing is assumed caught up.
    """

    def __init__(self, collector: CollectorStatusSource) -> None:
        if collector is None or not callable(getattr(collector, "peek_record", None)):
            raise LivePaperComposeError("reconciliation_requires_collector_status_source")
        self._collector = collector

    def status(self) -> SimpleNamespace | None:
        record = self._collector.peek_record()
        if record.status is None or record.event != "status":
            return None
        src = record.status
        values = {name: src.get(name) for name in _COLLECTOR_RECON_FIELDS}
        caught_up = values["caught_up"]
        scan_pending = src.get("startup_scan_pending")
        if scan_pending is None and isinstance(caught_up, bool):
            # The reconciler reports caught_up only after its startup database check.
            has_checked = src.get("has_checked_db")
            scan_pending = (not has_checked) if isinstance(has_checked, bool) else not caught_up
        return SimpleNamespace(
            **values,
            startup_scan_pending=scan_pending,
            last_reconcile_error=src.get("last_reconcile_error"),
        )


def build_reconciliation_from_collector_status(collector: CollectorStatusSource) -> CollectorRecordReconciliation:
    return CollectorRecordReconciliation(collector)


def build_feed_health_from_collector(
    collector: CollectorStatusSource,
    *,
    calendar: Any = None,
    calendar_path: str | Path | None = None,
) -> Any:
    """M2 feed health gate over the same collector status source the desk observes."""
    from src.desk_ops.feed_health_gate import CollectorFeedHealthSource
    from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar

    if calendar is None:
        path = Path(calendar_path) if calendar_path is not None else DEFAULT_CALENDAR_PATH
        if not path.exists():
            raise LivePaperComposeError(f"nse_calendar_missing: expected calendar at {path}")
        calendar = NseMarketCalendar.from_json_file(path)
    return CollectorFeedHealthSource(collector, calendar=calendar)


def build_underlying_from_completed_bars(
    bars: Sequence[MarketBar] | None,
    *,
    max_age_seconds: int | None,
) -> BufferedUnderlyingFeed:
    """Buffer of completed underlying bars only. Never invents candles."""
    feed = BufferedUnderlyingFeed(max_age_seconds=max_age_seconds)
    if bars is None:
        raise LivePaperComposeError("underlying_bars_required: no completed bars supplier")
    if len(bars) == 0:
        raise LivePaperComposeError("underlying_bars_empty: completed bar source returned no bars")
    feed.push_completed_bars(list(bars))
    return feed


def compose_live_paper_bundle(
    ctx: LivePaperComposeContext,
    factories: LivePaperProviderFactories,
) -> LivePaperComposeResult:
    """Construct config + LivePaperComponentBundle via factories. Fail closed; no synthetic options."""
    if factories is None:
        raise LivePaperComposeError("live_paper_provider_factories_required")
    if ctx.clock_start is None or ctx.clock_start.tzinfo is None:
        raise LivePaperComposeError("timezone-aware clock_start is required")

    try:
        config = factories.load_config(ctx)
    except LivePaperComposeError:
        raise
    except LivePaperAssemblyError as error:
        raise LivePaperComposeError(str(error)) from error
    except Exception as error:  # noqa: BLE001 - class name only
        raise LivePaperComposeError(f"owner_config_failed:{type(error).__name__}") from error
    try:
        validate_paper_live_config(config)
    except LivePaperAssemblyError as error:
        raise LivePaperComposeError(str(error)) from error
    ctx.config = config

    try:
        options = factories.build_options(ctx)
    except LivePaperComposeError:
        raise
    except Exception as error:  # noqa: BLE001
        raise LivePaperComposeError(f"kite_options_provider_failed:{type(error).__name__}") from error
    if options is None or options.live_feed is None:
        raise LivePaperComposeError("kite_options_provider_unavailable")
    if type(options.live_feed).__name__ == "SyntheticOptionsFeed":
        raise LivePaperComposeError("synthetic options feed cannot enter live-data PAPER mode")
    ctx.options_feed = options.live_feed

    try:
        underlying = factories.build_underlying(ctx)
    except LivePaperComposeError:
        raise
    except Exception as error:  # noqa: BLE001
        raise LivePaperComposeError(f"underlying_provider_failed:{type(error).__name__}") from error
    if underlying is None:
        raise LivePaperComposeError("underlying_provider_unavailable")

    try:
        collector = factories.build_collector(ctx)
    except LivePaperComposeError:
        raise
    except Exception as error:  # noqa: BLE001
        raise LivePaperComposeError(f"collector_provider_failed:{type(error).__name__}") from error
    if collector is None:
        raise LivePaperComposeError("collector_provider_unavailable")
    ctx.collector = collector

    try:
        reconciliation = factories.build_reconciliation(ctx)
    except LivePaperComposeError:
        raise
    except Exception as error:  # noqa: BLE001
        raise LivePaperComposeError(f"reconciliation_provider_failed:{type(error).__name__}") from error
    if reconciliation is None:
        raise LivePaperComposeError("reconciliation_provider_unavailable")

    try:
        stop = factories.build_stop(ctx)
    except LivePaperComposeError:
        raise
    except Exception as error:  # noqa: BLE001
        raise LivePaperComposeError(f"manual_stop_provider_failed:{type(error).__name__}") from error
    if stop is None:
        raise LivePaperComposeError("manual_stop_required")

    feed_health = None
    if factories.build_feed_health is not None:
        try:
            feed_health = factories.build_feed_health(ctx, collector)
        except LivePaperComposeError:
            raise
        except Exception as error:  # noqa: BLE001
            raise LivePaperComposeError(f"feed_health_provider_failed:{type(error).__name__}") from error
        if feed_health is None:
            raise LivePaperComposeError("feed_health_provider_unavailable")

    bundle = LivePaperComponentBundle(
        live_feed=options.live_feed,
        underlying=underlying,
        collector=collector,
        reconciliation=reconciliation,
        stop=stop,
        clock_start=ctx.clock_start,
        target=ctx.target,
        connect=options.connect,
        session_end=ctx.session_end,
        clock_step=ctx.clock_step,
        max_observation_lag=ctx.max_observation_lag,
        lifecycle=options.lifecycle,
        ticker=options.ticker,
        feed_health=feed_health,
    )
    return LivePaperComposeResult(config=config, bundle=bundle)


def _default_load_config(ctx: LivePaperComposeContext) -> DeskConfig:
    if ctx.config is None:
        raise LivePaperComposeError(
            "owner_desk_config_required: supply DeskConfig(environment=PAPER_LIVE_DATA) "
            "via operator entry / main(config=...)"
        )
    validate_paper_live_config(ctx.config)
    return ctx.config


def _default_build_collector(ctx: LivePaperComposeContext) -> CollectorStatusSource:
    path = ctx.collector_status_log or DEFAULT_COLLECTOR_STATUS_LOG
    if not Path(path).exists():
        raise LivePaperComposeError(
            f"collector_status_log_missing: expected status log at {path}"
        )
    return build_collector_from_status_log(path, process_alive=ctx.process_alive)


def _default_build_underlying(ctx: LivePaperComposeContext) -> BufferedUnderlyingFeed:
    max_age = None if ctx.config is None else ctx.config.max_underlying_age_seconds
    return build_underlying_from_completed_bars(ctx.completed_bars, max_age_seconds=max_age)


def _default_build_reconciliation(ctx: LivePaperComposeContext) -> Any:
    """Collector-embedded reconciliation status from the composed collector source (M2)."""
    if not isinstance(ctx.collector, CollectorStatusSource):
        raise LivePaperComposeError(
            "reconciliation_provider_required: bind build_reconciliation to an approved "
            "status() source (collector-embedded or NiftyHistoricalReconciler adapter)"
        )
    return build_reconciliation_from_collector_status(ctx.collector)


def _default_build_feed_health(ctx: LivePaperComposeContext, collector: Any) -> Any:
    _ = ctx
    if not isinstance(collector, CollectorStatusSource):
        raise LivePaperComposeError("feed_health_requires_collector_status_source")
    return build_feed_health_from_collector(collector)


def _default_build_stop(ctx: LivePaperComposeContext) -> ManualStop:
    if ctx.stop is not None:
        return ctx.stop
    raise LivePaperComposeError(
        "manual_stop_required: contract-matched ManualStop must be supplied for PAPER admits"
    )


def _production_build_options(ctx: LivePaperComposeContext) -> OptionsProviderResult:
    """Approved live options stack. Loads stored session — not for automated M16.2 runs."""
    from src.desk_ops.kite_options_smoke import (
        build_feed_from_masters,
        build_live_kite_session,
        fetch_masters_and_anchor,
    )
    from src.integrations.kite.options_ticker_lifecycle import OptionsTickerLifecycle
    from src.integrations.kite.option_selection import SelectionConfig

    try:
        kite, ticker, secrets = build_live_kite_session()
    except Exception as error:  # noqa: BLE001 - never copy secret text
        raise LivePaperComposeError(
            f"kite_session_unavailable:{type(error).__name__}"
        ) from error
    try:
        nse_rows, nfo_rows, anchor = fetch_masters_and_anchor(kite, secrets=secrets)
    except Exception as error:  # noqa: BLE001
        raise LivePaperComposeError(
            f"kite_masters_unavailable:{type(error).__name__}"
        ) from error
    as_of = ctx.selection_as_of or ctx.clock_start.date()
    max_quote_age = 10 if ctx.config is None or ctx.config.max_quote_age_seconds is None else (
        ctx.config.max_quote_age_seconds
    )
    try:
        feed = build_feed_from_masters(
            nse_rows=nse_rows,
            nfo_rows=nfo_rows,
            today=as_of,
            anchor=anchor,
            config=SelectionConfig(max_quote_age_seconds=max_quote_age),
        )
    except Exception as error:  # noqa: BLE001
        raise LivePaperComposeError(
            f"kite_options_selection_failed:{type(error).__name__}"
        ) from error

    lifecycle = OptionsTickerLifecycle(feed=feed)

    def _connect() -> None:
        lifecycle.attach(ticker)
        # Transport connect is owned by the ticker; operator-approved only.
        connect = getattr(ticker, "connect", None)
        if not callable(connect):
            raise LivePaperComposeError("kite_ticker_connect_unavailable")
        connect(threaded=True)

    return OptionsProviderResult(
        live_feed=feed,
        connect=_connect,
        lifecycle=lifecycle,
        ticker=ticker,
    )


def production_live_paper_factories(
    *,
    reconciliation_factory: Callable[[LivePaperComposeContext], Any] | None = None,
    options_factory: Callable[[LivePaperComposeContext], OptionsProviderResult] | None = None,
) -> LivePaperProviderFactories:
    """Factories bound to project integrations for the operator entry module.

    Calling ``compose_live_paper_bundle`` with these factories may load a Kite
    session and touch the network. Offline tests must not use this without mocks.
    """
    return LivePaperProviderFactories(
        load_config=_default_load_config,
        build_options=options_factory or _production_build_options,
        build_underlying=_default_build_underlying,
        build_collector=_default_build_collector,
        build_reconciliation=reconciliation_factory or _default_build_reconciliation,
        build_stop=_default_build_stop,
        build_feed_health=_default_build_feed_health,
    )


def mocked_ready_factories(
    *,
    live_feed: Any,
    underlying: Any,
    collector: Any,
    reconciliation: Any,
    stop: ManualStop,
    config: DeskConfig,
    connect: Callable[[], None] | None = None,
    lifecycle: Any | None = None,
    ticker: Any | None = None,
) -> LivePaperProviderFactories:
    """Test helper: factories that return already-built mocked adapters."""

    def load_config(ctx: LivePaperComposeContext) -> DeskConfig:
        _ = ctx
        validate_paper_live_config(config)
        return config

    def build_options(ctx: LivePaperComposeContext) -> OptionsProviderResult:
        _ = ctx
        if live_feed is None:
            raise LivePaperComposeError("kite_options_provider_unavailable")
        return OptionsProviderResult(
            live_feed=live_feed,
            connect=connect,
            lifecycle=lifecycle,
            ticker=ticker,
        )

    def build_underlying(ctx: LivePaperComposeContext) -> Any:
        _ = ctx
        if underlying is None:
            raise LivePaperComposeError("underlying_provider_unavailable")
        return underlying

    def build_collector(ctx: LivePaperComposeContext) -> Any:
        _ = ctx
        if collector is None:
            raise LivePaperComposeError("collector_provider_unavailable")
        return collector

    def build_reconciliation(ctx: LivePaperComposeContext) -> Any:
        _ = ctx
        if reconciliation is None:
            raise LivePaperComposeError("reconciliation_provider_unavailable")
        return reconciliation

    def build_stop(ctx: LivePaperComposeContext) -> ManualStop:
        _ = ctx
        if stop is None:
            raise LivePaperComposeError("manual_stop_required")
        return stop

    return LivePaperProviderFactories(
        load_config=load_config,
        build_options=build_options,
        build_underlying=build_underlying,
        build_collector=build_collector,
        build_reconciliation=build_reconciliation,
        build_stop=build_stop,
    )
