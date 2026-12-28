"""Read-only Kite historical fetcher for settlement verification.

Calls KiteConnect.historical_data only, by instrument token, so it never refreshes the collector's
shared instrument cache. Never logs request parameters that could include credentials.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any, Callable, Mapping
from zoneinfo import ZoneInfo

from src.settlement.lifecycle import TIMEFRAME_STEPS, Ohlc
from src.settlement.verifier import SettlementFetchBackoff, SettlementFetchError, SettlementFetchFatal

IST = ZoneInfo("Asia/Kolkata")
NIFTY_50_INSTRUMENT_TOKEN = 256265
DEFAULT_INSTRUMENT_TOKENS: Mapping[str, int] = {"NIFTY": NIFTY_50_INSTRUMENT_TOKEN}
KITE_INTERVALS = {"1m": "minute", "5m": "5minute"}


def _is_rate_limit(exc: BaseException) -> bool:
    if getattr(exc, "code", None) == 429 or getattr(getattr(exc, "response", None), "status_code", None) == 429:
        return True
    text = str(exc).lower()
    return "429" in text or "too many requests" in text or "rate limit" in text


def _classify(exc: BaseException) -> type[SettlementFetchError]:
    try:
        from kiteconnect import exceptions as kex
    except ImportError:  # pragma: no cover - kiteconnect is a project dependency
        kex = None
    token_exc = getattr(kex, "TokenException", ()) if kex else ()
    perm_exc = getattr(kex, "PermissionException", ()) if kex else ()
    net_exc = getattr(kex, "NetworkException", ()) if kex else ()
    if token_exc and isinstance(exc, token_exc) or perm_exc and isinstance(exc, perm_exc):
        return SettlementFetchFatal
    try:
        import requests
        transport = (requests.RequestException, TimeoutError, ConnectionError)
    except ImportError:  # pragma: no cover
        transport = (TimeoutError, ConnectionError)
    if _is_rate_limit(exc) or (net_exc and isinstance(exc, net_exc)) or isinstance(exc, transport):
        return SettlementFetchBackoff
    return SettlementFetchError


class KiteHistoricalFetcher:
    def __init__(
        self,
        kite: Any,
        *,
        clock: Callable[[], datetime],
        instrument_tokens: Mapping[str, int] = DEFAULT_INSTRUMENT_TOKENS,
        min_request_interval: float = 0.5,
        max_retries: int = 2,
        retry_backoff_seconds: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._kite = kite
        self._clock = clock
        self._tokens = dict(instrument_tokens)
        self._min_interval = float(min_request_interval)
        self._max_retries = int(max_retries)
        self._backoff = float(retry_backoff_seconds)
        self._sleep = sleep
        self._monotonic = monotonic
        self._last_request: float | None = None
        self.calls = 0
        self.failures = 0
        self.last_request_started_at: datetime | None = None

    def _throttle(self) -> None:
        if self._last_request is not None:
            wait = self._min_interval - (self._monotonic() - self._last_request)
            if wait > 0:
                self._sleep(wait)
        self._last_request = self._monotonic()

    def fetch(self, symbol: str, timeframe: str, start: datetime, end: datetime) -> dict[datetime, Ohlc]:
        if symbol not in self._tokens:
            raise SettlementFetchError(f"no instrument token configured for {symbol}")
        step = TIMEFRAME_STEPS[timeframe]
        start_ist, end_ist = start.astimezone(IST), end.astimezone(IST)
        # Kite anchors candles to `from` and treats `to` as inclusive.
        from_str = start_ist.strftime("%Y-%m-%d %H:%M:%S")
        to_str = (end_ist - timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        attempt = 0
        self.last_request_started_at = None
        while True:
            self._throttle()
            self.calls += 1
            started_at = self._clock()
            try:
                rows = self._kite.historical_data(
                    self._tokens[symbol], from_str, to_str, KITE_INTERVALS[timeframe], continuous=False, oi=False
                )
                break
            except Exception as exc:  # noqa: BLE001 - classified below
                self.failures += 1
                kind = _classify(exc)
                if kind is SettlementFetchBackoff and attempt < self._max_retries:
                    self._sleep(self._backoff * (2 ** attempt))
                    attempt += 1
                    continue
                raise kind(f"{kind.__name__}:{type(exc).__name__}") from exc
        if not isinstance(rows, (list, tuple)):
            raise SettlementFetchError("historical_data returned an invalid payload")
        self.last_request_started_at = started_at
        out: dict[datetime, Ohlc] = {}
        for row in rows:
            try:
                ts = row["date"]
                ts = datetime.fromisoformat(ts) if isinstance(ts, str) else ts
                ts = ts.astimezone(IST) if ts.tzinfo else ts.replace(tzinfo=IST)
                if not (start_ist <= ts < end_ist) or ts + step > started_at:
                    continue
                out[ts] = Ohlc(row["open"], row["high"], row["low"], row["close"], int(row.get("volume") or 0))
            except (KeyError, TypeError, ValueError, ArithmeticError):
                continue
        return out


def build_kite_client() -> Any:
    """Kite client from the stored session (read-only use of the token store)."""
    from kiteconnect import KiteConnect

    from src.integrations.kite.config import load_kite_config
    from src.integrations.kite.storage import LocalTokenStore

    cfg = load_kite_config()
    session = LocalTokenStore(cfg.token_store_path).load()
    if session is None:
        raise SettlementFetchFatal("no stored Kite session; authenticate first")
    from src.operations.read_only_kite import read_only

    kite = KiteConnect(api_key=cfg.api_key)
    kite.set_access_token(session.access_token)
    return read_only(kite)
