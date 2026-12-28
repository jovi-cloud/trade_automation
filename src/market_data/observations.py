"""Neutral NIFTY option observation type shared by market-data feeds and offline replay.

Kept outside ``src.desk_ops.replay`` so Kite market-data modules do not import the paper
replay stack. ``origin`` records provenance; Kite-origin observations are refused by the
paper and simulated execution paths (see ``src.market_data.data_policy``).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class MarketObservation:
    """One NIFTY option observation. `premium` is the print passed to mark."""

    at: datetime
    spot: Decimal
    underlying_close: Decimal
    bid: Decimal
    ask: Decimal
    premium: Decimal
    origin: str = "SYNTHETIC_TEST"
    last_price: Decimal | None = None
    symbol: str | None = None
    option_type: str | None = None
    expiry: date | None = None
    strike: Decimal | None = None
    lot_size: int | None = None
    multiplier: Decimal | None = None
    tick_size: Decimal | None = None
    metadata_as_of: datetime | None = None
    volume: int | None = None

    def __post_init__(self) -> None:
        if self.at.tzinfo is None:
            raise ValueError("observation time must be timezone-aware")


__all__ = ["MarketObservation"]
