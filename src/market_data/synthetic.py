"""Deterministic synthetic 5-minute candles.

Every bar from this module uses source "synthetic". These candles are
formula-generated test data. They are not exchange prints and must not be
stored or displayed as actual market data.
"""

from datetime import timedelta
from decimal import Decimal

from src.market_data.errors import MarketDataError
from src.market_data.models import SYNTHETIC_SOURCE, MarketBar, NSE, TIMEFRAME_5M
from src.market_data.session import require_aware, session_bar_times

# Symbol names are the scenario selector. Real NSE symbols are rejected.
SYNTHETIC_SCENARIOS = {
    "SYNTH_NORMAL": "normal",
    "SYNTH_IMPULSE_UP": "impulse_up",
    "SYNTH_IMPULSE_DOWN": "impulse_down",
    "SYNTH_PULLBACK": "pullback",
    "SYNTH_MISSING": "missing",
    "SYNTH_ZERO_VOLUME": "zero_volume",
}

# 09:35 and 09:40 when the session opens at 09:15.
_MISSING_INDEXES = {4, 5}


def _candle(open_price, close_price, volume, wick=Decimal("0.10")):
    open_price = Decimal(open_price)
    close_price = Decimal(close_price)
    high = max(open_price, close_price) + wick
    low = min(open_price, close_price) - wick
    if low <= 0 or high <= 0:
        raise MarketDataError("synthetic formula produced a non-positive price")
    return open_price, high, low, close_price, int(volume)


def _prices(scenario, index):
    """Return open, high, low, close, and volume for session index 0..74."""
    if scenario == "normal" or scenario == "missing" or scenario == "zero_volume":
        open_price = Decimal("100") + (Decimal(index) * Decimal("0.10"))
        close_price = open_price + Decimal("0.05")
        volume = 0 if scenario == "zero_volume" else 1000 + index
        return _candle(open_price, close_price, volume)

    if scenario == "impulse_up":
        if index < 10:
            return _candle(Decimal("100"), Decimal("100.20"), 1500)
        steps = index - 10
        open_price = Decimal("100") + (Decimal(steps) * Decimal("2"))
        return _candle(open_price, open_price + Decimal("1.50"), 5000 + steps)

    if scenario == "impulse_down":
        if index < 10:
            return _candle(Decimal("200"), Decimal("199.80"), 1500)
        steps = index - 10
        open_price = Decimal("200") - (Decimal(steps) * Decimal("2"))
        return _candle(open_price, open_price - Decimal("1.50"), 5000 + steps)

    if scenario == "pullback":
        # Six rising candles, three shallow down candles, then continuation.
        # The pullback stays above the open of the first candle.
        if index <= 5:
            open_price = Decimal("100") + (Decimal(index) * Decimal("1.50"))
            return _candle(open_price, open_price + Decimal("1.50"), 4000)
        if index <= 8:
            open_price = Decimal("109") - (Decimal(index - 6) * Decimal("0.40"))
            return _candle(open_price, open_price - Decimal("0.40"), 1800, Decimal("0.05"))
        open_price = Decimal("107.80") + (Decimal(index - 9) * Decimal("1.20"))
        return _candle(open_price, open_price + Decimal("1.20"), 4200)

    raise MarketDataError(f"unknown synthetic scenario {scenario}")


class SyntheticMarketDataProvider:
    """Build repeatable 5-minute candles for tests.

    get_historical_bars accepts only SYNTH_* symbols. A normal trading
    symbol is rejected so this provider cannot be mistaken for a vendor.
    """

    name = SYNTHETIC_SOURCE
    is_synthetic = True

    def get_historical_bars(self, symbol, timeframe, start, end):
        if timeframe != TIMEFRAME_5M:
            raise MarketDataError("synthetic provider builds 5-minute candles only")
        requested = symbol.strip().upper()
        scenario = SYNTHETIC_SCENARIOS.get(requested)
        if scenario is None:
            known = ", ".join(sorted(SYNTHETIC_SCENARIOS))
            raise MarketDataError(
                f"{symbol} is not a synthetic symbol. "
                "This provider does not supply actual market data. "
                f"Known symbols: {known}"
            )
        start_ist = require_aware(start, "start")
        end_ist = require_aware(end, "end")
        if end_ist <= start_ist:
            raise MarketDataError("end must be later than start")

        bars = []
        day = start_ist.date()
        last = end_ist.date()
        while day <= last:
            for index, bar_time in enumerate(session_bar_times(day)):
                if not (start_ist <= bar_time < end_ist):
                    continue
                if scenario == "missing" and index in _MISSING_INDEXES:
                    continue
                open_price, high, low, close, volume = _prices(scenario, index)
                bars.append(
                    MarketBar(
                        symbol=requested,
                        exchange=NSE,
                        timeframe=TIMEFRAME_5M,
                        timestamp=bar_time,
                        open=open_price,
                        high=high,
                        low=low,
                        close=close,
                        volume=volume,
                        source=SYNTHETIC_SOURCE,
                        is_complete=True,
                    )
                )
            day += timedelta(days=1)
        return tuple(bars)
