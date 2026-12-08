"""Risk settings for the trading desk.

Every risk figure used by the engine is defined here. Transaction costs and
slippage are not given a silent default of zero: callers pass a TradeCosts
value into the P&L calculation.
"""

from dataclasses import dataclass
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.risk.errors import InvalidInputError


def _positive_decimal(value, name):
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise InvalidInputError(f"{name} must be a positive finite Decimal")
    return value


def _non_negative_decimal(value, name):
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise InvalidInputError(
            f"{name} must be a non-negative finite Decimal"
        )
    return value


@dataclass(frozen=True)
class RiskConfig:
    """Desk risk limits.

    risk_per_trade is a fraction of current equity. Decimal("0.005") is 0.5%.
    gross_reward_to_risk is reward divided by risk. Decimal("1") is 1:1.
    max_trades_per_day is a hard cap, not a quota to fill.
    """

    starting_equity: Decimal = Decimal("200000")
    risk_per_trade: Decimal = Decimal("0.005")
    gross_reward_to_risk: Decimal = Decimal("1")
    max_trades_per_day: int = 3
    timezone_name: str = "Asia/Kolkata"

    def __post_init__(self):
        _positive_decimal(self.starting_equity, "starting_equity")
        risk = _positive_decimal(self.risk_per_trade, "risk_per_trade")
        if risk > 1:
            raise InvalidInputError("risk_per_trade cannot exceed 1")
        _positive_decimal(self.gross_reward_to_risk, "gross_reward_to_risk")
        if isinstance(self.max_trades_per_day, bool) or not isinstance(
            self.max_trades_per_day, int
        ):
            raise InvalidInputError("max_trades_per_day must be a positive int")
        if self.max_trades_per_day < 1:
            raise InvalidInputError("max_trades_per_day must be a positive int")
        if not isinstance(self.timezone_name, str) or not self.timezone_name:
            raise InvalidInputError("timezone_name must be a time zone name")
        try:
            ZoneInfo(self.timezone_name)
        except ZoneInfoNotFoundError as error:
            raise InvalidInputError(
                f"Unknown timezone: {self.timezone_name}"
            ) from error

    def timezone(self):
        """Return the trading time zone. Day boundaries use this zone only."""
        return ZoneInfo(self.timezone_name)


@dataclass(frozen=True)
class TradeCosts:
    """Explicit INR costs for one closed trade.

    transaction_costs covers brokerage, taxes, and exchange charges.
    slippage is the execution shortfall. Pass Decimal("0") only when the
    caller has decided that a particular figure is zero.
    """

    transaction_costs: Decimal
    slippage: Decimal

    def __post_init__(self):
        _non_negative_decimal(self.transaction_costs, "transaction_costs")
        _non_negative_decimal(self.slippage, "slippage")


DEFAULT_RISK_CONFIG = RiskConfig()
