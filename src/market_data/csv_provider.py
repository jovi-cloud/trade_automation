"""Historical OHLCV loaded from CSV files.

This provider does not call a network service. Naive timestamps are
interpreted in the timezone passed by the caller, then converted to
Asia/Kolkata. They are never interpreted in the computer's local zone.
"""

import csv
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src.market_data.errors import CsvLoadError, MarketDataError
from src.market_data.models import HISTORICAL_CSV_SOURCE, MarketBar, NSE, TIMEFRAME_5M
from src.market_data.session import IST, require_aware

_TRUE = {"1", "true", "t", "yes", "y"}
_FALSE = {"0", "false", "f", "no", "n"}

_GROUPS = {
    "timestamp": {"timestamp", "datetime", "bar_time", "candle_time"},
    "date": {"date", "trade_date", "session_date"},
    "open": {"open", "o"},
    "high": {"high", "h"},
    "low": {"low", "l"},
    "close": {"close", "c"},
    "volume": {"volume", "vol"},
    "symbol": {"symbol", "ticker", "tradingsymbol"},
    "exchange": {"exchange"},
    "source": {"source"},
    "is_complete": {"is_complete", "complete"},
    "timeframe": {"timeframe", "interval"},
}


def _normalize_header(name):
    if name is None:
        return ""
    return name.strip().lower().replace("-", "_").replace(" ", "_")


def _canonical(name, has_date):
    if name == "time":
        return "clock" if has_date else "timestamp"
    for canonical, aliases in _GROUPS.items():
        if name in aliases:
            return canonical
    return None


def _map_headers(fieldnames):
    normalized = [_normalize_header(name) for name in fieldnames]
    if not normalized or any(name == "" for name in normalized):
        raise MarketDataError("CSV header is missing or contains a blank name")
    has_date = any(name in _GROUPS["date"] for name in normalized)
    mapping = {}
    for original, name in zip(fieldnames, normalized):
        canonical = _canonical(name, has_date)
        if canonical is None:
            raise MarketDataError(f"unrecognized column {original.strip()!r}")
        if canonical in mapping:
            raise MarketDataError(f"duplicate column for {canonical}")
        mapping[canonical] = original
    if "timestamp" not in mapping and "date" not in mapping:
        raise MarketDataError(
            "CSV must contain a timestamp column or separate date and time columns"
        )
    if "date" in mapping and "clock" not in mapping and "timestamp" not in mapping:
        raise MarketDataError("CSV date column requires a time column")
    for required in ("open", "high", "low", "close", "volume"):
        if required not in mapping:
            raise MarketDataError(f"CSV is missing the {required} column")
    return mapping


def _cell(row, columns, field):
    if field not in columns:
        return None
    value = row.get(columns[field])
    if value is None:
        return ""
    return value.strip()


def _parse_timestamp(text, naive_zone):
    if text is None or text.strip() == "":
        raise MarketDataError("timestamp is missing")
    raw = text.strip()
    iso_text = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    parsed = None
    try:
        parsed = datetime.fromisoformat(iso_text)
    except ValueError:
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%d-%m-%Y %H:%M:%S",
            "%d-%m-%Y %H:%M",
        ):
            try:
                parsed = datetime.strptime(raw, fmt)
                break
            except ValueError:
                continue
    if parsed is None:
        raise MarketDataError(f"timestamp {raw!r} is not a recognized datetime")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=naive_zone)
    return parsed.astimezone(IST)


def _parse_complete(text, default):
    if text is None or text == "":
        return default
    key = text.strip().lower()
    if key in _TRUE:
        return True
    if key in _FALSE:
        return False
    raise MarketDataError(f"is_complete value {text!r} is not true or false")


class CsvMarketDataProvider:
    """Read one CSV file, or `{symbol}.csv` inside a directory.

    name is historical_csv. This is stored market history, not a live feed
    and not a synthetic series.
    """

    name = HISTORICAL_CSV_SOURCE

    def __init__(
        self,
        path,
        *,
        naive_timestamp_timezone,
        timeframe=TIMEFRAME_5M,
        default_exchange=NSE,
        default_is_complete=True,
    ):
        if naive_timestamp_timezone is None:
            raise MarketDataError(
                "naive_timestamp_timezone is required so naive clocks "
                "are not read in the computer's local zone"
            )
        if isinstance(naive_timestamp_timezone, str):
            zone = ZoneInfo(naive_timestamp_timezone)
        else:
            zone = naive_timestamp_timezone
        if not isinstance(default_is_complete, bool):
            raise MarketDataError("default_is_complete must be a boolean")
        self.path = Path(path)
        self.naive_timestamp_timezone = zone
        self.timeframe = timeframe
        self.default_exchange = default_exchange
        self.default_is_complete = default_is_complete

    def get_historical_bars(self, symbol, timeframe, start, end):
        if timeframe != self.timeframe:
            raise MarketDataError(
                f"CSV provider is configured for {self.timeframe}, not {timeframe}"
            )
        if timeframe != TIMEFRAME_5M:
            raise MarketDataError("historical CSV provider v1 loads 5-minute bars")
        start_ist = require_aware(start, "start")
        end_ist = require_aware(end, "end")
        if end_ist <= start_ist:
            raise MarketDataError("end must be later than start")
        requested = symbol.strip().upper()
        if not requested:
            raise MarketDataError("symbol is required")
        path = self._locate(requested)
        loaded = self._load(path, requested)
        selected = [
            bar
            for bar in loaded
            if bar.symbol == requested and start_ist <= bar.timestamp < end_ist
        ]
        duplicates = _duplicate_messages(selected)
        if duplicates:
            raise CsvLoadError(path, duplicates)
        return tuple(sorted(selected, key=lambda bar: bar.timestamp))

    def _locate(self, symbol):
        if self.path.is_file():
            return self.path
        if not self.path.is_dir():
            raise MarketDataError(f"CSV path does not exist: {self.path}")
        expected = {f"{symbol}.csv".lower(), f"{symbol}_5m.csv".lower()}
        for candidate in self.path.iterdir():
            if candidate.is_file() and candidate.name.lower() in expected:
                return candidate
        raise MarketDataError(
            f"No CSV file for {symbol} in {self.path}. "
            f"Expected {symbol}.csv or {symbol}_5m.csv."
        )

    def _load(self, path, requested_symbol):
        errors = []
        bars = []
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise CsvLoadError(path, ["CSV file has no header row"])
            try:
                columns = _map_headers(reader.fieldnames)
            except MarketDataError as error:
                raise CsvLoadError(path, [str(error)]) from error
            for row_number, row in enumerate(reader, start=2):
                if _blank(row):
                    continue
                try:
                    bars.append(self._row_to_bar(row, columns, requested_symbol))
                except MarketDataError as error:
                    errors.append(f"row {row_number}: {error}")
        if errors:
            raise CsvLoadError(path, errors)
        return bars

    def _row_to_bar(self, row, columns, requested_symbol):
        symbol_text = _cell(row, columns, "symbol")
        symbol = symbol_text if symbol_text else requested_symbol
        if not symbol:
            raise MarketDataError("symbol is missing")
        timeframe_text = _cell(row, columns, "timeframe")
        if timeframe_text and timeframe_text != self.timeframe:
            raise MarketDataError(
                f"timeframe {timeframe_text!r} does not match {self.timeframe}"
            )
        exchange_text = _cell(row, columns, "exchange")
        exchange = exchange_text if exchange_text else self.default_exchange
        source_text = _cell(row, columns, "source")
        source = source_text if source_text else HISTORICAL_CSV_SOURCE
        if "timestamp" in columns:
            timestamp_text = _cell(row, columns, "timestamp")
        else:
            date_text = _cell(row, columns, "date")
            clock_text = _cell(row, columns, "clock")
            if not date_text or not clock_text:
                raise MarketDataError("date and time are missing")
            timestamp_text = f"{date_text} {clock_text}"
        timestamp = _parse_timestamp(timestamp_text, self.naive_timestamp_timezone)
        is_complete = _parse_complete(
            _cell(row, columns, "is_complete"),
            self.default_is_complete,
        )
        values = {}
        for field in ("open", "high", "low", "close", "volume"):
            text = _cell(row, columns, field)
            if text is None or text == "":
                raise MarketDataError(f"{field} is missing")
            values[field] = text
        return MarketBar(
            symbol=symbol,
            exchange=exchange,
            timeframe=self.timeframe,
            timestamp=timestamp,
            open=values["open"],
            high=values["high"],
            low=values["low"],
            close=values["close"],
            volume=values["volume"],
            source=source,
            is_complete=is_complete,
        )


def _blank(row):
    return all(not (value or "").strip() for value in row.values())


def _duplicate_messages(bars):
    seen = set()
    messages = []
    for bar in bars:
        key = bar.identity()
        if key in seen:
            messages.append(
                "duplicate candle for "
                f"{bar.symbol} {bar.timeframe} at {bar.timestamp.isoformat()}"
            )
        seen.add(key)
    return messages
