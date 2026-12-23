"""Paired NIFTY underlying bars and option quotes for one trading session.

Alignment is separate from strategy and execution. A 5-minute bar timestamp is
the candle open. The close is usable only once the candle has closed, at
open plus five minutes. A quote aligns to the latest bar whose close time is
at or before the quote. The still-open candle is not used. Missing bars are
not invented, and warmup closes are not added.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from src.desk_ops.feeds import FEED_CONNECTED, FeedStatus
from src.desk_ops.recorded_quotes import (
    ORIGIN_RECORDED,
    ORIGIN_SCHEMA_TEST,
    RecordedQuoteSource,
)
from src.desk_ops.replay import MarketObservation
from src.market_data.csv_provider import CsvMarketDataProvider
from src.market_data.errors import MarketDataError
from src.market_data.models import HISTORICAL_CSV_SOURCE, MarketBar, TIMEFRAME_5M
from src.market_data.session import IST, is_weekend, session_bar_times

PAIRED_DATASET_FIXTURE = Path(__file__).with_name("fixtures") / "paired_session"
ALIGNMENT_POLICY = "completed-bar"
_BAR_MINUTES = 5
_MANIFEST = "dataset.json"
_REQUIRED_MANIFEST = frozenset({"origin", "session_date", "underlying", "options"})
_ALLOWED_ORIGINS = frozenset({ORIGIN_RECORDED, ORIGIN_SCHEMA_TEST})
_NIFTY_INDEX = "NIFTY 50"
_RECORDED_BAR_SOURCES = frozenset({ORIGIN_RECORDED, HISTORICAL_CSV_SOURCE})


@dataclass(frozen=True)
class QuoteAlignment:
    """The completed bar selected for one quote. The quote itself is unchanged."""

    at: datetime
    bar_open: datetime
    bar_close_time: datetime
    bar_close: Decimal


@dataclass(frozen=True)
class PairedSession:
    origin: str
    session_date: date
    session_start: datetime
    session_end: datetime
    bars: tuple[MarketBar, ...]
    observations: tuple[MarketObservation, ...]
    alignments: tuple[QuoteAlignment, ...]
    source: RecordedQuoteSource

    @property
    def recorded_market_data(self) -> bool:
        return self.origin == ORIGIN_RECORDED


class CompletedBarFeed:
    """Underlying feed that hides a candle until its close time.

    This does not decide entries or exits. It only withholds a bar whose
    close is not yet known.
    """

    name = "completed_bar_underlying"

    def __init__(self, bars: tuple[MarketBar, ...] | list[MarketBar]) -> None:
        self._bars = tuple(bars)

    def latest_bars(self, now: datetime, count: int) -> list[MarketBar]:
        if now.tzinfo is None:
            return []
        visible = [bar for bar in self._bars if bar.is_complete and _bar_close_time(bar) <= now]
        return visible[-count:]

    def status(self, now: datetime) -> FeedStatus:
        visible = self.latest_bars(now, 1)
        last = visible[-1].timestamp if visible else None
        return FeedStatus(self.name, FEED_CONNECTED, last, ALIGNMENT_POLICY)


class PairedDataset:
    """Load one local dataset directory. No network and no broker."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def load(self) -> PairedSession:
        root = self.path
        if not root.is_dir():
            raise ValueError("paired dataset path must be a directory")
        manifest = _manifest(root / _MANIFEST)
        origin = _origin(manifest["origin"])
        session_date = _session_date(manifest["session_date"])
        if is_weekend(session_date):
            raise ValueError("session date is not an NSE weekday")
        underlying_path = _child(root, manifest["underlying"])
        options_path = _child(root, manifest["options"])
        bars = _load_bars(underlying_path, session_date, origin)
        source = RecordedQuoteSource(options_path)
        try:
            observations = source.load()
        except ValueError:
            raise
        except OSError as error:
            raise ValueError(f"options quotes are not readable: {type(error).__name__}") from error
        if source.origin != origin:
            raise ValueError("options origin does not match the dataset")
        alignments = _align(observations, bars, session_date, bars[0].timestamp, _bar_close_time(bars[-1]))
        return PairedSession(
            origin=origin,
            session_date=session_date,
            session_start=bars[0].timestamp,
            session_end=_bar_close_time(bars[-1]),
            bars=bars,
            observations=observations,
            alignments=alignments,
            source=source,
        )


def _manifest(path: Path) -> dict[str, str]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"dataset manifest is not readable JSON: {type(error).__name__}") from error
    if not isinstance(payload, dict) or set(payload) != _REQUIRED_MANIFEST:
        raise ValueError("dataset manifest must contain origin, session_date, underlying, and options")
    if not all(isinstance(payload[name], str) for name in _REQUIRED_MANIFEST):
        raise ValueError("dataset manifest values must be strings")
    return payload


def _origin(value: str) -> str:
    origin = value.strip()
    if origin == "SYNTHETIC_TEST":
        raise ValueError("synthetic fixture cannot be loaded as a paired dataset")
    if origin not in _ALLOWED_ORIGINS:
        raise ValueError(f"dataset origin must be {ORIGIN_RECORDED} or {ORIGIN_SCHEMA_TEST}")
    return origin


def _session_date(value: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except ValueError as error:
        raise ValueError("session date is not a valid date") from error


def _child(root: Path, name: str) -> Path:
    relative = Path(name.strip())
    if not name.strip() or relative.is_absolute() or ".." in relative.parts:
        raise ValueError("dataset file path must stay inside the dataset directory")
    path = (root / relative).resolve()
    root_resolved = root.resolve()
    if path != root_resolved and root_resolved not in path.parents:
        raise ValueError("dataset file path must stay inside the dataset directory")
    if not path.is_file():
        raise ValueError(f"dataset file is missing: {relative.as_posix()}")
    return path


def _load_bars(path: Path, session_date: date, origin: str) -> tuple[MarketBar, ...]:
    declared = _declared_symbols(path)
    if any(symbol != _NIFTY_INDEX for symbol in declared):
        raise ValueError("underlying identity must be NIFTY 50")
    provider = CsvMarketDataProvider(path, naive_timestamp_timezone=IST, timeframe=TIMEFRAME_5M)
    start = datetime(1990, 1, 1, tzinfo=IST)
    end = datetime(2100, 1, 1, tzinfo=IST)
    try:
        loaded = provider.get_historical_bars(_NIFTY_INDEX, TIMEFRAME_5M, start, end)
    except MarketDataError as error:
        raise ValueError(f"underlying bars are malformed: {error}") from error
    if not loaded:
        raise ValueError("underlying file has no NIFTY 50 bars")
    expected = set(session_bar_times(session_date))
    bars = tuple(loaded)
    for bar in bars:
        opened = bar.timestamp.astimezone(IST)
        if opened.date() != session_date:
            raise ValueError("underlying trading date does not match the dataset session date")
        if opened not in expected:
            raise ValueError(f"underlying bar at {opened.isoformat()} is outside the NSE session")
        if not bar.is_complete:
            raise ValueError("forming underlying candle cannot be aligned")
        if bar.symbol != _NIFTY_INDEX:
            raise ValueError("underlying identity must be NIFTY 50")
        if origin == ORIGIN_SCHEMA_TEST and bar.source != ORIGIN_SCHEMA_TEST:
            raise ValueError("test underlying bars must stay labelled RECORDED_QUOTE_TEST")
        if origin == ORIGIN_RECORDED and bar.source not in _RECORDED_BAR_SOURCES:
            raise ValueError("recorded underlying bars have an unknown source")
    for previous, nxt in zip(bars, bars[1:]):
        if nxt.timestamp - previous.timestamp != timedelta(minutes=_BAR_MINUTES):
            raise ValueError(
                "missing underlying bar between "
                f"{previous.timestamp.isoformat()} and {nxt.timestamp.isoformat()}"
            )
    return bars


def _declared_symbols(path: Path) -> set[str]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise ValueError("underlying file has no header")
            field = _symbol_field(reader.fieldnames)
            if field is None:
                return set()
            symbols = set()
            for row in reader:
                if row is None or all(not (value or "").strip() for value in row.values()):
                    continue
                text = (row.get(field) or "").strip().upper()
                if text:
                    symbols.add(text)
            return symbols
    except ValueError:
        raise
    except OSError as error:
        raise ValueError(f"underlying file is not readable: {type(error).__name__}") from error


def _symbol_field(fieldnames: list[str]) -> str | None:
    for name in fieldnames:
        if name is not None and name.strip().lower().replace("-", "_").replace(" ", "_") in {
            "symbol",
            "ticker",
            "tradingsymbol",
        }:
            return name
    return None


def _align(
    observations: tuple[MarketObservation, ...],
    bars: tuple[MarketBar, ...],
    session_date: date,
    session_start: datetime,
    session_end: datetime,
) -> tuple[QuoteAlignment, ...]:
    alignments = []
    for observation in observations:
        quote_time = observation.at.astimezone(IST)
        if quote_time.date() != session_date:
            raise ValueError("quote trading date does not match the dataset session date")
        if quote_time < session_start or quote_time > session_end:
            raise ValueError(f"quote at {quote_time.isoformat()} is outside the underlying session")
        completed = [bar for bar in bars if _bar_close_time(bar) <= quote_time]
        if not completed:
            raise ValueError(f"quote at {quote_time.isoformat()} has no completed underlying bar")
        bar = completed[-1]
        if observation.underlying_close != bar.close:
            raise ValueError(
                f"quote at {quote_time.isoformat()} underlying close {observation.underlying_close} "
                f"does not match the completed bar close {bar.close}"
            )
        alignments.append(
            QuoteAlignment(
                at=observation.at,
                bar_open=bar.timestamp,
                bar_close_time=_bar_close_time(bar),
                bar_close=bar.close,
            )
        )
    return tuple(alignments)


def _bar_close_time(bar: MarketBar) -> datetime:
    return bar.timestamp + timedelta(minutes=_BAR_MINUTES)
