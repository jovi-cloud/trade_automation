"""Deterministic position sizing, targets, daily limits, and P&L.

Share quantity is a positive whole number. Cash amounts use Decimal.
Trading dates are calendar dates in the configured zone, Asia/Kolkata by
default. This module does not read market data or call a model.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_DOWN, Decimal, InvalidOperation

from src.risk.config import DEFAULT_RISK_CONFIG, TradeCosts
from src.risk.errors import (
    DailyTradeLimitError,
    InsufficientCapitalError,
    InvalidInputError,
    InvalidPriceError,
    InvalidQuantityError,
    InvalidStopError,
)

LONG = "LONG"
SHORT = "SHORT"
_DIRECTIONS = (LONG, SHORT)


@dataclass(frozen=True)
class PositionSize:
    """Risk-based share quantity before any order is sent."""

    direction: str
    quantity: int
    risk_budget: Decimal
    risk_per_share: Decimal
    position_notional: Decimal
    entry_price: Decimal
    stop_price: Decimal


@dataclass(frozen=True)
class TradeTarget:
    """Limit price that keeps the configured gross reward-to-risk ratio."""

    direction: str
    entry_price: Decimal
    stop_price: Decimal
    target_price: Decimal
    stop_distance: Decimal
    reward_distance: Decimal
    reward_to_risk: Decimal


@dataclass(frozen=True)
class ProfitAndLoss:
    """Gross price P&L and net P&L after explicit costs."""

    direction: str
    quantity: int
    gross_pnl: Decimal
    transaction_costs: Decimal
    slippage: Decimal
    net_pnl: Decimal


def _config(config):
    if config is None:
        return DEFAULT_RISK_CONFIG
    return config


def _to_decimal(value, name):
    if isinstance(value, bool):
        raise InvalidPriceError(f"{name} must be a Decimal, int, or numeric string")
    if isinstance(value, float):
        raise InvalidPriceError(
            f"{name} must be a Decimal, int, or numeric string, not float"
        )
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, str):
        try:
            number = Decimal(value)
        except InvalidOperation as error:
            raise InvalidPriceError(f"{name} is not a valid number") from error
    else:
        raise InvalidPriceError(f"{name} must be a Decimal, int, or numeric string")

    if not number.is_finite():
        raise InvalidPriceError(f"{name} must be a finite number")
    return number


def _require_positive_price(value, name):
    number = _to_decimal(value, name)
    if number <= 0:
        raise InvalidPriceError(f"{name} must be greater than zero")
    return number


def _require_positive_amount(value, name):
    try:
        number = _to_decimal(value, name)
    except InvalidPriceError as error:
        raise InvalidInputError(str(error)) from error
    if number <= 0:
        raise InvalidInputError(f"{name} must be greater than zero")
    return number


def _require_direction(direction):
    if direction not in _DIRECTIONS:
        raise InvalidInputError("direction must be LONG or SHORT")
    return direction


def _require_stop(direction, entry_price, stop_price):
    """Return the positive per-share risk after checking stop placement."""
    if direction == LONG and stop_price >= entry_price:
        raise InvalidStopError(
            "LONG stop must be below the entry price"
        )
    if direction == SHORT and stop_price <= entry_price:
        raise InvalidStopError(
            "SHORT stop must be above the entry price"
        )
    return abs(entry_price - stop_price)


def _require_whole_quantity(quantity):
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise InvalidInputError("quantity must be a positive whole number")
    return quantity


def size_position(
    equity,
    entry_price,
    stop_price,
    available_capital,
    direction,
    config=None,
):
    """Size a stock position in whole shares.

    risk budget = equity × risk_per_trade
    risk per share = absolute distance from entry to stop
    quantity = floor(risk budget / risk per share)

    The quantity is rejected when it is below 1 or when
    quantity × entry exceeds available_capital. It is never rounded up
    and never cut down to fit the capital.
    """
    settings = _config(config)
    direction = _require_direction(direction)
    equity = _require_positive_amount(equity, "equity")
    entry = _require_positive_price(entry_price, "entry_price")
    stop = _require_positive_price(stop_price, "stop_price")
    capital = _require_positive_amount(available_capital, "available_capital")
    risk_per_share = _require_stop(direction, entry, stop)

    risk_budget = equity * settings.risk_per_trade
    quantity = int(
        (risk_budget / risk_per_share).to_integral_value(rounding=ROUND_DOWN)
    )
    if quantity < 1:
        raise InvalidQuantityError(quantity, risk_budget, risk_per_share)

    notional = Decimal(quantity) * entry
    if notional > capital:
        raise InsufficientCapitalError(quantity, notional, capital)

    return PositionSize(
        direction=direction,
        quantity=quantity,
        risk_budget=risk_budget,
        risk_per_share=risk_per_share,
        position_notional=notional,
        entry_price=entry,
        stop_price=stop,
    )


def calculate_target(direction, entry_price, stop_price, config=None):
    """Price target at the configured gross reward-to-risk ratio.

    LONG target = entry + stop distance × ratio.
    SHORT target = entry - stop distance × ratio.
    With the default ratio of 1, reward per share equals risk per share.
    """
    settings = _config(config)
    direction = _require_direction(direction)
    entry = _require_positive_price(entry_price, "entry_price")
    stop = _require_positive_price(stop_price, "stop_price")
    stop_distance = _require_stop(direction, entry, stop)
    reward_distance = stop_distance * settings.gross_reward_to_risk

    if direction == LONG:
        target = entry + reward_distance
    else:
        target = entry - reward_distance

    if target <= 0:
        raise InvalidPriceError("target_price must be greater than zero")

    return TradeTarget(
        direction=direction,
        entry_price=entry,
        stop_price=stop,
        target_price=target,
        stop_distance=stop_distance,
        reward_distance=reward_distance,
        reward_to_risk=reward_distance / stop_distance,
    )


def trading_date(timestamp, config=None):
    """Calendar date of a timestamp in the trading time zone.

    Naive timestamps are rejected so the computer's local zone cannot
    decide which trading day a trade belongs to.
    """
    if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
        raise InvalidInputError(
            "timestamp must be timezone-aware; trading dates use "
            f"{_config(config).timezone_name}"
        )
    return timestamp.astimezone(_config(config).timezone()).date()


def count_trades_on_trading_date(existing_trade_times, proposed_time, config=None):
    """Count existing trades on the proposed timestamp's trading date."""
    settings = _config(config)
    day = trading_date(proposed_time, settings)
    count = 0
    for existing in existing_trade_times:
        if trading_date(existing, settings) == day:
            count += 1
    return count


def ensure_daily_trade_allowed(existing_trade_times, proposed_time, config=None):
    """Allow another trade only while the trading date is under the cap.

    Three existing trades block a fourth. Fewer than three does not create
    an obligation to trade. The date rolls at midnight in Asia/Kolkata.
    """
    settings = _config(config)
    day = trading_date(proposed_time, settings)
    taken = count_trades_on_trading_date(
        existing_trade_times,
        proposed_time,
        settings,
    )
    if taken >= settings.max_trades_per_day:
        raise DailyTradeLimitError(day, settings.max_trades_per_day, taken)


def calculate_pnl(direction, entry_price, exit_price, quantity, costs):
    """Gross and net P&L for a closed stock position.

    LONG gross = (exit - entry) × quantity
    SHORT gross = (entry - exit) × quantity
    net = gross - transaction_costs - slippage

    costs must be a TradeCosts instance. Slippage is subtracted only when
    the caller supplies it.
    """
    if not isinstance(costs, TradeCosts):
        raise InvalidInputError("costs must be a TradeCosts value")

    direction = _require_direction(direction)
    entry = _require_positive_price(entry_price, "entry_price")
    exit_price = _require_positive_price(exit_price, "exit_price")
    quantity = _require_whole_quantity(quantity)
    shares = Decimal(quantity)

    if direction == LONG:
        gross = (exit_price - entry) * shares
    else:
        gross = (entry - exit_price) * shares

    net = gross - costs.transaction_costs - costs.slippage
    return ProfitAndLoss(
        direction=direction,
        quantity=quantity,
        gross_pnl=gross,
        transaction_costs=costs.transaction_costs,
        slippage=costs.slippage,
        net_pnl=net,
    )


def apply_realized_pnl(equity, net_pnl):
    """Return equity after adding realized net P&L.

    A loss reduces equity. Later position sizes use the returned equity,
    so the rupee risk budget changes with the account.
    """
    equity = _require_positive_amount(equity, "equity")
    try:
        realized = _to_decimal(net_pnl, "net_pnl")
    except InvalidPriceError as error:
        raise InvalidInputError(str(error)) from error
    return equity + realized
