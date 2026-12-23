"""Operator harness for assembling LivePaperDeps (M16.1).

Assembles genuine live dependency *interfaces* for the existing continuous
live-data PAPER runtime. Does not open Kite WebSockets, load secrets, place
broker orders, or invent synthetic market data.

Callers supply already-constructed components (from an approved connect path
or mocked adapters in tests). This harness validates, preflights, builds
``LivePaperDeps``, and starts/stops ``assemble_live_continuous_paper``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Callable, Sequence

from src.desk_ops.config import DeskConfig
from src.desk_ops.feeds import FEED_CONNECTED, KiteOptionsFeed
from src.desk_ops.health import CRITICAL, HEALTHY, UNKNOWN, collector_view_for, reconciliation_view
from src.desk_ops.live_paper_runtime import (
    ENV_PAPER_LIVE_DATA,
    LiveContinuousPaperAssembly,
    LivePaperAssemblyError,
    LivePaperDeps,
    assemble_live_continuous_paper,
    redacted_runtime_config,
    validate_live_options_feed,
    validate_paper_live_config,
)
from src.desk_ops.options_feed_session import OptionsFeedSession
from src.desk_ops.options_market_gate import assess_live_options_market
from src.options_paper.service import ManualStop, TargetInput
from src.options_paper.sqlite_repository import PaperRecovery, SqliteOptionsPaperRepository

# Alias for operator-facing refusals (same fail-closed type as assembly).
LivePaperHarnessError = LivePaperAssemblyError

SEVERITY_HARD = "HARD"  # refuse startup
SEVERITY_SOFT = "SOFT"  # start allowed; admissions not ready


@dataclass(frozen=True)
class PreflightCheck:
    name: str
    ok: bool
    severity: str
    detail: str


@dataclass(frozen=True)
class PreflightReport:
    ok: bool
    admissions_ready: bool
    checks: tuple[PreflightCheck, ...]
    reason: str | None

    @property
    def passed(self) -> bool:
        return self.ok

    @property
    def hard_failures(self) -> tuple[PreflightCheck, ...]:
        return tuple(c for c in self.checks if c.severity == SEVERITY_HARD and not c.ok)

    def to_status_lines(self) -> list[str]:
        lines = [
            f"preflight_ok={str(self.ok).lower()}",
            f"admissions_ready={str(self.admissions_ready).lower()}",
            f"preflight_reason={self.reason or 'none'}",
        ]
        for check in self.checks:
            lines.append(
                f"preflight_check={check.name} ok={str(check.ok).lower()} "
                f"severity={check.severity} detail={check.detail}"
            )
        return lines


@dataclass(frozen=True)
class LivePaperComponentBundle:
    """Already-constructed genuine interfaces (no credentials in this object)."""

    live_feed: Any
    underlying: Any
    collector: Any
    reconciliation: Any
    stop: ManualStop
    clock_start: datetime
    target: TargetInput | None = None
    connect: Callable[[], None] | None = None
    session_end: datetime | None = None
    clock_step: timedelta = field(default_factory=lambda: timedelta(seconds=1))
    max_observation_lag: timedelta = field(default_factory=lambda: timedelta(minutes=5))
    # Optional ticker lifecycle for unambiguous shutdown ownership.
    lifecycle: Any | None = None
    ticker: Any | None = None
    # M2 live feed health gate (CollectorFeedHealthSource-like).
    feed_health: Any | None = None


@dataclass
class LivePaperOperatorHarness:
    """Operator-facing assembly of LivePaperDeps + fail-closed preflight."""

    config: DeskConfig
    bundle: LivePaperComponentBundle
    _feed_session: OptionsFeedSession | None = field(default=None, init=False, repr=False)
    _assembly: LiveContinuousPaperAssembly | None = field(default=None, init=False, repr=False)
    _ownership_established: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        validate_paper_live_config(self.config)
        if type(self.bundle.live_feed).__name__ == "SyntheticOptionsFeed":
            raise LivePaperAssemblyError("synthetic options feed cannot enter live-data PAPER mode")
        if self.bundle.live_feed is None:
            raise LivePaperAssemblyError("kite/live options feed is required")
        if self.bundle.underlying is None:
            raise LivePaperAssemblyError("underlying bar source is required")
        if self.bundle.collector is None:
            raise LivePaperAssemblyError("collector health source is required")
        if self.bundle.reconciliation is None:
            raise LivePaperAssemblyError("reconciliation source is required")
        if self.bundle.stop is None:
            raise LivePaperAssemblyError("manual stop is required")
        if self.bundle.clock_start is None or self.bundle.clock_start.tzinfo is None:
            raise LivePaperAssemblyError("timezone-aware clock_start is required")

    @property
    def ownership_established(self) -> bool:
        return self._ownership_established

    @property
    def assembly(self) -> LiveContinuousPaperAssembly | None:
        return self._assembly

    def redacted_config_lines(self) -> list[str]:
        return [f"config_{k}={v}" for k, v in redacted_runtime_config(self.config).items()]

    def build_deps(self) -> LivePaperDeps:
        """Assemble LivePaperDeps from the component bundle (no network)."""
        return LivePaperDeps(
            live_feed=self.bundle.live_feed,
            underlying=self.bundle.underlying,
            collector=self.bundle.collector,
            reconciliation=self.bundle.reconciliation,
            stop=self.bundle.stop,
            target=self.bundle.target,
            clock_start=self.bundle.clock_start,
            clock_step=self.bundle.clock_step,
            connect=self.bundle.connect,
            session_end=self.bundle.session_end,
            max_observation_lag=self.bundle.max_observation_lag,
            feed_health=self.bundle.feed_health,
        )

    def preflight(self, now: datetime) -> PreflightReport:
        """Fail-closed checks before PAPER admissions.

        HARD failures refuse startup. SOFT failures allow engine start in a
        non-admission-ready state (MONITOR_ONLY expected).
        """
        if now.tzinfo is None:
            raise LivePaperAssemblyError("preflight clock must be timezone-aware")
        checks: list[PreflightCheck] = []

        def hard(name: str, ok: bool, detail: str) -> None:
            checks.append(PreflightCheck(name, ok, SEVERITY_HARD, detail))

        def soft(name: str, ok: bool, detail: str) -> None:
            checks.append(PreflightCheck(name, ok, SEVERITY_SOFT, detail))

        # Config
        try:
            validate_paper_live_config(self.config)
            hard("owner_config", True, f"environment={ENV_PAPER_LIVE_DATA}")
        except LivePaperAssemblyError as exc:
            hard("owner_config", False, str(exc))

        # Structural deps
        hard("kite_options_feed", self.bundle.live_feed is not None, "live_feed bound")
        hard("underlying_source", self.bundle.underlying is not None, "underlying bound")
        hard("collector_source", self.bundle.collector is not None, "collector bound")
        hard("reconciliation_source", self.bundle.reconciliation is not None, "reconciliation bound")
        hard("manual_stop", self.bundle.stop is not None, "stop bound")

        # No synthetic options adapter
        probe = KiteOptionsFeed(self.bundle.live_feed)
        try:
            validate_live_options_feed(probe)
            hard("options_adapter", True, "KiteOptionsFeed.assess available")
        except LivePaperAssemblyError as exc:
            hard("options_adapter", False, str(exc))

        # Feed not shutdown
        stopped = bool(getattr(self.bundle.live_feed, "stopped", False))
        hard("feed_not_shutdown", not stopped, "stopped" if stopped else "active")

        # Subscriptions
        health = None
        try:
            health = self.bundle.live_feed.health(now)
            soft(
                "subscriptions_restored",
                bool(health.subscriptions_restored),
                f"subscriptions_restored={health.subscriptions_restored}",
            )
            soft(
                "transport_connected",
                bool(health.connected),
                f"connection_state={health.connection_state}",
            )
        except Exception as exc:  # noqa: BLE001
            hard("feed_health", False, f"health() raised {type(exc).__name__}")

        # Underlying freshness
        try:
            u_status = self.bundle.underlying.status(now)
            bars = self.bundle.underlying.latest_bars(now, 1)
            underlying_ok = u_status.state == FEED_CONNECTED and bool(bars)
            hard(
                "underlying_fresh",
                underlying_ok,
                f"state={u_status.state} bars={len(bars) if bars is not None else 0} detail={u_status.detail}",
            )
        except Exception as exc:  # noqa: BLE001
            hard("underlying_fresh", False, f"underlying raised {type(exc).__name__}")

        # Options market gate (M13) — soft until healthy
        try:
            age = self.config.max_quote_age_seconds
            assessment = assess_live_options_market(
                self.bundle.live_feed, now, max_quote_age_seconds=age
            )
            soft(
                "options_market_gate",
                bool(assessment.allowed),
                f"{assessment.reason_code}: {assessment.reason_detail}",
            )
        except Exception as exc:  # noqa: BLE001
            soft("options_market_gate", False, f"assess raised {type(exc).__name__}")

        # Collector
        try:
            collector = collector_view_for(
                self.bundle.collector,
                now,
                max_age_seconds=self.config.max_collector_evidence_age_seconds,
            )
            collector_ok = collector.state == HEALTHY
            hard(
                "collector_health",
                collector_ok,
                f"state={collector.state}",
            )
        except Exception as exc:  # noqa: BLE001
            hard("collector_health", False, f"collector raised {type(exc).__name__}")

        # Reconciliation — CRITICAL/UNKNOWN refuse; DEGRADED starts without admissions (M2)
        try:
            recon = reconciliation_view(self.bundle.reconciliation)
            recon_ok = recon.state not in (CRITICAL, UNKNOWN)
            hard(
                "reconciliation_health",
                recon_ok,
                f"state={recon.state}",
            )
            if recon_ok:
                codes = ", ".join(a.code for a in recon.alerts)
                soft(
                    "reconciliation_complete",
                    recon.state == HEALTHY,
                    f"state={recon.state}" + (f" ({codes})" if codes else ""),
                )
        except Exception as exc:  # noqa: BLE001
            hard("reconciliation_health", False, f"reconciliation raised {type(exc).__name__}")

        # M2 live feed admission contract — not admissible starts in MONITOR_ONLY
        if self.bundle.feed_health is not None:
            try:
                feed = self.bundle.feed_health.assess(
                    now, max_evidence_age_seconds=self.config.max_collector_evidence_age_seconds)
                soft("feed_admission", bool(feed.admissible), feed.summary())
            except Exception as exc:  # noqa: BLE001
                soft("feed_admission", False, f"feed health raised {type(exc).__name__}")

        hard_failed = [c for c in checks if c.severity == SEVERITY_HARD and not c.ok]
        soft_failed = [c for c in checks if c.severity == SEVERITY_SOFT and not c.ok]
        ok = not hard_failed
        admissions_ready = ok and not soft_failed
        reason = None
        if hard_failed:
            reason = f"{hard_failed[0].name}: {hard_failed[0].detail}"
        elif soft_failed:
            reason = f"admissions_not_ready:{soft_failed[0].name}: {soft_failed[0].detail}"
        return PreflightReport(
            ok=ok,
            admissions_ready=admissions_ready,
            checks=tuple(checks),
            reason=reason,
        )

    def establish_ownership(self) -> OptionsFeedSession:
        """Bind feed session (+ optional lifecycle). Idempotent."""
        if self._feed_session is None:
            self._feed_session = OptionsFeedSession(live_feed=self.bundle.live_feed)
            if self.bundle.lifecycle is not None:
                self._feed_session.attach_lifecycle(
                    self.bundle.lifecycle, ticker=self.bundle.ticker
                )
        self._ownership_established = True
        return self._feed_session

    def start(
        self,
        *,
        journal: SqliteOptionsPaperRepository,
        recovery: PaperRecovery,
        now: datetime | None = None,
        database_ping: Callable[[], bool] | None = None,
        stop_flag: Callable[[], bool] | None = None,
        pause_flag: Callable[[], bool] | None = None,
        require_admissions_ready: bool = False,
    ) -> tuple[LiveContinuousPaperAssembly, PreflightReport]:
        """Preflight, assemble runtime, start ContinuousSession.

        HARD preflight failure raises LivePaperAssemblyError (refuse startup).
        SOFT failure allows start; runtime remains MONITOR_ONLY until data healthy
        unless ``require_admissions_ready=True``.
        """
        clock = now if now is not None else self.bundle.clock_start
        report = self.preflight(clock)
        if not report.ok:
            raise LivePaperAssemblyError(report.reason or "preflight_failed")
        if require_admissions_ready and not report.admissions_ready:
            raise LivePaperAssemblyError(report.reason or "admissions_not_ready")

        self.establish_ownership()
        deps = self.build_deps()
        assembly = assemble_live_continuous_paper(
            config=self.config,
            deps=deps,
            journal=journal,
            recovery=recovery,
            database_ping=database_ping,
            stop_flag=stop_flag,
            pause_flag=pause_flag,
        )
        # Ensure session/lifecycle ownership is the same feed instance.
        if self._feed_session is not None and self.bundle.lifecycle is not None:
            assembly.feed_session.attach_lifecycle(
                self.bundle.lifecycle, ticker=self.bundle.ticker
            )
        mode = assembly.controller.start(clock)
        self._assembly = assembly
        if not report.admissions_ready and assembly.runtime.state != "MONITOR_ONLY":
            # Do not force TRADING when soft checks failed.
            pass
        _ = mode
        return assembly, report

    def shutdown(self, *, crashed: bool = False) -> None:
        """Release runtime then feed/lifecycle ownership. Idempotent."""
        if self._assembly is not None:
            try:
                self._assembly.shutdown(crashed=crashed)
            finally:
                self._assembly = None
        elif self._feed_session is not None:
            self._feed_session.shutdown()
        self._feed_session = None
        self._ownership_established = False


def build_harness(
    config: DeskConfig,
    bundle: LivePaperComponentBundle,
) -> LivePaperOperatorHarness:
    """Factory: validate config/bundle and return an operator harness."""
    return LivePaperOperatorHarness(config=config, bundle=bundle)


def summarize_harness_startup(
    *,
    confirm: bool = True,
    preflight: PreflightReport | None = None,
    mode: str = "PAPER_LIVE_DATA",
) -> list[str]:
    """Operator-facing status lines (no secrets)."""
    lines = [
        "mode=LIVE_MARKET_DATA_PAPER",
        f"owner_environment={mode}",
        "execution_mode=PAPER",
        "broker_execution=disabled",
        "orders_placed=0",
        "dependencies=kite_options,underlying_bars,collector,reconciliation,owner_config",
        f"confirm_live_market_data_paper={str(confirm).lower()}",
        f"engine_phase={mode}",
    ]
    if preflight is not None:
        lines.extend(preflight.to_status_lines())
    return lines
