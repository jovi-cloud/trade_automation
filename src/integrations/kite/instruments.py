"""Stage 1: NSE instrument-token mapping and daily cache for Kite Connect.

Maps internal desk symbols and the NIFTY benchmark to Zerodha Kite Connect
integer instrument_token values using the official NSE instrument master.
No historical candle retrieval, WebSocket streaming, or order placement
is implemented in this module.
"""

from dataclasses import dataclass
from datetime import date, datetime
import json
import os
from pathlib import Path
import tempfile

from kiteconnect import KiteConnect
from kiteconnect import exceptions as kite_exceptions
import requests

from src.integrations.kite.config import PROJECT_ROOT, KiteAuthConfig
from src.integrations.kite.errors import (
    KiteMappingError,
    KiteNetworkError,
    KiteSessionExpiredError,
)
from src.integrations.kite.redact import safe_error_text
from src.integrations.kite.storage import LocalTokenStore
from src.market_data.session import IST

DEFAULT_INSTRUMENT_CACHE_PATH = PROJECT_ROOT / ".kite" / "instruments_nse.json"

BENCHMARK_ALIASES = {
    "NIFTY": ("NSE", "NIFTY 50", "EQ", "INDICES"),
}


def _validate_positive_token(value, label):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise KiteMappingError(
            f"Invalid instrument_token for {label}: must be a positive integer"
        )
    return value


def _normalize_symbol(value, field_name):
    if not isinstance(value, str) or not value.strip():
        raise KiteMappingError(f"{field_name} must be a non-empty string")
    return value.strip().upper()


@dataclass(frozen=True)
class KiteInstrument:
    """Resolved Zerodha Kite Connect instrument record."""

    symbol: str
    exchange: str
    tradingsymbol: str
    instrument_type: str
    instrument_token: int
    segment: str = "NSE"

    def __post_init__(self):
        object.__setattr__(self, "symbol", _normalize_symbol(self.symbol, "symbol"))
        object.__setattr__(self, "exchange", _normalize_symbol(self.exchange, "exchange"))
        object.__setattr__(
            self, "tradingsymbol", _normalize_symbol(self.tradingsymbol, "tradingsymbol")
        )
        object.__setattr__(
            self,
            "instrument_type",
            _normalize_symbol(self.instrument_type, "instrument_type"),
        )
        object.__setattr__(self, "segment", _normalize_symbol(self.segment, "segment"))
        _validate_positive_token(self.instrument_token, self.symbol)


@dataclass(frozen=True)
class KiteInstrumentCatalog:
    """Daily snapshot of resolved NSE equity and benchmark instrument tokens."""

    trading_date: date
    fetched_at: datetime
    instruments: dict[str, KiteInstrument]

    def get(self, symbol):
        """Return the KiteInstrument for symbol, or raise KiteMappingError."""
        key = _normalize_symbol(symbol, "symbol")
        record = self.instruments.get(key)
        if record is None:
            raise KiteMappingError(f"No instrument token mapped for {key}")
        return record


def _index_master_rows(raw_rows):
    """Separate NSE equity rows and INDICES benchmark rows by exact keys."""
    equities = {}
    indices = {}
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        exchange = str(row.get("exchange") or "").strip().upper()
        tradingsymbol = str(row.get("tradingsymbol") or "").strip().upper()
        instrument_type = str(row.get("instrument_type") or "").strip().upper()
        segment = str(row.get("segment") or "").strip().upper()
        if not exchange or not tradingsymbol or not instrument_type:
            continue
        if segment == "INDICES":
            indices.setdefault((exchange, tradingsymbol, instrument_type, segment), []).append(row)
        else:
            equities.setdefault((exchange, tradingsymbol, instrument_type), []).append(row)
    return equities, indices


class KiteInstrumentMapper:
    """Deterministic exact matcher over official Kite NSE instrument master data."""

    def __init__(self, benchmark_aliases=None):
        self.benchmark_aliases = (
            dict(BENCHMARK_ALIASES)
            if benchmark_aliases is None
            else dict(benchmark_aliases)
        )

    def build_catalog(
        self,
        raw_rows,
        equity_symbols,
        *,
        benchmark_symbol="NIFTY",
        fetched_at=None,
    ):
        """Resolve all equity symbols and benchmark strictly against master rows."""
        now_ist = (
            datetime.now(IST)
            if fetched_at is None
            else fetched_at.astimezone(IST)
        )
        if now_ist.tzinfo is None:
            raise KiteMappingError("fetched_at must be timezone-aware")

        equities, indices = _index_master_rows(raw_rows)
        targets = []
        seen = set()

        for raw_symbol in equity_symbols:
            symbol = _normalize_symbol(raw_symbol, "symbol")
            if symbol in seen:
                continue
            seen.add(symbol)
            targets.append((symbol, False, ("NSE", symbol, "EQ")))

        if benchmark_symbol is not None:
            bench = _normalize_symbol(benchmark_symbol, "benchmark_symbol")
            alias = self.benchmark_aliases.get(bench)
            if alias is None:
                raise KiteMappingError(
                    f"No explicit Kite benchmark alias configured for {bench}"
                )
            if bench not in seen:
                seen.add(bench)
                targets.append((bench, True, alias))

        resolved = {}
        missing = []
        duplicates = []

        for symbol, is_index, key in targets:
            matches = indices.get(key, ()) if is_index else equities.get(key, ())
            label = (
                f"{key[0]}:{key[1]} [{key[2]}/{key[3]}]"
                if is_index
                else f"{key[0]}:{key[1]} [{key[2]}]"
            )
            if not matches:
                missing.append(f"{symbol} ({label})")
                continue
            if len(matches) > 1:
                duplicates.append(f"{symbol} ({len(matches)} matches for {label})")
                continue
            row = matches[0]
            token = _validate_positive_token(row.get("instrument_token"), symbol)
            segment = (
                key[3]
                if is_index
                else (str(row.get("segment") or "NSE").strip().upper() or "NSE")
            )
            resolved[symbol] = KiteInstrument(
                symbol=symbol,
                exchange=key[0],
                tradingsymbol=key[1],
                instrument_type=key[2],
                instrument_token=token,
                segment=segment,
            )

        if duplicates:
            raise KiteMappingError(
                "Duplicate Kite instrument master entries found: "
                + ", ".join(duplicates)
            )
        if missing:
            raise KiteMappingError(
                "Missing Kite instrument master entries for: "
                + ", ".join(missing)
            )

        return KiteInstrumentCatalog(
            trading_date=now_ist.date(),
            fetched_at=now_ist,
            instruments=resolved,
        )


class KiteInstrumentCache:
    """Atomic JSON cache for resolved Kite instrument tokens in .kite/."""

    def __init__(self, path=DEFAULT_INSTRUMENT_CACHE_PATH):
        self.path = Path(path)

    def save(self, catalog):
        if not isinstance(catalog, KiteInstrumentCatalog):
            raise KiteMappingError("catalog must be a KiteInstrumentCatalog")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "trading_date": catalog.trading_date.isoformat(),
            "fetched_at": catalog.fetched_at.astimezone(IST).isoformat(),
            "instruments": {
                symbol: {
                    "symbol": item.symbol,
                    "exchange": item.exchange,
                    "tradingsymbol": item.tradingsymbol,
                    "instrument_type": item.instrument_type,
                    "instrument_token": item.instrument_token,
                    "segment": item.segment,
                }
                for symbol, item in sorted(catalog.instruments.items())
            },
        }
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.path.parent),
            prefix=".kite_instruments_",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2)
            os.replace(tmp_name, self.path)
        except Exception as error:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise KiteMappingError(
                f"Failed to save instrument cache: {type(error).__name__}"
            ) from error
        return self.path

    def load(self):
        if not self.path.is_file():
            return None
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as error:
            raise KiteMappingError(
                f"Failed to read instrument cache: {type(error).__name__}"
            ) from error
        if not isinstance(data, dict):
            raise KiteMappingError("Instrument cache has invalid format")
        try:
            trading_day = date.fromisoformat(data["trading_date"])
            fetched_at = datetime.fromisoformat(data["fetched_at"])
        except Exception as error:
            raise KiteMappingError("Instrument cache has invalid timestamps") from error
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=IST)
        raw_instruments = data.get("instruments")
        if not isinstance(raw_instruments, dict):
            raise KiteMappingError("Instrument cache is missing instruments map")

        instruments = {}
        for symbol, item in raw_instruments.items():
            if not isinstance(item, dict):
                raise KiteMappingError(f"Invalid cached instrument entry for {symbol}")
            record = KiteInstrument(
                symbol=item.get("symbol", symbol),
                exchange=item.get("exchange", ""),
                tradingsymbol=item.get("tradingsymbol", ""),
                instrument_type=item.get("instrument_type", ""),
                instrument_token=item.get("instrument_token"),
                segment=item.get("segment", "NSE"),
            )
            instruments[record.symbol] = record

        return KiteInstrumentCatalog(
            trading_date=trading_day,
            fetched_at=fetched_at.astimezone(IST),
            instruments=instruments,
        )

    def is_stale(self, catalog, now=None):
        if catalog is None:
            return True
        current = datetime.now(IST) if now is None else now.astimezone(IST)
        return catalog.trading_date < current.date()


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


class KiteInstrumentService:
    """Fetches NSE master instruments, resolves tokens strictly, and caches daily."""

    def __init__(
        self,
        config,
        *,
        token_store=None,
        cache=None,
        mapper=None,
        kite_factory=None,
        clock=None,
    ):
        if not isinstance(config, KiteAuthConfig):
            raise TypeError("config must be a KiteAuthConfig")
        self.config = config
        self.token_store = (
            token_store
            if token_store is not None
            else LocalTokenStore(config.token_store_path)
        )
        self.cache = cache if cache is not None else KiteInstrumentCache()
        self.mapper = mapper if mapper is not None else KiteInstrumentMapper()
        self._kite_factory = (
            kite_factory if kite_factory is not None else _default_kite_factory
        )
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))

    def fetch_nse_master(self):
        """Download the official NSE instrument master list using the stored session."""
        session = self.token_store.load()
        if session is None:
            raise KiteSessionExpiredError(
                "No stored Kite session found. Authenticate before fetching instruments."
            )
        kite = self._kite_factory(self.config.api_key)
        kite.set_access_token(session.access_token)
        secrets = (self.config.api_secret, session.access_token)
        try:
            rows = kite.instruments("NSE")
        except Exception as error:
            if _is_token_error(error):
                raise KiteSessionExpiredError(
                    "Kite access token is invalid or expired while fetching instruments."
                ) from error
            if _is_network_error(error):
                raise KiteNetworkError(
                    f"Network error fetching Kite instruments: {safe_error_text(error, secrets)}"
                ) from error
            raise KiteMappingError(
                f"Failed to fetch Kite instruments: {safe_error_text(error, secrets)}"
            ) from error
        if not isinstance(rows, (list, tuple)):
            raise KiteMappingError("Kite instruments response must be a sequence")
        return rows

    def get_catalog(
        self,
        equity_symbols,
        *,
        benchmark_symbol="NIFTY",
        force_refresh=False,
    ):
        """Return a fresh daily KiteInstrumentCatalog, refreshing when stale or forced."""
        now_ist = self._clock().astimezone(IST)
        required = {_normalize_symbol(s, "symbol") for s in equity_symbols}
        if benchmark_symbol is not None:
            required.add(_normalize_symbol(benchmark_symbol, "benchmark_symbol"))

        if not force_refresh:
            cached = self.cache.load()
            if (
                cached is not None
                and not self.cache.is_stale(cached, now=now_ist)
                and required.issubset(cached.instruments.keys())
            ):
                return cached

        raw_rows = self.fetch_nse_master()
        catalog = self.mapper.build_catalog(
            raw_rows,
            equity_symbols,
            benchmark_symbol=benchmark_symbol,
            fetched_at=now_ist,
        )
        self.cache.save(catalog)
        return catalog
