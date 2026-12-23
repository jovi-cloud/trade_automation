"""Canonical instrument identity for L10.4 shadow paper trading.

Approved identity (2026-12-10):
- Exchange: NSE
- Canonical instrument key: NIFTY (stored in instruments.symbol and market_bars.symbol)
- Display form: NSE:NIFTY 50 (display and logging only; never a stored key)

Matching is exact after strip() and upper(). There is no fuzzy matching. A
display string such as "NSE:NIFTY 50" is refused as an input, so it cannot
enter the data path. The Kite instrument token is not stored here; it stays
in the runtime instrument catalog (src/integrations/kite/instruments.py).
"""

from __future__ import annotations

from src.paper_trading.errors import InvalidPaperSignalError

CANONICAL_SYMBOL = "NIFTY"
CANONICAL_EXCHANGE = "NSE"
DISPLAY_SYMBOL = "NSE:NIFTY 50"
KITE_TRADINGSYMBOL = "NIFTY 50"


def _normalise(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip().upper()


def is_canonical(symbol: object, exchange: object) -> bool:
    """True only for the canonical key on the canonical exchange."""
    return _normalise(symbol) == CANONICAL_SYMBOL and _normalise(exchange) == CANONICAL_EXCHANGE


def require_canonical(symbol: object, exchange: object, *, context: str = "instrument") -> None:
    """Raise InvalidPaperSignalError unless (symbol, exchange) is the canonical NIFTY identity."""
    if not is_canonical(symbol, exchange):
        raise InvalidPaperSignalError(
            f"{context} identity {symbol!r} on {exchange!r} is not the canonical "
            f"{CANONICAL_SYMBOL}/{CANONICAL_EXCHANGE} instrument"
        )


def to_display(symbol: str = CANONICAL_SYMBOL) -> str:
    """Return the display form. Only the canonical key is accepted."""
    require_canonical(symbol, CANONICAL_EXCHANGE, context="display")
    return DISPLAY_SYMBOL
