"""Unit and PostgreSQL integration tests for L10.2 Persistent Operational Risk Guard."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time
from decimal import Decimal
import unittest
import uuid
from zoneinfo import ZoneInfo

import psycopg

from src.database.connection import get_connection
from src.market_data.calendar import (
    SESSION_TYPE_HOLIDAY,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
    CalendarEntry,
    NseMarketCalendar,
)
from src.operational_risk import (
    APPROVED,
    DAILY_RISK_LOCKED,
    DATABASE_UNAVAILABLE,
    IDEMPOTENT_REPLAY,
    INVALID_NSE_SESSION,
    MAX_DAILY_TRADES_REACHED,
    OPEN_POSITION_EXISTS,
    STALE_MARKET_DATA,
    TRADE_RISK_LIMIT_EXCEEDED,
    UNSUPPORTED_INSTRUMENT,
    UNVERIFIED_INSTRUMENT_SIZING,
    EntryAuthorizationRequest,
    InstrumentSizingRegistry,
    OperationalRiskConfig,
    PersistentOperationalRiskGuard,
    TradableInstrumentSpec,
)
from src.risk.config import TradeCosts

IST = ZoneInfo("Asia/Kolkata")
TEST_DAY_1 = date(2099, 2, 2)  # Monday
TEST_DAY_2 = date(2099, 2, 3)  # Tuesday
TEST_HOLIDAY = date(2099, 2, 4)  # Wednesday


def _build_test_calendar() -> NseMarketCalendar:
    entries = (
        CalendarEntry(
            trading_date=TEST_DAY_1,
            session_type=SESSION_TYPE_REGULAR,
            open_time=time(9, 15),
            close_time=time(15, 30),
            source="L10.2 test fixture",
            verification_status=VERIFICATION_VERIFIED,
        ),
        CalendarEntry(
            trading_date=TEST_DAY_2,
            session_type=SESSION_TYPE_REGULAR,
            open_time=time(9, 15),
            close_time=time(15, 30),
            source="L10.2 test fixture",
            verification_status=VERIFICATION_VERIFIED,
        ),
        CalendarEntry(
            trading_date=TEST_HOLIDAY,
            session_type=SESSION_TYPE_HOLIDAY,
            source="L10.2 test fixture",
            verification_status=VERIFICATION_VERIFIED,
            notes="Test holiday",
        ),
    )
    return NseMarketCalendar(
        entries=entries,
        verified_date_ranges=((TEST_DAY_1, TEST_HOLIDAY),),
    )


class TestOperationalRiskGuardPostgres(unittest.TestCase):
    """Unit & PostgreSQL integration tests using isolated test symbol and 2099 dates."""

    test_symbol: str
    calendar: NseMarketCalendar
    registry: InstrumentSizingRegistry

    @classmethod
    def setUpClass(cls) -> None:
        cls.test_symbol = f"TEST:RG_{uuid.uuid4().hex[:10]}"
        cls.calendar = _build_test_calendar()
        cls.registry = InstrumentSizingRegistry(
            {
                cls.test_symbol: TradableInstrumentSpec(
                    symbol=cls.test_symbol,
                    lot_size=1,
                    contract_multiplier=Decimal("1"),
                    is_verified=True,
                )
            }
        )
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
        cls._cleanup_test_rows(cls.test_symbol)
        with get_connection() as conn:
            conn.execute("DELETE FROM instruments WHERE symbol = %s", (cls.test_symbol,))
            conn.commit()

    @staticmethod
    def _cleanup_test_rows(symbol: str) -> None:
        with get_connection() as conn:
            conn.execute(
                "DELETE FROM risk_decision_log WHERE session_date IN (%s, %s, %s)",
                (TEST_DAY_1, TEST_DAY_2, TEST_HOLIDAY),
            )
            conn.execute(
                "DELETE FROM daily_risk_state WHERE session_date IN (%s, %s, %s)",
                (TEST_DAY_1, TEST_DAY_2, TEST_HOLIDAY),
            )
            conn.execute(
                "DELETE FROM trade_events WHERE trade_id IN (SELECT trade_id FROM trades WHERE symbol = %s)",
                (symbol,),
            )
            conn.execute("DELETE FROM trades WHERE symbol = %s", (symbol,))
            conn.commit()

    def setUp(self) -> None:
        self._cleanup_test_rows(self.test_symbol)

    def _make_request(
        self,
        *,
        idx: int = 1,
        symbol: str | None = None,
        direction: str = "LONG",
        quantity: int = 10,
        entry_price: Decimal = Decimal("100.00"),
        stop_price: Decimal = Decimal("92.00"),
        target_price: Decimal = Decimal("116.00"),
        costs: TradeCosts = TradeCosts(transaction_costs=Decimal("8.00"), slippage=Decimal("2.00")),
        timestamp: datetime = datetime(2099, 2, 2, 9, 30, tzinfo=IST),
        data_age_seconds: int = 2,
        signal_age_seconds: int = 5,
        client_trade_id: str | None = None,
    ) -> EntryAuthorizationRequest:
        return EntryAuthorizationRequest(
            request_id=f"req-{idx}-{uuid.uuid4().hex[:6]}",
            client_trade_id=client_trade_id or f"trade-{idx}-{uuid.uuid4().hex[:6]}",
            symbol=symbol or self.test_symbol,
            direction=direction,
            quantity=quantity,
            entry_price=entry_price,
            stop_price=stop_price,
            target_price=target_price,
            estimated_costs=costs,
            timestamp=timestamp,
            data_age_seconds=data_age_seconds,
            signal_age_seconds=signal_age_seconds,
            setup_name="TEST_SETUP",
            rationale="Deterministic L10.2 test",
        )

    def _guard(self, config: OperationalRiskConfig | None = None) -> PersistentOperationalRiskGuard:
        if config is None:
            return PersistentOperationalRiskGuard(
                connection_factory=get_connection,
                calendar=self.calendar,
                sizing_registry=self.registry,
            )
        return PersistentOperationalRiskGuard(
            connection_factory=get_connection,
            calendar=self.calendar,
            sizing_registry=self.registry,
            config=config,
        )

    def test_unsupported_index_and_unverified_instrument_rejected(self) -> None:
        guard = self._guard()
        d1 = guard.authorize_entry(self._make_request(symbol="NSE:NIFTY 50"))
        d2 = guard.authorize_entry(self._make_request(symbol="NSE:UNKNOWN_OPT"))
        self.assertFalse(d1.approved)
        self.assertEqual(d1.reason_code, UNSUPPORTED_INSTRUMENT)
        self.assertFalse(d2.approved)
        self.assertEqual(d2.reason_code, UNVERIFIED_INSTRUMENT_SIZING)

    def test_100_rupee_trade_risk_limit_and_costs_enforced(self) -> None:
        guard = self._guard()
        over_limit = self._make_request(
            quantity=10,
            entry_price=Decimal("100.00"),
            stop_price=Decimal("91.00"),
            costs=TradeCosts(transaction_costs=Decimal("8.00"), slippage=Decimal("3.00")),
        )
        decision = guard.authorize_entry(over_limit)
        self.assertFalse(decision.approved)
        self.assertEqual(decision.reason_code, TRADE_RISK_LIMIT_EXCEEDED)

    def test_open_position_reservation_second_position_rejected_and_restart_restore(self) -> None:
        guard = self._guard()
        req1 = self._make_request(idx=1, client_trade_id=f"t1-{uuid.uuid4().hex[:6]}")
        d1, trade1 = guard.authorize_and_open_paper_trade(req1)
        self.assertTrue(d1.approved, msg=d1.reason_detail)
        self.assertEqual(d1.reason_code, APPROVED)
        self.assertIsNotNone(trade1)
        self.assertEqual(d1.daily_state.open_risk_reserved, Decimal("90.00"))
        self.assertEqual(d1.daily_state.entries_count, 1)
        self.assertEqual(d1.daily_state.open_positions_count, 1)

        d2, trade2 = guard.authorize_and_open_paper_trade(self._make_request(idx=2))
        self.assertFalse(d2.approved)
        self.assertEqual(d2.reason_code, OPEN_POSITION_EXISTS)
        self.assertIsNone(trade2)

        restarted_guard = self._guard()
        restored = restarted_guard.get_daily_state(TEST_DAY_1)
        self.assertIsNotNone(restored)
        self.assertEqual(restored.entries_count, 1)
        self.assertEqual(restored.open_positions_count, 1)
        self.assertEqual(restored.open_risk_reserved, Decimal("90.00"))

        replay_d, replay_t = restarted_guard.authorize_and_open_paper_trade(req1)
        self.assertTrue(replay_d.approved)
        self.assertEqual(replay_d.reason_code, IDEMPOTENT_REPLAY)
        self.assertTrue(replay_d.idempotent_replay)
        self.assertEqual(replay_t.trade_id, trade1.trade_id)

    def test_three_trade_limit_and_fourth_trade_rejected(self) -> None:
        guard = self._guard()
        for i in (1, 2, 3):
            d, trade = guard.authorize_and_open_paper_trade(self._make_request(idx=i))
            self.assertTrue(d.approved, msg=d.reason_detail)
            guard.record_paper_trade_exit(
                trade_id=trade.trade_id,
                exit_time=datetime(2099, 2, 2, 10 + i, 0, tzinfo=IST),
                exit_price=Decimal("102.00"),
                gross_pnl=Decimal("20.00"),
                total_costs=Decimal("5.00"),
            )

        d4, t4 = guard.authorize_and_open_paper_trade(self._make_request(idx=4))
        self.assertFalse(d4.approved)
        self.assertEqual(d4.reason_code, MAX_DAILY_TRADES_REACHED)
        self.assertIsNone(t4)

    def test_400_daily_loss_limit_includes_charges_and_locks_across_restart(self) -> None:
        guard_high_count = self._guard(OperationalRiskConfig(max_trades_per_day=10))

        for i in (1, 2, 3):
            d, trade = guard_high_count.authorize_and_open_paper_trade(self._make_request(idx=i))
            self.assertTrue(d.approved)
            guard_high_count.record_paper_trade_exit(
                trade_id=trade.trade_id,
                exit_time=datetime(2099, 2, 2, 10 + i, 0, tzinfo=IST),
                exit_price=Decimal("91.00"),
                gross_pnl=Decimal("-90.00"),
                total_costs=Decimal("10.00"),
            )

        d4, t4 = guard_high_count.authorize_and_open_paper_trade(self._make_request(idx=4))
        self.assertTrue(d4.approved)
        _, state4 = guard_high_count.record_paper_trade_exit(
            trade_id=t4.trade_id,
            exit_time=datetime(2099, 2, 2, 14, 0, tzinfo=IST),
            exit_price=Decimal("90.00"),
            gross_pnl=Decimal("-100.00"),
            total_costs=Decimal("10.00"),
        )
        self.assertEqual(state4.realized_gross_pnl, Decimal("-370.00"))
        self.assertEqual(state4.realized_charges, Decimal("40.00"))
        self.assertEqual(state4.realized_net_pnl, Decimal("-410.00"))
        self.assertTrue(state4.is_locked)

        restarted = self._guard(OperationalRiskConfig(max_trades_per_day=10))
        d5 = restarted.authorize_entry(self._make_request(idx=5))
        self.assertFalse(d5.approved)
        self.assertEqual(d5.reason_code, DAILY_RISK_LOCKED)

        d_next_day = restarted.authorize_entry(
            self._make_request(
                idx=6,
                timestamp=datetime(2099, 2, 3, 9, 30, tzinfo=IST),
            )
        )
        self.assertTrue(d_next_day.approved)
        self.assertEqual(d_next_day.daily_state.session_date, TEST_DAY_2)
        self.assertEqual(d_next_day.daily_state.realized_net_pnl, Decimal("0.00"))

    def test_holiday_stale_data_and_db_failure_fail_closed(self) -> None:
        guard = self._guard()
        holiday_decision = guard.authorize_entry(
            self._make_request(timestamp=datetime(2099, 2, 4, 10, 0, tzinfo=IST))
        )
        self.assertFalse(holiday_decision.approved)
        self.assertEqual(holiday_decision.reason_code, INVALID_NSE_SESSION)

        stale_decision = guard.authorize_entry(self._make_request(data_age_seconds=90))
        self.assertFalse(stale_decision.approved)
        self.assertEqual(stale_decision.reason_code, STALE_MARKET_DATA)

        def broken_conn():
            raise psycopg.OperationalError("Simulated DB outage")

        broken_guard = PersistentOperationalRiskGuard(
            connection_factory=broken_conn,
            calendar=self.calendar,
            sizing_registry=self.registry,
        )
        db_down = broken_guard.authorize_entry(self._make_request())
        self.assertFalse(db_down.approved)
        self.assertEqual(db_down.reason_code, DATABASE_UNAVAILABLE)

    def test_concurrent_entry_attempts_only_one_succeeds(self) -> None:
        guard = self._guard()
        req_a = self._make_request(idx=101)
        req_b = self._make_request(idx=102)

        with ThreadPoolExecutor(max_workers=2) as pool:
            f_a = pool.submit(guard.authorize_and_open_paper_trade, req_a)
            f_b = pool.submit(guard.authorize_and_open_paper_trade, req_b)
            res_a = f_a.result()
            res_b = f_b.result()

        approved_count = sum(1 for d, _ in (res_a, res_b) if d.approved)
        rejected_codes = [d.reason_code for d, _ in (res_a, res_b) if not d.approved]
        self.assertEqual(approved_count, 1)
        self.assertEqual(rejected_codes, [OPEN_POSITION_EXISTS])
