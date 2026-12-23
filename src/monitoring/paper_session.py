"""Controlled NIFTY shadow paper-session execution (L10.4.5 C1-C4).

Monitor and reconcile only: no signals are generated here and no positions are opened by this
module. It feeds completed NIFTY 1-minute bars from ``market_bars`` to the existing runner in
deterministic chronological order, through the existing feed gate.

Observation source and timing:
- ``market_bars`` rows for NIFTY, timeframe 1m, written by the collector. Only ``is_complete`` bars
  are passed on. Reading stops at the first incomplete bar, so a bar that completes later can never
  arrive behind a newer one.
- ``MarketBar.timestamp`` is the candle OPEN time, timezone-aware IST.
- Only bars inside the verified calendar session (open_at, close_at) are passed on.

Restart cursor: ``paper_runner_state.last_processed_bar_time`` and its fingerprint (migration 009),
written by the runner in the same transaction as the observation. On restart the cursor bar is
re-sent; the runner answers DUPLICATE when its fingerprint matches, and refuses on a conflict.

Gaps: missing candles are never filled. A gap between two processed bars (or between the session
open and the first bar) is recorded once as a RESOLVED DATA_QUALITY incident, keyed so that a repeat
writes nothing.

Finalisation: only after the existing end-of-session cutoff (``DEFAULT_EOD_CUTOFF``) and after the
calendar session close, with every committed bar processed first. A stopped process never finalises.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable

import psycopg
from psycopg.types.json import Jsonb

from src.market_data.models import MarketBar
from src.market_data.session import IST
from src.monitoring.db_target import ApprovedTarget, DbTargetError, verify_connection_identity
from src.paper_trading.daily_report import build_report, persist_final_report
from src.paper_trading.errors import (
    ObservationConflictError,
    OutOfOrderObservationError,
    PaperTradingPersistenceError,
    RunnerHaltedError,
)
from src.paper_trading.feed_gate import GatedOutcome
from src.paper_trading.incremental import STATUS_DUPLICATE
from src.paper_trading.models import DEFAULT_EOD_CUTOFF
from src.paper_trading.runner import PostgresPaperRunner

SYMBOL = "NIFTY"
EXCHANGE = "NSE"
TIMEFRAME = "1m"
BAR_DELTA = timedelta(minutes=1)
GAP_INCIDENT_KIND = "DATA_QUALITY"
GAP_INCIDENT_TYPE = "CANDLE_GAP"

# Outcomes of one step, or of a whole run.
STATUS_RUNNING = "RUNNING"                 # step finished; nothing blocked
STATUS_WAITING_FOR_FEED = "WAITING_FOR_FEED"  # gate refused; cursor not advanced
STATUS_HALTED_DATABASE = "HALTED_DATABASE"    # database failure; transaction aborted; cursor kept
STATUS_HALTED_INTEGRITY = "HALTED_INTEGRITY"  # conflict, out-of-order or runner refusal; needs review
STATUS_STOPPED_RESUMABLE = "STOPPED_RESUMABLE"  # graceful shutdown; session left ACTIVE
STATUS_FINALISED = "FINALISED"             # session completed at the cutoff
STATUS_NOT_DUE = "NOT_DUE"                 # finalisation requested before cutoff/close

_READ_BARS_SQL = """
SELECT bar_time, open, high, low, close, volume, volume_status, source, is_complete
FROM market_bars
WHERE symbol = %s AND timeframe = %s AND bar_time >= %s AND bar_time < %s
ORDER BY bar_time ASC
"""

_GAP_SQL = """
INSERT INTO paper_feed_incidents
    (incident_key, session_date, incident_kind, incident_type, started_at, resolved_at, status, details)
VALUES (%s, %s, %s, %s, %s, %s, 'RESOLVED', %s)
ON CONFLICT (incident_key) DO NOTHING
"""

_OTHER_SESSION_POSITIONS_SQL = """
SELECT count(*) FROM paper_positions
WHERE session_date <> %s AND state IN ('OPEN', 'RECONCILE_REQUIRED', 'ABANDONED')
"""


class _RolledBack(Exception):
    """Internal: leave one bar's transaction uncommitted and return ``status``."""

    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


class SessionRefused(Exception):
    """The session may not start or finalise. ``reason_code`` names the refusal; nothing is written."""

    def __init__(self, reason_code: str, message: str = ""):
        super().__init__(message or reason_code)
        self.reason_code = reason_code


@dataclass(frozen=True)
class SessionWindow:
    session_date: date
    open_at: datetime
    close_at: datetime
    eod_cutoff_at: datetime

    @property
    def finalise_not_before(self) -> datetime:
        return max(self.eod_cutoff_at, self.close_at)


def resolve_session_window(calendar, session_date: date, *, today: date) -> SessionWindow:
    """Validate a session date against the verified calendar and return its boundaries.

    Live sessions must be for today (IST); historical dates are accepted only by tests and dry runs,
    which pass their own ``today``. Unverified dates, weekends and holidays are refused.
    """
    if session_date != today:
        raise SessionRefused("SESSION_NOT_TODAY", "a live session must be for today's IST date")
    session = calendar.get_session(session_date)
    if not session.is_verified:
        raise SessionRefused("SESSION_UNVERIFIED", "the calendar does not verify this date")
    if not session.is_trading_day or session.open_at is None or session.close_at is None:
        raise SessionRefused("SESSION_NOT_TRADING", "not a verified trading session")
    return SessionWindow(
        session_date=session_date,
        open_at=session.open_at.astimezone(IST),
        close_at=session.close_at.astimezone(IST),
        eod_cutoff_at=datetime.combine(session_date, DEFAULT_EOD_CUTOFF, tzinfo=IST),
    )


def read_completed_bars(connection, window: SessionWindow, *, from_time: datetime | None) -> list[MarketBar]:
    """Complete NIFTY 1m bars in [max(from_time, open), close), ascending by open time.

    ``from_time`` is inclusive, so the cursor bar is returned on restart for the duplicate check.
    Reading stops at the first incomplete bar; it is never skipped.
    """
    lower = window.open_at if from_time is None else max(from_time, window.open_at)
    with connection.cursor() as cur:
        cur.execute(_READ_BARS_SQL, (SYMBOL, TIMEFRAME, lower, window.close_at))
        rows = cur.fetchall()
    bars: list[MarketBar] = []
    for bar_time, open_, high, low, close, volume, volume_status, source, is_complete in rows:
        if not is_complete:
            break
        bars.append(MarketBar(
            symbol=SYMBOL, exchange=EXCHANGE, timeframe=TIMEFRAME,
            timestamp=bar_time.astimezone(IST), open=open_, high=high, low=low, close=close,
            volume=int(volume), source=source, is_complete=True, volume_status=volume_status,
        ))
    return bars


def missing_interval(previous: datetime, current: datetime) -> tuple[datetime, datetime] | None:
    """The interval of candles missing between two processed bars, or None if contiguous."""
    expected = previous + BAR_DELTA
    if current > expected:
        return expected, current
    return None


def record_gap(connection, window: SessionWindow, start: datetime, end: datetime, *, after_bar: datetime | None) -> bool:
    """Record one missing interval as a RESOLVED DATA_QUALITY incident. Returns True if newly written."""
    key = f"{window.session_date.isoformat()}|{GAP_INCIDENT_TYPE}|{start.isoformat()}"
    details = {
        "missing_from": start.isoformat(),
        "next_available_bar": end.isoformat(),
        "after_bar": after_bar.isoformat() if after_bar else None,
        "missing_minutes": int((end - start) / BAR_DELTA),
        "action": "recorded; no candle was created or interpolated",
    }
    with connection.cursor() as cur:
        cur.execute(_GAP_SQL, (key, window.session_date, GAP_INCIDENT_KIND, GAP_INCIDENT_TYPE,
                               start, end, Jsonb(details)))
        return cur.rowcount == 1


@dataclass(frozen=True)
class StepResult:
    status: str
    processed: int
    gaps_recorded: int
    cursor: datetime | None


class PaperSession:
    """Drives one NIFTY session through the existing runner. Monitor and reconcile only."""

    def __init__(
        self,
        *,
        connection: psycopg.Connection,
        runner: PostgresPaperRunner,
        window: SessionWindow,
        clock: Callable[[], datetime],
        target: ApprovedTarget,
    ) -> None:
        # Invariant: the runner must write through the connection whose identity this session verifies.
        # Checked first, so a mismatch refuses with no database access at all.
        if getattr(runner, "connection", None) is not connection:
            raise SessionRefused(
                "RUNNER_CONNECTION_MISMATCH",
                "the runner writes through a different connection from the verified one; refused",
            )
        self._connection = connection
        self._runner = runner
        self._window = window
        self._clock = clock
        self._target = target
        self._identity_verified = False

    @property
    def window(self) -> SessionWindow:
        return self._window

    def cursor(self) -> datetime | None:
        state, _status = self._runner.load_state(self._window.session_date)
        return state.last_bar_time

    def verify_identity(self) -> None:
        """Read-only check that this connection is the approved target. Passes once; refuses with no write."""
        if self._identity_verified:
            return
        try:
            verify_connection_identity(self._connection, self._target)
        except DbTargetError as error:
            raise SessionRefused("IDENTITY_REFUSED", str(error)) from None
        self._identity_verified = True

    def preflight(self) -> None:
        """Refuse to start when another session's position is open or unresolved (preserved, not reset)."""
        self.verify_identity()
        with self._connection.cursor() as cur:
            cur.execute(_OTHER_SESSION_POSITIONS_SQL, (self._window.session_date,))
            if cur.fetchone()[0]:
                raise SessionRefused(
                    "OTHER_SESSION_POSITION_PRESERVED",
                    "another session has an open or unresolved position; it is preserved for review",
                )
        try:
            _state, status = self._runner.load_state(self._window.session_date)
        except RunnerHaltedError as error:
            raise SessionRefused("SESSION_HALTED_REVIEW", str(error)) from None
        if status == "COMPLETED":
            raise SessionRefused("SESSION_ALREADY_FINALISED", "this session is already completed")
        if status == "HALTED":
            raise SessionRefused("SESSION_HALTED_REVIEW", "this session is halted and needs review")

    def step(self) -> StepResult:
        """Process every complete bar after the cursor, in order, and stop at the first refusal."""
        try:
            self.verify_identity()
        except SessionRefused:
            return StepResult(STATUS_HALTED_INTEGRITY, 0, 0, None)
        try:
            cursor = self.cursor()
        except RunnerHaltedError:
            return StepResult(STATUS_HALTED_INTEGRITY, 0, 0, None)
        except psycopg.Error:
            return StepResult(STATUS_HALTED_DATABASE, 0, 0, None)
        bars = read_completed_bars(self._connection, self._window, from_time=cursor)
        previous = cursor if cursor is not None else self._window.open_at - BAR_DELTA
        processed = 0
        gaps = 0
        for bar in bars:
            is_cursor_bar = cursor is not None and bar.timestamp == cursor
            interval = None if is_cursor_bar else missing_interval(previous, bar.timestamp)
            gap_written = False
            # One transaction per bar: the gap record and the observation commit or roll back together.
            # The runner's own transaction nests as a savepoint on this connection.
            try:
                with self._connection.transaction():
                    if interval is not None:
                        gap_written = record_gap(self._connection, self._window, interval[0], interval[1],
                                                 after_bar=previous)
                    outcome = self._runner.process_observation(bar)
                    if (not isinstance(outcome, GatedOutcome) and outcome.status == STATUS_DUPLICATE
                            and not is_cursor_bar):
                        raise _RolledBack(STATUS_HALTED_INTEGRITY)
            except _RolledBack as stop:
                return StepResult(stop.status, processed, gaps, cursor)
            except PaperTradingPersistenceError:
                return StepResult(STATUS_HALTED_DATABASE, processed, gaps, cursor)
            except psycopg.Error:
                return StepResult(STATUS_HALTED_DATABASE, processed, gaps, cursor)
            except (ObservationConflictError, OutOfOrderObservationError, RunnerHaltedError):
                return StepResult(STATUS_HALTED_INTEGRITY, processed, gaps, cursor)
            if gap_written:
                gaps += 1
            if isinstance(outcome, GatedOutcome):
                return StepResult(STATUS_WAITING_FOR_FEED, processed, gaps, cursor)
            if outcome.status != STATUS_DUPLICATE:
                processed += 1
            previous = bar.timestamp
            cursor = bar.timestamp
        return StepResult(STATUS_RUNNING, processed, gaps, cursor)

    def finalise_if_due(self) -> str:
        """Finalise only after the cutoff and session close, with every committed bar processed first."""
        if self._clock() < self._window.finalise_not_before:
            return STATUS_NOT_DUE
        result = self.step()
        if result.status != STATUS_RUNNING:
            return result.status
        cursor = result.cursor
        if cursor is None:
            return STATUS_HALTED_INTEGRITY  # no observations: nothing to finalise against
        bars = read_completed_bars(self._connection, self._window, from_time=cursor)
        last = next((bar for bar in bars if bar.timestamp == cursor), None)
        if last is None:
            return STATUS_HALTED_INTEGRITY
        try:
            outcome = self._runner.finalize_session(self._window.session_date, last)
        except PaperTradingPersistenceError:
            return STATUS_HALTED_DATABASE
        except (ObservationConflictError, OutOfOrderObservationError, RunnerHaltedError):
            return STATUS_HALTED_INTEGRITY
        if isinstance(outcome, GatedOutcome):
            return STATUS_WAITING_FOR_FEED
        report = build_report(self._connection, self._window.session_date)
        if report.is_final:
            persist_final_report(self._connection, report)
        return STATUS_FINALISED

    def run(
        self,
        *,
        should_stop: Callable[[], bool],
        poll_seconds: float,
        sleep: Callable[[float], None],
        max_cycles: int | None = None,
    ) -> str:
        """Poll until finalised, halted, or asked to stop. A stop never finalises."""
        cycles = 0
        while True:
            if should_stop():
                return STATUS_STOPPED_RESUMABLE
            result = self.step()
            if result.status in (STATUS_HALTED_DATABASE, STATUS_HALTED_INTEGRITY):
                return result.status
            if self._clock() >= self._window.finalise_not_before:
                final = self.finalise_if_due()
                if final == STATUS_FINALISED:
                    return STATUS_FINALISED
                if final in (STATUS_HALTED_DATABASE, STATUS_HALTED_INTEGRITY):
                    return final
            cycles += 1
            if max_cycles is not None and cycles >= max_cycles:
                return STATUS_STOPPED_RESUMABLE
            sleep(poll_seconds)
