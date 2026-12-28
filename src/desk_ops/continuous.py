"""Continuous PAPER session controller.

Runs DeskRuntime against an explicit observation source and the existing SQLite
paper journal. Admission, sizing, risk and exits stay inside OptionsPaperService
and DeskRuntime. This module does not place broker orders or invent exits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from src.desk_ops.replay import (
    POLL_AVAILABLE,
    POLL_EXHAUSTED,
    POLL_WAITING,
    MarketObservation,
    ReplayClock,
    ReplayReport,
    ReplayStep,
)
from src.desk_ops.runtime import DeskRuntime, StartupRefused
from src.market_data.data_policy import KiteDataPolicyViolation, refuse_kite_in_simulation
from src.options_paper.service import ManualStop, TargetInput
from src.options_paper.sqlite_repository import PaperRecovery, SqliteOptionsPaperRepository

STARTING = "STARTING"
RUNNING = "RUNNING"
PAUSED = "PAUSED"
STOPPING = "STOPPING"
STOPPED = "STOPPED"
DEGRADED = "DEGRADED"
FAILED = "FAILED"

_TRANSITIONS: dict[str, frozenset[str]] = {
    STARTING: frozenset({RUNNING, FAILED, STOPPING}),
    RUNNING: frozenset({PAUSED, DEGRADED, STOPPING, FAILED}),
    PAUSED: frozenset({RUNNING, STOPPING, FAILED, DEGRADED}),
    DEGRADED: frozenset({RUNNING, STOPPING, FAILED, PAUSED}),
    STOPPING: frozenset({STOPPED, FAILED}),
    STOPPED: frozenset(),
    FAILED: frozenset(),
}

# KITE_LIVE is deliberately absent: Kite data must never reach paper or simulated execution.
_ALLOWED_ORIGINS = frozenset(
    {"SYNTHETIC_TEST", "RECORDED_MARKET_DATA", "RECORDED_QUOTE_TEST"}
)


class InvalidTransition(ValueError):
    """Raised when an operator or control path requests an illegal state change."""


class ObservationRejected(ValueError):
    """Raised when an observation fails integrity checks. Fail closed."""


@dataclass(frozen=True)
class ContinuousReport:
    steps: tuple[ReplayStep, ...]
    skipped: int
    rejected: int
    waits: int
    state: str
    reason: str | None
    session_id: str | None
    last_observation_at: datetime | None
    open_trade_id: str | None


@dataclass
class ContinuousSession:
    """Operator-controlled PAPER loop over DeskRuntime and one observation source."""

    runtime: DeskRuntime
    source: Any
    clock: ReplayClock
    stop: ManualStop
    target: TargetInput | None
    journal: SqliteOptionsPaperRepository | None = None
    recovery: PaperRecovery | None = None
    expected_origin: str | None = None
    max_observation_lag: timedelta = field(default_factory=lambda: timedelta(minutes=5))
    stop_flag: Callable[[], bool] | None = None
    pause_flag: Callable[[], bool] | None = None
    state: str = STARTING
    reason: str | None = None
    last_observation_at: datetime | None = None
    rejected: int = 0
    skipped: int = 0
    live_quotes_reached_paper: bool = False
    _processed: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        if self.expected_origin is not None:
            refuse_kite_in_simulation(self.expected_origin, context="continuous_paper_session")
        if self.recovery is not None and self.recovery.last_observation_at is not None:
            self.last_observation_at = datetime.fromisoformat(self.recovery.last_observation_at)

    @property
    def admits_allowed(self) -> bool:
        return self.state == RUNNING

    def transition(self, new_state: str, *, reason: str | None = None) -> None:
        allowed = _TRANSITIONS.get(self.state, frozenset())
        if new_state not in allowed:
            raise InvalidTransition(f"cannot move from {self.state} to {new_state}")
        self.state = new_state
        self.reason = reason

    def start(self, now: datetime) -> str:
        if self.state != STARTING:
            raise InvalidTransition(f"start requires {STARTING}, have {self.state}")
        # M14: when the source can resolve open-contract premiums, bind the ledger symbol.
        bind = getattr(self.source, "bind_open_symbol_provider", None)
        if callable(bind):
            bind(lambda: None if self.runtime.ledger.open is None else self.runtime.ledger.open.symbol)
        try:
            mode = self.runtime.start(now)
        except StartupRefused as error:
            self.transition(FAILED, reason=str(error))
            raise
        if self.last_observation_at is not None:
            seek = getattr(self.source, "seek_after", None)
            if seek is None:
                self.transition(FAILED, reason="observation source cannot resume")
                raise ObservationRejected("observation source cannot resume after a prior observation")
            self.skipped = int(seek(self.last_observation_at))
        self.transition(RUNNING, reason=f"runtime={mode}")
        return self.state

    def pause(self, *, reason: str = "operator_pause") -> None:
        self.transition(PAUSED, reason=reason)

    def resume(self, *, reason: str = "operator_resume") -> None:
        if self.state == DEGRADED:
            self.transition(RUNNING, reason=reason)
            return
        self.transition(RUNNING, reason=reason)

    def degrade(self, *, reason: str) -> None:
        if self.state == DEGRADED:
            self.reason = reason
            return
        self.transition(DEGRADED, reason=reason)

    def request_stop(self, *, reason: str = "operator_stop") -> None:
        if self.state in (STOPPING, STOPPED, FAILED):
            return
        self.transition(STOPPING, reason=reason)

    def fail(self, *, reason: str) -> None:
        if self.state == FAILED:
            self.reason = reason
            return
        if self.state == STOPPED:
            raise InvalidTransition(f"cannot move from {STOPPED} to {FAILED}")
        self.transition(FAILED, reason=reason)

    def step(self) -> ReplayStep | None:
        """One poll cycle. Returns a step when an observation is applied."""
        self._refresh_operator_flags()
        if self.state == STOPPING:
            return None
        if self.state in (STOPPED, FAILED, STARTING):
            raise InvalidTransition(f"step is not valid in {self.state}")
        if self.state == DEGRADED:
            # Wait for operator resume or stop. Do not invent prices or exits.
            return None
        try:
            result = self.source.poll(self.clock.now())
        except Exception as error:  # noqa: BLE001 - source failure must fail closed
            self.degrade(reason=f"source_failure:{type(error).__name__}")
            return None
        if result.status == POLL_EXHAUSTED:
            self.request_stop(reason="source_exhausted")
            return None
        if result.status == POLL_WAITING:
            self.clock.advance()
            return None
        if result.status != POLL_AVAILABLE or result.observation is None:
            self.degrade(reason=f"source_status:{result.status}")
            return None
        observation = result.observation
        try:
            self._validate_observation(observation)
            # PAUSED still marks open positions; admits_allowed is false so no new trades.
            step = self._apply(observation)
        except ObservationRejected as error:
            self.rejected += 1
            self.degrade(reason=str(error))
            return None
        self._remember(observation)
        return step

    def run(
        self,
        *,
        session_end: datetime | None = None,
        stop_after: int | None = None,
        crash_after: int | None = None,
        sleeper=None,
    ) -> ContinuousReport:
        """Process until stop, exhaustion, session end, or a deterministic stop count.

        stop_after ends gracefully and closes the journal session.
        crash_after ends unexpectedly and leaves the journal session open.
        """
        if stop_after is not None and crash_after is not None:
            raise ValueError("stop_after and crash_after cannot both be set")
        if self.state == STARTING:
            self.start(self.clock.now())
        steps: list[ReplayStep] = []
        while self.state not in (STOPPING, STOPPED, FAILED):
            if session_end is not None and self.clock.now() > session_end:
                self.request_stop(reason="session_end")
                break
            if self.state == DEGRADED:
                self._refresh_operator_flags()
                if sleeper is not None:
                    sleeper(self.clock.step)
                self.clock.advance()
                continue
            step = self.step()
            if self.state == STOPPING:
                break
            if step is None:
                if sleeper is not None and self.state in (RUNNING, PAUSED):
                    sleeper(self.clock.step)
                continue
            steps.append(step)
            if crash_after is not None and len(steps) >= crash_after:
                return self.crash_stop(tuple(steps))
            if stop_after is not None and len(steps) >= stop_after:
                self.request_stop(reason="stop_after")
                break
        return self._finish(tuple(steps), crashed=False)

    def crash_stop(self, steps: tuple[ReplayStep, ...]) -> ContinuousReport:
        """Unexpected termination: leave the journal session open."""
        if self.state not in (STOPPING, STOPPED, FAILED):
            try:
                self.transition(STOPPING, reason="unexpected_stop")
            except InvalidTransition:
                self.fail(reason="unexpected_stop")
        return self._finish(steps, crashed=True)

    def shutdown(self, *, crashed: bool = False) -> None:
        self.runtime.shutdown()
        if self.journal is None:
            if self.state == STOPPING:
                self.transition(STOPPED, reason="shutdown")
            return
        if crashed:
            self.journal.close()
            if self.state == STOPPING:
                self.transition(STOPPED, reason="crashed_open_session")
            return
        try:
            self.journal.close_session()
        finally:
            self.journal.close()
        if self.state == STOPPING:
            self.transition(STOPPED, reason="graceful_shutdown")

    def status_lines(self) -> list[str]:
        open_trade = self.runtime.ledger.open
        return [
            f"controller_state={self.state}",
            f"controller_reason={self.reason or 'none'}",
            f"runtime_state={self.runtime.state}",
            f"session_id={self.recovery.session_id if self.recovery else 'none'}",
            f"last_observation={self.last_observation_at.isoformat() if self.last_observation_at else 'none'}",
            f"open_trade={open_trade.trade_id if open_trade is not None else 'none'}",
            f"open_exit={'none' if open_trade is not None else 'n/a'}",
            f"admits_allowed={str(self.admits_allowed).lower()}",
            f"live_quotes_reached_paper={str(self.live_quotes_reached_paper).lower()}",
            "execution_mode=PAPER",
            "autonomous_execution=disabled",
            "orders_placed=0",
        ]

    def _finish(self, steps: tuple[ReplayStep, ...], *, crashed: bool) -> ContinuousReport:
        if self.state not in (STOPPING, STOPPED, FAILED):
            self.request_stop(reason="complete")
        open_trade = self.runtime.ledger.open
        open_trade_id = None if open_trade is None else open_trade.trade_id
        self.shutdown(crashed=crashed)
        return ContinuousReport(
            steps=steps,
            skipped=self.skipped,
            rejected=self.rejected,
            waits=self.clock.waits,
            state=self.state,
            reason=self.reason,
            session_id=None if self.recovery is None else self.recovery.session_id,
            last_observation_at=self.last_observation_at,
            open_trade_id=open_trade_id,
        )

    def _apply(self, observation: MarketObservation) -> ReplayStep:
        """Mark open positions always; admit only while RUNNING. Exits stay in mark rules."""
        open_pos = self.runtime.ledger.open
        was_open = open_pos is not None
        # Never mark an open PAPER position with a different contract's premium.
        if (
            was_open
            and observation.symbol is not None
            and open_pos.symbol is not None
            and observation.symbol != open_pos.symbol
        ):
            raise ObservationRejected(
                f"observation symbol {observation.symbol!r} does not match open {open_pos.symbol!r}"
            )
        mark = self.runtime.on_mark(observation.premium, observation.at) if was_open else None
        closed_by_mark = mark is not None
        trace = None
        if self.admits_allowed and not (was_open and closed_by_mark):
            # Admission always goes through DeskRuntime.evaluate (M13 options health gate included).
            trace = self.runtime.evaluate(now=observation.at, stop=self.stop, target=self.target)
        # Validated observation applied on the PAPER mark/evaluate path (not transport alone).
        if observation.origin in _ALLOWED_ORIGINS and observation.origin == "KITE_LIVE":
            self.live_quotes_reached_paper = True
        position = "OPEN" if self.runtime.ledger.open is not None else "FLAT"
        return ReplayStep(
            index=len(self._processed) + 1,
            at=observation.at,
            premium=observation.premium,
            position=position,
            trace_status=None if trace is None else trace.status,
            trace_reason=None if trace is None else trace.reason_code,
            exit_reason=None if mark is None else mark.exit_reason,
            net_pnl=None if mark is None else mark.net_pnl,
            admission_count=self.runtime.ledger.trade_count,
        )

    def _remember(self, observation: MarketObservation) -> None:
        key = observation.at.isoformat()
        self._processed.add(key)
        self.last_observation_at = observation.at
        if self.journal is not None:
            self.journal.record_observation(observation.at)

    def _validate_observation(self, observation: MarketObservation) -> None:
        if observation.at.tzinfo is None:
            raise ObservationRejected("observation timestamp must be timezone-aware")
        try:
            refuse_kite_in_simulation(observation.origin, context="continuous_paper_session")
        except KiteDataPolicyViolation as exc:
            raise ObservationRejected(str(exc)) from None
        if observation.origin not in _ALLOWED_ORIGINS:
            raise ObservationRejected(f"observation origin {observation.origin!r} is not allowed")
        if self.expected_origin is not None and observation.origin != self.expected_origin:
            raise ObservationRejected(
                f"observation origin {observation.origin!r} does not match {self.expected_origin!r}"
            )
        key = observation.at.isoformat()
        if key in self._processed:
            raise ObservationRejected("duplicate observation timestamp")
        if self.last_observation_at is not None and observation.at <= self.last_observation_at:
            raise ObservationRejected("observation is not newer than the last persisted observation")
        lag = self.clock.now() - observation.at
        if lag > self.max_observation_lag:
            raise ObservationRejected("observation is stale relative to the session clock")

    def _refresh_operator_flags(self) -> None:
        if self.stop_flag is not None and self.stop_flag():
            self.request_stop(reason="operator_stop")
            return
        if self.state == RUNNING and self.pause_flag is not None and self.pause_flag():
            self.pause(reason="operator_pause")
            return
        if self.state == PAUSED and self.pause_flag is not None and not self.pause_flag():
            self.resume(reason="operator_resume")


def stop_signal_path(journal_path: Path) -> Path:
    return Path(str(journal_path) + ".stop")


def pause_signal_path(journal_path: Path) -> Path:
    return Path(str(journal_path) + ".pause")


def write_stop_signal(journal_path: Path) -> Path:
    path = stop_signal_path(journal_path)
    path.write_text("stop\n", encoding="utf-8")
    return path


def write_pause_signal(journal_path: Path) -> Path:
    path = pause_signal_path(journal_path)
    path.write_text("pause\n", encoding="utf-8")
    return path


def clear_pause_signal(journal_path: Path) -> None:
    path = pause_signal_path(journal_path)
    if path.exists():
        path.unlink()


def clear_control_signals(journal_path: Path) -> None:
    for path in (stop_signal_path(journal_path), pause_signal_path(journal_path)):
        if path.exists():
            path.unlink()


def format_continuous(report: ContinuousReport) -> list[str]:
    lines = [
        "execution_mode=PAPER",
        "autonomous_execution=disabled",
        f"controller_state={report.state}",
        f"controller_reason={report.reason or 'none'}",
        f"continuous_observations={len(report.steps)}",
        f"continuous_skipped={report.skipped}",
        f"continuous_rejected={report.rejected}",
    ]
    replay = ReplayReport(report.steps)
    for step in report.steps:
        reason = step.trace_reason or "none"
        status = step.trace_status or "none"
        if step.exit_reason is None:
            lines.append(
                f"step={step.index} at={step.at.isoformat()} action=OBSERVE "
                f"premium={step.premium} position={step.position} "
                f"trace_status={status} trace_reason={reason} exit=none "
                f"admission_count={step.admission_count}"
            )
        else:
            lines.append(
                f"step={step.index} at={step.at.isoformat()} action=OBSERVE "
                f"premium={step.premium} position={step.position} "
                f"trace_status={status} trace_reason={reason} "
                f"exit={step.exit_reason} net_pnl={step.net_pnl} "
                f"admission_count={step.admission_count}"
            )
    open_positions = 1 if report.open_trade_id is not None else 0
    lines.append(f"continuous_closed={len(replay.exits)}")
    lines.append(f"continuous_open={open_positions}")
    lines.append(f"continuous_open_trade={report.open_trade_id or 'none'}")
    lines.append(
        f"last_observation={report.last_observation_at.isoformat() if report.last_observation_at else 'none'}"
    )
    lines.append("orders_placed=0")
    return lines
