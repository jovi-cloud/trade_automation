"""L10.4 NIFTY index-point shadow paper trading. Points only, never rupees, no orders."""

from src.paper_trading.engine import simulate_paper_session, simulate_paper_trade
from src.paper_trading.errors import (
    InvalidPaperSignalError,
    PaperTradingError,
    PaperTradingPersistenceError,
)
from src.paper_trading.models import (
    DEFAULT_EOD_CUTOFF,
    DIRECTION_LONG,
    DIRECTION_SHORT,
    PaperRejection,
    PaperSignal,
    PaperTradeResult,
)
from src.paper_trading.reporter import (
    PointsPerformanceReport,
    build_points_report,
    format_points_report,
)
from src.paper_trading.repository import PostgresPaperTradeRepository

__all__ = [
    "DEFAULT_EOD_CUTOFF",
    "DIRECTION_LONG",
    "DIRECTION_SHORT",
    "InvalidPaperSignalError",
    "PaperRejection",
    "PaperSignal",
    "PaperTradeResult",
    "PaperTradingError",
    "PaperTradingPersistenceError",
    "PointsPerformanceReport",
    "PostgresPaperTradeRepository",
    "build_points_report",
    "format_points_report",
    "simulate_paper_session",
    "simulate_paper_trade",
]
