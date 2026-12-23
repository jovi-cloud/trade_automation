"""Restart-safe, persistent NIFTY index-point shadow runner (L10.4.1, feed gate added in L10.4.2).

The runner processes one complete observation at a time. The rules are in
``incremental.observe_bar``. This module loads state from PostgreSQL, asks the feed-health gate
whether it may act, applies one step, and writes its outputs.

Transaction design
- The connection must be in autocommit mode. The runner opens each unit of work with
  ``connection.transaction()``, so it is committed as a whole or not at all.
- Each observation is one transaction. It locks the session's row in paper_runner_state
  (SELECT ... FOR UPDATE), asks the feed gate, loads state, applies one step, writes decisions,
  positions, trades, events and incidents, and advances last_processed_bar_time. An exception
  anywhere rolls back all of it.
- No state is kept in memory between calls. Restart reloads state from the database, so the
  runner resumes from the last committed observation.
- Migration 007/008 triggers enforce the lifecycle. The runner writes ENTRY, EXIT,
  RECONCILE_REQUIRED and RECONCILED events in the same transaction as each position transition.

Feed-health gate (L10.4.2)
- With a gate, a blocked observation, finalise or signal registration writes nothing to the
  session's progress, decisions, trades or events. It records an incident (at most one open per
  session, kind and type), moves an OPEN position to RECONCILE_REQUIRED, and returns GatedOutcome
  (or raises FeedGateBlockedError for a registration). It never closes a position, never invents
  an observation, and never advances last_processed_bar_time.
- When the gate is healthy again, the first non-duplicate observation resolves the open
  incidents, returns RECONCILE_REQUIRED positions to OPEN (RECONCILED event), and is then
  processed normally. Exits in the gap come only from observed bars.
- Without a gate (``feed_gate=None``), behaviour is the L10.4.1 behaviour and decisions record
  feed_state NOT_INTEGRATED. Do not use an ungated runner for a paper session.

Duplicates and ordering
- An exact repeat of the last committed observation returns DUPLICATE and writes nothing.
- An observation older than the last committed one raises OutOfOrderObservationError and writes
  nothing. It is never applied silently.
- Missing minutes are not filled. They are simply absent, as in the simulator.

Points only. No orders. No rupee conversion. No monetary sizing (src.operational_risk is not used).
This module does not import monitoring, the Kite integration or the risk guard; the gate is injected.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Callable

import psycopg
from psycopg.types.json import Jsonb

from src.backtest.costs import PointCostModel
from src.market_data.models import MarketBar
from src.market_data.session import IST
from src.paper_trading.engine import _ist, _require_complete_bars
from src.paper_trading.errors import (
    FeedGateBlockedError,
    InvalidPaperSignalError,
    LateSignalError,
    PaperTradingPersistenceError,
    RunnerHaltedError,
)
from src.paper_trading.feed_gate import (
    STATUS_BLOCKED,
    FeedGate,
    FeedGateDecision,
    GatedOutcome,
)
from src.paper_trading.incremental import (
    STATUS_DUPLICATE,
    OpenPosition,
    SessionState,
    StepOutcome,
    finalize_session,
    observe_bar,
)
from src.paper_trading.instrument import CANONICAL_SYMBOL
from src.paper_trading.models import (
    DEFAULT_EOD_CUTOFF,
    UNIT_INDEX_POINTS,
    PaperSignal,
)
from src.paper_trading.repository import PostgresPaperTradeRepository

RUN_ACTIVE = "ACTIVE"
RUN_COMPLETED = "COMPLETED"
# Decisions and runner state carry this value only when the runner has no feed gate (L10.4.1 mode).
FEED_STATE_NOT_INTEGRATED = "NOT_INTEGRATED"

_SIGNAL_KEY = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")

_LOCK_SESSION_INSERT = """
INSERT INTO paper_runner_state (session_date, symbol) VALUES (%s, %s)
ON CONFLICT (session_date) DO NOTHING
"""
_LOCK_SESSION = """
SELECT last_processed_bar_time, run_status, last_observation_fingerprint, last_observation_payload
FROM paper_runner_state
WHERE session_date = %s FOR UPDATE
"""
_OTHER_SESSION_OPEN = """
SELECT count(*) FROM paper_positions
WHERE state IN ('OPEN', 'RECONCILE_REQUIRED') AND session_date <> %s
"""
_ABANDONED_IN_SESSION = """
SELECT count(*) FROM paper_positions WHERE session_date = %s AND state = 'ABANDONED'
"""
_RECONCILE_REQUIRED_IN_SESSION = """
SELECT count(*) FROM paper_positions WHERE session_date = %s AND state = 'RECONCILE_REQUIRED'
"""
_PENDING_SIGNALS = """
SELECT s.signal_key, s.direction, s.signal_time, s.stop_distance_points, s.target_distance_points
FROM paper_signals s
LEFT JOIN paper_signal_decisions d ON d.signal_key = s.signal_key
WHERE s.session_date = %s AND d.decision_id IS NULL
ORDER BY s.signal_time, s.signal_key
"""
_OPEN_POSITIONS = """
SELECT p.signal_key, p.direction, s.signal_time, p.entry_time,
       p.entry_price, p.stop_price, p.target_price
FROM paper_positions p
JOIN paper_signals s ON s.signal_key = p.signal_key
WHERE p.session_date = %s AND p.state IN ('OPEN', 'RECONCILE_REQUIRED')
"""
_CLOSED_STATS = """
SELECT count(*), max(closed_at) FROM paper_positions
WHERE session_date = %s AND state = 'CLOSED'
"""
_SIGNAL_CONTENT_HASH = """
SELECT content_hash FROM paper_signals WHERE signal_key = %s
"""
_INSERT_SIGNAL = """
INSERT INTO paper_signals (
    signal_key, symbol, session_date, direction, signal_time, registered_at,
    stop_distance_points, target_distance_points, content_hash, source
) VALUES (%s, %s, %s, %s, %s, NOW(), %s, %s, %s, %s)
"""
_INSERT_DECISION = """
INSERT INTO paper_signal_decisions (signal_key, observation_time, decision, reason_code, feed_state, details)
VALUES (%s, %s, %s, %s, %s, %s)
"""
_INSERT_POSITION = """
INSERT INTO paper_positions (
    signal_key, symbol, session_date, direction, state, entry_time, entry_price,
    stop_price, target_price, last_observation_time
) VALUES (%s, %s, %s, %s, 'OPEN', %s, %s, %s, %s, %s)
"""
_INSERT_EVENT = """
INSERT INTO paper_trade_events (event_key, signal_key, event_type, event_time, state_after, trade_id, details)
VALUES (%s, %s, %s, %s, %s, %s, %s)
"""
_CLOSE_POSITION = """
UPDATE paper_positions
SET state = 'CLOSED', closed_trade_id = %s, closed_at = %s, updated_at = NOW()
WHERE signal_key = %s AND state = 'OPEN'
"""
_TOUCH_POSITION = """
UPDATE paper_positions SET last_observation_time = %s, updated_at = NOW()
WHERE signal_key = %s AND state = 'OPEN'
"""
_ADVANCE_RUNNER = """
UPDATE paper_runner_state
SET last_processed_bar_time = %s, run_status = %s,
    last_observation_fingerprint = %s, last_observation_payload = %s, updated_at = NOW()
WHERE session_date = %s
"""
_OPEN_POSITIONS_IN_SESSION = """
SELECT signal_key FROM paper_positions WHERE session_date = %s AND state = 'OPEN' ORDER BY signal_key
"""
_MARK_RECONCILE_REQUIRED = """
UPDATE paper_positions SET state = 'RECONCILE_REQUIRED', updated_at = NOW()
WHERE signal_key = %s AND state = 'OPEN'
"""
_RETURN_TO_OPEN = """
UPDATE paper_positions SET state = 'OPEN', updated_at = NOW()
WHERE session_date = %s AND state = 'RECONCILE_REQUIRED'
RETURNING signal_key
"""
_INSERT_INCIDENT = """
INSERT INTO paper_feed_incidents (incident_key, session_date, incident_kind, incident_type, started_at, status, details)
VALUES (%s, %s, %s, %s, %s, 'OPEN', %s)
ON CONFLICT DO NOTHING
"""
_OPEN_INCIDENT_ID = """
SELECT incident_id FROM paper_feed_incidents
WHERE session_date = %s AND incident_kind = %s AND incident_type = %s AND status = 'OPEN'
"""
_RESOLVE_INCIDENTS = """
UPDATE paper_feed_incidents
SET status = 'RESOLVED', resolved_at = GREATEST(%s, started_at),
    details = COALESCE(details, '{}'::jsonb) || %s::jsonb
WHERE session_date = %s AND status = 'OPEN'
"""
_RUNNER_STATE_BLOCKED = """
UPDATE paper_runner_state
SET feed_state = %s,
    reconciliation_state = CASE WHEN %s THEN 'RECONCILE_REQUIRED' ELSE reconciliation_state END,
    updated_at = NOW()
WHERE session_date = %s
"""
_RUNNER_STATE_HEALTHY = """
UPDATE paper_runner_state
SET feed_state = %s,
    reconciliation_state = CASE WHEN %s THEN 'RECONCILED' ELSE reconciliation_state END,
    updated_at = NOW()
WHERE session_date = %s
"""


def _content_hash(signal: PaperSignal) -> str:
    """Identity of a signal's content within a session (CHAR(64) column)."""
    text = "|".join(
        (
            signal.session_date.isoformat(),
            signal.direction,
            signal.signal_time.astimezone(timezone.utc).isoformat(),
            str(Decimal(signal.stop_distance_points).normalize()),
            str(Decimal(signal.target_distance_points).normalize()),
        )
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_key(signal_id: str) -> None:
    if not _SIGNAL_KEY.fullmatch(signal_id):
        raise InvalidPaperSignalError(
            f"signal_id {signal_id!r} must be 1-128 characters of letters, digits, '_', '.', '-'"
        )


def _default_clock() -> datetime:
    return datetime.now(IST)


class PostgresPaperRunner:
    """Persistent incremental runner. Owns its transactions; the connection must be autocommit."""

    def __init__(
        self,
        connection: psycopg.Connection,
        *,
        cost_model: PointCostModel | None = None,
        max_trades_per_day: int = 3,
        eod_cutoff=DEFAULT_EOD_CUTOFF,
        fault_hook: Callable[[str], None] | None = None,
        feed_gate: FeedGate | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not connection.autocommit:
            raise InvalidPaperSignalError(
                "PostgresPaperRunner needs an autocommit connection: it opens its own transactions"
            )
        self._connection = connection
        self._cost = cost_model or PointCostModel()
        self._max_trades = max_trades_per_day
        self._eod_cutoff = eod_cutoff
        self._repo = PostgresPaperTradeRepository(connection)
        self._fault = fault_hook or (lambda point: None)
        self._gate = feed_gate
        self._clock = clock or _default_clock

    @property
    def connection(self) -> psycopg.Connection:
        """The one connection every persistent write of this runner uses (read-only access)."""
        return self._connection

    # ------------------------------------------------------------------ public API

    def register_signal(self, signal: PaperSignal) -> bool:
        """Persist a new signal. Return False if the identical signal is already stored.

        Refused if the session has already processed the signal's entry bar, if the session
        is no longer active, or (with a feed gate) if the feed gate blocks. A gate block records
        its incident, then raises FeedGateBlockedError.
        """
        _check_key(signal.signal_id)
        digest = _content_hash(signal)
        blocked: FeedGateDecision | None = None
        result = False
        try:
            with self._connection.transaction():
                with self._connection.cursor() as cur:
                    last, status, _, _ = self._lock_session(cur, signal.session_date)
                    if status != RUN_ACTIVE:
                        raise RunnerHaltedError(f"session {signal.session_date} is {status}; no new signals")
                    if last is not None and signal.signal_time <= last:
                        raise LateSignalError(
                            f"signal {signal.signal_id} is not after the last processed "
                            f"observation {last.isoformat()}"
                        )
                    decision, now = self._assess(signal.signal_time)
                    if decision is not None and not decision.healthy:
                        self._block(cur, signal.session_date, signal.signal_time, decision, now)
                        blocked = decision
                    else:
                        cur.execute(_SIGNAL_CONTENT_HASH, (signal.signal_id,))
                        row = cur.fetchone()
                        if row is not None:
                            if row[0] != digest:
                                raise PaperTradingPersistenceError(
                                    f"signal_id {signal.signal_id} already exists with different content"
                                )
                            result = False
                        else:
                            cur.execute(
                                _INSERT_SIGNAL,
                                (
                                    signal.signal_id, CANONICAL_SYMBOL, signal.session_date, signal.direction,
                                    signal.signal_time, signal.stop_distance_points, signal.target_distance_points,
                                    digest, "paper_runner",
                                ),
                            )
                            result = True
        except psycopg.Error as exc:
            raise PaperTradingPersistenceError(f"failed to register signal: {exc}") from exc
        if blocked is not None:
            raise FeedGateBlockedError(
                f"signal {signal.signal_id} refused by the feed gate: {blocked.reason_code}",
                reason_code=blocked.reason_code,
            )
        return result

    def process_observation(self, bar: MarketBar) -> StepOutcome | GatedOutcome:
        """Apply one complete observation, atomically. Return the step outcome, or a GatedOutcome."""
        _require_complete_bars([bar])
        session = _ist(bar.timestamp).date()
        try:
            with self._connection.transaction():
                with self._connection.cursor() as cur:
                    last, status, fingerprint, payload = self._lock_session(cur, session)
                    if status != RUN_ACTIVE:
                        raise RunnerHaltedError(f"session {session} is {status}; observation refused")
                    decision, now = self._assess(bar.timestamp)
                    if decision is not None and not decision.healthy:
                        return self._block(cur, session, bar.timestamp, decision, now)
                    state = self._load_state(
                        cur, session, last, fingerprint, payload, reconcile_ok=decision is not None
                    )
                    outcome = observe_bar(
                        state, bar, cost_model=self._cost,
                        max_trades_per_day=self._max_trades, eod_cutoff=self._eod_cutoff,
                    )
                    if outcome.status == STATUS_DUPLICATE:
                        return outcome
                    if decision is not None:
                        self._recover(cur, session, bar.timestamp, now, decision)
                    self._fault("after_observe")
                    self._persist(cur, session, outcome, bar.timestamp, RUN_ACTIVE, _feed_state(decision))
                    return outcome
        except psycopg.Error as exc:
            raise PaperTradingPersistenceError(f"failed to process observation: {exc}") from exc

    def finalize_session(self, session_date: date, last_bar: MarketBar) -> StepOutcome | GatedOutcome:
        """End a session at its last processed observation (data-end rules; no invented data)."""
        _require_complete_bars([last_bar])
        if _ist(last_bar.timestamp).date() != session_date:
            raise InvalidPaperSignalError("last bar is not in the session being finalised")
        try:
            with self._connection.transaction():
                with self._connection.cursor() as cur:
                    last, status, fingerprint, payload = self._lock_session(cur, session_date)
                    if status != RUN_ACTIVE:
                        raise RunnerHaltedError(f"session {session_date} is already {status}")
                    if last is None or last != last_bar.timestamp:
                        raise InvalidPaperSignalError(
                            "finalize requires the last committed observation of the session"
                        )
                    decision, now = self._assess(last_bar.timestamp)
                    if decision is not None and not decision.healthy:
                        return self._block(cur, session_date, last_bar.timestamp, decision, now)
                    state = self._load_state(
                        cur, session_date, last, fingerprint, payload, reconcile_ok=decision is not None
                    )
                    outcome = finalize_session(
                        state, last_bar, cost_model=self._cost, max_trades_per_day=self._max_trades
                    )
                    if decision is not None:
                        self._recover(cur, session_date, last_bar.timestamp, now, decision)
                    self._fault("after_finalize")
                    self._persist(cur, session_date, outcome, last_bar.timestamp, RUN_COMPLETED, _feed_state(decision))
                    return outcome
        except psycopg.Error as exc:
            raise PaperTradingPersistenceError(f"failed to finalise session: {exc}") from exc

    def load_state(self, session_date: date) -> tuple[SessionState, str | None]:
        """Read-only view of a session: (state, run_status). Does not lock."""
        with self._connection.cursor() as cur:
            cur.execute("SELECT last_processed_bar_time, run_status, last_observation_fingerprint, "
                        "last_observation_payload FROM paper_runner_state WHERE session_date = %s", (session_date,))
            row = cur.fetchone()
            if row is None:
                return self._load_state(cur, session_date, None, None, None, reconcile_ok=True), None
            return self._load_state(cur, session_date, row[0], row[2], row[3], reconcile_ok=True), row[1]

    # ------------------------------------------------------------------ feed gate

    def _assess(self, observation_time: datetime) -> tuple[FeedGateDecision | None, datetime]:
        now = self._clock()
        if self._gate is None:
            return None, now
        return self._gate.assess(observation_time=observation_time, now=now), now

    def _block(self, cur, session_date: date, observation_time: datetime,
               decision: FeedGateDecision, now: datetime) -> GatedOutcome:
        """Record a blocked condition. Keep incidents auditable; preserve any open position."""
        incident_id = None
        if decision.incident_kind is not None:
            details = Jsonb({
                "reason_code": decision.reason_code,
                "detail": decision.detail,
                "feed_state": decision.feed_state,
                "observation_time": observation_time.isoformat(),
            })
            key = f"{session_date.isoformat()}|{decision.incident_kind}|{decision.incident_type}|{now.isoformat()}"
            cur.execute(_INSERT_INCIDENT, (key, session_date, decision.incident_kind,
                                           decision.incident_type, now, details))
            cur.execute(_OPEN_INCIDENT_ID, (session_date, decision.incident_kind, decision.incident_type))
            incident_id = cur.fetchone()[0]

        cur.execute(_OPEN_POSITIONS_IN_SESSION, (session_date,))
        open_signals = [row[0] for row in cur.fetchall()]
        for signal_key in open_signals:
            cur.execute(_MARK_RECONCILE_REQUIRED, (signal_key,))
            if cur.rowcount != 1:
                raise PaperTradingPersistenceError(f"position {signal_key} changed while being marked")
            marker = incident_id if incident_id is not None else observation_time.isoformat()
            cur.execute(
                _INSERT_EVENT,
                (
                    f"{signal_key}|RECONCILE_REQUIRED|{marker}", signal_key, "RECONCILE_REQUIRED",
                    observation_time, "RECONCILE_REQUIRED", None,
                    Jsonb({"reason_code": decision.reason_code, "incident_id": incident_id,
                           "position_preserved": True}),
                ),
            )
        cur.execute(_RUNNER_STATE_BLOCKED, (decision.reason_code, bool(open_signals), session_date))
        return GatedOutcome(
            status=STATUS_BLOCKED,
            observation_time=observation_time,
            reason_code=decision.reason_code,
            detail=decision.detail,
        )

    def _recover(self, cur, session_date: date, observation_time: datetime,
                 now: datetime, decision: FeedGateDecision) -> None:
        """Gate is healthy: resolve open incidents and return RECONCILE_REQUIRED positions to OPEN."""
        cur.execute(_RESOLVE_INCIDENTS, (
            now,
            Jsonb({"resolution": "FEED_HEALTH_RESTORED", "resolved_at_observation": observation_time.isoformat()}),
            session_date,
        ))
        cur.execute(_RETURN_TO_OPEN, (session_date,))
        returned = [row[0] for row in cur.fetchall()]
        for signal_key in returned:
            cur.execute(
                _INSERT_EVENT,
                (
                    f"{signal_key}|RECONCILED|{observation_time.isoformat()}", signal_key, "RECONCILED",
                    observation_time, "OPEN", None,
                    Jsonb({"feed_state": decision.feed_state, "position_preserved": True}),
                ),
            )
        cur.execute(_RUNNER_STATE_HEALTHY, (decision.feed_state, bool(returned), session_date))

    # ------------------------------------------------------------------ internals

    def _lock_session(self, cur, session_date: date):
        cur.execute(_LOCK_SESSION_INSERT, (session_date, CANONICAL_SYMBOL))
        cur.execute(_LOCK_SESSION, (session_date,))
        row = cur.fetchone()
        return row[0], row[1], row[2], row[3]

    def _load_state(self, cur, session_date: date, last: datetime | None,
                    fingerprint: str | None, payload: dict | None, *, reconcile_ok: bool) -> SessionState:
        """Load a session's state. RECONCILE_REQUIRED positions halt unless the feed gate is healthy
        (``reconcile_ok``), in which case they are loaded as open and returned to OPEN on recovery.
        """
        cur.execute(_OTHER_SESSION_OPEN, (session_date,))
        if cur.fetchone()[0]:
            raise RunnerHaltedError("another session has an open position; finalise that session first")
        cur.execute(_ABANDONED_IN_SESSION, (session_date,))
        if cur.fetchone()[0]:
            raise RunnerHaltedError(f"session {session_date} has an ABANDONED position; recovery is required")
        if not reconcile_ok:
            cur.execute(_RECONCILE_REQUIRED_IN_SESSION, (session_date,))
            if cur.fetchone()[0]:
                raise RunnerHaltedError(
                    f"session {session_date} has a RECONCILE_REQUIRED position; recovery is required"
                )
        cur.execute(_PENDING_SIGNALS, (session_date,))
        pending = tuple(
            PaperSignal(
                signal_id=row[0], session_date=session_date, direction=row[1], signal_time=row[2],
                stop_distance_points=row[3], target_distance_points=row[4],
            )
            for row in cur.fetchall()
        )
        cur.execute(_OPEN_POSITIONS, (session_date,))
        rows = cur.fetchall()
        if len(rows) > 1:
            raise RunnerHaltedError(f"session {session_date} has {len(rows)} open positions; refused")
        open_position = None
        if rows:
            row = rows[0]
            open_position = OpenPosition(
                signal_id=row[0], session_date=session_date, direction=row[1], signal_time=row[2],
                entry_time=row[3], entry_price=row[4], stop_price=row[5], target_price=row[6],
            )
        cur.execute(_CLOSED_STATS, (session_date,))
        closed_count, free_at = cur.fetchone()
        return SessionState(
            session_date=session_date,
            last_bar_time=last,
            pending=pending,
            open_position=open_position,
            position_free_at=free_at,
            closed_count=closed_count,
            last_bar_fingerprint=fingerprint,
            last_bar_payload=payload,
        )

    def _persist(self, cur, session_date: date, outcome: StepOutcome, observed_at: datetime,
                 run_status: str, feed_state: str) -> None:
        for decision in outcome.decisions:
            cur.execute(
                _INSERT_DECISION,
                (
                    decision.signal.signal_id, decision.observation_time, decision.decision,
                    decision.reason_code, feed_state, None,
                ),
            )
        if outcome.opened is not None:
            position = outcome.opened
            cur.execute(
                _INSERT_POSITION,
                (
                    position.signal_id, CANONICAL_SYMBOL, session_date, position.direction,
                    position.entry_time, position.entry_price, position.stop_price,
                    position.target_price, position.entry_time,
                ),
            )
            cur.execute(
                _INSERT_EVENT,
                (
                    f"{position.signal_id}|ENTRY|1", position.signal_id, "ENTRY", position.entry_time,
                    "OPEN", None,
                    Jsonb({"unit": UNIT_INDEX_POINTS, "entry_price": str(position.entry_price),
                           "stop_price": str(position.stop_price), "target_price": str(position.target_price)}),
                ),
            )
            self._fault("after_entry")
        if outcome.closed is not None:
            trade = outcome.closed
            trade_id = self._repo.record_result_id(trade)
            if trade_id is None:
                raise PaperTradingPersistenceError(f"shadow trade already stored for {trade.signal_id}")
            cur.execute(
                _INSERT_EVENT,
                (
                    f"{trade.signal_id}|EXIT|1", trade.signal_id, "EXIT", trade.exit_time, "CLOSED", trade_id,
                    Jsonb({"unit": UNIT_INDEX_POINTS, "exit_price": str(trade.exit_price),
                           "exit_reason": trade.exit_reason, "net_points": str(trade.net_points)}),
                ),
            )
            self._fault("after_exit")
            cur.execute(_CLOSE_POSITION, (trade_id, trade.exit_time, trade.signal_id))
            if cur.rowcount != 1:
                raise PaperTradingPersistenceError(f"no OPEN position to close for {trade.signal_id}")
        elif outcome.state.open_position is not None:
            cur.execute(_TOUCH_POSITION, (observed_at, outcome.state.open_position.signal_id))
            if cur.rowcount != 1:
                raise PaperTradingPersistenceError("open position missing while touching observation")
        self._fault("before_runner_advance")
        cur.execute(
            _ADVANCE_RUNNER,
            (
                observed_at, run_status,
                outcome.state.last_bar_fingerprint,
                Jsonb(outcome.state.last_bar_payload) if outcome.state.last_bar_payload is not None else None,
                session_date,
            ),
        )
        if cur.rowcount != 1:
            raise PaperTradingPersistenceError(f"runner state missing for {session_date}")


def _feed_state(decision: FeedGateDecision | None) -> str:
    return FEED_STATE_NOT_INTEGRATED if decision is None else decision.feed_state
