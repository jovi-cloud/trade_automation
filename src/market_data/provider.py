"""Historical bar providers.

A later vendor adapter should implement MarketDataProvider and return
MarketBar values. This version does not connect to a vendor and does not
define which vendor that adapter will be.
"""

from typing import Protocol, runtime_checkable


@runtime_checkable
class MarketDataProvider(Protocol):
    """Read historical bars for one symbol and timeframe.

    start is inclusive and end is exclusive. Both timestamps must be
    timezone-aware. The method returns candles in chronological order.
    """

    name: str

    def get_historical_bars(self, symbol, timeframe, start, end):
        """Return MarketBar values for [start, end)."""
