"""NIFTY index and NFO options instrument discovery (pure, no network).

Selection and validation rules match docs/research/L12_2_OPTIONS_INGESTION_DESIGN.md
and the S0 probe. Durable contract identity is (exchange, tradingsymbol). Instrument
tokens are transport identifiers only. No order APIs and no PostgreSQL.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

UNDERLYING = "NIFTY"
OPTION_SEGMENTS = frozenset({"NFO-OPT"})
OPTION_EXCHANGE = "NFO"
OPTION_TYPES = ("CE", "PE")
INDEX_TRADINGSYMBOL = "NIFTY 50"
INDEX_SEGMENT = "INDICES"
INDEX_EXCHANGE = "NSE"


class InstrumentSelectionError(ValueError):
    """Instrument master or selection cannot be trusted. Fail closed."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class OptionContract:
    instrument_token: int
    tradingsymbol: str
    option_type: str
    expiry: date
    strike: Decimal
    lot_size: int
    tick_size: Decimal
    exchange: str
    segment: str

    @property
    def contract_id(self) -> str:
        """Durable identity: exchange + trading symbol (not instrument token alone)."""
        return f"{self.exchange}:{self.tradingsymbol}"


@dataclass(frozen=True)
class IndexInstrument:
    instrument_token: int
    tradingsymbol: str
    exchange: str
    segment: str

    @property
    def contract_id(self) -> str:
        return f"{self.exchange}:{self.tradingsymbol}"


@dataclass(frozen=True)
class MasterValidation:
    contracts: tuple[OptionContract, ...]
    rejections: tuple[dict[str, Any], ...]
    nifty_option_rows: int
    other_underlying_option_rows: int


def _as_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None
    return out if out.is_finite() else None


def _parse_expiry(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value.strip())
    raise ValueError("expiry is not a date")


def _parse_positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} is not an integer")
    try:
        out = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{field} is not an integer") from error
    if out <= 0:
        raise ValueError(f"{field} must be positive")
    return out


def _parse_positive_decimal(value: Any, field: str) -> Decimal:
    out = _as_decimal(value)
    if out is None or out <= 0:
        raise ValueError(f"{field} must be a positive number")
    return out


def resolve_index_instrument(nse_rows: Sequence[Mapping[str, Any]]) -> IndexInstrument:
    """Identify the NIFTY 50 index instrument. Exactly one match, else fail closed."""
    matches = [
        row
        for row in nse_rows
        if isinstance(row, Mapping)
        and str(row.get("tradingsymbol") or "").strip().upper() == INDEX_TRADINGSYMBOL
        and str(row.get("segment") or "").strip().upper() == INDEX_SEGMENT
        and str(row.get("exchange") or "").strip().upper() == INDEX_EXCHANGE
    ]
    if len(matches) != 1:
        raise InstrumentSelectionError(
            "INDEX_TOKEN_AMBIGUOUS",
            f"{len(matches)} NIFTY 50 index rows in the NSE master",
        )
    row = matches[0]
    return IndexInstrument(
        instrument_token=_parse_positive_int(row.get("instrument_token"), "instrument_token"),
        tradingsymbol=INDEX_TRADINGSYMBOL,
        exchange=INDEX_EXCHANGE,
        segment=INDEX_SEGMENT,
    )


def validate_master_rows(rows: Sequence[Mapping[str, Any]]) -> MasterValidation:
    """Validate raw NFO rows. Only NIFTY index options (CE/PE) are accepted."""
    if not rows:
        raise InstrumentSelectionError("MASTER_EMPTY", "NFO instrument master contains no rows")

    rejections: list[dict[str, Any]] = []
    candidates: list[tuple[int, OptionContract]] = []
    nifty_rows = 0
    other_rows = 0

    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            rejections.append({"row": index, "tradingsymbol": None, "reason": "ROW_NOT_MAPPING"})
            continue
        segment = str(row.get("segment") or "").strip().upper()
        if segment not in OPTION_SEGMENTS:
            continue
        symbol = str(row.get("tradingsymbol") or "").strip().upper() or None
        name = str(row.get("name") or "").strip().upper()
        if not name:
            rejections.append({"row": index, "tradingsymbol": symbol, "reason": "MISSING_FIELD:name"})
            continue
        if name != UNDERLYING:
            other_rows += 1
            continue
        nifty_rows += 1
        try:
            contract = _build_contract(row, symbol)
        except (ValueError, TypeError) as error:
            reason = str(error)
            if reason.startswith("missing:"):
                code = "MISSING_FIELD:" + reason.split(":", 1)[1]
            else:
                code = "INVALID_FIELD:" + reason.replace(" ", "_").upper()[:80]
            rejections.append({"row": index, "tradingsymbol": symbol, "reason": code})
            continue
        candidates.append((index, contract))

    by_symbol = Counter(contract.tradingsymbol for _, contract in candidates)
    by_token = Counter(contract.instrument_token for _, contract in candidates)
    by_key = Counter(
        (contract.expiry, contract.strike, contract.option_type) for _, contract in candidates
    )
    accepted: list[OptionContract] = []
    for index, contract in candidates:
        key = (contract.expiry, contract.strike, contract.option_type)
        if by_symbol[contract.tradingsymbol] > 1 or by_token[contract.instrument_token] > 1:
            rejections.append(
                {
                    "row": index,
                    "tradingsymbol": contract.tradingsymbol,
                    "reason": "DUPLICATE_CONTRACT",
                }
            )
        elif by_key[key] > 1:
            rejections.append(
                {
                    "row": index,
                    "tradingsymbol": contract.tradingsymbol,
                    "reason": "AMBIGUOUS_EXPIRY_STRIKE_TYPE",
                }
            )
        else:
            accepted.append(contract)

    return MasterValidation(
        contracts=tuple(sorted(accepted, key=lambda item: (item.expiry, item.strike, item.option_type))),
        rejections=tuple(rejections),
        nifty_option_rows=nifty_rows,
        other_underlying_option_rows=other_rows,
    )


def token_to_contract_map(contracts: Sequence[OptionContract]) -> dict[int, OptionContract]:
    """Map instrument tokens to contracts. Duplicate tokens fail closed."""
    mapping: dict[int, OptionContract] = {}
    for contract in contracts:
        if contract.instrument_token in mapping:
            raise InstrumentSelectionError(
                "DUPLICATE_TOKEN",
                f"token {contract.instrument_token} maps to more than one contract",
            )
        mapping[contract.instrument_token] = contract
    return mapping


def _build_contract(row: Mapping[str, Any], symbol: str | None) -> OptionContract:
    if symbol is None:
        raise ValueError("missing:tradingsymbol")
    option_type = str(row.get("instrument_type") or "").strip().upper()
    if option_type not in OPTION_TYPES:
        raise ValueError(f"option_type {option_type!r} is not CE or PE")
    exchange = str(row.get("exchange") or "").strip().upper()
    if exchange != OPTION_EXCHANGE:
        raise ValueError(f"exchange {exchange!r} is not {OPTION_EXCHANGE}")
    for field in ("instrument_token", "expiry", "strike", "lot_size", "tick_size"):
        value = row.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError(f"missing:{field}")
    try:
        expiry = _parse_expiry(row["expiry"])
    except (ValueError, TypeError) as error:
        raise ValueError("expiry is not a valid date") from error
    return OptionContract(
        instrument_token=_parse_positive_int(row["instrument_token"], "instrument_token"),
        tradingsymbol=symbol,
        option_type=option_type,
        expiry=expiry,
        strike=_parse_positive_decimal(row["strike"], "strike"),
        lot_size=_parse_positive_int(row["lot_size"], "lot_size"),
        tick_size=_parse_positive_decimal(row["tick_size"], "tick_size"),
        exchange=exchange,
        segment=str(row.get("segment") or "").strip().upper(),
    )
