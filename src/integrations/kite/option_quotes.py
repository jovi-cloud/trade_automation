"""Normalize Kite full-mode option and index packets (pure).

Preserves exchange timestamps separately from local receipt time. Never substitutes
LTP for bid/ask or invents missing book fields. Origin for desk observations is
KITE_LIVE. No order APIs.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Mapping

from src.market_data.observations import MarketObservation
from src.integrations.kite.nfo_instruments import (
    IndexInstrument,
    InstrumentSelectionError,
    OptionContract,
    _as_decimal,
    _parse_positive_int,
)
from src.integrations.kite.option_selection import (
    SelectionConfig,
    require_approved_nifty_multiplier,
)
from src.market_data.session import IST

ORIGIN_KITE_LIVE = "KITE_LIVE"
MAX_QUOTE_AGE_SECONDS = 15.0


@dataclass(frozen=True)
class QuoteObservation:
    instrument_token: int
    bid: Decimal | None
    ask: Decimal | None
    last_price: Decimal | None
    open_interest: int | None
    volume: int | None
    exchange_timestamp: datetime | None
    received_at: datetime | None
    packet_mode: str | None = None
    bid_levels: int = 0
    ask_levels: int = 0
    bid_quantity: int | None = None
    ask_quantity: int | None = None


@dataclass(frozen=True)
class IndexObservation:
    instrument_token: int
    last_price: Decimal
    exchange_timestamp: datetime | None
    received_at: datetime
    volume: int | None = None


def book_verdict(bid: Any, ask: Any) -> str | None:
    """Zero-tolerance book rules. None means valid."""
    if bid is None:
        return "BID_MISSING"
    if ask is None:
        return "ASK_MISSING"
    bid_value = _as_decimal(bid)
    ask_value = _as_decimal(ask)
    if bid_value is None:
        return "BID_MISSING"
    if ask_value is None:
        return "ASK_MISSING"
    if bid_value <= 0:
        return "BID_NON_POSITIVE"
    if ask_value <= 0:
        return "ASK_NON_POSITIVE"
    if ask_value < bid_value:
        return "CROSSED_BOOK"
    return None


def freshness_verdict(
    exchange_timestamp: datetime | None,
    received_at: datetime | None,
    now: datetime,
    max_age_seconds: float = MAX_QUOTE_AGE_SECONDS,
) -> str | None:
    if exchange_timestamp is None:
        return "EXCHANGE_TIMESTAMP_MISSING"
    if exchange_timestamp.tzinfo is None or now.tzinfo is None:
        return "EXCHANGE_TIMESTAMP_NAIVE"
    exchange_age = (now - exchange_timestamp).total_seconds()
    if exchange_age > max_age_seconds:
        return "STALE_EXCHANGE_TIME"
    if exchange_age < -max_age_seconds:
        return "EXCHANGE_TIMESTAMP_IN_FUTURE"
    if received_at is not None and (now - received_at).total_seconds() > max_age_seconds:
        return "STALE_RECEIPT_TIME"
    return None


def _ist_timestamp(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.strip())
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=IST)


def _levels(side: Any) -> list[Mapping[str, Any]]:
    if not isinstance(side, list):
        return []
    return [level for level in side if isinstance(level, Mapping)]


def extract_option_quote(
    raw: Mapping[str, Any],
    *,
    received_at: datetime | None = None,
) -> QuoteObservation:
    """Parse one raw option packet. Missing bid/ask stay None; never invent prices."""
    token = _parse_positive_int(raw.get("instrument_token"), "instrument_token")
    depth = raw.get("depth")
    depth = depth if isinstance(depth, Mapping) else {}
    buy = _levels(depth.get("buy"))
    sell = _levels(depth.get("sell"))
    oi_raw = raw.get("oi")
    oi_present = isinstance(oi_raw, int) and not isinstance(oi_raw, bool) and oi_raw >= 0
    volume_raw = raw.get("volume_traded")
    volume = (
        volume_raw
        if isinstance(volume_raw, int) and not isinstance(volume_raw, bool) and volume_raw >= 0
        else None
    )
    bid_qty = buy[0].get("quantity") if buy else None
    ask_qty = sell[0].get("quantity") if sell else None
    return QuoteObservation(
        instrument_token=token,
        bid=_as_decimal(buy[0].get("price")) if buy else None,
        ask=_as_decimal(sell[0].get("price")) if sell else None,
        last_price=_as_decimal(raw.get("last_price")),
        open_interest=oi_raw if oi_present else None,
        volume=volume,
        exchange_timestamp=_ist_timestamp(raw.get("exchange_timestamp")),
        received_at=received_at,
        packet_mode=raw.get("mode") if isinstance(raw.get("mode"), str) else None,
        bid_levels=sum(1 for level in buy if _as_decimal(level.get("price")) is not None),
        ask_levels=sum(1 for level in sell if _as_decimal(level.get("price")) is not None),
        bid_quantity=bid_qty if isinstance(bid_qty, int) and not isinstance(bid_qty, bool) else None,
        ask_quantity=ask_qty if isinstance(ask_qty, int) and not isinstance(ask_qty, bool) else None,
    )


def extract_index_observation(
    raw: Mapping[str, Any],
    *,
    received_at: datetime,
    expected_token: int,
) -> IndexObservation:
    token = _parse_positive_int(raw.get("instrument_token"), "instrument_token")
    if token != expected_token:
        raise InstrumentSelectionError(
            "INDEX_TOKEN_MISMATCH",
            f"packet token {token} is not the NIFTY 50 token {expected_token}",
        )
    last = _as_decimal(raw.get("last_price"))
    if last is None or last <= 0:
        raise InstrumentSelectionError("INDEX_PRICE_INVALID", "index last_price must be positive")
    if received_at.tzinfo is None:
        raise InstrumentSelectionError("RECEIPT_TIME_NAIVE", "received_at must be timezone-aware")
    volume_raw = raw.get("volume_traded")
    volume = (
        volume_raw
        if isinstance(volume_raw, int) and not isinstance(volume_raw, bool) and volume_raw >= 0
        else None
    )
    return IndexObservation(
        instrument_token=token,
        last_price=last,
        exchange_timestamp=_ist_timestamp(raw.get("exchange_timestamp")),
        received_at=received_at.astimezone(IST),
        volume=volume,
    )


def to_market_observation(
    *,
    contract: OptionContract,
    quote: QuoteObservation,
    spot: Decimal,
    index: IndexInstrument,
    config: SelectionConfig | None = None,
    metadata_as_of: datetime | None = None,
) -> MarketObservation:
    """Map a validated option quote into the desk MarketObservation model."""
    settings = SelectionConfig() if config is None else config
    try:
        multiplier = require_approved_nifty_multiplier(settings.paper_multiplier)
    except ValueError as error:
        raise InstrumentSelectionError("MULTIPLIER_INVALID", str(error)) from error
    book = book_verdict(quote.bid, quote.ask)
    if book is not None:
        raise InstrumentSelectionError("BOOK_INVALID", book)
    if quote.exchange_timestamp is None:
        raise InstrumentSelectionError("EXCHANGE_TIMESTAMP_MISSING", "option packet has no exchange time")
    if quote.bid is None or quote.ask is None:
        raise InstrumentSelectionError("BOOK_INVALID", "bid and ask are required")
    if contract.lot_size <= 0:
        raise InstrumentSelectionError("LOT_SIZE_INVALID", "lot_size must be positive")
    premium = ((quote.bid + quote.ask) / Decimal("2")).quantize(Decimal("0.01"))
    as_of = metadata_as_of or quote.received_at or quote.exchange_timestamp
    return MarketObservation(
        at=quote.exchange_timestamp,
        spot=spot,
        underlying_close=spot,
        bid=quote.bid,
        ask=quote.ask,
        premium=premium,
        origin=ORIGIN_KITE_LIVE,
        last_price=quote.last_price,
        symbol=contract.tradingsymbol,
        option_type=contract.option_type,
        expiry=contract.expiry,
        strike=contract.strike,
        lot_size=contract.lot_size,
        multiplier=multiplier,
        tick_size=contract.tick_size,
        metadata_as_of=as_of,
        volume=quote.volume,
    )
