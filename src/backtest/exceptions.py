"""Exceptions for the L9 deterministic NIFTY backtesting engine."""


class BacktestError(Exception):
    """Base exception for all backtesting errors."""


class BacktestConfigError(BacktestError):
    """Raised when backtest configuration or cost parameters are invalid."""


class BacktestDataError(BacktestError):
    """Raised when historical market data fails validation or alignment."""


class BacktestExecutionError(BacktestError):
    """Raised when execution simulation encounters an invalid state."""
