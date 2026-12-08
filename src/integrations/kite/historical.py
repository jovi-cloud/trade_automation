"""Stage 2: Kite Connect historical 5-minute OHLCV data provider.

Retrieves 5-minute candles via KiteConnect.historical_data(), converts prices
to Decimal and timestamps to Asia/Kolkata, marks forming candles incomplete,
and enforces strict safeguards for benchmark, session, and rate-limit errors.

No WebSocket streaming, PostgreSQL bar caching, or order placement is
implemented in this module.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import threading
import time

from kiteconnect import KiteConnect
from kiteconnect import exceptions as kite_exceptions
import requests

from src.integrations.kite.config import KiteAuthConfig
from src.integrations.kite.errors import (
    KiteHistoricalError,
    KiteNetworkError,
    KiteSessionExpiredError,
)
from src.integrations.kite.instruments import KiteInstrumentService
from src.integrations.kite.redact import safe_error_text
from src.integrations.kite.storage import LocalTokenStore
from src.market_data.errors import MarketDataError
from src.market_data.models import (
    MarketBar,
    NSE,
    TIMEFRAME_5M,
    VOLUME_AVAILABLE,
    VOLUME_UNAVAILABLE,
)
from src.market_data.session import IST, TIMEFRAME_1M, require_aware

KITE_HISTORICAL_SOURCE = "kite_historical"
KITE_1M_INTERVAL = "minute"
KITE_5M_INTERVAL = "5minute"
KITE_DAY_INTERVAL = "day"
MAX_CHUNK_DAYS = 60
DAILY_LOOKBACK_DAYS = 15
DEFAULT_MIN_REQUEST_INTERVAL = 0.35
DEFAULT_MAX_RETRIES = 2
DEFAULT_RETRY_BACKOFF_SECONDS = 1.0

_ONE_MINUTE = timedelta(minutes=1)
_FIVE_MINUTES = timedelta(minutes=5)
_OPEN_MINUTES = (9 * 60) + 15
_LAST_1M_MINUTES = (15 * 60) + 29
_LAST_MINUTES = (15 * 60) + 25
_HISTORICAL_SPECS = {
    TIMEFRAME_1M: (KITE_1M_INTERVAL, _ONE_MINUTE, MAX_CHUNK_DAYS),
    TIMEFRAME_5M: (KITE_5M_INTERVAL, _FIVE_MINUTES, MAX_CHUNK_DAYS),
}


@dataclass(frozen=True)
class SymbolFetchFailure:
    """Recorded when an individual equity's historical retrieval fails."""

    symbol: str
    error_category: str
    reason: str


@dataclass(frozen=True)
class KiteUniverseFetchResult:
    """Consolidated universe + benchmark bars and run telemetry."""

    bars: tuple
    benchmark_bars: tuple
    api_calls: int
    retries: int
    failed_symbols: tuple
    previous_closes: dict = field(default_factory=dict)


def _default_kite_factory(api_key):
    return KiteConnect(api_key=api_key)


def _is_token_error(error):
    token_exc = getattr(kite_exceptions, "TokenException", ())
    return isinstance(error, token_exc)


def _is_network_error(error):
    net_exc = getattr(kite_exceptions, "NetworkException", ())
    return isinstance(
        error, (net_exc, requests.RequestException, TimeoutError, ConnectionError)
    )


def _is_rate_limit_error(error):
    if getattr(error, "code", None) == 429:
        return True
    response = getattr(error, "response", None)
    if getattr(response, "status_code", None) == 429:
        return True
    text = str(error).lower()
    return "429" in text or "too many requests" in text or "rate limit" in text


def _is_transient_error(error):
    return _is_rate_limit_error(error) or _is_network_error(error)


def _to_decimal(value, field_name):
    if isinstance(value, bool):
        raise KiteHistoricalError(f"Invalid {field_name}: boolean is not numeric")
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError) as error:
        raise KiteHistoricalError(f"Invalid {field_name}: {error}") from error
    if not number.is_finite() or number <= 0:
        raise KiteHistoricalError(f"Invalid {field_name}: must be positive and finite")
    return number


def _to_volume(value):
    if isinstance(value, bool) or isinstance(value, float):
        raise KiteHistoricalError("Invalid volume: must be a non-negative integer")
    try:
        volume = int(value)
    except (TypeError, ValueError) as error:
        raise KiteHistoricalError(f"Invalid volume: {error}") from error
    if volume < 0:
        raise KiteHistoricalError("Invalid volume: cannot be negative")
    return volume


def _to_ist_datetime(value):
    if isinstance(value, str):
        raw = value.strip()
        iso = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
        try:
            parsed = datetime.fromisoformat(iso)
        except ValueError as error:
            raise KiteHistoricalError(f"Unrecognized candle timestamp: {raw!r}") from error
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise KiteHistoricalError("Candle timestamp must be a datetime or ISO string")
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=IST)
    return parsed.astimezone(IST)


def _is_regular_nse_open(timestamp_ist, timeframe=TIMEFRAME_5M):
    if timestamp_ist.weekday() >= 5:
        return False
    if timestamp_ist.second != 0 or timestamp_ist.microsecond != 0:
        return False
    minutes = (timestamp_ist.hour * 60) + timestamp_ist.minute
    if timeframe == TIMEFRAME_1M:
        return _OPEN_MINUTES <= minutes <= _LAST_1M_MINUTES
    return _OPEN_MINUTES <= minutes <= _LAST_MINUTES and (minutes - _OPEN_MINUTES) % 5 == 0


def _is_regular_nse_5m_open(timestamp_ist):
    return _is_regular_nse_open(timestamp_ist, TIMEFRAME_5M)


def _is_index_instrument(record):
    return (
        record.segment.strip().upper() == "INDICES"
        or record.instrument_type.strip().upper() == "INDEX"
    )


def _chunk_date_range(start_ist, end_ist, max_days=MAX_CHUNK_DAYS):
    step = timedelta(days=max_days)
    cursor = start_ist
    while cursor < end_ist:
        chunk_end = min(cursor + step, end_ist)
        yield cursor, chunk_end
        cursor = chunk_end


def _row_to_market_bar(
    row,
    symbol,
    reference_time,
    *,
    timeframe=TIMEFRAME_5M,
    unavailable_volume=False,
):
    if not isinstance(row, dict):
        raise KiteHistoricalError("Historical candle row must be a dictionary")
    if timeframe not in _HISTORICAL_SPECS:
        raise MarketDataError(
            "KiteMarketDataProvider supports 1m and 5m timeframes only"
        )
    bar_time = _to_ist_datetime(row.get("date"))
    if not _is_regular_nse_open(bar_time, timeframe):
        return None
    _, delta, _ = _HISTORICAL_SPECS[timeframe]
    is_complete = (bar_time + delta) <= reference_time
    if unavailable_volume:
        volume = 0
        volume_status = VOLUME_UNAVAILABLE
    else:
        volume = _to_volume(row.get("volume"))
        volume_status = VOLUME_AVAILABLE
    return MarketBar(
        symbol=symbol,
        exchange=NSE,
        timeframe=timeframe,
        timestamp=bar_time,
        open=_to_decimal(row.get("open"), "open"),
        high=_to_decimal(row.get("high"), "high"),
        low=_to_decimal(row.get("low"), "low"),
        close=_to_decimal(row.get("close"), "close"),
        volume=volume,
        source=KITE_HISTORICAL_SOURCE,
        is_complete=is_complete,
        volume_status=volume_status,
    )


class KiteMarketDataProvider:
    """Historical 5-minute MarketDataProvider backed by Zerodha Kite Connect."""

    name = KITE_HISTORICAL_SOURCE

    def __init__(
        self,
        config,
        *,
        token_store=None,
        instrument_service=None,
        kite_factory=None,
        min_request_interval=DEFAULT_MIN_REQUEST_INTERVAL,
        max_retries=DEFAULT_MAX_RETRIES,
        retry_backoff_seconds=DEFAULT_RETRY_BACKOFF_SECONDS,
        monotonic=None,
        sleep=None,
    ):
        if not isinstance(config, KiteAuthConfig):
            raise TypeError("config must be a KiteAuthConfig")
        self.config = config
        self.token_store = (
            token_store
            if token_store is not None
            else LocalTokenStore(config.token_store_path)
        )
        self.instrument_service = (
            instrument_service
            if instrument_service is not None
            else KiteInstrumentService(
                config,
                token_store=self.token_store,
                kite_factory=kite_factory,
            )
        )
        self._kite_factory = (
            kite_factory if kite_factory is not None else _default_kite_factory
        )
        self.min_request_interval = float(min_request_interval)
        self.max_retries = int(max_retries)
        self.retry_backoff_seconds = float(retry_backoff_seconds)
        self._monotonic = monotonic if monotonic is not None else time.monotonic
        self._sleep = sleep if sleep is not None else time.sleep
        self._last_request_at = None
        self.last_api_calls = 0
        self.last_retries = 0
        self._metrics_lock = threading.Lock()
        self._total_historical_calls = 0
        self._succeeded_historical_calls = 0
        self._failed_historical_calls = 0

    @property
    def total_historical_calls(self):
        with self._metrics_lock:
            return self._total_historical_calls

    @property
    def succeeded_historical_calls(self):
        with self._metrics_lock:
            return self._succeeded_historical_calls

    @property
    def failed_historical_calls(self):
        with self._metrics_lock:
            return self._failed_historical_calls

    def _authenticated_client(self):
        session = self.token_store.load()
        if session is None:
            raise KiteSessionExpiredError(
                "No stored Kite session found. Authenticate before fetching historical data."
            )
        kite = self._kite_factory(self.config.api_key)
        kite.set_access_token(session.access_token)
        return kite, (self.config.api_secret, session.access_token)

    def _throttle(self):
        if self.min_request_interval <= 0:
            return
        now = self._monotonic()
        if self._last_request_at is not None:
            elapsed = now - self._last_request_at
            remaining = self.min_request_interval - elapsed
            if remaining > 0:
                self._sleep(remaining)
        self._last_request_at = self._monotonic()

    def _call_historical_raw(self, kite, secrets, token, from_str, to_str, interval):
        calls = 0
        retries = 0
        attempt = 0
        while True:
            self._throttle()
            calls += 1
            with self._metrics_lock:
                self._total_historical_calls += 1
            try:
                rows = kite.historical_data(
                    token,
                    from_str,
                    to_str,
                    interval,
                    continuous=False,
                    oi=False,
                )
                with self._metrics_lock:
                    self._succeeded_historical_calls += 1
                return rows, calls, retries
            except Exception as error:
                with self._metrics_lock:
                    self._failed_historical_calls += 1
                if _is_token_error(error):
                    raise KiteSessionExpiredError(
                        "Kite access token is invalid or expired during historical fetch."
                    ) from error
                if _is_transient_error(error) and attempt < self.max_retries:
                    backoff = self.retry_backoff_seconds * (2 ** attempt)
                    attempt += 1
                    retries += 1
                    if backoff > 0:
                        self._sleep(backoff)
                    continue
                if _is_transient_error(error):
                    raise KiteNetworkError(
                        f"Kite historical API rate-limit or network failure: "
                        f"{safe_error_text(error, secrets)}"
                    ) from error
                raise KiteHistoricalError(
                    f"Kite historical API error: {safe_error_text(error, secrets)}"
                ) from error

    def _call_historical_chunk(
        self,
        kite,
        secrets,
        token,
        chunk_start,
        chunk_end,
        *,
        interval=KITE_5M_INTERVAL,
    ):
        # Kite historical_data `to_date` is inclusive; subtract 1s from exclusive end
        # and also filter strictly on [start, end) after parsing.
        inclusive_to = max(chunk_start, chunk_end - timedelta(seconds=1))
        from_str = chunk_start.strftime("%Y-%m-%d %H:%M:%S")
        to_str = inclusive_to.strftime("%Y-%m-%d %H:%M:%S")
        return self._call_historical_raw(
            kite, secrets, token, from_str, to_str, interval
        )

    def _fetch_daily_previous_close(
        self,
        kite,
        secrets,
        symbol,
        instrument_token,
        scan_day,
        lookback_days=DAILY_LOOKBACK_DAYS,
    ):
        start_day = scan_day - timedelta(days=lookback_days)
        end_day = scan_day - timedelta(days=1)
        from_str = f"{start_day.isoformat()} 00:00:00"
        to_str = f"{end_day.isoformat()} 23:59:59"
        rows, calls, retries = self._call_historical_raw(
            kite, secrets, instrument_token, from_str, to_str, KITE_DAY_INTERVAL
        )
        if not isinstance(rows, (list, tuple)):
            raise KiteHistoricalError(
                f"Kite daily historical_data returned invalid payload for {symbol}"
            )
        candidates = []
        for row in rows:
            if not isinstance(row, dict):
                raise KiteHistoricalError(f"Invalid daily candle row for {symbol}")
            candle_dt = _to_ist_datetime(row.get("date"))
            candle_day = candle_dt.date()
            if candle_day >= scan_day:
                continue
            close_price = _to_decimal(row.get("close"), "close")
            candidates.append((candle_day, close_price))
        if not candidates:
            raise KiteHistoricalError(
                f"No prior daily close available for {symbol} before {scan_day.isoformat()}"
            )
        latest_day, latest_close = max(candidates, key=lambda item: item[0])
        return latest_close, latest_day, calls, retries

    def _fetch_for_instrument(
        self,
        kite,
        secrets,
        symbol,
        instrument_token,
        start_ist,
        end_ist,
        reference_time,
        *,
        timeframe=TIMEFRAME_5M,
        unavailable_volume=False,
    ):
        if timeframe not in _HISTORICAL_SPECS:
            raise MarketDataError(
                "KiteMarketDataProvider supports 1m and 5m timeframes only"
            )
        interval, _, max_days = _HISTORICAL_SPECS[timeframe]
        by_identity = {}
        total_calls = 0
        total_retries = 0

        for chunk_start, chunk_end in _chunk_date_range(
            start_ist, end_ist, max_days=max_days
        ):
            rows, calls, retries = self._call_historical_chunk(
                kite,
                secrets,
                instrument_token,
                chunk_start,
                chunk_end,
                interval=interval,
            )
            total_calls += calls
            total_retries += retries
            if not isinstance(rows, (list, tuple)):
                raise KiteHistoricalError(
                    f"Kite historical_data returned invalid payload for {symbol}"
                )
            for row in rows:
                bar = _row_to_market_bar(
                    row,
                    symbol,
                    reference_time,
                    timeframe=timeframe,
                    unavailable_volume=unavailable_volume,
                )
                if bar is None:
                    continue
                if not (start_ist <= bar.timestamp < end_ist):
                    continue
                by_identity[bar.identity()] = bar

        bars = tuple(sorted(by_identity.values(), key=lambda b: b.timestamp))
        return bars, total_calls, total_retries

    def get_historical_bars(
        self,
        symbol,
        timeframe,
        start,
        end,
        *,
        reference_time=None,
    ):
        """Return chronological 1m or 5m MarketBar values for [start, end)."""
        if timeframe not in _HISTORICAL_SPECS:
            raise MarketDataError(
                "KiteMarketDataProvider supports 1m and 5m timeframes only"
            )
        start_ist = require_aware(start, "start")
        end_ist = require_aware(end, "end")
        if end_ist <= start_ist:
            raise MarketDataError("end must be later than start")
        ref_ist = end_ist if reference_time is None else require_aware(reference_time, "reference_time")
        normalized = symbol.strip().upper()
        if not normalized:
            raise MarketDataError("symbol is required")

        is_benchmark = normalized in self.instrument_service.mapper.benchmark_aliases
        equity_args = () if is_benchmark else (normalized,)
        bench_arg = normalized if is_benchmark else None
        catalog = self.instrument_service.get_catalog(
            equity_args,
            benchmark_symbol=bench_arg,
        )
        record = catalog.get(normalized)
        unavailable_volume = _is_index_instrument(record)
        kite, secrets = self._authenticated_client()
        bars, calls, retries = self._fetch_for_instrument(
            kite,
            secrets,
            normalized,
            record.instrument_token,
            start_ist,
            end_ist,
            ref_ist,
            timeframe=timeframe,
            unavailable_volume=unavailable_volume,
        )
        self.last_api_calls = calls
        self.last_retries = retries
        return bars

    def get_previous_close(self, symbol, as_of, *, lookback_days=DAILY_LOOKBACK_DAYS):
        """Return (close, session_date) from Kite interval='day' strictly before as_of."""
        as_of_ist = require_aware(as_of, "as_of")
        normalized = symbol.strip().upper()
        if not normalized:
            raise MarketDataError("symbol is required")
        is_benchmark = normalized in self.instrument_service.mapper.benchmark_aliases
        equity_args = () if is_benchmark else (normalized,)
        bench_arg = normalized if is_benchmark else None
        catalog = self.instrument_service.get_catalog(
            equity_args,
            benchmark_symbol=bench_arg,
        )
        record = catalog.get(normalized)
        kite, secrets = self._authenticated_client()
        close_price, session_day, calls, retries = self._fetch_daily_previous_close(
            kite,
            secrets,
            normalized,
            record.instrument_token,
            as_of_ist.date(),
            lookback_days=lookback_days,
        )
        self.last_api_calls = calls
        self.last_retries = retries
        return close_price, session_day

    def fetch_universe_bars(
        self,
        instruments,
        start,
        end,
        *,
        benchmark_symbol="NIFTY",
        reference_time=None,
        force_refresh_instruments=False,
    ):
        """Fetch 5-minute bars for all active NSE F&O equities and the benchmark.

        Strict safeguards:
        - Missing/ambiguous instrument mappings fail fast (Stage 1 policy).
        - Session/auth errors, rate-limit exhaustion, and benchmark failures fail fast.
        - Individual equity retrieval failures are recorded and excluded without
          converting failures into silent empty success.
        """
        start_ist = require_aware(start, "start")
        end_ist = require_aware(end, "end")
        if end_ist <= start_ist:
            raise MarketDataError("end must be later than start")
        ref_ist = end_ist if reference_time is None else require_aware(reference_time, "reference_time")

        equity_symbols = tuple(
            item.symbol if hasattr(item, "symbol") else str(item["symbol"])
            for item in instruments
        )
        catalog = self.instrument_service.get_catalog(
            equity_symbols,
            benchmark_symbol=benchmark_symbol,
            force_refresh=force_refresh_instruments,
        )
        kite, secrets = self._authenticated_client()

        total_calls = 0
        total_retries = 0

        # Benchmark is mandatory: any failure stops the run.
        scan_day = ref_ist.date()
        bench_record = catalog.get(benchmark_symbol)
        benchmark_bars, b_calls, b_retries = self._fetch_for_instrument(
            kite,
            secrets,
            bench_record.symbol,
            bench_record.instrument_token,
            start_ist,
            end_ist,
            ref_ist,
        )
        total_calls += b_calls
        total_retries += b_retries

        previous_closes = {}
        b_close, b_day, bd_calls, bd_retries = self._fetch_daily_previous_close(
            kite,
            secrets,
            bench_record.symbol,
            bench_record.instrument_token,
            scan_day,
        )
        total_calls += bd_calls
        total_retries += bd_retries
        previous_closes[bench_record.symbol] = (b_close, b_day)

        equity_bars = []
        failed = []
        for symbol in equity_symbols:
            record = catalog.get(symbol)
            try:
                bars, calls, retries = self._fetch_for_instrument(
                    kite,
                    secrets,
                    record.symbol,
                    record.instrument_token,
                    start_ist,
                    end_ist,
                    ref_ist,
                )
                total_calls += calls
                total_retries += retries
                eq_close, eq_day, d_calls, d_retries = self._fetch_daily_previous_close(
                    kite,
                    secrets,
                    record.symbol,
                    record.instrument_token,
                    scan_day,
                )
                total_calls += d_calls
                total_retries += d_retries
                previous_closes[record.symbol] = (eq_close, eq_day)
                equity_bars.extend(bars)
            except (KiteSessionExpiredError, KiteNetworkError):
                raise
            except KiteHistoricalError as error:
                failed.append(
                    SymbolFetchFailure(
                        symbol=record.symbol,
                        error_category=type(error).__name__,
                        reason=str(error),
                    )
                )

        self.last_api_calls = total_calls
        self.last_retries = total_retries
        return KiteUniverseFetchResult(
            bars=tuple(equity_bars),
            benchmark_bars=benchmark_bars,
            api_calls=total_calls,
            retries=total_retries,
            failed_symbols=tuple(failed),
            previous_closes=previous_closes,
        )
