"""Isolated deterministic NIFTY 50 index backtesting package (L9.2)."""

from src.backtest.costs import PointCostModel
from src.backtest.data_loader import AlignedSessionBars, load_aligned_sessions
from src.backtest.engine import NiftyBacktestEngine
from src.backtest.exceptions import (
    BacktestConfigError,
    BacktestDataError,
    BacktestError,
    BacktestExecutionError,
)
from src.backtest.models import (
    CONFLICT_STOP_FIRST,
    EXIT_EOD,
    EXIT_GAP_STOP,
    EXIT_GAP_TARGET,
    EXIT_STOP,
    EXIT_TARGET,
    BacktestConfig,
    BacktestResult,
    PerformanceMetrics,
    SessionResult,
    SignalEvent,
    SignalRejection,
    TradeRecord,
)
from src.backtest.strategies import (
    AfternoonRangeBreakoutStrategy,
    OpeningRangeBreakoutStrategy,
    OpeningRangeFadeStrategy,
    StrategySignalGenerator,
)

__all__ = [
    "AfternoonRangeBreakoutStrategy",
    "AlignedSessionBars",
    "BacktestConfig",
    "BacktestConfigError",
    "BacktestDataError",
    "BacktestError",
    "BacktestExecutionError",
    "BacktestResult",
    "CONFLICT_STOP_FIRST",
    "EXIT_EOD",
    "EXIT_GAP_STOP",
    "EXIT_GAP_TARGET",
    "EXIT_STOP",
    "EXIT_TARGET",
    "NiftyBacktestEngine",
    "OpeningRangeBreakoutStrategy",
    "OpeningRangeFadeStrategy",
    "PerformanceMetrics",
    "PointCostModel",
    "SessionResult",
    "SignalEvent",
    "SignalRejection",
    "StrategySignalGenerator",
    "TradeRecord",
    "load_aligned_sessions",
]
