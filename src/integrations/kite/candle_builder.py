"""Stage L2: Deterministic 1-minute and 5-minute live candle construction.

Consumes Stage L1 LiveTick events in Asia/Kolkata and builds forming and
completed 1m and 5m OHLCV candles simultaneously. Preserves unavailable volume
(None, e.g., NIFTY 50 index packets) distinctly from genuine zero volume (0).

No WebSocket connections, database writes, technical indicators, or trading
strategies are implemented in this module.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import Decimal

from src.integrations.kite.errors import KiteTickError
from src.integrations.kite.ticks import LiveTick
from src.market_data.models import MarketBar, NSE
from src.market_data.session import IST, SESSION_CLOSE, SESSION_OPEN, is_weekend

KITE_WEBSOCKET_SOURCE = "kite_websocket"
TIMEFRAME_1M = "1m"
TIMEFRAME_5M = "5m"
SUPPORTED_LIVE_TIMEFRAMES = (TIMEFRAME_1M, TIMEFRAME_5M)
DEFAULT_COMPLETION_GRACE = timedelta(seconds=2)

VOLUME_AVAILABLE = "AVAILABLE"
VOLUME_UNAVAILABLE = "UNAVAILABLE"

_INTERVALS = {
    TIMEFRAME_1M: timedelta(minutes=1),
    TIMEFRAME_5M: timedelta(minutes=5),
}


def candle_open_for(timestamp_ist, timeframe):
    """Return the Asia/Kolkata candle open time for timeframe ('1m' or '5m')."""
    if timeframe not in _INTERVALS:
        raise KiteTickError(f"Unsupported live timeframe: {timeframe}")
    local = timestamp_ist.astimezone(IST)
    if timeframe == TIMEFRAME_1M:
        return local.replace(second=0, microsecond=0)
    floored_minute = (local.minute // 5) * 5
    return local.replace(minute=floored_minute, second=0, microsecond=0)


def is_in_nse_session(timestamp_ist):
    """True when timestamp_ist falls in regular NSE hours 09:15-15:30 on a weekday."""
    local = timestamp_ist.astimezone(IST)
    if is_weekend(local.date()):
        return False
    clock = local.time()
    return SESSION_OPEN <= clock < SESSION_CLOSE


@dataclass(frozen=True)
class LiveCandle:
    """One 1m or 5m OHLCV candle constructed from live ticks.

    volume is None when the underlying tick stream reports no volume (such as
    NIFTY 50 index packets), and int >= 0 when genuine volume is available.
    """

    symbol: str
    exchange: str
    timeframe: str
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int | None
    volume_status: str
    source: str
    is_complete: bool
    is_partial: bool = False
    tick_count: int = 1

    def to_market_bar(self, *, allow_unavailable_volume=False):
        """Convert to MarketBar.

        Raises KiteTickError when volume is None unless allow_unavailable_volume
        is explicitly True (in which case volume=0 and volume_status='UNAVAILABLE').
        """
        if self.volume is None:
            if not allow_unavailable_volume:
                raise KiteTickError(
                    f"Cannot convert {self.symbol} {self.timeframe} candle at "
                    f"{self.timestamp.isoformat()} to MarketBar: volume is unavailable (None)"
                )
            return MarketBar(
                symbol=self.symbol,
                exchange=self.exchange,
                timeframe=self.timeframe,
                timestamp=self.timestamp,
                open=self.open,
                high=self.high,
                low=self.low,
                close=self.close,
                volume=0,
                source=self.source,
                is_complete=self.is_complete,
                volume_status=VOLUME_UNAVAILABLE,
            )
        return MarketBar(
            symbol=self.symbol,
            exchange=self.exchange,
            timeframe=self.timeframe,
            timestamp=self.timestamp,
            open=self.open,
            high=self.high,
            low=self.low,
            close=self.close,
            volume=self.volume,
            source=self.source,
            is_complete=self.is_complete,
            volume_status=VOLUME_AVAILABLE,
        )


@dataclass
class _Accumulator:
    symbol: str
    timeframe: str
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int | None
    is_partial: bool
    tick_count: int

    def to_candle(self, *, is_complete):
        return LiveCandle(
            symbol=self.symbol,
            exchange=NSE,
            timeframe=self.timeframe,
            timestamp=self.timestamp,
            open=self.open,
            high=self.high,
            low=self.low,
            close=self.close,
            volume=self.volume,
            volume_status=VOLUME_UNAVAILABLE if self.volume is None else VOLUME_AVAILABLE,
            source=KITE_WEBSOCKET_SOURCE,
            is_complete=is_complete,
            is_partial=self.is_partial,
            tick_count=self.tick_count,
        )


class LiveCandleBuilder:
    """Simultaneous deterministic 1m and 5m candle builder from LiveTick events."""

    def __init__(
        self,
        *,
        allowed_symbols=("NIFTY",),
        timeframes=SUPPORTED_LIVE_TIMEFRAMES,
        completion_grace=DEFAULT_COMPLETION_GRACE,
        on_late_tick=None,
    ):
        if allowed_symbols is not None:
            self.allowed_symbols = frozenset(s.strip().upper() for s in allowed_symbols)
        else:
            self.allowed_symbols = None
        for tf in timeframes:
            if tf not in _INTERVALS:
                raise KiteTickError(f"Unsupported timeframe: {tf}")
        self.timeframes = tuple(timeframes)
        if not isinstance(completion_grace, timedelta) or completion_grace < timedelta(0):
            raise KiteTickError("completion_grace must be a non-negative timedelta")
        self.completion_grace = completion_grace
        self._on_late_tick = on_late_tick

        self._last_tick = {}
        self._last_cum_volume = {}
        self._forming = {}
        self._completed = {tf: [] for tf in self.timeframes}
        self._finalized_buckets = {}
        self.late_ticks = 0
        self.late_ticks_by_timeframe = {tf: 0 for tf in self.timeframes}

    def _is_duplicate_or_out_of_order(self, tick):
        prior = self._last_tick.get(tick.symbol)
        if prior is None:
            return False
        if tick.exchange_timestamp < prior.exchange_timestamp:
            return True
        if (
            tick.exchange_timestamp == prior.exchange_timestamp
            and tick.last_price == prior.last_price
            and tick.volume_traded == prior.volume_traded
        ):
            return True
        return False

    def _compute_volume_delta(self, tick, bucket_open_1m):
        if tick.volume_traded is None:
            return None, False
        session_key = (tick.symbol, tick.exchange_timestamp.astimezone(IST).date())
        prior_vol = self._last_cum_volume.get(session_key)
        if prior_vol is None:
            # First tick observed for this session: establish baseline without
            # attributing prior cumulative volume to the current candle.
            self._last_cum_volume[session_key] = tick.volume_traded
            session_start = datetime.combine(session_key[1], SESSION_OPEN, tzinfo=IST)
            started_mid_session = bucket_open_1m > session_start
            return 0, started_mid_session
        if tick.volume_traded < prior_vol:
            # Guard against cumulative volume regression.
            return 0, True
        delta = tick.volume_traded - prior_vol
        self._last_cum_volume[session_key] = tick.volume_traded
        return delta, False

    def process_tick(self, tick):
        """Ingest one LiveTick and return any newly completed LiveCandles."""
        if not isinstance(tick, LiveTick):
            raise KiteTickError("tick must be a LiveTick")
        if self.allowed_symbols is not None and tick.symbol not in self.allowed_symbols:
            raise KiteTickError(f"Symbol {tick.symbol} is outside allowed live scope")
        if tick.exchange_timestamp is None:
            return ()
        exch_ist = tick.exchange_timestamp.astimezone(IST)
        if not is_in_nse_session(exch_ist):
            return ()
        if self._is_duplicate_or_out_of_order(tick):
            return ()

        bucket_1m = candle_open_for(exch_ist, TIMEFRAME_1M)
        vol_delta, started_mid_session = self._compute_volume_delta(tick, bucket_1m)
        self._last_tick[tick.symbol] = tick

        newly_completed = []
        late_buckets = []
        for tf in self.timeframes:
            bucket = candle_open_for(exch_ist, tf)
            key = (tick.symbol, tf)
            if bucket in self._finalized_buckets.get(key, ()):
                self.late_ticks_by_timeframe[tf] += 1
                late_buckets.append((tf, bucket))
                continue

            acc = self._forming.get(key)

            if acc is not None and bucket > acc.timestamp:
                finished = acc.to_candle(is_complete=True)
                self._finalize(key, finished, newly_completed)
                acc = None

            if acc is None:
                acc = _Accumulator(
                    symbol=tick.symbol,
                    timeframe=tf,
                    timestamp=bucket,
                    open=tick.last_price,
                    high=tick.last_price,
                    low=tick.last_price,
                    close=tick.last_price,
                    volume=vol_delta,
                    is_partial=started_mid_session,
                    tick_count=1,
                )
                self._forming[key] = acc
            else:
                acc.high = max(acc.high, tick.last_price)
                acc.low = min(acc.low, tick.last_price)
                acc.close = tick.last_price
                acc.tick_count += 1
                if acc.volume is not None and vol_delta is not None:
                    acc.volume += vol_delta
                elif vol_delta is None:
                    acc.volume = None

        if late_buckets:
            self.late_ticks += 1
            if self._on_late_tick is not None:
                self._on_late_tick(tick, tuple(late_buckets))

        return tuple(newly_completed)

    def _finalize(self, key, finished, newly_completed):
        finalized = self._finalized_buckets.setdefault(key, set())
        if finished.timestamp in finalized:
            return
        finalized.add(finished.timestamp)
        self._completed[finished.timeframe].append(finished)
        newly_completed.append(finished)

    def flush(self, now):
        """Complete any forming candles whose interval + grace has elapsed by now."""
        if not isinstance(now, datetime) or now.tzinfo is None:
            raise KiteTickError("now must be a timezone-aware datetime")
        now_ist = now.astimezone(IST)
        newly_completed = []
        for key in list(self._forming.keys()):
            acc = self._forming[key]
            interval = _INTERVALS[acc.timeframe]
            if now_ist >= acc.timestamp + interval + self.completion_grace:
                finished = acc.to_candle(is_complete=True)
                self._finalize(key, finished, newly_completed)
                del self._forming[key]
        return tuple(newly_completed)

    def forming_candles(self, symbol=None, timeframe=None):
        """Return currently open forming candles (is_complete=False)."""
        result = []
        for (sym, tf), acc in self._forming.items():
            if symbol is not None and sym != symbol.strip().upper():
                continue
            if timeframe is not None and tf != timeframe:
                continue
            result.append(acc.to_candle(is_complete=False))
        return tuple(result)

    def completed_candles(self, timeframe=None, symbol=None):
        """Return completed candles in chronological order."""
        tfs = self.timeframes if timeframe is None else (timeframe,)
        result = []
        for tf in tfs:
            for candle in self._completed.get(tf, ()):
                if symbol is not None and candle.symbol != symbol.strip().upper():
                    continue
                result.append(candle)
        return tuple(result)
