"""PostgreSQL repository for trade_signals, trades, and trade_events."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import json
from typing import Any

import psycopg

from src.trade_journal.errors import (
    InvalidJournalInputError,
    InvalidLifecycleTransitionError,
    JournalNotFoundError,
    JournalPersistenceError,
)
from src.trade_journal.models import (
    CANCELLED,
    FAILED,
    IST,
    JOURNALED,
    PAPER_ENTRY,
    PAPER_EXIT,
    VALID_DIRECTIONS,
    VALID_LIFECYCLE_STATES,
    VALID_SIGNAL_STATUSES,
    VALID_TRADE_STATUSES,
    DailyTradeSummary,
    TradeEventRecord,
    TradeRecord,
    TradeSignalRecord,
    require_aware_datetime,
    require_decimal,
    validate_lifecycle_transition,
)


def _json_dumps(value: dict[str, Any] | None) -> str | None:
    if value is None:
        return None
    return json.dumps(value, sort_keys=True, default=str)


def _as_dict(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        return dict(json.loads(value))
    return dict(value)


def _row_to_signal(row: tuple[Any, ...]) -> TradeSignalRecord:
    return TradeSignalRecord(
        signal_id=int(row[0]),
        created_at=row[1],
        symbol=row[2],
        timeframe=row[3],
        direction=row[4],
        setup_name=row[5],
        entry_price=row[6],
        stop_price=row[7],
        target_price=row[8],
        status=row[9],
        human_approved=bool(row[10]),
        rationale=row[11],
        agent_run_id=row[12],
        idempotency_key=row[13],
        session_date=row[14],
        metadata=_as_dict(row[15]),
    )


def _row_to_trade(row: tuple[Any, ...]) -> TradeRecord:
    return TradeRecord(
        trade_id=int(row[0]),
        signal_id=row[1],
        client_trade_id=row[2],
        symbol=row[3],
        direction=row[4],
        quantity=int(row[5]),
        entry_time=row[6],
        entry_price=row[7],
        stop_price=row[8],
        target_price=row[9],
        exit_time=row[10],
        exit_price=row[11],
        gross_pnl=row[12],
        total_costs=row[13],
        net_pnl=row[14],
        status=row[15],
        lifecycle_state=row[16],
        session_date=row[17],
        risk_at_entry=row[18],
        setup_name=row[19],
        rationale=row[20],
        is_paper=bool(row[21]),
        created_at=row[22],
        updated_at=row[23],
        metadata=_as_dict(row[24]),
    )


def _row_to_event(row: tuple[Any, ...]) -> TradeEventRecord:
    return TradeEventRecord(
        event_id=int(row[0]),
        trade_id=int(row[1]),
        event_time=row[2],
        event_type=row[3],
        event_price=row[4],
        lifecycle_state=row[5],
        idempotency_key=row[6],
        details=_as_dict(row[7]),
    )


_SIGNAL_COLUMNS = """
    signal_id, created_at, symbol, timeframe, direction, setup_name,
    entry_price, stop_price, target_price, status, human_approved,
    rationale, agent_run_id, idempotency_key, session_date, metadata
"""

_TRADE_COLUMNS = """
    trade_id, signal_id, client_trade_id, symbol, direction, quantity,
    entry_time, entry_price, stop_price, target_price, exit_time, exit_price,
    gross_pnl, total_costs, net_pnl, status, lifecycle_state, session_date,
    risk_at_entry, setup_name, rationale, is_paper, created_at, updated_at, metadata
"""

_EVENT_COLUMNS = """
    event_id, trade_id, event_time, event_type, event_price,
    lifecycle_state, idempotency_key, details
"""


class PostgresTradeJournalRepository:
    """Transactional PostgreSQL repository for signals, paper trades, and events."""

    def create_signal(
        self,
        conn: psycopg.Connection[Any],
        *,
        symbol: str,
        direction: str,
        timeframe: str = "5m",
        setup_name: str | None = None,
        entry_price: Decimal | int | str | None = None,
        stop_price: Decimal | int | str | None = None,
        target_price: Decimal | int | str | None = None,
        status: str = "READY",
        human_approved: bool = False,
        rationale: str | None = None,
        agent_run_id: int | None = None,
        idempotency_key: str | None = None,
        session_date: date | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> TradeSignalRecord:
        """Create a trade_signals row (idempotent when idempotency_key is provided)."""
        if direction not in VALID_DIRECTIONS:
            raise InvalidJournalInputError(f"Invalid direction: {direction!r}")
        if status not in VALID_SIGNAL_STATUSES:
            raise InvalidJournalInputError(f"Invalid signal status: {status!r}")
        entry_dec = require_decimal(entry_price, "entry_price", allow_none=True)
        stop_dec = require_decimal(stop_price, "stop_price", allow_none=True)
        target_dec = require_decimal(target_price, "target_price", allow_none=True)

        try:
            with conn.cursor() as cur:
                if idempotency_key is not None:
                    cur.execute(
                        f"SELECT {_SIGNAL_COLUMNS} FROM trade_signals WHERE idempotency_key = %s",
                        (idempotency_key,),
                    )
                    existing = cur.fetchone()
                    if existing is not None:
                        return _row_to_signal(existing)

                cur.execute(
                    f"""
                    INSERT INTO trade_signals (
                        symbol, timeframe, direction, setup_name,
                        entry_price, stop_price, target_price, status,
                        human_approved, rationale, agent_run_id,
                        idempotency_key, session_date, metadata
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    RETURNING {_SIGNAL_COLUMNS}
                    """,
                    (
                        symbol,
                        timeframe,
                        direction,
                        setup_name,
                        entry_dec,
                        stop_dec,
                        target_dec,
                        status,
                        human_approved,
                        rationale,
                        agent_run_id,
                        idempotency_key,
                        session_date,
                        _json_dumps(metadata),
                    ),
                )
                row = cur.fetchone()
                if row is None:
                    raise JournalPersistenceError("Failed to insert trade_signals row")
                return _row_to_signal(row)
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error creating signal: {exc}") from exc

    def get_signal(self, conn: psycopg.Connection[Any], signal_id: int) -> TradeSignalRecord:
        """Retrieve a trade_signals row by primary key."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_SIGNAL_COLUMNS} FROM trade_signals WHERE signal_id = %s",
                    (signal_id,),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error reading signal: {exc}") from exc
        if row is None:
            raise JournalNotFoundError(f"Signal {signal_id} not found")
        return _row_to_signal(row)

    def update_signal_status(
        self,
        conn: psycopg.Connection[Any],
        signal_id: int,
        status: str,
        *,
        human_approved: bool | None = None,
    ) -> TradeSignalRecord:
        """Update status (and optionally human_approved) on an existing trade signal."""
        if status not in VALID_SIGNAL_STATUSES:
            raise InvalidJournalInputError(f"Invalid signal status: {status!r}")
        try:
            with conn.cursor() as cur:
                if human_approved is None:
                    cur.execute(
                        f"""
                        UPDATE trade_signals
                        SET status = %s
                        WHERE signal_id = %s
                        RETURNING {_SIGNAL_COLUMNS}
                        """,
                        (status, signal_id),
                    )
                else:
                    cur.execute(
                        f"""
                        UPDATE trade_signals
                        SET status = %s, human_approved = %s
                        WHERE signal_id = %s
                        RETURNING {_SIGNAL_COLUMNS}
                        """,
                        (status, human_approved, signal_id),
                    )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error updating signal: {exc}") from exc
        if row is None:
            raise JournalNotFoundError(f"Signal {signal_id} not found")
        return _row_to_signal(row)

    def create_trade(
        self,
        conn: psycopg.Connection[Any],
        *,
        symbol: str,
        direction: str,
        quantity: int,
        entry_time: datetime,
        entry_price: Decimal | int | str,
        stop_price: Decimal | int | str | None = None,
        target_price: Decimal | int | str | None = None,
        signal_id: int | None = None,
        client_trade_id: str | None = None,
        session_date: date | None = None,
        risk_at_entry: Decimal | int | str | None = None,
        setup_name: str | None = None,
        rationale: str | None = None,
        lifecycle_state: str = PAPER_ENTRY,
        is_paper: bool = True,
        metadata: dict[str, Any] | None = None,
    ) -> TradeRecord:
        """Create a paper/live trade row (idempotent when client_trade_id is given)."""
        if direction not in VALID_DIRECTIONS:
            raise InvalidJournalInputError(f"Invalid direction: {direction!r}")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise InvalidJournalInputError("quantity must be a positive integer")
        if lifecycle_state not in VALID_LIFECYCLE_STATES:
            raise InvalidJournalInputError(f"Invalid lifecycle_state: {lifecycle_state!r}")

        aware_entry = require_aware_datetime(entry_time, "entry_time")
        entry_dec = require_decimal(entry_price, "entry_price")
        stop_dec = require_decimal(stop_price, "stop_price", allow_none=True)
        target_dec = require_decimal(target_price, "target_price", allow_none=True)
        risk_dec = require_decimal(risk_at_entry, "risk_at_entry", allow_none=True)
        resolved_session_date = session_date or aware_entry.astimezone(IST).date()

        try:
            with conn.cursor() as cur:
                if client_trade_id is not None:
                    cur.execute(
                        f"SELECT {_TRADE_COLUMNS} FROM trades WHERE client_trade_id = %s",
                        (client_trade_id,),
                    )
                    existing = cur.fetchone()
                    if existing is not None:
                        return _row_to_trade(existing)

                cur.execute(
                    f"""
                    INSERT INTO trades (
                        signal_id, client_trade_id, symbol, direction, quantity,
                        entry_time, entry_price, stop_price, target_price,
                        status, lifecycle_state, session_date, risk_at_entry,
                        setup_name, rationale, is_paper, metadata
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        'OPEN', %s, %s, %s,
                        %s, %s, %s, %s::jsonb
                    )
                    RETURNING {_TRADE_COLUMNS}
                    """,
                    (
                        signal_id,
                        client_trade_id,
                        symbol,
                        direction,
                        quantity,
                        aware_entry,
                        entry_dec,
                        stop_dec,
                        target_dec,
                        lifecycle_state,
                        resolved_session_date,
                        risk_dec,
                        setup_name,
                        rationale,
                        is_paper,
                        _json_dumps(metadata),
                    ),
                )
                row = cur.fetchone()
                if row is None:
                    raise JournalPersistenceError("Failed to insert trades row")
                return _row_to_trade(row)
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error creating trade: {exc}") from exc

    def get_trade(self, conn: psycopg.Connection[Any], trade_id: int) -> TradeRecord:
        """Retrieve a trade by trade_id."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_TRADE_COLUMNS} FROM trades WHERE trade_id = %s",
                    (trade_id,),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error reading trade: {exc}") from exc
        if row is None:
            raise JournalNotFoundError(f"Trade {trade_id} not found")
        return _row_to_trade(row)

    def get_trade_by_client_id(
        self, conn: psycopg.Connection[Any], client_trade_id: str
    ) -> TradeRecord | None:
        """Retrieve a trade by client_trade_id, or None if not found."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_TRADE_COLUMNS} FROM trades WHERE client_trade_id = %s",
                    (client_trade_id,),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error reading trade: {exc}") from exc
        return _row_to_trade(row) if row is not None else None

    def record_trade_event(
        self,
        conn: psycopg.Connection[Any],
        *,
        trade_id: int,
        event_type: str,
        event_time: datetime,
        event_price: Decimal | int | str | None = None,
        lifecycle_state: str | None = None,
        idempotency_key: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> TradeEventRecord:
        """Append an auditable event to trade_events (idempotent on idempotency_key)."""
        aware_time = require_aware_datetime(event_time, "event_time")
        price_dec = require_decimal(event_price, "event_price", allow_none=True)
        if lifecycle_state is not None and lifecycle_state not in VALID_LIFECYCLE_STATES:
            raise InvalidJournalInputError(f"Invalid lifecycle_state: {lifecycle_state!r}")

        try:
            with conn.cursor() as cur:
                if idempotency_key is not None:
                    cur.execute(
                        f"SELECT {_EVENT_COLUMNS} FROM trade_events WHERE idempotency_key = %s",
                        (idempotency_key,),
                    )
                    existing = cur.fetchone()
                    if existing is not None:
                        return _row_to_event(existing)

                cur.execute(
                    f"""
                    INSERT INTO trade_events (
                        trade_id, event_time, event_type, event_price,
                        lifecycle_state, idempotency_key, details
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                    RETURNING {_EVENT_COLUMNS}
                    """,
                    (
                        trade_id,
                        aware_time,
                        event_type,
                        price_dec,
                        lifecycle_state,
                        idempotency_key,
                        _json_dumps(details),
                    ),
                )
                row = cur.fetchone()
                if row is None:
                    raise JournalPersistenceError("Failed to insert trade_events row")
                return _row_to_event(row)
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error recording trade event: {exc}") from exc

    def record_entry(
        self,
        conn: psycopg.Connection[Any],
        *,
        trade_id: int,
        entry_time: datetime,
        entry_price: Decimal | int | str,
        idempotency_key: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> TradeEventRecord:
        """Record a PAPER_ENTRY audit event for an existing trade."""
        return self.record_trade_event(
            conn,
            trade_id=trade_id,
            event_type="PAPER_ENTRY",
            event_time=entry_time,
            event_price=entry_price,
            lifecycle_state=PAPER_ENTRY,
            idempotency_key=idempotency_key,
            details=details,
        )

    def record_exit(
        self,
        conn: psycopg.Connection[Any],
        *,
        trade_id: int,
        exit_time: datetime,
        exit_price: Decimal | int | str,
        gross_pnl: Decimal | int | str,
        total_costs: Decimal | int | str,
        idempotency_key: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> TradeRecord:
        """Close an OPEN trade, compute net_pnl = gross_pnl - total_costs, and append PAPER_EXIT event."""
        aware_exit = require_aware_datetime(exit_time, "exit_time")
        exit_dec = require_decimal(exit_price, "exit_price")
        gross_dec = require_decimal(gross_pnl, "gross_pnl")
        costs_dec = require_decimal(total_costs, "total_costs")
        if costs_dec < 0:
            raise InvalidJournalInputError("total_costs cannot be negative")
        net_dec = gross_dec - costs_dec

        try:
            with conn.cursor() as cur:
                if idempotency_key is not None:
                    cur.execute(
                        f"SELECT {_EVENT_COLUMNS} FROM trade_events WHERE idempotency_key = %s",
                        (idempotency_key,),
                    )
                    if cur.fetchone() is not None:
                        return self.get_trade(conn, trade_id)

                cur.execute(
                    f"SELECT {_TRADE_COLUMNS} FROM trades WHERE trade_id = %s FOR UPDATE",
                    (trade_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise JournalNotFoundError(f"Trade {trade_id} not found")
                trade = _row_to_trade(row)
                validate_lifecycle_transition(trade.lifecycle_state, PAPER_EXIT)

                cur.execute(
                    f"""
                    UPDATE trades
                    SET exit_time = %s,
                        exit_price = %s,
                        gross_pnl = %s,
                        total_costs = %s,
                        net_pnl = %s,
                        status = 'CLOSED',
                        lifecycle_state = %s,
                        updated_at = NOW()
                    WHERE trade_id = %s
                    RETURNING {_TRADE_COLUMNS}
                    """,
                    (
                        aware_exit,
                        exit_dec,
                        gross_dec,
                        costs_dec,
                        net_dec,
                        PAPER_EXIT,
                        trade_id,
                    ),
                )
                updated_row = cur.fetchone()
                if updated_row is None:
                    raise JournalPersistenceError(f"Failed to update trade {trade_id} on exit")
                updated = _row_to_trade(updated_row)

            self.record_trade_event(
                conn,
                trade_id=trade_id,
                event_type="PAPER_EXIT",
                event_time=aware_exit,
                event_price=exit_dec,
                lifecycle_state=PAPER_EXIT,
                idempotency_key=idempotency_key,
                details={
                    **(details or {}),
                    "gross_pnl": str(gross_dec),
                    "total_costs": str(costs_dec),
                    "net_pnl": str(net_dec),
                },
            )
            return updated
        except (InvalidLifecycleTransitionError, JournalNotFoundError):
            raise
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error recording exit: {exc}") from exc

    def cancel_trade(
        self,
        conn: psycopg.Connection[Any],
        *,
        trade_id: int,
        event_time: datetime,
        reason: str,
        idempotency_key: str | None = None,
    ) -> TradeRecord:
        """Cancel an open/pending trade and record an auditable CANCELLED event."""
        aware_time = require_aware_datetime(event_time, "event_time")
        try:
            with conn.cursor() as cur:
                if idempotency_key is not None:
                    cur.execute(
                        f"SELECT {_EVENT_COLUMNS} FROM trade_events WHERE idempotency_key = %s",
                        (idempotency_key,),
                    )
                    if cur.fetchone() is not None:
                        return self.get_trade(conn, trade_id)

                cur.execute(
                    f"SELECT {_TRADE_COLUMNS} FROM trades WHERE trade_id = %s FOR UPDATE",
                    (trade_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise JournalNotFoundError(f"Trade {trade_id} not found")
                trade = _row_to_trade(row)
                validate_lifecycle_transition(trade.lifecycle_state, CANCELLED)

                cur.execute(
                    f"""
                    UPDATE trades
                    SET status = 'CANCELLED',
                        lifecycle_state = %s,
                        updated_at = NOW()
                    WHERE trade_id = %s
                    RETURNING {_TRADE_COLUMNS}
                    """,
                    (CANCELLED, trade_id),
                )
                updated_row = cur.fetchone()
                if updated_row is None:
                    raise JournalPersistenceError(f"Failed to cancel trade {trade_id}")
                updated = _row_to_trade(updated_row)

            self.record_trade_event(
                conn,
                trade_id=trade_id,
                event_type="TRADE_CANCELLED",
                event_time=aware_time,
                lifecycle_state=CANCELLED,
                idempotency_key=idempotency_key,
                details={"reason": reason},
            )
            return updated
        except (InvalidLifecycleTransitionError, JournalNotFoundError):
            raise
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error cancelling trade: {exc}") from exc

    def mark_trade_journaled(
        self,
        conn: psycopg.Connection[Any],
        *,
        trade_id: int,
        event_time: datetime,
        notes: str | None = None,
        idempotency_key: str | None = None,
    ) -> TradeRecord:
        """Transition a PAPER_EXIT trade to JOURNALED with an audit event."""
        aware_time = require_aware_datetime(event_time, "event_time")
        try:
            with conn.cursor() as cur:
                if idempotency_key is not None:
                    cur.execute(
                        f"SELECT {_EVENT_COLUMNS} FROM trade_events WHERE idempotency_key = %s",
                        (idempotency_key,),
                    )
                    if cur.fetchone() is not None:
                        return self.get_trade(conn, trade_id)

                cur.execute(
                    f"SELECT {_TRADE_COLUMNS} FROM trades WHERE trade_id = %s FOR UPDATE",
                    (trade_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise JournalNotFoundError(f"Trade {trade_id} not found")
                trade = _row_to_trade(row)
                validate_lifecycle_transition(trade.lifecycle_state, JOURNALED)

                cur.execute(
                    f"""
                    UPDATE trades
                    SET lifecycle_state = %s,
                        updated_at = NOW()
                    WHERE trade_id = %s
                    RETURNING {_TRADE_COLUMNS}
                    """,
                    (JOURNALED, trade_id),
                )
                updated = _row_to_trade(cur.fetchone())

            self.record_trade_event(
                conn,
                trade_id=trade_id,
                event_type="JOURNALED",
                event_time=aware_time,
                lifecycle_state=JOURNALED,
                idempotency_key=idempotency_key,
                details={"notes": notes} if notes else {},
            )
            return updated
        except (InvalidLifecycleTransitionError, JournalNotFoundError):
            raise
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error marking trade journaled: {exc}") from exc

    def mark_trade_failed(
        self,
        conn: psycopg.Connection[Any],
        *,
        trade_id: int,
        event_time: datetime,
        reason: str,
        idempotency_key: str | None = None,
    ) -> TradeRecord:
        """Transition an active trade to FAILED with an audit event."""
        aware_time = require_aware_datetime(event_time, "event_time")
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_TRADE_COLUMNS} FROM trades WHERE trade_id = %s FOR UPDATE",
                    (trade_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise JournalNotFoundError(f"Trade {trade_id} not found")
                trade = _row_to_trade(row)
                validate_lifecycle_transition(trade.lifecycle_state, FAILED)

                cur.execute(
                    f"""
                    UPDATE trades
                    SET status = 'CANCELLED',
                        lifecycle_state = %s,
                        updated_at = NOW()
                    WHERE trade_id = %s
                    RETURNING {_TRADE_COLUMNS}
                    """,
                    (FAILED, trade_id),
                )
                updated = _row_to_trade(cur.fetchone())

            self.record_trade_event(
                conn,
                trade_id=trade_id,
                event_type="TRADE_FAILED",
                event_time=aware_time,
                lifecycle_state=FAILED,
                idempotency_key=idempotency_key,
                details={"reason": reason},
            )
            return updated
        except (InvalidLifecycleTransitionError, JournalNotFoundError):
            raise
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error marking trade failed: {exc}") from exc

    def list_trades_by_date_and_status(
        self,
        conn: psycopg.Connection[Any],
        session_date: date,
        *,
        status: str | None = None,
    ) -> list[TradeRecord]:
        """Return trades for a session_date, optionally filtered by status."""
        if status is not None and status not in VALID_TRADE_STATUSES:
            raise InvalidJournalInputError(f"Invalid trade status: {status!r}")
        try:
            with conn.cursor() as cur:
                if status is None:
                    cur.execute(
                        f"""
                        SELECT {_TRADE_COLUMNS}
                        FROM trades
                        WHERE session_date = %s
                        ORDER BY entry_time ASC, trade_id ASC
                        """,
                        (session_date,),
                    )
                else:
                    cur.execute(
                        f"""
                        SELECT {_TRADE_COLUMNS}
                        FROM trades
                        WHERE session_date = %s AND status = %s
                        ORDER BY entry_time ASC, trade_id ASC
                        """,
                        (session_date, status),
                    )
                return [_row_to_trade(row) for row in cur.fetchall()]
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error listing trades: {exc}") from exc

    def reconstruct_open_positions(
        self,
        conn: psycopg.Connection[Any],
        *,
        session_date: date | None = None,
    ) -> list[TradeRecord]:
        """Reconstruct currently OPEN positions from persisted trades."""
        try:
            with conn.cursor() as cur:
                if session_date is None:
                    cur.execute(
                        f"""
                        SELECT {_TRADE_COLUMNS}
                        FROM trades
                        WHERE status = 'OPEN'
                        ORDER BY entry_time ASC, trade_id ASC
                        """
                    )
                else:
                    cur.execute(
                        f"""
                        SELECT {_TRADE_COLUMNS}
                        FROM trades
                        WHERE status = 'OPEN' AND session_date = %s
                        ORDER BY entry_time ASC, trade_id ASC
                        """,
                        (session_date,),
                    )
                return [_row_to_trade(row) for row in cur.fetchall()]
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error reconstructing open positions: {exc}") from exc

    def get_daily_summary(
        self,
        conn: psycopg.Connection[Any],
        session_date: date,
    ) -> DailyTradeSummary:
        """Compute exact Decimal daily trading summary from persisted trades."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        COUNT(*)::int,
                        COUNT(*) FILTER (WHERE status = 'OPEN')::int,
                        COUNT(*) FILTER (WHERE status = 'CLOSED')::int,
                        COUNT(*) FILTER (WHERE status = 'CANCELLED')::int,
                        COALESCE(SUM(gross_pnl) FILTER (WHERE status = 'CLOSED'), 0),
                        COALESCE(SUM(total_costs) FILTER (WHERE status = 'CLOSED'), 0),
                        COALESCE(SUM(net_pnl) FILTER (WHERE status = 'CLOSED'), 0),
                        COALESCE(SUM(risk_at_entry) FILTER (WHERE status != 'CANCELLED'), 0)
                    FROM trades
                    WHERE session_date = %s
                    """,
                    (session_date,),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error computing daily summary: {exc}") from exc

        return DailyTradeSummary(
            session_date=session_date,
            total_trades=int(row[0]),
            open_trades=int(row[1]),
            closed_trades=int(row[2]),
            cancelled_trades=int(row[3]),
            realized_gross_pnl=Decimal(row[4]),
            realized_charges=Decimal(row[5]),
            realized_net_pnl=Decimal(row[6]),
            total_risk_at_entry=Decimal(row[7]),
        )

    def list_trade_events(
        self, conn: psycopg.Connection[Any], trade_id: int
    ) -> list[TradeEventRecord]:
        """List all audit events for a trade in chronological order."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {_EVENT_COLUMNS}
                    FROM trade_events
                    WHERE trade_id = %s
                    ORDER BY event_time ASC, event_id ASC
                    """,
                    (trade_id,),
                )
                return [_row_to_event(row) for row in cur.fetchall()]
        except psycopg.Error as exc:
            raise JournalPersistenceError(f"Database error listing trade events: {exc}") from exc
