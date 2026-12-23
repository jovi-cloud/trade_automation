"""Unit and PostgreSQL integration tests for L10.2 Trade Journal."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import unittest
import uuid
from zoneinfo import ZoneInfo

from src.database.connection import get_connection
from src.trade_journal import (
    JOURNALED,
    PAPER_EXIT,
    InvalidJournalInputError,
    InvalidLifecycleTransitionError,
    PostgresTradeJournalRepository,
)

IST = ZoneInfo("Asia/Kolkata")


class TestTradeJournalPostgres(unittest.TestCase):
    """Integration tests using isolated test-only symbol and session dates."""

    test_symbol: str
    test_session: date
    repo: PostgresTradeJournalRepository

    @classmethod
    def setUpClass(cls) -> None:
        cls.test_symbol = f"TEST:TJ_{uuid.uuid4().hex[:10]}"
        cls.test_session = date(2099, 1, 15)
        cls.repo = PostgresTradeJournalRepository()
        with get_connection() as conn:
            conn.execute(
                """
                INSERT INTO instruments (symbol, exchange, instrument_type, is_fno, is_active)
                VALUES (%s, 'NSE', 'EQUITY', FALSE, TRUE)
                ON CONFLICT (symbol) DO NOTHING
                """,
                (cls.test_symbol,),
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls) -> None:
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM trade_events WHERE trade_id IN (SELECT trade_id FROM trades WHERE symbol = %s)",
                (cls.test_symbol,),
            )
            conn.execute("DELETE FROM trades WHERE symbol = %s", (cls.test_symbol,))
            conn.execute("DELETE FROM trade_signals WHERE symbol = %s", (cls.test_symbol,))
            conn.execute("DELETE FROM instruments WHERE symbol = %s", (cls.test_symbol,))
            conn.commit()

    def setUp(self) -> None:
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM trade_events WHERE trade_id IN (SELECT trade_id FROM trades WHERE symbol = %s)",
                (self.test_symbol,),
            )
            conn.execute("DELETE FROM trades WHERE symbol = %s", (self.test_symbol,))
            conn.execute("DELETE FROM trade_signals WHERE symbol = %s", (self.test_symbol,))
            conn.commit()

    def test_signal_creation_retrieval_and_idempotency(self) -> None:
        key = f"sig-{uuid.uuid4().hex[:8]}"
        with get_connection() as conn:
            with conn.transaction():
                s1 = self.repo.create_signal(
                    conn,
                    symbol=self.test_symbol,
                    direction="LONG",
                    timeframe="5m",
                    setup_name="TEST_SETUP",
                    entry_price=Decimal("100.00"),
                    stop_price=Decimal("95.00"),
                    target_price=Decimal("110.00"),
                    status="READY",
                    rationale="Test rationale",
                    idempotency_key=key,
                    session_date=self.test_session,
                )
                s2 = self.repo.create_signal(
                    conn,
                    symbol=self.test_symbol,
                    direction="LONG",
                    idempotency_key=key,
                )
                fetched = self.repo.get_signal(conn, s1.signal_id)
                updated = self.repo.update_signal_status(
                    conn, s1.signal_id, "APPROVED", human_approved=True
                )

        self.assertEqual(s1.signal_id, s2.signal_id)
        self.assertEqual(fetched.entry_price, Decimal("100.000000"))
        self.assertEqual(updated.status, "APPROVED")
        self.assertTrue(updated.human_approved)

    def test_trade_lifecycle_exit_charges_once_and_daily_summary(self) -> None:
        t_entry = datetime(2099, 1, 15, 9, 30, tzinfo=IST)
        t_exit = datetime(2099, 1, 15, 10, 15, tzinfo=IST)
        t_journal = datetime(2099, 1, 15, 15, 35, tzinfo=IST)
        suffix = uuid.uuid4().hex[:8]

        with get_connection() as conn:
            with conn.transaction():
                trade = self.repo.create_trade(
                    conn,
                    symbol=self.test_symbol,
                    direction="LONG",
                    quantity=10,
                    entry_time=t_entry,
                    entry_price=Decimal("100.00"),
                    stop_price=Decimal("92.00"),
                    target_price=Decimal("116.00"),
                    client_trade_id=f"client-trade-{suffix}",
                    session_date=self.test_session,
                    risk_at_entry=Decimal("90.00"),
                    setup_name="TEST_SETUP",
                    rationale="Lifecycle test",
                )
                self.repo.record_entry(
                    conn,
                    trade_id=trade.trade_id,
                    entry_time=t_entry,
                    entry_price=Decimal("100.00"),
                    idempotency_key=f"evt-entry-{suffix}",
                )
                self.repo.record_entry(
                    conn,
                    trade_id=trade.trade_id,
                    entry_time=t_entry,
                    entry_price=Decimal("100.00"),
                    idempotency_key=f"evt-entry-{suffix}",
                )
                open_positions = self.repo.reconstruct_open_positions(
                    conn, session_date=self.test_session
                )
                self.assertEqual(len(open_positions), 1)
                self.assertEqual(open_positions[0].trade_id, trade.trade_id)

                closed = self.repo.record_exit(
                    conn,
                    trade_id=trade.trade_id,
                    exit_time=t_exit,
                    exit_price=Decimal("112.00"),
                    gross_pnl=Decimal("120.00"),
                    total_costs=Decimal("15.50"),
                    idempotency_key=f"evt-exit-{suffix}",
                )
                closed_again = self.repo.record_exit(
                    conn,
                    trade_id=trade.trade_id,
                    exit_time=t_exit,
                    exit_price=Decimal("112.00"),
                    gross_pnl=Decimal("120.00"),
                    total_costs=Decimal("15.50"),
                    idempotency_key=f"evt-exit-{suffix}",
                )
                journaled = self.repo.mark_trade_journaled(
                    conn,
                    trade_id=trade.trade_id,
                    event_time=t_journal,
                    notes="Reviewed post-close",
                    idempotency_key=f"evt-journal-{suffix}",
                )
                events = self.repo.list_trade_events(conn, trade.trade_id)
                summary = self.repo.get_daily_summary(conn, self.test_session)
                closed_list = self.repo.list_trades_by_date_and_status(
                    conn, self.test_session, status="CLOSED"
                )

        self.assertEqual(closed.status, "CLOSED")
        self.assertEqual(closed.lifecycle_state, PAPER_EXIT)
        self.assertEqual(closed.gross_pnl, Decimal("120.00"))
        self.assertEqual(closed.total_costs, Decimal("15.50"))
        self.assertEqual(closed.net_pnl, Decimal("104.50"))
        self.assertEqual(closed_again.net_pnl, Decimal("104.50"))
        self.assertEqual(journaled.lifecycle_state, JOURNALED)
        self.assertEqual([e.event_type for e in events], ["PAPER_ENTRY", "PAPER_EXIT", "JOURNALED"])
        self.assertEqual(summary.total_trades, 1)
        self.assertEqual(summary.open_trades, 0)
        self.assertEqual(summary.closed_trades, 1)
        self.assertEqual(summary.realized_gross_pnl, Decimal("120.00"))
        self.assertEqual(summary.realized_charges, Decimal("15.50"))
        self.assertEqual(summary.realized_net_pnl, Decimal("104.50"))
        self.assertEqual(len(closed_list), 1)

    def test_invalid_lifecycle_transition_and_float_rejected(self) -> None:
        t_entry = datetime(2099, 1, 15, 9, 30, tzinfo=IST)
        with self.assertRaises(InvalidJournalInputError):
            with get_connection() as conn:
                self.repo.create_trade(
                    conn,
                    symbol=self.test_symbol,
                    direction="LONG",
                    quantity=1,
                    entry_time=t_entry,
                    entry_price=100.5,  # float forbidden
                )

        with get_connection() as conn:
            with conn.transaction():
                trade = self.repo.create_trade(
                    conn,
                    symbol=self.test_symbol,
                    direction="LONG",
                    quantity=1,
                    entry_time=t_entry,
                    entry_price=Decimal("100.00"),
                    session_date=self.test_session,
                )
                self.repo.cancel_trade(
                    conn,
                    trade_id=trade.trade_id,
                    event_time=t_entry,
                    reason="User cancelled",
                )
                with self.assertRaises(InvalidLifecycleTransitionError):
                    self.repo.record_exit(
                        conn,
                        trade_id=trade.trade_id,
                        exit_time=t_entry,
                        exit_price=Decimal("101.00"),
                        gross_pnl=Decimal("1.00"),
                        total_costs=Decimal("0.00"),
                    )

    def test_transaction_rollback_after_simulated_failure(self) -> None:
        t_entry = datetime(2099, 1, 15, 9, 45, tzinfo=IST)
        client_id = f"rollback-{uuid.uuid4().hex[:8]}"
        with get_connection() as conn:
            with self.assertRaises(RuntimeError):
                with conn.transaction():
                    trade = self.repo.create_trade(
                        conn,
                        symbol=self.test_symbol,
                        direction="LONG",
                        quantity=5,
                        entry_time=t_entry,
                        entry_price=Decimal("100.00"),
                        client_trade_id=client_id,
                        session_date=self.test_session,
                    )
                    self.repo.record_entry(
                        conn,
                        trade_id=trade.trade_id,
                        entry_time=t_entry,
                        entry_price=Decimal("100.00"),
                    )
                    raise RuntimeError("Simulated mid-transaction failure")

            self.assertIsNone(self.repo.get_trade_by_client_id(conn, client_id))
            self.assertEqual(
                self.repo.reconstruct_open_positions(conn, session_date=self.test_session), []
            )
