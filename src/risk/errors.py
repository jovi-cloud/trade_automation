"""Rejections raised by the deterministic risk engine."""


class RiskError(ValueError):
    """Base class for risk-engine rejections."""


class InvalidInputError(RiskError):
    """An input has the wrong type or is outside the allowed range."""


class InvalidPriceError(RiskError):
    """A price is missing, non-finite, zero, or negative."""


class InvalidStopError(RiskError):
    """The stop is on the wrong side of the entry for the trade direction."""


class InvalidQuantityError(RiskError):
    """The risk budget does not cover one whole share.

    The engine does not raise the quantity to 1.
    """

    def __init__(self, quantity, risk_budget, risk_per_share):
        self.quantity = quantity
        self.risk_budget = risk_budget
        self.risk_per_share = risk_per_share
        super().__init__(
            "Risk budget "
            f"{risk_budget} covers {quantity} whole shares at "
            f"{risk_per_share} risk per share. Quantity was not increased."
        )


class InsufficientCapitalError(RiskError):
    """The sized position costs more than the capital available for it.

    The engine does not reduce the quantity to fit.
    """

    def __init__(self, quantity, position_notional, available_capital):
        self.quantity = quantity
        self.position_notional = position_notional
        self.available_capital = available_capital
        super().__init__(
            f"Position notional {position_notional} for {quantity} shares "
            f"exceeds available capital {available_capital}. "
            "Quantity was not reduced."
        )


class DailyTradeLimitError(RiskError):
    """The Asia/Kolkata trading date already has the maximum number of trades."""

    def __init__(self, trading_day, limit, trades_taken):
        self.trading_day = trading_day
        self.limit = limit
        self.trades_taken = trades_taken
        super().__init__(
            f"{trades_taken} trades already recorded on {trading_day} "
            f"(Asia/Kolkata). The maximum is {limit}."
        )
