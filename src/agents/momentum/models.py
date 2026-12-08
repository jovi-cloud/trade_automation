"""Watchlist output. These records are not trade signals or orders."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

WATCHLIST_CANDIDATES = "WATCHLIST_CANDIDATES"
WATCHLIST_CANDIDATE = "WATCHLIST_CANDIDATE"
RESULT_NOTE = (
    "WATCHLIST CANDIDATES only. These are not trade signals, "
    "not orders, and not confirmed setups."
)

WARNING_PREVIOUS_CLOSE = "previous_close_unavailable"
WARNING_SESSION_OPEN = "session_open_unavailable"
WARNING_LATEST_PRICE = "latest_price_unavailable"
WARNING_PARTIAL_SESSION = "partial_session"
WARNING_RELATIVE_STRENGTH = "relative_strength_unavailable"
WARNING_BENCHMARK = "benchmark_unavailable"
WARNING_BENCHMARK_SESSION = "benchmark_session_mismatch"
WARNING_RELATIVE_VOLUME = "relative_volume_unavailable"
WARNING_VOLUME_HISTORY = "insufficient_volume_history"
WARNING_INCOMPLETE = "incomplete_candle_excluded"
WARNING_FORMING = "forming_or_future_candle_excluded"
WARNING_INVALID = "invalid_candle_excluded"
WARNING_DUPLICATE = "duplicate_candle_excluded"
WARNING_TURNOVER = "below_min_turnover"

DIRECTION_POSITIVE = "positive"
DIRECTION_NEGATIVE = "negative"
DIRECTION_NEUTRAL = "neutral"
DIRECTION_UNAVAILABLE = "unavailable"

WATCHLIST_STRONGEST = "strongest"
WATCHLIST_WEAKEST = "weakest"
WATCHLIST_UNRANKED = "unranked"
WATCHLIST_FILTERED = "filtered"


def freeze_warnings(warnings):
    return tuple(sorted(set(warnings)))


@dataclass(frozen=True)
class SymbolSnapshot:
    """Prices and volumes visible at the scan timestamp for one symbol."""

    symbol: str
    previous_close: Decimal | None
    previous_session: date | None
    session_open: Decimal | None
    latest_open: Decimal | None
    latest_close: Decimal | None
    latest_timestamp: datetime | None
    cumulative_volume: int | None
    historical_cumulative_volumes: tuple
    approximate_turnover: Decimal
    warnings: tuple


@dataclass(frozen=True)
class WatchlistCandidate:
    """One ranked or reported symbol. classification is never a trade signal."""

    symbol: str
    scan_timestamp: datetime
    direction: str
    percentage_change: Decimal | None
    change_from_open: Decimal | None
    latest_candle_return: Decimal | None
    relative_strength: Decimal | None
    relative_volume: Decimal | None
    approximate_turnover: Decimal
    latest_completed_timestamp: datetime | None
    warnings: tuple
    ranking_position: int | None = None
    watchlist: str = WATCHLIST_UNRANKED
    classification: str = WATCHLIST_CANDIDATE


@dataclass(frozen=True)
class ScanResult:
    """Strongest and weakest watchlists for one scan timestamp."""

    label: str
    note: str
    scan_timestamp: datetime
    timeframe: str
    benchmark_symbol: str
    benchmark_percentage_change: Decimal | None
    benchmark_warnings: tuple
    long_watchlist: tuple
    short_watchlist: tuple
    unranked: tuple
    filtered_by_liquidity: tuple
