"""Incremental NIFTY index-point shadow simulator (L10.4.1). Pure: no database, no I/O.

The rules are the same as ``engine.simulate_paper_session``. This module applies them one
complete 1m observation at a time, so that a runner can persist progress after each one.
The helper functions for fills, exit checks and costs are imported from the engine, so the
rules are not copied.

Processing contract for one observation (bar B, time t):
1. Refuse an incomplete bar, a bar of another session, or a bar older than the last one.
   An exact repeat of the last observation is a DUPLICATE: no state change.
2. If a position is open, check it against B (EOD cutoff first, then stop/target), as the
   simulator does for every bar from the entry bar onwards.
3. Each pending signal whose signal_time <= t is decided on B. That bar is its first bar at
   or after signal_time, so no bar is skipped and no signal is decided twice. Rejections use
   the simulator's reason codes and order of checks.

Lookahead: a decision on B uses only the signals registered so far, the state after the
previous observation, and the fields of B itself. Bars after B are never read. A signal can
only be registered while its entry bar has not been processed (see ``register_signal``).

Nothing here converts index points into rupees or places orders.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, time
from decimal import Decimal
from typing import Sequence

from src.backtest.costs import PointCostModel
from src.market_data.models import MarketBar
from src.paper_trading.engine import (
    _check_exit_on_bar,
    _entry_fill,
    _exit_fill,
    _ist,
    _require_complete_bars,
)
from src.paper_trading.errors import (
    InvalidPaperSignalError,
    LateSignalError,
    ObservationConflictError,
    OutOfOrderObservationError,
)
from src.paper_trading.observation import changed_fields, observation_fingerprint
from src.paper_trading.models import (
    DEFAULT_EOD_CUTOFF,
    DIRECTION_LONG,
    EXIT_DATA_END,
    EXIT_EOD,
    IST,
    REJECT_AFTER_EOD_CUTOFF,
    REJECT_ENTRY_OPEN_BEYOND_STOP,
    REJECT_MAX_TRADES_PER_DAY,
    REJECT_NO_ENTRY_BAR,
    REJECT_POSITION_OPEN,
    PaperSignal,
    PaperTradeResult,
)

STATUS_PROCESSED = "PROCESSED"
STATUS_DUPLICATE = "DUPLICATE"

DECISION_ACCEPTED = "ACCEPTED"
DECISION_REJECTED = "REJECTED"
REASON_ENTERED = "ENTERED"


@dataclass(frozen=True)
class OpenPosition:
    """An entered trade that has not exited. Prices are index points."""

    signal_id: str
    session_date: date
    direction: str
    signal_time: datetime
    entry_time: datetime
    entry_price: Decimal
    stop_price: Decimal
    target_price: Decimal


@dataclass(frozen=True)
class SignalDecision:
    signal: PaperSignal
    decision: str
    reason_code: str
    observation_time: datetime


@dataclass(frozen=True)
class SessionState:
    """Everything the simulator needs to continue one session. Nothing else is kept."""

    session_date: date
    last_bar_time: datetime | None = None
    pending: tuple[PaperSignal, ...] = ()
    open_position: OpenPosition | None = None
    position_free_at: datetime | None = None
    closed_count: int = 0
    # Identity of the last processed observation (see observation.py). Needed to tell an exact
    # replay from a changed candle that reuses the same timestamp.
    last_bar_fingerprint: str | None = None
    last_bar_payload: dict | None = None


def _conflict(state: SessionState, bar: MarketBar, fingerprint: str, payload: dict) -> ObservationConflictError:
    if state.last_bar_fingerprint is None:
        fields = ("<identity unavailable>",)
    else:
        fields = changed_fields(state.last_bar_payload or {}, payload)
    return ObservationConflictError(
        f"observation {bar.timestamp.isoformat()} repeats a processed timestamp with different content "
        f"({', '.join(fields)}); refused, no state changed",
        session_date=state.session_date,
        timestamp=bar.timestamp,
        stored_fingerprint=state.last_bar_fingerprint,
        incoming_fingerprint=fingerprint,
        stored_payload=state.last_bar_payload,
        incoming_payload=payload,
        changed_fields=fields,
    )


@dataclass(frozen=True)
class StepOutcome:
    state: SessionState
    status: str
    decisions: tuple[SignalDecision, ...] = ()
    opened: OpenPosition | None = None
    closed: PaperTradeResult | None = None


def _key(signal: PaperSignal) -> tuple[datetime, str]:
    return signal.signal_time, signal.signal_id


def register_signal(state: SessionState, signal: PaperSignal) -> SessionState:
    """Add a signal that is not yet decided.

    Refused if its entry bar could already have been processed: the signal must be
    strictly later than the last processed observation.
    """
    if signal.session_date != state.session_date:
        raise InvalidPaperSignalError(
            f"signal {signal.signal_id} belongs to {signal.session_date}, not {state.session_date}"
        )
    if state.last_bar_time is not None and signal.signal_time <= state.last_bar_time:
        raise LateSignalError(
            f"signal {signal.signal_id} at {signal.signal_time.isoformat()} is not after the last "
            f"processed observation {state.last_bar_time.isoformat()}"
        )
    if any(existing.signal_id == signal.signal_id for existing in state.pending):
        raise InvalidPaperSignalError(f"signal {signal.signal_id} is already pending")
    return replace(state, pending=tuple(sorted(state.pending + (signal,), key=_key)))


def _result(
    position: OpenPosition,
    raw_exit: Decimal,
    reason: str,
    exit_time: datetime,
    cost_model: PointCostModel,
    conflict: bool = False,
) -> PaperTradeResult:
    slippage = cost_model.slippage_per_side
    exit_price = _exit_fill(raw_exit, position.direction, slippage)
    if position.direction == DIRECTION_LONG:
        gross = exit_price - position.entry_price
    else:
        gross = position.entry_price - exit_price
    cost = cost_model.round_trip_cost_points
    return PaperTradeResult(
        signal_id=position.signal_id,
        session_date=position.session_date,
        direction=position.direction,
        signal_time=position.signal_time,
        entry_time=position.entry_time,
        entry_price=position.entry_price,
        stop_price=position.stop_price,
        target_price=position.target_price,
        exit_time=exit_time,
        exit_price=exit_price,
        exit_reason=reason,
        gross_points=gross,
        cost_points=cost,
        net_points=gross - cost,
        same_bar_conflict=conflict,
    )


def _exit_on_bar(
    position: OpenPosition, bar: MarketBar, bar_ist: datetime, eod_cutoff: time, cost_model: PointCostModel
) -> PaperTradeResult | None:
    """Return the closed trade if the position exits on this bar, else None."""
    if bar_ist.time() >= eod_cutoff:
        return _result(position, bar.open, EXIT_EOD, bar_ist, cost_model)
    price, reason, conflict = _check_exit_on_bar(
        bar, position.direction, position.stop_price, position.target_price
    )
    if price is None:
        return None
    return _result(position, price, reason, bar_ist, cost_model, conflict)


def _try_enter(
    signal: PaperSignal, bar: MarketBar, session_date: date, cost_model: PointCostModel
) -> tuple[OpenPosition | None, str | None]:
    slippage = cost_model.slippage_per_side
    entry_price = _entry_fill(bar.open, signal.direction, slippage)
    if signal.direction == DIRECTION_LONG:
        stop = entry_price - signal.stop_distance_points
        target = entry_price + signal.target_distance_points
        if bar.open <= stop:
            return None, REJECT_ENTRY_OPEN_BEYOND_STOP
    else:
        stop = entry_price + signal.stop_distance_points
        target = entry_price - signal.target_distance_points
        if bar.open >= stop:
            return None, REJECT_ENTRY_OPEN_BEYOND_STOP
    return (
        OpenPosition(
            signal_id=signal.signal_id,
            session_date=session_date,
            direction=signal.direction,
            signal_time=signal.signal_time,
            entry_time=_ist(bar.timestamp),
            entry_price=entry_price,
            stop_price=stop,
            target_price=target,
        ),
        None,
    )


def observe_bar(
    state: SessionState,
    bar: MarketBar,
    *,
    cost_model: PointCostModel,
    max_trades_per_day: int = 3,
    eod_cutoff: time = DEFAULT_EOD_CUTOFF,
) -> StepOutcome:
    """Advance one session by one complete observation. Returns the new state and what changed."""
    if max_trades_per_day < 1:
        raise InvalidPaperSignalError("max_trades_per_day must be >= 1")
    _require_complete_bars([bar])
    bar_ist = _ist(bar.timestamp)
    if bar_ist.date() != state.session_date:
        raise InvalidPaperSignalError(
            f"observation {bar.timestamp.isoformat()} is outside session {state.session_date}"
        )
    fingerprint, payload = observation_fingerprint(bar)
    if state.last_bar_time is not None:
        if bar.timestamp == state.last_bar_time:
            if state.last_bar_fingerprint is not None and fingerprint == state.last_bar_fingerprint:
                return StepOutcome(state=state, status=STATUS_DUPLICATE)
            raise _conflict(state, bar, fingerprint, payload)
        if bar.timestamp < state.last_bar_time:
            raise OutOfOrderObservationError(
                f"observation {bar.timestamp.isoformat()} is older than the last processed "
                f"{state.last_bar_time.isoformat()}; refused"
            )

    open_pos = state.open_position
    free_at = state.position_free_at
    closed_count = state.closed_count
    closed: PaperTradeResult | None = None
    opened: OpenPosition | None = None
    decisions: list[SignalDecision] = []
    remaining: list[PaperSignal] = []

    if open_pos is not None:
        result = _exit_on_bar(open_pos, bar, bar_ist, eod_cutoff, cost_model)
        if result is not None:
            closed = result
            open_pos = None
            free_at = result.exit_time
            closed_count += 1

    for signal in state.pending:
        if signal.signal_time > bar.timestamp:
            remaining.append(signal)
            continue
        # Same order of checks as simulate_paper_session.
        if open_pos is not None or (free_at is not None and signal.signal_time <= free_at):
            reason = REJECT_POSITION_OPEN
        elif closed_count >= max_trades_per_day:
            reason = REJECT_MAX_TRADES_PER_DAY
        elif bar_ist.time() >= eod_cutoff:
            reason = REJECT_AFTER_EOD_CUTOFF
        else:
            candidate, reason = _try_enter(signal, bar, state.session_date, cost_model)
            if candidate is not None:
                opened = candidate
                open_pos = candidate
                decisions.append(SignalDecision(signal, DECISION_ACCEPTED, REASON_ENTERED, bar.timestamp))
                # The simulator also checks the entry bar for exit, so a same-bar exit is possible.
                result = _exit_on_bar(open_pos, bar, bar_ist, eod_cutoff, cost_model)
                if result is not None:
                    closed = result
                    open_pos = None
                    free_at = result.exit_time
                    closed_count += 1
                continue
        decisions.append(SignalDecision(signal, DECISION_REJECTED, reason, bar.timestamp))

    new_state = SessionState(
        session_date=state.session_date,
        last_bar_time=bar.timestamp,
        pending=tuple(remaining),
        open_position=open_pos,
        position_free_at=free_at,
        closed_count=closed_count,
        last_bar_fingerprint=fingerprint,
        last_bar_payload=payload,
    )
    return StepOutcome(
        state=new_state,
        status=STATUS_PROCESSED,
        decisions=tuple(decisions),
        opened=opened,
        closed=closed,
    )


def finalize_session(
    state: SessionState,
    last_bar: MarketBar,
    *,
    cost_model: PointCostModel,
    max_trades_per_day: int = 3,
) -> StepOutcome:
    """End a session at its last processed observation, as the simulator does at data end.

    An open position closes at the last bar's close (DATA_END). A pending signal with no entry
    bar is rejected (NO_ENTRY_BAR). Nothing is invented: both rules use only processed data.
    """
    if state.last_bar_time is None or last_bar.timestamp != state.last_bar_time:
        raise InvalidPaperSignalError("finalize requires the last processed observation")
    fingerprint, payload = observation_fingerprint(last_bar)
    if state.last_bar_fingerprint is None or fingerprint != state.last_bar_fingerprint:
        raise _conflict(state, last_bar, fingerprint, payload)
    last_ist = _ist(last_bar.timestamp)
    closed: PaperTradeResult | None = None
    free_at = state.position_free_at
    closed_count = state.closed_count
    if state.open_position is not None:
        closed = _result(state.open_position, last_bar.close, EXIT_DATA_END, last_ist, cost_model)
        free_at = closed.exit_time
        closed_count += 1

    decisions: list[SignalDecision] = []
    for signal in state.pending:
        if free_at is not None and signal.signal_time <= free_at:
            reason = REJECT_POSITION_OPEN
        elif closed_count >= max_trades_per_day:
            reason = REJECT_MAX_TRADES_PER_DAY
        else:
            reason = REJECT_NO_ENTRY_BAR
        decisions.append(SignalDecision(signal, DECISION_REJECTED, reason, last_bar.timestamp))

    final = replace(
        state,
        pending=(),
        open_position=None,
        position_free_at=free_at,
        closed_count=closed_count,
    )
    return StepOutcome(state=final, status=STATUS_PROCESSED, decisions=tuple(decisions), closed=closed)


def run_incremental(
    session_date: date,
    signals: Sequence[PaperSignal],
    bars: Sequence[MarketBar],
    *,
    cost_model: PointCostModel,
    max_trades_per_day: int = 3,
    eod_cutoff: time = DEFAULT_EOD_CUTOFF,
) -> tuple[list[PaperTradeResult], list[SignalDecision]]:
    """Fold the step function over bars (used for tests and as a reference fold).

    Signals are registered before any bar is processed, which is valid because none of their
    entry bars has been processed yet.
    """
    state = SessionState(session_date=session_date)
    for signal in signals:
        state = register_signal(state, signal)
    results: list[PaperTradeResult] = []
    decisions: list[SignalDecision] = []
    for bar in bars:
        outcome = observe_bar(
            state, bar, cost_model=cost_model, max_trades_per_day=max_trades_per_day, eod_cutoff=eod_cutoff
        )
        state = outcome.state
        decisions.extend(outcome.decisions)
        if outcome.closed is not None:
            results.append(outcome.closed)
    if bars:
        outcome = finalize_session(state, bars[-1], cost_model=cost_model, max_trades_per_day=max_trades_per_day)
        decisions.extend(outcome.decisions)
        if outcome.closed is not None:
            results.append(outcome.closed)
    return results, decisions
