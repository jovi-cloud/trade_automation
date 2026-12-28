"""Single controlled lifecycle for the NIFTY desk.

Startup order: configuration → database → state restore → feeds → collector status → mode.
- Database unreachable or state cannot be restored: startup is REFUSED (fail closed).
- Missing owner parameters or an unhealthy feed: the desk starts in MONITOR_ONLY, where
  candidates are still evaluated and recorded, but no trade is admitted.
- Trading requires TRADING mode: complete owner configuration, connected feeds, and a
  healthy collector.

The desk never starts a live collector or authenticates to Kite. Feeds and collector
status are injected, so the same lifecycle runs offline against synthetic data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable, Protocol

from src.desk_ops.config import DeskConfig
from src.desk_ops.feeds import FEED_CONNECTED, age_seconds
from src.desk_ops.health import HEALTHY, collector_view_for, reconciliation_view
from src.execution.integration import PipelineExecutionRoute
from src.monitoring.feed_admission import (
    REASON_ASSESSMENT_FAILED,
    REASON_EVIDENCE_MISSING,
    unknown_assessment,
)
from src.options_engine import engine as eng
from src.options_engine import pipeline as pl
from src.options_engine import underlying as und
from src.options_paper.postgres_repository import DatabaseUnavailable
from src.options_paper.service import ManualStop, OptionsPaperService, TargetInput

STOPPED = "STOPPED"
MONITOR_ONLY = "MONITOR_ONLY"
TRADING = "TRADING"

BLOCK_NOT_TRADING = "DESK_NOT_TRADING"
BLOCK_FEED = "FEED_UNAVAILABLE"
BLOCK_STALE = "STALE_DATA"
BLOCK_DATABASE = "DATABASE_UNAVAILABLE"
BLOCK_HEALTH = "HEALTH_GATE_BLOCKED"
BLOCK_OPTIONS_MARKET = "OPTIONS_MARKET_GATE_BLOCKED"


class StartupRefused(RuntimeError):
    """Raised when the desk must not start (fail closed)."""


class StateStore(Protocol):
    def save(self, state: dict[str, Any]) -> None: ...
    def load(self) -> dict[str, Any] | None: ...


@dataclass
class StartupCheck:
    name: str
    ok: bool
    detail: str


@dataclass
class DeskRuntime:
    config: DeskConfig
    underlying: Any
    options: Any
    ledger: OptionsPaperService
    database_ping: Callable[[], bool]
    store: StateStore | None = None
    # Real health sources (see health.py). None means the source is missing: reported UNKNOWN.
    collector: Any = None          # CollectorStatusSource-like: observe(now) -> CollectorView
    reconciliation: Any = None     # reconciler-like: status() -> ReconciliationStatus
    # M2 live feed health (CollectorFeedHealthSource-like). When set it is an admission gate and a
    # MONITOR_ONLY desk re-checks every gate on each pass, so verified recovery resumes entries.
    feed_health: Any = None
    # R1.2: None (default) keeps direct PAPER admit. Explicit route uses ExecutionGateway, or the OMS
    # when it is an OmsPaperRoute (src.execution.oms.paper_route) attached to ``ledger``.
    execution_route: PipelineExecutionRoute | Any | None = None
    state: str = STOPPED
    startup_checks: list[StartupCheck] = field(default_factory=list)
    database_ok: bool = False
    # Last options market-data assessment from evaluate() (M13 observability; never secrets).
    _last_options_assessment: Any = field(default=None, init=False, repr=False)
    _last_feed_health: Any = field(default=None, init=False, repr=False)
    _last_gate_failures: list[str] = field(default_factory=list, init=False, repr=False)

    # ---- lifecycle -----------------------------------------------------------
    def start(self, now: datetime) -> str:
        self.startup_checks = []
        # 1. configuration is validated in DeskConfig; re-check its type here.
        self._check("config", isinstance(self.config, DeskConfig), "DeskConfig supplied")
        # 2. database must be reachable before any state is read.
        db_ok = self._probe_database()
        self._check("database", db_ok, "reachable" if db_ok else "unreachable: startup refused")
        if not db_ok:
            self.state = STOPPED
            raise StartupRefused("database unavailable; refusing to start")
        # 3. restore persisted state for in-memory stores. Durable stores need no restore.
        if self.store is not None:
            snap = self.store.load()
            if snap is not None:
                try:
                    self.ledger.repo.restore(snap)
                except Exception as exc:  # noqa: BLE001 - unrestorable state fails closed
                    self._check("restore", False, f"restore failed: {type(exc).__name__}")
                    self.state = STOPPED
                    raise StartupRefused("persisted state could not be restored") from exc
            self._check("restore", True, "snapshot restored" if snap is not None else "no prior state")
        # 4. feeds and collector.
        self.state = self._evaluate_mode(now)
        return self.state

    def shutdown(self) -> None:
        """Persist state (open positions and journal) and stop. Open positions are kept, not closed."""
        if self.store is not None:
            self.store.save(self.ledger.to_state())
        self.state = STOPPED

    def recover(self, now: datetime) -> str:
        """Re-probe database and feeds after an interruption. Never re-admits an existing trade."""
        self._probe_database()
        self.state = self._evaluate_mode(now)
        return self.state

    # ---- trading --------------------------------------------------------------
    def evaluate(self, *, now: datetime, stop: ManualStop, target: TargetInput | None,
                 count: int = 12, sentiment_regime: str | None = None) -> pl.CandidateTrace:
        """One evaluation pass. Every outcome is traced. Only TRADING mode can admit a trade."""
        if self.state == MONITOR_ONLY and self.feed_health is not None and self.database_ok:
            self._reassess_mode(now)
        if self.state != TRADING:
            detail = "; ".join(self.config.admission_blockers()) or f"mode is {self.state}"
            if self.feed_health is not None and self._last_gate_failures:
                detail = f"{detail}; " + "; ".join(self._last_gate_failures)
            return self._blocked_trace(now, BLOCK_NOT_TRADING, detail)
        # Health is re-checked at admission time, not only at start/recover: a source that turns
        # CRITICAL or UNKNOWN later must stop new admission immediately.
        failed_gates = [f"{name} {detail}" for name, ok, detail in self._health_gates(now) if not ok]
        if failed_gates:
            self.state = MONITOR_ONLY
            return self._blocked_trace(now, BLOCK_HEALTH, "; ".join(failed_gates))
        u_status = self.underlying.status(now)
        if u_status.state != FEED_CONNECTED:
            return self._blocked_trace(now, BLOCK_FEED, f"underlying feed {u_status.state}")
        bars = self.underlying.latest_bars(now, count)
        if not is_fresh_bars(bars, now, self.config.max_underlying_age_seconds):
            return self._blocked_trace(now, BLOCK_STALE, "underlying bars missing or stale")
        # M13: prefer explicit options market-data assessment (fail-closed reasons).
        # Synthetic feeds without assess() keep the legacy snapshot emptiness path.
        snap = None
        assess = getattr(self.options, "assess", None)
        if callable(assess):
            assessment = assess(now, max_quote_age_seconds=self.config.max_quote_age_seconds)
            self._last_options_assessment = assessment
            if not assessment.allowed or assessment.snapshot is None:
                return self._blocked_trace(
                    now,
                    BLOCK_OPTIONS_MARKET,
                    f"{assessment.reason_code}: {assessment.reason_detail}",
                )
            snap = assessment.snapshot
        else:
            self._last_options_assessment = None
            snap = self.options.snapshot(now)
            if snap.as_of is None or snap.spot is None:
                return self._blocked_trace(now, BLOCK_FEED, "options snapshot unavailable")
            if age_seconds(snap.as_of, now) is None or age_seconds(snap.as_of, now) > (
                self.config.max_quote_age_seconds or -1
            ):
                return self._blocked_trace(
                    now, BLOCK_STALE, "options snapshot stale or threshold unconfigured"
                )
        try:
            return pl.run_workflow(
                bars=bars,
                chain=list(snap.rows),
                spot=snap.spot,
                now=now,
                ledger=self.ledger,
                stop=stop,
                target=target,
                max_stop_age_seconds=self.config.stop_freshness_seconds,
                settings=self.config.risk_settings,
                bounds=self.config.risk_bounds,
                cost_per_lot=self.config.cost_per_lot,
                sentiment_regime=sentiment_regime,
                risk_profile_id=self.config.risk_profile_id,
                risk_profile_approved_at=self.config.risk_profile_approved_at,
                execution_route=self.execution_route,
            )
        except DatabaseUnavailable:
            self.database_ok = False
            self.state = MONITOR_ONLY
            return self._blocked_trace(now, BLOCK_DATABASE, "database unavailable during evaluation")

    def on_mark(self, price: Decimal, at: datetime, eod_time=None):
        try:
            return self.ledger.mark(price, at, eod_time=eod_time)
        except DatabaseUnavailable:
            self.database_ok = False
            self.state = MONITOR_ONLY
            return None

    def feed_health_status(self) -> dict[str, Any] | None:
        """Last engine feed health assessment for snapshots. None when no feed gate is configured."""
        if self.feed_health is None:
            return None
        assessment = self._last_feed_health
        out = assessment.to_dict() if assessment is not None else unknown_assessment(
            REASON_EVIDENCE_MISSING, "feed health not assessed yet").to_dict()
        open_trade = getattr(self.ledger, "open", None)
        out["open_position"] = open_trade is not None
        out["open_position_warning"] = (
            "open position remains under PAPER mark and exit management; no new entries until the "
            "feed is verified healthy" if open_trade is not None and not out["admissible"] else None)
        return out

    def last_options_market_status(self) -> dict[str, Any] | None:
        """Redacted options market-data gate status from the last evaluate() (M13)."""
        assessment = self._last_options_assessment
        if assessment is None:
            return None
        to_dict = getattr(assessment, "to_status_dict", None)
        if callable(to_dict):
            return to_dict()
        return None

    # ---- helpers --------------------------------------------------------------
    def _blocked_trace(self, now: datetime, code: str, detail: str) -> pl.CandidateTrace:
        trace_id = pl.make_trace_id(["BLOCKED", code, now.isoformat()])
        trace = pl.CandidateTrace(
            trace_id=trace_id, underlying_last_close=None, underlying_as_of=None, bias="NONE",
            sentiment_regime=None, chain_size=0, ranked=(), rejected=(), selected_symbol=None,
            quote_time=None, stop_premium=None, stop_source=None, sizing_status=None, sizing_reason=None,
            lots=0, quantity=0, worst_case_loss=None, status=pl.STATUS_BLOCKED, reason_code=code,
            reason_detail=detail,
        )
        if self.database_ok:
            try:
                pl._record(self.ledger, trace)
            except DatabaseUnavailable:
                self.database_ok = False
        return trace

    def _probe_database(self) -> bool:
        try:
            ok = bool(self.database_ping())
        except Exception:  # noqa: BLE001 - probe failure is unavailability
            ok = False
        self.database_ok = ok
        return ok

    def _evaluate_mode(self, now: datetime) -> str:
        u = self.underlying.status(now)
        o = self.options.status(now)
        feeds_ok = u.state == FEED_CONNECTED and o.state == FEED_CONNECTED
        self._check("underlying_feed", u.state == FEED_CONNECTED, u.state)
        self._check("options_feed", o.state == FEED_CONNECTED, o.state)
        gates = self._health_gates(now)
        for name, ok, detail in gates:
            self._check(name, ok, detail)
        self._check("owner_config", self.config.is_complete(),
                    "complete" if self.config.is_complete() else "; ".join(self.config.admission_blockers()))
        gates_ok = all(ok for _, ok, _ in gates)
        if self.config.is_complete() and feeds_ok and gates_ok and self.database_ok:
            return TRADING
        return MONITOR_ONLY

    def _reassess_mode(self, now: datetime) -> None:
        kept = [c for c in self.startup_checks if c.name in ("config", "database", "restore")]
        self.startup_checks = kept
        self.state = self._evaluate_mode(now)

    def _health_gates(self, now: datetime) -> list[tuple[str, bool, str]]:
        """Health gates evaluated at `now`. Every gate must pass for a new admission.

        Collector and reconciliation: HEALTHY only (M2 admission safety: pending, retrying or
        failed reconciliation never admits). Feed (when configured): the shared M2 contract must
        report HEALTHY with confirmed recovery. Open positions are never closed by these gates;
        on_mark keeps monitoring them.
        """
        collector = collector_view_for(
            self.collector, now, max_age_seconds=self.config.max_collector_evidence_age_seconds
        )
        reconciliation = reconciliation_view(self.reconciliation)
        gates = [
            ("collector", collector.state == HEALTHY, collector.state),
            ("reconciliation", reconciliation.state == HEALTHY, reconciliation.state),
        ]
        if self.feed_health is not None:
            try:
                assessment = self.feed_health.assess(
                    now, max_evidence_age_seconds=self.config.max_collector_evidence_age_seconds)
            except Exception as exc:  # noqa: BLE001 - a failed assessment is UNKNOWN, never HEALTHY
                assessment = unknown_assessment(REASON_ASSESSMENT_FAILED,
                                                f"feed health assessment raised {type(exc).__name__}",
                                                assessed_at=now)
            self._last_feed_health = assessment
            gates.append(("feed", bool(assessment.admissible), assessment.summary()))
        self._last_gate_failures = [f"{name} {detail}" for name, ok, detail in gates if not ok]
        return gates

    def _check(self, name: str, ok: bool, detail: str) -> None:
        self.startup_checks.append(StartupCheck(name, bool(ok), detail))


_STEP_MINUTES = {"1m": 1, "5m": 5}


def bar_end(bar) -> datetime | None:
    """A candle is fresh from when it completes, not from its open time."""
    from datetime import timedelta

    step = _STEP_MINUTES.get(bar.timeframe)
    if step is None:
        return None
    return bar.timestamp + timedelta(minutes=step)


def is_fresh_bars(bars, now: datetime, max_age_seconds: int | None) -> bool:
    if not bars or max_age_seconds is None:
        return False
    end = bar_end(bars[-1])
    age = age_seconds(end, now) if end is not None else None
    return age is not None and age <= max_age_seconds
