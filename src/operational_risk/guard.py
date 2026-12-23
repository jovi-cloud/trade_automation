"""Persistent, transaction-safe Operational Risk Guard (L10.2)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable

import psycopg

from src.market_data.calendar import (
    TRADING_SESSION_TYPES,
    VERIFICATION_VERIFIED,
    NseMarketCalendar,
)
from src.operational_risk.config import (
    DEFAULT_OPERATIONAL_RISK_CONFIG,
    OperationalRiskConfig,
)
from src.operational_risk.errors import (
    InconsistentRiskStateError,
    RiskDatabaseUnavailableError,
)
from src.operational_risk.models import (
    APPROVED,
    DAILY_LOSS_LIMIT_EXCEEDED,
    DAILY_RISK_LOCKED,
    DATABASE_UNAVAILABLE,
    IDEMPOTENT_REPLAY,
    INCONSISTENT_RISK_STATE,
    INVALID_NSE_SESSION,
    MAX_DAILY_TRADES_REACHED,
    OPEN_POSITION_EXISTS,
    STALE_MARKET_DATA,
    STALE_SIGNAL,
    TRADE_RISK_LIMIT_EXCEEDED,
    DailyRiskState,
    EntryAuthorizationDecision,
    EntryAuthorizationRequest,
)
from src.operational_risk.sizing import InstrumentSizingRegistry, SizedTradeRisk
from src.trade_journal.models import PAPER_ENTRY, RISK_APPROVED, TradeRecord
from src.trade_journal.repository import PostgresTradeJournalRepository


def _row_to_daily_state(row: tuple[Any, ...]) -> DailyRiskState:
    return DailyRiskState(
        session_date=row[0],
        starting_capital=row[1],
        realized_gross_pnl=row[2],
        realized_charges=row[3],
        realized_net_pnl=row[4],
        open_risk_reserved=row[5],
        entries_count=int(row[6]),
        open_positions_count=int(row[7]),
        active_trade_id=row[8],
        is_locked=bool(row[9]),
        lock_reason=row[10],
        updated_at=row[11],
    )


_DAILY_STATE_COLUMNS = """
    session_date, starting_capital, realized_gross_pnl, realized_charges,
    realized_net_pnl, open_risk_reserved, entries_count, open_positions_count,
    active_trade_id, is_locked, lock_reason, updated_at
"""


class PersistentOperationalRiskGuard:
    """PostgreSQL-backed operational risk guard for paper-trading safety."""

    def __init__(
        self,
        *,
        connection_factory: Callable[[], psycopg.Connection[Any]],
        calendar: NseMarketCalendar,
        sizing_registry: InstrumentSizingRegistry | None = None,
        journal_repo: PostgresTradeJournalRepository | None = None,
        config: OperationalRiskConfig = DEFAULT_OPERATIONAL_RISK_CONFIG,
    ) -> None:
        self._connection_factory = connection_factory
        self._calendar = calendar
        self._sizing_registry = sizing_registry or InstrumentSizingRegistry()
        self._journal_repo = journal_repo or PostgresTradeJournalRepository()
        self._config = config

    def _session_date_for(self, timestamp: datetime) -> date:
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        return timestamp.astimezone(self._config.timezone()).date()

    def _validate_pre_db_checks(
        self, request: EntryAuthorizationRequest
    ) -> tuple[EntryAuthorizationDecision | None, SizedTradeRisk | None, date]:
        ist_dt = request.timestamp.astimezone(self._config.timezone())
        session_date = ist_dt.date()

        # 1. Valid NSE session
        day_info = self._calendar.get_session(session_date)
        if not day_info.is_verified or not day_info.is_trading_day:
            return (
                EntryAuthorizationDecision(
                    approved=False,
                    reason_code=INVALID_NSE_SESSION,
                    reason_detail=(
                        f"Session {session_date.isoformat()} is not a verified trading session "
                        f"(type={day_info.session_type}, status={day_info.verification_status})"
                    ),
                    session_date=session_date,
                ),
                None,
                session_date,
            )

        if not day_info.contains(request.timestamp):
            return (
                EntryAuthorizationDecision(
                    approved=False,
                    reason_code=INVALID_NSE_SESSION,
                    reason_detail=(
                        f"Timestamp {ist_dt.isoformat()} is outside NSE session "
                        f"{day_info.open_at}–{day_info.close_at}"
                    ),
                    session_date=session_date,
                ),
                None,
                session_date,
            )

        # 2. Data and signal freshness
        if (
            request.data_age_seconds is None
            or request.data_age_seconds < 0
            or request.data_age_seconds > self._config.max_data_age_seconds
        ):
            return (
                EntryAuthorizationDecision(
                    approved=False,
                    reason_code=STALE_MARKET_DATA,
                    reason_detail=(
                        f"Market data age {request.data_age_seconds!r}s exceeds "
                        f"limit {self._config.max_data_age_seconds}s"
                    ),
                    session_date=session_date,
                ),
                None,
                session_date,
            )

        if (
            request.signal_age_seconds is None
            or request.signal_age_seconds < 0
            or request.signal_age_seconds > self._config.max_signal_age_seconds
        ):
            return (
                EntryAuthorizationDecision(
                    approved=False,
                    reason_code=STALE_SIGNAL,
                    reason_detail=(
                        f"Signal age {request.signal_age_seconds!r}s exceeds "
                        f"limit {self._config.max_signal_age_seconds}s"
                    ),
                    session_date=session_date,
                ),
                None,
                session_date,
            )

        # 3 & 4. Supported instrument and verified position sizing
        sizing_eval = self._sizing_registry.evaluate(
            symbol=request.symbol,
            direction=request.direction,
            quantity=request.quantity,
            entry_price=request.entry_price,
            stop_price=request.stop_price,
            estimated_costs=request.estimated_costs,
        )
        if not sizing_eval.is_valid or sizing_eval.sized_risk is None:
            return (
                EntryAuthorizationDecision(
                    approved=False,
                    reason_code=sizing_eval.reason_code,
                    reason_detail=sizing_eval.reason_detail,
                    session_date=session_date,
                ),
                None,
                session_date,
            )

        sized = sizing_eval.sized_risk

        # 5. Per-trade worst-case risk <= Rs 100
        if sized.worst_case_total_loss > self._config.max_risk_per_trade:
            return (
                EntryAuthorizationDecision(
                    approved=False,
                    reason_code=TRADE_RISK_LIMIT_EXCEEDED,
                    reason_detail=(
                        f"Estimated worst-case loss ₹{sized.worst_case_total_loss} "
                        f"exceeds ₹{self._config.max_risk_per_trade} per-trade limit"
                    ),
                    session_date=session_date,
                    sized_risk=sized,
                ),
                sized,
                session_date,
            )

        return None, sized, session_date

    def _lock_and_load_daily_state(
        self, cur: psycopg.Cursor[Any], session_date: date
    ) -> DailyRiskState:
        cur.execute(
            """
            INSERT INTO daily_risk_state (session_date, starting_capital)
            VALUES (%s, %s)
            ON CONFLICT (session_date) DO NOTHING
            """,
            (session_date, self._config.starting_capital),
        )
        cur.execute(
            f"""
            SELECT {_DAILY_STATE_COLUMNS}
            FROM daily_risk_state
            WHERE session_date = %s
            FOR UPDATE
            """,
            (session_date,),
        )
        row = cur.fetchone()
        if row is None:
            raise InconsistentRiskStateError(
                f"Failed to load daily_risk_state for {session_date.isoformat()}"
            )
        state = _row_to_daily_state(row)
        self._verify_state_consistency(cur, state)
        return state

    def _verify_state_consistency(
        self, cur: psycopg.Cursor[Any], state: DailyRiskState
    ) -> None:
        expected_net = (state.realized_gross_pnl - state.realized_charges).quantize(
            Decimal("0.01")
        )
        if state.realized_net_pnl != expected_net:
            raise InconsistentRiskStateError(
                f"Corrupted net P&L on {state.session_date}: "
                f"{state.realized_net_pnl} != {expected_net}"
            )
        if state.open_positions_count > 0:
            if state.active_trade_id is None:
                raise InconsistentRiskStateError(
                    "open_positions_count > 0 but active_trade_id is NULL"
                )
            cur.execute(
                "SELECT status FROM trades WHERE trade_id = %s",
                (state.active_trade_id,),
            )
            trade_row = cur.fetchone()
            if trade_row is None or trade_row[0] != "OPEN":
                raise InconsistentRiskStateError(
                    f"active_trade_id={state.active_trade_id} is not OPEN in trades"
                )

    def _evaluate_state_rules(
        self, state: DailyRiskState, sized: SizedTradeRisk
    ) -> EntryAuthorizationDecision | None:
        if state.is_locked:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=DAILY_RISK_LOCKED,
                reason_detail=state.lock_reason or "Daily risk state is locked",
                session_date=state.session_date,
                sized_risk=sized,
                daily_state=state,
            )

        if state.entries_count >= self._config.max_trades_per_day:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=MAX_DAILY_TRADES_REACHED,
                reason_detail=(
                    f"Daily entry count {state.entries_count} has reached "
                    f"limit {self._config.max_trades_per_day}"
                ),
                session_date=state.session_date,
                sized_risk=sized,
                daily_state=state,
            )

        if state.open_positions_count >= self._config.max_open_positions:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=OPEN_POSITION_EXISTS,
                reason_detail=(
                    f"Open positions count {state.open_positions_count} has reached "
                    f"limit {self._config.max_open_positions}"
                ),
                session_date=state.session_date,
                sized_risk=sized,
                daily_state=state,
            )

        projected_worst_case_loss = (
            (-state.realized_net_pnl)
            + state.open_risk_reserved
            + sized.worst_case_total_loss
        )
        if projected_worst_case_loss > self._config.max_daily_net_loss:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=DAILY_LOSS_LIMIT_EXCEEDED,
                reason_detail=(
                    f"Projected worst-case daily loss ₹{projected_worst_case_loss} "
                    f"exceeds ₹{self._config.max_daily_net_loss} daily limit"
                ),
                session_date=state.session_date,
                sized_risk=sized,
                daily_state=state,
            )

        return None

    def _log_decision(
        self,
        cur: psycopg.Cursor[Any],
        request: EntryAuthorizationRequest,
        decision: EntryAuthorizationDecision,
    ) -> None:
        cur.execute(
            """
            INSERT INTO risk_decision_log (
                request_id, session_date, symbol, approved,
                reason_code, reason_detail, estimated_risk
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (request_id) DO NOTHING
            """,
            (
                request.request_id,
                decision.session_date,
                request.symbol,
                decision.approved,
                decision.reason_code,
                decision.reason_detail,
                decision.sized_risk.worst_case_total_loss
                if decision.sized_risk is not None
                else None,
            ),
        )

    def authorize_entry(
        self, request: EntryAuthorizationRequest
    ) -> EntryAuthorizationDecision:
        """Evaluate all risk rules without opening a trade (fail-closed on DB errors)."""
        rejection, sized, session_date = self._validate_pre_db_checks(request)
        if rejection is not None:
            return rejection
        assert sized is not None

        try:
            with self._connection_factory() as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        existing = self._journal_repo.get_trade_by_client_id(
                            conn, request.client_trade_id
                        )
                        state = self._lock_and_load_daily_state(cur, session_date)
                        if existing is not None:
                            return EntryAuthorizationDecision(
                                approved=True,
                                reason_code=IDEMPOTENT_REPLAY,
                                reason_detail=(
                                    f"Trade {request.client_trade_id} already authorized"
                                ),
                                session_date=session_date,
                                sized_risk=sized,
                                daily_state=state,
                                trade_id=existing.trade_id,
                                idempotent_replay=True,
                            )

                        state_rejection = self._evaluate_state_rules(state, sized)
                        if state_rejection is not None:
                            self._log_decision(cur, request, state_rejection)
                            return state_rejection

                        decision = EntryAuthorizationDecision(
                            approved=True,
                            reason_code=APPROVED,
                            reason_detail="All operational risk checks passed",
                            session_date=session_date,
                            sized_risk=sized,
                            daily_state=state,
                        )
                        self._log_decision(cur, request, decision)
                        return decision
        except InconsistentRiskStateError as exc:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=INCONSISTENT_RISK_STATE,
                reason_detail=str(exc),
                session_date=session_date,
                sized_risk=sized,
            )
        except Exception as exc:
            return EntryAuthorizationDecision(
                approved=False,
                reason_code=DATABASE_UNAVAILABLE,
                reason_detail=f"PostgreSQL unavailable for risk check: {exc}",
                session_date=session_date,
                sized_risk=sized,
            )

    def authorize_and_open_paper_trade(
        self, request: EntryAuthorizationRequest
    ) -> tuple[EntryAuthorizationDecision, TradeRecord | None]:
        """Atomically authorize, reserve daily risk, and open a paper trade in PostgreSQL."""
        rejection, sized, session_date = self._validate_pre_db_checks(request)
        if rejection is not None:
            return rejection, None
        assert sized is not None

        try:
            with self._connection_factory() as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        existing = self._journal_repo.get_trade_by_client_id(
                            conn, request.client_trade_id
                        )
                        state = self._lock_and_load_daily_state(cur, session_date)
                        if existing is not None:
                            decision = EntryAuthorizationDecision(
                                approved=True,
                                reason_code=IDEMPOTENT_REPLAY,
                                reason_detail=(
                                    f"Trade {request.client_trade_id} already persisted"
                                ),
                                session_date=session_date,
                                sized_risk=sized,
                                daily_state=state,
                                trade_id=existing.trade_id,
                                idempotent_replay=True,
                            )
                            return decision, existing

                        state_rejection = self._evaluate_state_rules(state, sized)
                        if state_rejection is not None:
                            self._log_decision(cur, request, state_rejection)
                            return state_rejection, None

                        trade = self._journal_repo.create_trade(
                            conn,
                            symbol=request.symbol,
                            direction=request.direction,
                            quantity=request.quantity,
                            entry_time=request.timestamp,
                            entry_price=sized.entry_price,
                            stop_price=sized.stop_price,
                            target_price=request.target_price,
                            signal_id=request.signal_id,
                            client_trade_id=request.client_trade_id,
                            session_date=session_date,
                            risk_at_entry=sized.worst_case_total_loss,
                            setup_name=request.setup_name,
                            rationale=request.rationale,
                            lifecycle_state=PAPER_ENTRY,
                            is_paper=True,
                            metadata=request.metadata,
                        )

                        self._journal_repo.record_trade_event(
                            conn,
                            trade_id=trade.trade_id,
                            event_type="RISK_APPROVED",
                            event_time=request.timestamp,
                            event_price=sized.entry_price,
                            lifecycle_state=RISK_APPROVED,
                            idempotency_key=f"{request.client_trade_id}:RISK_APPROVED",
                            details={
                                "request_id": request.request_id,
                                "worst_case_total_loss": str(sized.worst_case_total_loss),
                                "estimated_costs": str(sized.estimated_costs),
                            },
                        )
                        self._journal_repo.record_entry(
                            conn,
                            trade_id=trade.trade_id,
                            entry_time=request.timestamp,
                            entry_price=sized.entry_price,
                            idempotency_key=f"{request.client_trade_id}:PAPER_ENTRY",
                            details={"quantity": request.quantity, "is_paper": True},
                        )

                        cur.execute(
                            f"""
                            UPDATE daily_risk_state
                            SET open_risk_reserved = open_risk_reserved + %s,
                                entries_count = entries_count + 1,
                                open_positions_count = open_positions_count + 1,
                                active_trade_id = %s,
                                updated_at = NOW()
                            WHERE session_date = %s
                            RETURNING {_DAILY_STATE_COLUMNS}
                            """,
                            (sized.worst_case_total_loss, trade.trade_id, session_date),
                        )
                        updated_state = _row_to_daily_state(cur.fetchone())

                        decision = EntryAuthorizationDecision(
                            approved=True,
                            reason_code=APPROVED,
                            reason_detail="Paper trade authorized and opened",
                            session_date=session_date,
                            sized_risk=sized,
                            daily_state=updated_state,
                            trade_id=trade.trade_id,
                        )
                        self._log_decision(cur, request, decision)
                        return decision, trade
        except InconsistentRiskStateError as exc:
            return (
                EntryAuthorizationDecision(
                    approved=False,
                    reason_code=INCONSISTENT_RISK_STATE,
                    reason_detail=str(exc),
                    session_date=session_date,
                    sized_risk=sized,
                ),
                None,
            )
        except Exception as exc:
            return (
                EntryAuthorizationDecision(
                    approved=False,
                    reason_code=DATABASE_UNAVAILABLE,
                    reason_detail=f"PostgreSQL transaction failed: {exc}",
                    session_date=session_date,
                    sized_risk=sized,
                ),
                None,
            )

    def record_paper_trade_exit(
        self,
        *,
        trade_id: int,
        exit_time: datetime,
        exit_price: Decimal,
        gross_pnl: Decimal,
        total_costs: Decimal,
        idempotency_key: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> tuple[TradeRecord, DailyRiskState]:
        """Atomically close a paper trade, update realized P&L/charges, and release reservation."""
        try:
            with self._connection_factory() as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        existing_trade = self._journal_repo.get_trade(conn, trade_id)
                        session_date = existing_trade.session_date or self._session_date_for(
                            existing_trade.entry_time
                        )
                        state = self._lock_and_load_daily_state(cur, session_date)

                        if existing_trade.status == "CLOSED":
                            return existing_trade, state

                        closed_trade = self._journal_repo.record_exit(
                            conn,
                            trade_id=trade_id,
                            exit_time=exit_time,
                            exit_price=exit_price,
                            gross_pnl=gross_pnl,
                            total_costs=total_costs,
                            idempotency_key=idempotency_key,
                            details=details,
                        )

                        risk_release = existing_trade.risk_at_entry or Decimal("0.00")
                        new_gross = (state.realized_gross_pnl + closed_trade.gross_pnl).quantize(
                            Decimal("0.01")
                        )
                        new_charges = (state.realized_charges + closed_trade.total_costs).quantize(
                            Decimal("0.01")
                        )
                        new_net = (new_gross - new_charges).quantize(Decimal("0.01"))
                        new_reserved = max(
                            Decimal("0.00"),
                            (state.open_risk_reserved - risk_release).quantize(Decimal("0.01")),
                        )
                        new_open_count = max(0, state.open_positions_count - 1)
                        should_lock = state.is_locked or (
                            new_net <= -self._config.max_daily_net_loss
                        )
                        lock_reason = state.lock_reason or (
                            "DAILY_LOSS_LIMIT_REACHED"
                            if new_net <= -self._config.max_daily_net_loss
                            else None
                        )

                        cur.execute(
                            f"""
                            UPDATE daily_risk_state
                            SET realized_gross_pnl = %s,
                                realized_charges = %s,
                                realized_net_pnl = %s,
                                open_risk_reserved = %s,
                                open_positions_count = %s,
                                active_trade_id = NULL,
                                is_locked = %s,
                                lock_reason = %s,
                                updated_at = NOW()
                            WHERE session_date = %s
                            RETURNING {_DAILY_STATE_COLUMNS}
                            """,
                            (
                                new_gross,
                                new_charges,
                                new_net,
                                new_reserved,
                                new_open_count,
                                should_lock,
                                lock_reason,
                                session_date,
                            ),
                        )
                        updated_state = _row_to_daily_state(cur.fetchone())
                        return closed_trade, updated_state
        except psycopg.Error as exc:
            raise RiskDatabaseUnavailableError(
                f"PostgreSQL error recording paper trade exit: {exc}"
            ) from exc

    def cancel_paper_trade(
        self,
        *,
        trade_id: int,
        event_time: datetime,
        reason: str,
        idempotency_key: str | None = None,
    ) -> tuple[TradeRecord, DailyRiskState]:
        """Atomically cancel an open paper trade and release its risk reservation."""
        try:
            with self._connection_factory() as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        existing_trade = self._journal_repo.get_trade(conn, trade_id)
                        session_date = existing_trade.session_date or self._session_date_for(
                            existing_trade.entry_time
                        )
                        state = self._lock_and_load_daily_state(cur, session_date)

                        if existing_trade.status == "CANCELLED":
                            return existing_trade, state

                        cancelled_trade = self._journal_repo.cancel_trade(
                            conn,
                            trade_id=trade_id,
                            event_time=event_time,
                            reason=reason,
                            idempotency_key=idempotency_key,
                        )
                        risk_release = existing_trade.risk_at_entry or Decimal("0.00")
                        new_reserved = max(
                            Decimal("0.00"),
                            (state.open_risk_reserved - risk_release).quantize(Decimal("0.01")),
                        )
                        new_open_count = max(0, state.open_positions_count - 1)

                        cur.execute(
                            f"""
                            UPDATE daily_risk_state
                            SET open_risk_reserved = %s,
                                open_positions_count = %s,
                                active_trade_id = NULL,
                                updated_at = NOW()
                            WHERE session_date = %s
                            RETURNING {_DAILY_STATE_COLUMNS}
                            """,
                            (new_reserved, new_open_count, session_date),
                        )
                        updated_state = _row_to_daily_state(cur.fetchone())
                        return cancelled_trade, updated_state
        except psycopg.Error as exc:
            raise RiskDatabaseUnavailableError(
                f"PostgreSQL error cancelling paper trade: {exc}"
            ) from exc

    def get_daily_state(self, session_date: date) -> DailyRiskState | None:
        """Load persisted daily risk state for a session date (or None if not yet initialized)."""
        try:
            with self._connection_factory() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f"SELECT {_DAILY_STATE_COLUMNS} FROM daily_risk_state WHERE session_date = %s",
                        (session_date,),
                    )
                    row = cur.fetchone()
                    return _row_to_daily_state(row) if row is not None else None
        except psycopg.Error as exc:
            raise RiskDatabaseUnavailableError(
                f"PostgreSQL error reading daily risk state: {exc}"
            ) from exc
