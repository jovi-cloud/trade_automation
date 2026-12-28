"""File-backed NIFTY option quotes for the existing timed replay loop.

The loader validates a local CSV and yields MarketObservation values. It does
not evaluate entries, mark positions, or place orders. A file labelled
SYNTHETIC_TEST is rejected. RECORDED_MARKET_DATA is accepted only when the
file itself carries that origin. This repository's schema fixture uses
RECORDED_QUOTE_TEST and is not recorded market data.
"""

from __future__ import annotations

import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

from src.desk_ops.replay import (
    POLL_AVAILABLE,
    POLL_EXHAUSTED,
    POLL_WAITING,
    MarketObservation,
    PollResult,
)
from src.market_data.data_policy import is_kite_origin, is_kite_source, refuse_kite_in_simulation

RECORDED_QUOTE_FIXTURE = Path(__file__).with_name("fixtures") / "recorded_quote_schema.csv"
ORIGIN_RECORDED = "RECORDED_MARKET_DATA"
ORIGIN_SCHEMA_TEST = "RECORDED_QUOTE_TEST"
_ALLOWED_ORIGINS = frozenset({ORIGIN_RECORDED, ORIGIN_SCHEMA_TEST})
_IST = ZoneInfo("Asia/Kolkata")
_UTC = ZoneInfo("UTC")
_COLUMNS = (
    "origin",
    "timestamp",
    "timezone",
    "underlying",
    "symbol",
    "option_type",
    "expiry",
    "strike",
    "spot",
    "underlying_close",
    "bid",
    "ask",
    "last_price",
    "volume",
    "metadata_as_of",
    "lot_size",
    "multiplier",
    "tick_size",
)
_PRICE_FIELDS = ("spot", "underlying_close", "bid", "ask", "last_price")


class RecordedQuoteSource:
    """Load recorded-format NIFTY option quotes from a local CSV. No network."""

    def __init__(self, path: Path = RECORDED_QUOTE_FIXTURE) -> None:
        self.path = Path(path)
        self._observations: tuple[MarketObservation, ...] | None = None
        self._origin: str | None = None
        self._cursor = 0

    def __iter__(self):
        yield from self.load()

    @property
    def origin(self) -> str:
        if self._origin is None:
            self.load()
        assert self._origin is not None
        return self._origin

    @property
    def recorded_market_data(self) -> bool:
        return self.origin == ORIGIN_RECORDED

    def load(self) -> tuple[MarketObservation, ...]:
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError as error:
            raise ValueError(f"recorded quote file is not readable: {type(error).__name__}") from error
        lines = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
        if not lines:
            raise ValueError("recorded quote file has no rows")
        reader = csv.DictReader(lines)
        if reader.fieldnames is None:
            raise ValueError("recorded quote file has no header")
        fields = tuple(reader.fieldnames)
        if fields != _COLUMNS:
            raise ValueError("recorded quote file header does not match the required columns")
        rows = list(reader)
        if not rows:
            raise ValueError("recorded quote file has no quote rows")
        observations = tuple(_observation_from_csv(row, index) for index, row in enumerate(rows, start=1))
        origins = {observation.origin for observation in observations}
        if len(origins) != 1:
            raise ValueError("recorded quote file rows must share one origin")
        contracts = {
            (
                observation.symbol,
                observation.option_type,
                observation.expiry,
                observation.strike,
                observation.lot_size,
                observation.multiplier,
                observation.tick_size,
            )
            for observation in observations
        }
        if len(contracts) != 1:
            raise ValueError("recorded quote file rows must be one option contract")
        previous = None
        for observation in observations:
            if previous is not None and observation.at <= previous:
                raise ValueError("recorded quotes must be strictly chronological")
            previous = observation.at
        self._observations = observations
        self._origin = observations[0].origin
        self._cursor = 0
        return observations

    def seek_after(self, at: datetime) -> int:
        """Skip observations at or before `at`. Used when a timed session resumes."""
        if at.tzinfo is None:
            raise ValueError("resume time must be timezone-aware")
        if self._observations is None:
            self.load()
        assert self._observations is not None
        skipped = 0
        while self._cursor < len(self._observations) and self._observations[self._cursor].at <= at:
            self._cursor += 1
            skipped += 1
        return skipped

    def poll(self, as_of: datetime) -> PollResult:
        if as_of.tzinfo is None:
            raise ValueError("replay clock must be timezone-aware")
        if self._observations is None:
            self.load()
        assert self._observations is not None
        if self._cursor >= len(self._observations):
            return PollResult(POLL_EXHAUSTED)
        upcoming = self._observations[self._cursor]
        if upcoming.at > as_of:
            return PollResult(POLL_WAITING)
        self._cursor += 1
        return PollResult(POLL_AVAILABLE, upcoming)


def _observation_from_csv(row: dict[str, str | None], index: int) -> MarketObservation:
    origin = _required(row, "origin", index)
    if is_kite_origin(origin) or is_kite_source(origin):
        refuse_kite_in_simulation(origin, context="recorded_quotes")
    if origin == "SYNTHETIC_TEST":
        raise ValueError(f"row {index} is a synthetic fixture and cannot be loaded as recorded quotes")
    if origin not in _ALLOWED_ORIGINS:
        raise ValueError(f"row {index} origin must be {ORIGIN_RECORDED} or {ORIGIN_SCHEMA_TEST}")
    timezone_name = _required(row, "timezone", index, allow_blank=True)
    at = _timestamp(row, "timestamp", timezone_name, index)
    metadata_as_of = _timestamp(row, "metadata_as_of", timezone_name, index)
    if metadata_as_of > at:
        raise ValueError(f"row {index} metadata_as_of is after the quote timestamp")
    underlying = _required(row, "underlying", index).upper()
    if underlying != "NIFTY":
        raise ValueError(f"row {index} underlying must be NIFTY")
    option_type = _required(row, "option_type", index).upper()
    if option_type not in ("CE", "PE"):
        raise ValueError(f"row {index} option_type must be CE or PE")
    symbol = _required(row, "symbol", index).upper()
    expiry = _expiry(_required(row, "expiry", index), index)
    strike = _decimal(row, "strike", index)
    if not symbol.endswith(option_type) or _strike_text(strike) not in symbol:
        raise ValueError(f"row {index} symbol does not match the option contract")
    prices = {name: _decimal(row, name, index) for name in _PRICE_FIELDS}
    if prices["ask"] < prices["bid"]:
        raise ValueError(f"row {index} ask is below bid")
    last_price = prices["last_price"]
    return MarketObservation(
        at=at,
        spot=prices["spot"],
        underlying_close=prices["underlying_close"],
        bid=prices["bid"],
        ask=prices["ask"],
        premium=last_price,
        origin=origin,
        last_price=last_price,
        symbol=symbol,
        option_type=option_type,
        expiry=expiry,
        strike=strike,
        lot_size=_positive_int(row, "lot_size", index),
        multiplier=_decimal(row, "multiplier", index),
        tick_size=_decimal(row, "tick_size", index),
        metadata_as_of=metadata_as_of,
        volume=_positive_int(row, "volume", index),
    )


def _required(row: dict[str, str | None], name: str, index: int, *, allow_blank: bool = False) -> str:
    if name not in row or row[name] is None:
        raise ValueError(f"row {index} is missing {name}")
    text = row[name].strip()
    if text == "" and not allow_blank:
        raise ValueError(f"row {index} is missing {name}")
    return text


def _timestamp(row: dict[str, str | None], name: str, timezone_name: str, index: int) -> datetime:
    text = _required(row, name, index)
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as error:
        raise ValueError(f"row {index} {name} is not a valid timestamp") from error
    zone = _named_zone(timezone_name, index, name)
    if parsed.tzinfo is None:
        if zone is None:
            raise ValueError(f"row {index} {name} needs an offset or Asia/Kolkata")
        return parsed.replace(tzinfo=zone)
    if zone is not None and parsed.utcoffset() != parsed.replace(tzinfo=zone).utcoffset():
        raise ValueError(f"row {index} {name} offset does not match {timezone_name}")
    return parsed


def _named_zone(timezone_name: str, index: int, field: str) -> ZoneInfo | None:
    if timezone_name == "":
        return None
    if timezone_name in ("Asia/Kolkata", "IST"):
        return _IST
    if timezone_name in ("UTC", "Etc/UTC"):
        return _UTC
    raise ValueError(f"row {index} {field} timezone is not IST or UTC")


def _expiry(text: str, index: int) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise ValueError(f"row {index} expiry is not a valid date") from error


def _decimal(row: dict[str, str | None], name: str, index: int) -> Decimal:
    text = _required(row, name, index)
    try:
        number = Decimal(text)
    except InvalidOperation as error:
        raise ValueError(f"row {index} {name} must be a positive decimal") from error
    if not number.is_finite() or number <= 0:
        raise ValueError(f"row {index} {name} must be a positive decimal")
    return number


def _positive_int(row: dict[str, str | None], name: str, index: int) -> int:
    text = _required(row, name, index)
    if not text.isdigit():
        raise ValueError(f"row {index} {name} must be a positive integer")
    value = int(text)
    if value <= 0:
        raise ValueError(f"row {index} {name} must be a positive integer")
    return value


def _strike_text(strike: Decimal) -> str:
    integral = strike.to_integral_value()
    if strike == integral:
        return str(integral)
    return format(strike, "f").rstrip("0").rstrip(".")
