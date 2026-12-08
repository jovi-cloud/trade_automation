"""Synthetic unit tests for Risk Engine v1. No market data and no database."""

from datetime import date, datetime, timezone
from decimal import Decimal
import unittest
from zoneinfo import ZoneInfo

from src.risk import (
    DEFAULT_RISK_CONFIG,
    LONG,
    SHORT,
    DailyTradeLimitError,
    InsufficientCapitalError,
    InvalidInputError,
    InvalidPriceError,
    InvalidQuantityError,
    InvalidStopError,
    TradeCosts,
    apply_realized_pnl,
    calculate_pnl,
    calculate_target,
    count_trades_on_trading_date,
    ensure_daily_trade_allowed,
    size_position,
    trading_date,
)

IST = ZoneInfo("Asia/Kolkata")
EQUITY = Decimal("200000")
ENTRY = Decimal("250")
LONG_STOP = Decimal("240")
SHORT_STOP = Decimal("260")
CAPITAL = Decimal("30000")


class RiskConfigTests(unittest.TestCase):
    def test_desk_rules_live_in_one_config(self):
        self.assertEqual(DEFAULT_RISK_CONFIG.starting_equity, Decimal("200000"))
        self.assertEqual(DEFAULT_RISK_CONFIG.risk_per_trade, Decimal("0.005"))
        self.assertEqual(DEFAULT_RISK_CONFIG.gross_reward_to_risk, Decimal("1"))
        self.assertEqual(DEFAULT_RISK_CONFIG.max_trades_per_day, 3)
        self.assertEqual(DEFAULT_RISK_CONFIG.timezone_name, "Asia/Kolkata")
        self.assertEqual(str(DEFAULT_RISK_CONFIG.timezone()), "Asia/Kolkata")


class PositionSizingTests(unittest.TestCase):
    def test_long_position_sizes_to_whole_shares(self):
        sized = size_position(EQUITY, ENTRY, LONG_STOP, CAPITAL, LONG)

        self.assertEqual(sized.direction, LONG)
        self.assertEqual(sized.risk_budget, Decimal("1000"))
        self.assertEqual(sized.risk_per_share, Decimal("10"))
        self.assertEqual(sized.quantity, 100)
        self.assertEqual(sized.position_notional, Decimal("25000"))

    def test_long_quantity_floors_and_is_not_rounded_up(self):
        sized = size_position(
            EQUITY,
            ENTRY,
            Decimal("247"),
            Decimal("100000"),
            LONG,
        )

        # 1000 / 3 = 333.333..., which must not become 334 shares.
        self.assertEqual(sized.risk_per_share, Decimal("3"))
        self.assertEqual(sized.quantity, 333)
        self.assertEqual(sized.position_notional, Decimal("83250"))

    def test_short_position_sizes_to_whole_shares(self):
        sized = size_position(EQUITY, ENTRY, SHORT_STOP, CAPITAL, SHORT)

        self.assertEqual(sized.direction, SHORT)
        self.assertEqual(sized.risk_budget, Decimal("1000.000"))
        self.assertEqual(sized.risk_per_share, Decimal("10"))
        self.assertEqual(sized.quantity, 100)
        self.assertEqual(sized.position_notional, Decimal("25000"))

    def test_exact_available_capital_is_accepted(self):
        sized = size_position(EQUITY, ENTRY, LONG_STOP, Decimal("25000"), LONG)

        self.assertEqual(sized.quantity, 100)
        self.assertEqual(sized.position_notional, Decimal("25000"))

    def test_zero_share_result_is_rejected_without_raising_quantity(self):
        with self.assertRaises(InvalidQuantityError) as raised:
            size_position(
                EQUITY,
                Decimal("2500"),
                Decimal("1000"),
                Decimal("1000000"),
                LONG,
            )

        self.assertEqual(raised.exception.quantity, 0)
        self.assertEqual(raised.exception.risk_budget, Decimal("1000"))
        self.assertEqual(raised.exception.risk_per_share, Decimal("1500"))

    def test_incorrect_stop_placement_is_rejected(self):
        cases = (
            (LONG, Decimal("255")),
            (LONG, ENTRY),
            (SHORT, Decimal("245")),
            (SHORT, ENTRY),
        )
        for direction, stop in cases:
            with self.subTest(direction=direction, stop=stop):
                with self.assertRaises(InvalidStopError):
                    size_position(EQUITY, ENTRY, stop, CAPITAL, direction)

    def test_zero_or_negative_prices_are_rejected(self):
        cases = (
            (Decimal("0"), LONG_STOP),
            (Decimal("-250"), LONG_STOP),
            (ENTRY, Decimal("0")),
            (ENTRY, Decimal("-5")),
        )
        for entry, stop in cases:
            with self.subTest(entry=entry, stop=stop):
                with self.assertRaises(InvalidPriceError):
                    size_position(EQUITY, entry, stop, CAPITAL, LONG)

    def test_non_positive_equity_or_capital_is_rejected(self):
        with self.assertRaises(InvalidInputError):
            size_position(Decimal("0"), ENTRY, LONG_STOP, CAPITAL, LONG)
        with self.assertRaises(InvalidInputError):
            size_position(Decimal("-1"), ENTRY, LONG_STOP, CAPITAL, LONG)
        with self.assertRaises(InvalidInputError):
            size_position(EQUITY, ENTRY, LONG_STOP, Decimal("0"), LONG)

    def test_position_above_available_capital_is_rejected_without_resizing(self):
        with self.assertRaises(InsufficientCapitalError) as raised:
            size_position(EQUITY, ENTRY, LONG_STOP, Decimal("24999.99"), LONG)

        self.assertEqual(raised.exception.quantity, 100)
        self.assertEqual(raised.exception.position_notional, Decimal("25000"))
        self.assertEqual(raised.exception.available_capital, Decimal("24999.99"))


class TargetTests(unittest.TestCase):
    def test_long_target_is_one_to_one(self):
        target = calculate_target(LONG, ENTRY, LONG_STOP)

        self.assertEqual(target.target_price, Decimal("260"))
        self.assertEqual(target.stop_distance, Decimal("10"))
        self.assertEqual(target.reward_distance, Decimal("10"))
        self.assertEqual(target.reward_to_risk, Decimal("1"))

    def test_short_target_is_one_to_one(self):
        target = calculate_target(SHORT, ENTRY, SHORT_STOP)

        self.assertEqual(target.target_price, Decimal("240"))
        self.assertEqual(target.stop_distance, Decimal("10"))
        self.assertEqual(target.reward_distance, Decimal("10"))
        self.assertEqual(target.reward_to_risk, Decimal("1"))

    def test_incorrect_stop_is_rejected_before_a_target_is_produced(self):
        with self.assertRaises(InvalidStopError):
            calculate_target(LONG, ENTRY, SHORT_STOP)
        with self.assertRaises(InvalidStopError):
            calculate_target(SHORT, ENTRY, LONG_STOP)

    def test_short_target_at_or_below_zero_is_rejected(self):
        with self.assertRaises(InvalidPriceError):
            calculate_target(SHORT, Decimal("10"), Decimal("20"))


class DailyLimitTests(unittest.TestCase):
    def _at(self, hour, minute, day=28):
        return datetime(2026, 11, day, hour, minute, tzinfo=IST)

    def test_up_to_three_trades_are_allowed_on_one_kolkata_date(self):
        first = self._at(9, 50)
        second = self._at(10, 30)
        third = self._at(13, 15)

        self.assertEqual(count_trades_on_trading_date([], first), 0)
        ensure_daily_trade_allowed([], first)

        self.assertEqual(count_trades_on_trading_date([first], second), 1)
        ensure_daily_trade_allowed([first], second)

        taken = count_trades_on_trading_date([first, second], third)
        self.assertEqual(taken, 2)
        ensure_daily_trade_allowed([first, second], third)

    def test_fourth_trade_on_the_same_kolkata_date_is_rejected(self):
        existing = [self._at(9, 50), self._at(11, 0), self._at(14, 0)]
        proposed = self._at(15, 10)

        self.assertEqual(count_trades_on_trading_date(existing, proposed), 3)
        with self.assertRaises(DailyTradeLimitError) as raised:
            ensure_daily_trade_allowed(existing, proposed)

        self.assertEqual(raised.exception.trades_taken, 3)
        self.assertEqual(raised.exception.limit, 3)
        self.assertEqual(raised.exception.trading_day, date(2026, 11, 28))

    def test_next_kolkata_date_is_not_blocked_by_the_previous_day(self):
        existing = [self._at(9, 50), self._at(11, 0), self._at(14, 0)]
        next_day = self._at(9, 50, day=29)

        self.assertEqual(count_trades_on_trading_date(existing, next_day), 0)
        ensure_daily_trade_allowed(existing, next_day)

    def test_day_boundary_follows_kolkata_not_the_timestamp_wall_clock(self):
        # 28 Nov 2026 19:30 UTC is 29 Nov 2026 01:00 IST.
        proposed = datetime(2026, 11, 28, 19, 30, tzinfo=timezone.utc)
        self.assertEqual(trading_date(proposed), date(2026, 11, 29))

        filled_on_29 = [
            self._at(9, 45, day=29),
            self._at(10, 15, day=29),
            self._at(12, 0, day=29),
        ]
        with self.assertRaises(DailyTradeLimitError) as raised:
            ensure_daily_trade_allowed(filled_on_29, proposed)
        self.assertEqual(raised.exception.trading_day, date(2026, 11, 29))

        # The same UTC instant is a new trading day after three 28 Nov IST trades.
        filled_on_28 = [self._at(9, 50), self._at(11, 0), self._at(14, 0)]
        self.assertEqual(count_trades_on_trading_date(filled_on_28, proposed), 0)
        ensure_daily_trade_allowed(filled_on_28, proposed)

        # 15:00 in New York on 28 Nov is 01:30 IST on 29 Nov.
        new_york = datetime(
            2026, 11, 28, 15, 0, tzinfo=ZoneInfo("America/New_York")
        )
        self.assertEqual(trading_date(new_york), date(2026, 11, 29))

    def test_naive_timestamp_is_rejected(self):
        with self.assertRaises(InvalidInputError):
            trading_date(datetime(2026, 11, 28, 10, 0))
        with self.assertRaises(InvalidInputError):
            ensure_daily_trade_allowed([], datetime(2026, 11, 28, 10, 0))


class ProfitAndLossTests(unittest.TestCase):
    def test_long_gross_and_net_pnl(self):
        costs = TradeCosts(Decimal("40"), Decimal("15"))
        result = calculate_pnl(LONG, ENTRY, Decimal("260"), 100, costs)

        self.assertEqual(result.gross_pnl, Decimal("1000"))
        self.assertEqual(result.transaction_costs, Decimal("40"))
        self.assertEqual(result.slippage, Decimal("15"))
        self.assertEqual(result.net_pnl, Decimal("945"))

    def test_long_loss_still_subtracts_costs(self):
        costs = TradeCosts(Decimal("40"), Decimal("15"))
        result = calculate_pnl(LONG, ENTRY, Decimal("240"), 100, costs)

        self.assertEqual(result.gross_pnl, Decimal("-1000"))
        self.assertEqual(result.net_pnl, Decimal("-1055"))

    def test_short_gross_and_net_pnl(self):
        costs = TradeCosts(Decimal("40"), Decimal("15"))
        result = calculate_pnl(SHORT, ENTRY, Decimal("240"), 100, costs)

        self.assertEqual(result.gross_pnl, Decimal("1000"))
        self.assertEqual(result.net_pnl, Decimal("945"))

    def test_short_loss_still_subtracts_costs(self):
        costs = TradeCosts(Decimal("40"), Decimal("15"))
        result = calculate_pnl(SHORT, ENTRY, Decimal("260"), 100, costs)

        self.assertEqual(result.gross_pnl, Decimal("-1000"))
        self.assertEqual(result.net_pnl, Decimal("-1055"))

    def test_explicit_zero_costs_leave_net_equal_to_gross(self):
        costs = TradeCosts(Decimal("0"), Decimal("0"))
        result = calculate_pnl(LONG, ENTRY, Decimal("260"), 100, costs)

        self.assertEqual(result.gross_pnl, Decimal("1000"))
        self.assertEqual(result.net_pnl, Decimal("1000"))

    def test_negative_costs_are_rejected(self):
        with self.assertRaises(InvalidInputError):
            TradeCosts(Decimal("-1"), Decimal("0"))
        with self.assertRaises(InvalidInputError):
            TradeCosts(Decimal("0"), Decimal("-1"))

    def test_missing_cost_object_is_rejected(self):
        with self.assertRaises(InvalidInputError):
            calculate_pnl(LONG, ENTRY, Decimal("260"), 100, None)


class EquityTests(unittest.TestCase):
    def test_realized_profit_increases_equity_and_the_next_risk_budget(self):
        updated = apply_realized_pnl(EQUITY, Decimal("10000"))
        self.assertEqual(updated, Decimal("210000"))

        before = size_position(
            EQUITY, ENTRY, Decimal("247"), Decimal("100000"), LONG
        )
        after = size_position(
            updated, ENTRY, Decimal("247"), Decimal("100000"), LONG
        )

        self.assertEqual(before.quantity, 333)
        self.assertEqual(before.risk_budget, Decimal("1000"))
        self.assertEqual(after.risk_budget, Decimal("1050"))
        self.assertEqual(after.quantity, 350)

    def test_realized_loss_decreases_equity_and_the_next_risk_budget(self):
        updated = apply_realized_pnl(EQUITY, Decimal("-10000"))
        self.assertEqual(updated, Decimal("190000"))

        after = size_position(
            updated, ENTRY, Decimal("247"), Decimal("100000"), LONG
        )

        self.assertEqual(after.risk_budget, Decimal("950"))
        self.assertEqual(after.quantity, 316)

    def test_closed_trade_net_pnl_updates_equity(self):
        costs = TradeCosts(Decimal("40"), Decimal("15"))
        closed = calculate_pnl(LONG, ENTRY, Decimal("260"), 100, costs)
        updated = apply_realized_pnl(DEFAULT_RISK_CONFIG.starting_equity, closed.net_pnl)

        self.assertEqual(closed.net_pnl, Decimal("945"))
        self.assertEqual(updated, Decimal("200945"))


if __name__ == "__main__":
    unittest.main()
