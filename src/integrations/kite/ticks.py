"""Stage L1: Live Kite Connect tick normalisation and in-memory state.

Normalises raw KiteTicker binary/dict packets into timezone-aware (Asia/Kolkata),
Decimal-priced LiveTick records. Preserves missing/unavailable volume as None
(e.g., NIFTY 50 index packets) distinct from genuine zero volume (0).

No WebSocket connections, candle construction, or order endpoints are
implemented in this module.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from src.integrations.kite.errors import KiteTickError
from src.market_data.session import IST


def _positive_token(value):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise KiteTickError("instrument_token must be a positive integer")
    return value


def _positive_decimal(value, field_name):
    if isinstance(value, bool) or value is None:
        raise KiteTickError(f"{field_name} must be a positive finite number")
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError) as error:
        raise KiteTickError(f"Invalid {field_name}: {error}") from error
    if not number.is_finite() or number <= 0:
        raise KiteTickError(f"{field_name} must be greater than zero")
    return number


def _non_negative_decimal_or_zero(value, field_name):
    if isinstance(value, bool) or value is None:
        raise KiteTickError(f"{field_name} must be a non-negative finite number")
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError) as error:
        raise KiteTickError(f"Invalid {field_name}: {error}") from error
    if not number.is_finite() or number < 0:
        raise KiteTickError(f"{field_name} must be non-negative")
    return number


def _optional_volume(raw_tick):
    if "volume_traded" not in raw_tick or raw_tick["volume_traded"] is None:
        return None
    value = raw_tick["volume_traded"]
    if isinstance(value, bool) or isinstance(value, float) or not isinstance(value, int):
        raise KiteTickError("volume_traded must be an integer or None")
    if value < 0:
        raise KiteTickError("volume_traded cannot be negative")
    return value


def _optional_ist_timestamp(value, fallback_zone):
    if value is None:
        return None
    if not isinstance(value, datetime):
        raise KiteTickError("exchange_timestamp must be a datetime or None")
    if value.tzinfo is None:
        return value.replace(tzinfo=fallback_zone).astimezone(IST)
    return value.astimezone(IST)


def _require_aware_ist(value, field_name):
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise KiteTickError(f"{field_name} must be a timezone-aware datetime")
    return value.astimezone(IST)


@dataclass(frozen=True)
class LiveTick:
    """Normalised live market tick in Asia/Kolkata with Decimal prices.

    volume_traded is None when the packet carries no volume (such as NIFTY 50
    index packets) and int >= 0 when volume is reported.
    """

    symbol: str
    instrument_token: int
    mode: str
    tradable: bool
    last_price: Decimal
    volume_traded: int | None
    exchange_timestamp: datetime | None
    received_at: datetime
    ohlc: dict[str, Decimal] | None = None


def normalize_ticker_packet(
    raw_tick,
    symbol,
    *,
    received_at=None,
    exchange_naive_timezone=IST,
):
    """Convert one raw KiteTicker packet dict into a validated LiveTick."""
    if not isinstance(raw_tick, dict):
        raise KiteTickError("raw_tick must be a dictionary")
    if not isinstance(symbol, str) or not symbol.strip():
        raise KiteTickError("symbol must be a non-empty string")
    normalized_symbol = symbol.strip().upper()

    token = _positive_token(raw_tick.get("instrument_token"))
    mode = str(raw_tick.get("mode") or "unknown").strip().lower()
    tradable = bool(raw_tick.get("tradable", False))
    last_price = _positive_decimal(raw_tick.get("last_price"), "last_price")
    volume_traded = _optional_volume(raw_tick)
    exchange_ts = _optional_ist_timestamp(
        raw_tick.get("exchange_timestamp"),
        exchange_naive_timezone,
    )
    recv_ts = (
        datetime.now(IST)
        if received_at is None
        else _require_aware_ist(received_at, "received_at")
    )

    ohlc_raw = raw_tick.get("ohlc")
    ohlc = None
    if isinstance(ohlc_raw, dict):
        ohlc = {
            key: _non_negative_decimal_or_zero(ohlc_raw[key], f"ohlc.{key}")
            for key in ("open", "high", "low", "close")
            if key in ohlc_raw and ohlc_raw[key] is not None
        }

    return LiveTick(
        symbol=normalized_symbol,
        instrument_token=token,
        mode=mode,
        tradable=tradable,
        last_price=last_price,
        volume_traded=volume_traded,
        exchange_timestamp=exchange_ts,
        received_at=recv_ts,
        ohlc=ohlc,
    )


class LiveMarketState:
    """Thread-unsafe/caller-synchronized in-memory store for latest live ticks."""

    def __init__(self):
        self._latest = {}

    def update(self, tick):
        if not isinstance(tick, LiveTick):
            raise KiteTickError("tick must be a LiveTick")
        self._latest[tick.symbol] = tick
        return tick

    def get(self, symbol):
        if not isinstance(symbol, str) or not symbol.strip():
            return None
        return self._latest.get(symbol.strip().upper())

    def snapshot(self):
        return dict(self._latest)
