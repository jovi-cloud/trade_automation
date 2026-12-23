"""Build desk OptionsChainSnapshot rows from OptionsLiveFeed (S7 / O4).

Market-data only. Uses Kite NFO lot_size and tick_size, and the owner-approved
NIFTY options multiplier of Decimal("1"). Never fabricates quotes or orders.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from src.desk_ops.feeds import OptionsChainSnapshot
from src.integrations.kite.nfo_instruments import InstrumentSelectionError, OptionContract
from src.integrations.kite.option_quotes import (
    QuoteObservation,
    book_verdict,
    freshness_verdict,
)
from src.integrations.kite.option_selection import (
    APPROVED_NIFTY_OPTIONS_MULTIPLIER,
    STATUS_FAILED_CLOSED,
    require_approved_nifty_multiplier,
)
from src.operational_risk import option_sizing as sizing
from src.options_engine.engine import ChainRow

if TYPE_CHECKING:
    from src.integrations.kite.options_live_feed import OptionsLiveFeed


def contract_metadata_for(
    contract: OptionContract,
    *,
    as_of: datetime,
    multiplier: Decimal | None = None,
) -> sizing.ContractMetadata:
    """Map NFO contract + approved multiplier into ContractMetadata."""
    try:
        mult = require_approved_nifty_multiplier(
            APPROVED_NIFTY_OPTIONS_MULTIPLIER if multiplier is None else multiplier
        )
    except ValueError as error:
        raise InstrumentSelectionError("MULTIPLIER_INVALID", str(error)) from error
    if contract.lot_size <= 0:
        raise InstrumentSelectionError("LOT_SIZE_INVALID", "lot_size must be positive")
    if contract.tick_size <= 0:
        raise InstrumentSelectionError("TICK_SIZE_INVALID", "tick_size must be positive")
    option_type = str(contract.option_type or "").strip().upper()
    if option_type not in ("CE", "PE"):
        raise InstrumentSelectionError("OPTION_TYPE_INVALID", f"unsupported type {option_type!r}")
    return sizing.ContractMetadata(
        symbol=contract.tradingsymbol,
        underlying="NIFTY",
        option_type=option_type,
        expiry=contract.expiry,
        strike=contract.strike,
        lot_size=contract.lot_size,
        multiplier=mult,
        tick_size=contract.tick_size,
        as_of=as_of,
    )


def option_quote_for(contract: OptionContract, quote: QuoteObservation) -> sizing.OptionQuote:
    """Map a validated live quote; never invent bid/ask."""
    book = book_verdict(quote.bid, quote.ask)
    if book is not None:
        raise InstrumentSelectionError("BOOK_INVALID", book)
    if quote.bid is None or quote.ask is None:
        raise InstrumentSelectionError("BOOK_INVALID", "bid and ask are required")
    if quote.exchange_timestamp is None:
        raise InstrumentSelectionError("EXCHANGE_TIMESTAMP_MISSING", "option packet has no exchange time")
    if quote.last_price is not None and quote.last_price <= 0:
        raise InstrumentSelectionError("LTP_INVALID", "last_price must be positive when present")
    return sizing.OptionQuote(
        symbol=contract.tradingsymbol,
        bid=quote.bid,
        ask=quote.ask,
        quote_time=quote.exchange_timestamp,
        volume=quote.volume,
        open_interest=quote.open_interest,
    )


def build_options_chain_snapshot(
    live_feed: "OptionsLiveFeed",
    now: datetime,
) -> OptionsChainSnapshot:
    """Assemble a complete selected-window snapshot or fail closed with empty rows.

    Fail closed when:
    - approved multiplier config is missing/invalid
    - selection failed or lacks both CE and PE
    - index quote missing or stale
    - any selected contract lacks a fresh valid quote
    - lot size / tick / identity metadata is invalid
    """
    if now.tzinfo is None:
        raise InstrumentSelectionError("CLOCK_NAIVE", "snapshot clock must be timezone-aware")

    try:
        multiplier = require_approved_nifty_multiplier(live_feed.config.paper_multiplier)
    except ValueError as error:
        raise InstrumentSelectionError("MULTIPLIER_INVALID", str(error)) from error

    selection = live_feed.selection
    if selection.status == STATUS_FAILED_CLOSED or not selection.selected:
        return OptionsChainSnapshot(as_of=None, spot=None, rows=())

    types = {c.option_type for c in selection.selected}
    if types != {"CE", "PE"}:
        return OptionsChainSnapshot(as_of=None, spot=None, rows=())

    from src.integrations.kite.options_live_feed import FEED_CONNECTED

    health = live_feed.health(now)
    # Connectivity alone is insufficient: require restored subscriptions and
    # full-window data health so incomplete/stale chains never trade.
    if health.state != FEED_CONNECTED or not health.subscriptions_restored or not health.data_healthy:
        return OptionsChainSnapshot(as_of=None, spot=None, rows=())

    index_tick = live_feed._index_tick
    if index_tick is None:
        return OptionsChainSnapshot(as_of=None, spot=None, rows=())
    index_stale = freshness_verdict(
        index_tick.exchange_timestamp,
        index_tick.received_at,
        now,
        live_feed.config.max_quote_age_seconds,
    )
    if index_stale is not None:
        return OptionsChainSnapshot(as_of=None, spot=None, rows=())

    rows: list[ChainRow] = []
    as_of_times: list[datetime] = []
    for contract in selection.selected:
        quote = live_feed._quotes.get(contract.instrument_token)
        if quote is None:
            return OptionsChainSnapshot(as_of=None, spot=None, rows=())
        stale = freshness_verdict(
            quote.exchange_timestamp,
            quote.received_at,
            now,
            live_feed.config.max_quote_age_seconds,
        )
        if stale is not None:
            return OptionsChainSnapshot(as_of=None, spot=None, rows=())
        try:
            meta = contract_metadata_for(
                contract,
                as_of=quote.received_at or quote.exchange_timestamp or now,
                multiplier=multiplier,
            )
            option_quote = option_quote_for(contract, quote)
        except InstrumentSelectionError:
            return OptionsChainSnapshot(as_of=None, spot=None, rows=())
        rows.append(
            ChainRow(
                contract=meta,
                quote=option_quote,
                open_interest=quote.open_interest,
            )
        )
        if quote.exchange_timestamp is not None:
            as_of_times.append(quote.exchange_timestamp)

    if len(rows) != len(selection.selected):
        return OptionsChainSnapshot(as_of=None, spot=None, rows=())

    return OptionsChainSnapshot(
        as_of=max(as_of_times) if as_of_times else now,
        spot=index_tick.last_price,
        rows=tuple(rows),
    )
