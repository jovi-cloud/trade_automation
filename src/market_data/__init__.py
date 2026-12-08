"""Provider-independent historical market data.

Live vendor access is not implemented. Use CsvMarketDataProvider for files
or SyntheticMarketDataProvider for labelled test candles.
"""

from src.market_data.csv_provider import CsvMarketDataProvider
from src.market_data.errors import (
    CsvLoadError,
    MarketDataError,
    MarketDataQualityError,
    ValidationIssue,
)
from src.market_data.models import (
    HISTORICAL_CSV_SOURCE,
    NSE,
    SYNTHETIC_SOURCE,
    TIMEFRAME_5M,
    VOLUME_AVAILABLE,
    VOLUME_UNAVAILABLE,
    MarketBar,
)
from src.market_data.provider import MarketDataProvider
from src.market_data.session import IST, find_session_coverage, session_bar_times
from src.market_data.synthetic import SYNTHETIC_SCENARIOS, SyntheticMarketDataProvider
from src.market_data.validation import BarValidation, confirmed_bars, validate_bars

__all__ = [
    "BarValidation",
    "CsvLoadError",
    "CsvMarketDataProvider",
    "HISTORICAL_CSV_SOURCE",
    "IST",
    "MarketBar",
    "MarketDataError",
    "MarketDataProvider",
    "MarketDataQualityError",
    "NSE",
    "SYNTHETIC_SCENARIOS",
    "SYNTHETIC_SOURCE",
    "SyntheticMarketDataProvider",
    "TIMEFRAME_5M",
    "VOLUME_AVAILABLE",
    "VOLUME_UNAVAILABLE",
    "ValidationIssue",
    "confirmed_bars",
    "find_session_coverage",
    "session_bar_times",
    "validate_bars",
]
