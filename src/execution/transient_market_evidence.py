"""Read-only TRANSIENT_KITE_MEMORY market-data evidence for the safety gate.

Quotes and underlying observations stay in process memory. This module never persists Kite
live market data and never writes collector state.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from src.execution.execution_safety import InstrumentSpec, QuoteSnapshot

SOURCE_TRANSIENT_KITE_MEMORY = "TRANSIENT_KITE_MEMORY"


class TransientMemoryMarketData:
    """In-memory MarketDataPort backed by injected transient observations."""

    def __init__(self) -> None:
        self._specs: dict[str, InstrumentSpec] = {}
        self._quotes: dict[str, QuoteSnapshot] = {}
        self._underlying_at: datetime | None = None
        self._underlying_price: Decimal | None = None
        self._collector_at: datetime | None = None

    def observe(
        self,
        spec: InstrumentSpec,
        quote: QuoteSnapshot | None,
        *,
        underlying_price: Decimal | None,
        underlying_at: datetime | None,
        collector_at: datetime | None,
    ) -> None:
        self._specs[spec.tradingsymbol] = spec
        if quote is not None:
            sourced = quote if quote.source else QuoteSnapshot(
                quote.bid, quote.ask, quote.last_price, quote.volume, quote.observed_at, SOURCE_TRANSIENT_KITE_MEMORY
            )
            if sourced.source != SOURCE_TRANSIENT_KITE_MEMORY:
                raise ValueError("transient_quote_provenance_mismatch")
            self._quotes[spec.tradingsymbol] = sourced
        self._underlying_price = underlying_price
        self._underlying_at = underlying_at
        self._collector_at = collector_at

    def instrument(self, exchange: str, tradingsymbol: str) -> InstrumentSpec | None:
        spec = self._specs.get(tradingsymbol)
        return spec if spec is not None and spec.exchange == exchange else None

    def quote(self, exchange: str, tradingsymbol: str) -> QuoteSnapshot | None:
        return self._quotes.get(tradingsymbol)

    def underlying_observed_at(self) -> datetime | None:
        return self._underlying_at

    def underlying_price(self) -> Decimal | None:
        return self._underlying_price

    def collector_observed_at(self) -> datetime | None:
        return self._collector_at

    def provenance(self) -> dict[str, Any]:
        return {
            "source": SOURCE_TRANSIENT_KITE_MEMORY,
            "persistence": "memory_only",
            "kite_live_persisted": False,
        }
