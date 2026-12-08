"""Normalized OHLCV bar used by every provider and by storage."""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from src.market_data.errors import MarketDataError

TIMEFRAME_5M = "5m"
NSE = "NSE"
SYNTHETIC_SOURCE = "synthetic"
HISTORICAL_CSV_SOURCE = "historical_csv"
VOLUME_AVAILABLE = "AVAILABLE"
VOLUME_UNAVAILABLE = "UNAVAILABLE"
_VALID_VOLUME_STATUSES = (VOLUME_AVAILABLE, VOLUME_UNAVAILABLE)


def _decimal(value, name):
    if isinstance(value, bool) or isinstance(value, float):
        raise MarketDataError(f"{name} must be a Decimal, int, or numeric string")
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, str):
        try:
            number = Decimal(value.strip())
        except InvalidOperation as error:
            raise MarketDataError(f"{name} is not a valid number") from error
    else:
        raise MarketDataError(f"{name} must be a Decimal, int, or numeric string")
    if not number.is_finite():
        raise MarketDataError(f"{name} must be a finite number")
    return number


def _whole_volume(value):
    if isinstance(value, bool) or isinstance(value, float):
        raise MarketDataError("volume must be a whole number")
    if isinstance(value, str):
        try:
            number = Decimal(value.strip())
        except InvalidOperation as error:
            raise MarketDataError("volume is not a valid number") from error
        if number != number.to_integral_value():
            raise MarketDataError("volume must be a whole number")
        value = int(number)
    if not isinstance(value, int):
        raise MarketDataError("volume must be a whole number")
    return value


@dataclass(frozen=True)
class MarketBar:
    """One OHLCV candle.

    timestamp is the candle open time and must be timezone-aware.
    source identifies where the candle came from. Synthetic candles use
    the source value "synthetic" and must not be treated as exchange prints.
    is_complete is false while a candle is still forming. Callers that need
    confirmed candles have to filter on this flag.
    """

    symbol: str
    exchange: str
    timeframe: str
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    source: str
    is_complete: bool
    volume_status: str = VOLUME_AVAILABLE

    def __post_init__(self):
        symbol = str(self.symbol).strip().upper()
        exchange = str(self.exchange).strip().upper()
        timeframe = str(self.timeframe).strip()
        source = str(self.source).strip()
        if not symbol or len(symbol) > 30:
            raise MarketDataError("symbol must be 1 to 30 characters")
        if not exchange or len(exchange) > 10:
            raise MarketDataError("exchange must be 1 to 10 characters")
        if not timeframe or len(timeframe) > 10:
            raise MarketDataError("timeframe must be 1 to 10 characters")
        if not source or len(source) > 50:
            raise MarketDataError("source must be 1 to 50 characters")
        if not isinstance(self.timestamp, datetime) or self.timestamp.tzinfo is None:
            raise MarketDataError(
                "timestamp must be timezone-aware. "
                "Pass an explicit zone; the computer's local zone is not used."
            )
        if not isinstance(self.is_complete, bool):
            raise MarketDataError("is_complete must be a boolean")
        if not isinstance(self.volume_status, str):
            raise MarketDataError("volume_status must be AVAILABLE or UNAVAILABLE")
        volume_status = self.volume_status.strip().upper()
        if volume_status not in _VALID_VOLUME_STATUSES:
            raise MarketDataError("volume_status must be AVAILABLE or UNAVAILABLE")
        parsed_volume = _whole_volume(self.volume)
        if volume_status == VOLUME_UNAVAILABLE and parsed_volume != 0:
            raise MarketDataError(
                "volume must be 0 when volume_status is UNAVAILABLE"
            )
        object.__setattr__(self, "symbol", symbol)
        object.__setattr__(self, "exchange", exchange)
        object.__setattr__(self, "timeframe", timeframe)
        object.__setattr__(self, "source", source)
        object.__setattr__(self, "open", _decimal(self.open, "open"))
        object.__setattr__(self, "high", _decimal(self.high, "high"))
        object.__setattr__(self, "low", _decimal(self.low, "low"))
        object.__setattr__(self, "close", _decimal(self.close, "close"))
        object.__setattr__(self, "volume", parsed_volume)
        object.__setattr__(self, "volume_status", volume_status)

    def identity(self):
        """Symbol, timeframe, and absolute timestamp. Equal instants match."""
        return (
            self.symbol,
            self.timeframe,
            self.timestamp.astimezone(timezone.utc),
        )
