"""Momentum scanner settings.

The selection window is 09:45–10:00 Asia/Kolkata. Liquidity is off unless
min_turnover is set, so a stock is not dropped because of turnover by default.
"""

from dataclasses import dataclass
from datetime import time
from decimal import Decimal

from src.agents.momentum.errors import ScannerError
from src.market_data.models import TIMEFRAME_5M

DEFAULT_BENCHMARK = "NIFTY"


@dataclass(frozen=True)
class ScannerConfig:
    """Deterministic scanner limits.

    relative_volume_sessions is the number of prior available sessions
    required before a relative-volume figure is produced. Fewer sessions
    leave the figure unavailable.
    """

    timeframe: str = TIMEFRAME_5M
    window_start: time = time(9, 45)
    window_end: time = time(10, 0)
    benchmark_symbol: str = DEFAULT_BENCHMARK
    relative_volume_sessions: int = 20
    top_n: int = 10
    min_turnover: Decimal | None = None
    history_search_days: int = 120

    def __post_init__(self):
        if self.timeframe != TIMEFRAME_5M:
            raise ScannerError("momentum scanner v1 uses 5-minute bars")
        if self.window_start >= self.window_end:
            raise ScannerError("scan window start must be before its end")
        if (
            isinstance(self.relative_volume_sessions, bool)
            or not isinstance(self.relative_volume_sessions, int)
            or self.relative_volume_sessions < 1
        ):
            raise ScannerError("relative_volume_sessions must be a positive int")
        if isinstance(self.top_n, bool) or not isinstance(self.top_n, int) or self.top_n < 1:
            raise ScannerError("top_n must be a positive int")
        if (
            isinstance(self.history_search_days, bool)
            or not isinstance(self.history_search_days, int)
            or self.history_search_days < 1
        ):
            raise ScannerError("history_search_days must be a positive int")
        if self.min_turnover is not None and (
            not isinstance(self.min_turnover, Decimal) or self.min_turnover < 0
        ):
            raise ScannerError("min_turnover must be a non-negative Decimal or None")
        symbol = str(self.benchmark_symbol).strip().upper()
        if not symbol:
            raise ScannerError("benchmark_symbol is required")
        object.__setattr__(self, "benchmark_symbol", symbol)
