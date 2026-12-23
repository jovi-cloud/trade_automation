"""Deterministic SYNTHETIC NIFTY 1-minute bars for the L11.1 paper replay.

Synthetic test data only. Every bar carries source ``SYNTHETIC_L11_TEST`` and is not market
data. Prices are index points. The generator has no randomness: the same arguments always
produce the same bars.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal

from src.market_data.models import VOLUME_UNAVAILABLE, MarketBar
from src.market_data.session import IST
from src.paper_trading.instrument import CANONICAL_SYMBOL
from src.paper_trading.signal_source import SYNTHETIC_LABEL

SESSION_OPEN_MINUTE = 9 * 60 + 15  # 09:15 IST
SESSION_BAR_COUNT = 375  # 09:15 through 15:29 inclusive


def synthetic_bar(session_date: date, minute_of_day: int, ohlc: tuple[str, str, str, str]) -> MarketBar:
    """One complete synthetic 1-minute bar. ``minute_of_day`` is minutes after midnight IST."""
    start = datetime(session_date.year, session_date.month, session_date.day, tzinfo=IST)
    timestamp = start + timedelta(minutes=minute_of_day)
    o, h, l, c = (Decimal(value) for value in ohlc)
    return MarketBar(
        symbol=CANONICAL_SYMBOL,
        exchange="NSE",
        timeframe="1m",
        timestamp=timestamp,
        open=o,
        high=h,
        low=l,
        close=c,
        volume=0,
        source=SYNTHETIC_LABEL,
        is_complete=True,
        volume_status=VOLUME_UNAVAILABLE,
    )


def flat_session_bars(
    session_date: date,
    *,
    price: str = "24000",
    overrides: dict[int, tuple[str, str, str, str]] | None = None,
    last_minute: int = SESSION_OPEN_MINUTE + SESSION_BAR_COUNT - 1,
) -> tuple[MarketBar, ...]:
    """A flat session at ``price`` with per-minute OHLC overrides.

    ``overrides`` maps a minute of day (IST) to an (open, high, low, close) tuple.
    Bars run from 09:15 to ``last_minute`` inclusive.
    """
    overrides = overrides or {}
    bars = []
    for minute in range(SESSION_OPEN_MINUTE, last_minute + 1):
        ohlc = overrides.get(minute, (price, price, price, price))
        bars.append(synthetic_bar(session_date, minute, ohlc))
    return tuple(bars)
