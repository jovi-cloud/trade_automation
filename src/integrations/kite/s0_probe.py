"""L12.2 S0 read-only probe: NIFTY options feasibility evidence (data only).

Purpose: capture and validate the NFO instrument master for the NIFTY nearest valid expiry, select the ATM +/- 10
strike window (CE and PE, 42 contracts at a 50-point interval), optionally subscribe to those option tokens for a
bounded live window, and record quote evidence. The probe never places an order, never opens a database connection,
and never writes outside ``.kite/s0/``. It never prints or records credentials, tokens, the session file or account
identifiers.

Design reference: docs/research/L12_2_OPTIONS_INGESTION_DESIGN.md (sections 8-10) and
docs/research/L12_2_S0_RUNBOOK.md.

Decisions implemented here:
* Strike window: ATM +/- 10 strikes, ATM included, CE and PE for every selected strike (42 contracts at 50 points).
  The interval is derived from the validated master, not assumed.
* Expiry: the nearest valid (non-expired) NIFTY expiry in the master. One expiry only. Fail closed if none.
* Missing contracts (U1): a missing CE or PE excludes both sides of that strike, recorded, status DEGRADED. A missing
  ATM CE or PE fails the whole window closed.
* Quote age (O3): 15 seconds, configurable. Stale quotes are rejected from admission.
* Book quality (zero tolerance): bid present, ask present, bid > 0, ask > 0, ask >= bid. Any failure rejects the quote.
  Rejected books are recorded and never repaired.
* Coverage: subscribed coverage and valid quote coverage are reported separately.
* ATM quote invalid or missing (ATM rule): the window fails closed.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import threading
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from kiteconnect import KiteTicker

from src.integrations.kite.config import PROJECT_ROOT, load_kite_config
from src.integrations.kite.errors import (
    KiteAuthError,
    KiteMappingError,
    KiteNetworkError,
    KiteSessionExpiredError,
)
from src.integrations.kite.instruments import _default_kite_factory, _is_network_error, _is_token_error
from src.integrations.kite.redact import redact_text, safe_error_text
from src.integrations.kite.storage import LocalTokenStore
from src.market_data.data_policy import KiteDataPolicyViolation, PERSISTENT_KITE_STORAGE_ENABLED
from src.market_data.session import IST

# ---- configuration (initial values; all configurable through the function arguments) -------------------------------

UNDERLYING = "NIFTY"
OPTION_SEGMENTS = frozenset({"NFO-OPT"})
OPTION_EXCHANGE = "NFO"
OPTION_TYPES = ("CE", "PE")
STRIKE_STEPS_EACH_SIDE = 10
INCLUDE_ATM = True
# One expiry only. This is a fixed design decision (design sections 8-10), not a tunable parameter, so no
# expiry-count setting exists in this module.
EXPIRY_COUNT_FIXED = 1
TARGET_CONTRACTS = 2 * (2 * STRIKE_STEPS_EACH_SIDE + 1) if INCLUDE_ATM else 2 * (2 * STRIKE_STEPS_EACH_SIDE)
MAX_QUOTE_AGE_SECONDS = 15
# Offline-phase manual anchor limits. The market phase takes no manual anchor; its anchor is the live index tick.
ANCHOR_MAX_AGE_SECONDS = 60
ANCHOR_FUTURE_TOLERANCE_SECONDS = 5
ANCHOR_SOURCE = "operator_cli_manual"
# Packet times from the SDK are naive exchange-epoch conversions. They are read as IST, so the host must be IST.
IST_UTC_OFFSET_SECONDS = 19800
# Depth required by design section 10 and runbook S0-6: five bid and five ask levels per option contract.
REQUIRED_DEPTH_LEVELS = 5
CLOSE_TIMEOUT_SECONDS = 10
# Market phase: the NIFTY index tick is the authoritative ATM anchor. It must arrive valid and fresh within this bound,
# or the run fails closed before any option is subscribed. Engineering default, configurable per run.
INDEX_TICK_WAIT_SECONDS = 20
ANCHOR_SOURCE_LIVE = "kite_live_index_tick"
# Documented Kite limits recorded in the design (section 8.3). Used only for the S0-11 comparison.
KITE_TOKENS_PER_CONNECTION_LIMIT = 3000
KITE_CONNECTIONS_PER_KEY_LIMIT = 3

EVIDENCE_ROOT = PROJECT_ROOT / ".kite" / "s0"

STATUS_COMPLETE = "COMPLETE"
STATUS_DEGRADED = "DEGRADED"
STATUS_FAILED_CLOSED = "FAILED_CLOSED"

CHECK_PASS = "PASS"
CHECK_FAIL = "FAIL"
CHECK_DEGRADED = "DEGRADED"
CHECK_RECORDED = "RECORDED"
CHECK_NOT_RUN = "NOT_RUN"
CHECK_OFFLINE_ONLY = "OFFLINE_ONLY"


class S0Failure(Exception):
    """A fail-closed condition with a stable machine-readable code."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


# ---- data model ---------------------------------------------------------------------------------------------------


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


@dataclass(frozen=True)
class MasterValidation:
    contracts: tuple[OptionContract, ...]
    rejections: tuple[dict[str, Any], ...]
    nifty_option_rows: int
    other_underlying_option_rows: int


@dataclass(frozen=True)
class WindowSelection:
    status: str
    reason: str | None
    expiry: date | None
    atm_strike: Decimal | None
    interval: Decimal | None
    target_contracts: int
    selected: tuple[OptionContract, ...]
    exclusions: tuple[dict[str, Any], ...]
    window_strikes: tuple[Decimal, ...]

    def option_tokens(self) -> tuple[int, ...]:
        return tuple(c.instrument_token for c in self.selected)


@dataclass(frozen=True)
class QuoteObservation:
    instrument_token: int
    bid: Decimal | None
    ask: Decimal | None
    open_interest: int | None
    exchange_timestamp: datetime | None
    received_at: datetime | None
    raw_last_price: Any = None
    # Evidence fields, reported independently of each other and of the book rules.
    packet_mode: str | None = None
    bid_levels: int = 0
    ask_levels: int = 0
    oi_present: bool = False


@dataclass(frozen=True)
class ContractVerdict:
    contract: OptionContract
    quote_seen: bool
    valid: bool
    reason: str | None


@dataclass(frozen=True)
class CoverageReport:
    status: str
    reason: str | None
    target_contracts: int
    subscribed_contracts: int
    valid_quote_contracts: int
    subscribed_coverage: str
    valid_quote_coverage: str
    verdicts: tuple[ContractVerdict, ...]
    rejections: tuple[dict[str, Any], ...]


# ---- helpers -----------------------------------------------------------------------------------------------------


def _as_decimal(value: Any) -> Decimal | None:
    """Return a finite Decimal for a numeric value, or None when missing or unparseable (never zero)."""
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


def _jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (set, frozenset, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_jsonable(v) for v in value]
    return value


def _ist_timestamp(value: Any) -> datetime | None:
    """Parse an exchange timestamp. Naive values are interpreted as IST. Unparseable values return None."""
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.strip())
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=IST)


# ---- evidence reproduction (pure) ---------------------------------------------------------------------------------


def _iso_or_none(value: datetime | None) -> str | None:
    return value.isoformat() if isinstance(value, datetime) else None


def _aware_iso(value: Any) -> datetime | None:
    """Parse a saved ISO timestamp. Only timezone-aware values are accepted; anything else is None (fail closed)."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def reproduce_quote_decisions(records: Sequence[Mapping[str, Any]], option_tokens: Sequence[int],
                              assessment_time: datetime,
                              max_age_seconds: float = MAX_QUOTE_AGE_SECONDS) -> dict[int, dict[str, Any]]:
    """Recompute the per-contract quote decision from saved packet records alone.

    The latest record for each option token is the last one in file order, which is arrival order (the probe
    appends in arrival order). Book rules and freshness are applied at ``assessment_time``, the same as the probe. A
    saved record with no timezone-aware receipt time yields ``RECEIPT_TIME_MISSING``; no receipt time is ever guessed.
    """
    wanted = {int(t) for t in option_tokens}
    latest: dict[int, tuple[int, Mapping[str, Any]]] = {}
    for line_no, record in enumerate(records, start=1):
        try:
            token = int(record.get("instrument_token"))
        except (TypeError, ValueError):
            continue
        if token in wanted:
            latest[token] = (line_no, record)
    decisions: dict[int, dict[str, Any]] = {}
    for token in sorted(wanted):
        if token not in latest:
            decisions[token] = {"packet_line": None, "verdict": "QUOTE_NOT_RECEIVED", "book_verdict": None,
                                "freshness_verdict": None}
            continue
        line_no, record = latest[token]
        received = _aware_iso(record.get("received_at"))
        exchange = _ist_timestamp(record.get("exchange_timestamp"))
        entry: dict[str, Any] = {"packet_line": line_no, "received_at": record.get("received_at"),
                                 "exchange_timestamp_ist": _iso_or_none(exchange)}
        if received is None:
            entry.update(verdict="RECEIPT_TIME_MISSING", book_verdict=None, freshness_verdict=None)
            decisions[token] = entry
            continue
        obs = extract_quote(record, received_at=received)
        book = book_verdict(obs.bid, obs.ask)
        fresh = freshness_verdict(obs.exchange_timestamp, received, assessment_time, max_age_seconds)
        entry.update(
            exchange_age_seconds=round((assessment_time - exchange).total_seconds(), 3) if exchange else None,
            receipt_age_seconds=round((assessment_time - received).total_seconds(), 3),
            book_verdict=book, freshness_verdict=fresh, verdict=book or fresh)
        decisions[token] = entry
    return decisions


# ---- 1. master validation (pure) ---------------------------------------------------------------------------------


def validate_master_rows(rows: Sequence[Mapping[str, Any]]) -> MasterValidation:
    """Validate raw NFO instrument rows. Only NFO option rows are considered; NIFTY rows are validated strictly.

    Rejections are recorded with a reason and the row index. Duplicate tradingsymbols, duplicate tokens and ambiguous
    (expiry, strike, type) keys reject every row involved, so an ambiguous contract never enters a selection.
    """
    if not rows:
        raise S0Failure("MASTER_EMPTY", "NFO instrument master contains no rows")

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
            continue  # futures, equities and other segments are not option rows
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
            rejections.append({"row": index, "tradingsymbol": symbol, "reason": _reason_from(error)})
            continue
        candidates.append((index, contract))

    # Duplicates and ambiguity: every row involved is rejected, never silently chosen.
    by_symbol = Counter(c.tradingsymbol for _, c in candidates)
    by_token = Counter(c.instrument_token for _, c in candidates)
    by_key = Counter((c.expiry, c.strike, c.option_type) for _, c in candidates)
    accepted: list[OptionContract] = []
    for index, contract in candidates:
        key = (contract.expiry, contract.strike, contract.option_type)
        if by_symbol[contract.tradingsymbol] > 1 or by_token[contract.instrument_token] > 1:
            rejections.append({"row": index, "tradingsymbol": contract.tradingsymbol,
                               "reason": "DUPLICATE_CONTRACT"})
        elif by_key[key] > 1:
            rejections.append({"row": index, "tradingsymbol": contract.tradingsymbol,
                               "reason": "AMBIGUOUS_EXPIRY_STRIKE_TYPE"})
        else:
            accepted.append(contract)

    return MasterValidation(
        contracts=tuple(sorted(accepted, key=lambda c: (c.expiry, c.strike, c.option_type))),
        rejections=tuple(rejections),
        nifty_option_rows=nifty_rows,
        other_underlying_option_rows=other_rows,
    )


def _reason_from(error: Exception) -> str:
    text = str(error)
    if text.startswith("missing:"):
        return "MISSING_FIELD:" + text.split(":", 1)[1]
    return "INVALID_FIELD:" + text.replace(" ", "_").upper()[:80]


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
        if row.get(field) is None or (isinstance(row.get(field), str) and not row.get(field).strip()):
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


# ---- 2. expiry and interval (pure) -------------------------------------------------------------------------------


def resolve_expiry(contracts: Sequence[OptionContract], today: date) -> date:
    """Nearest valid, non-expired NIFTY expiry. An expiry equal to today is still trading, so it is not expired."""
    valid = sorted({c.expiry for c in contracts if c.expiry >= today})
    if not valid:
        raise S0Failure("NO_VALID_EXPIRY", "no non-expired NIFTY expiry in the validated master")
    return valid[0]


def derive_strike_interval(contracts: Sequence[OptionContract], expiry: date) -> Decimal:
    """The most common difference between consecutive listed strikes. A tie is ambiguous and fails closed."""
    strikes = sorted({c.strike for c in contracts if c.expiry == expiry})
    if len(strikes) < 2:
        raise S0Failure("INTERVAL_UNRESOLVABLE", "fewer than two listed strikes for the expiry")
    counts = Counter(b - a for a, b in zip(strikes, strikes[1:]))
    ranked = counts.most_common()
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        raise S0Failure("INTERVAL_AMBIGUOUS", "two strike differences occur equally often")
    interval = ranked[0][0]
    if interval <= 0:
        raise S0Failure("INTERVAL_UNRESOLVABLE", "derived interval is not positive")
    return interval


# ---- 3. window selection (pure) ----------------------------------------------------------------------------------


def select_window(
    contracts: Sequence[OptionContract],
    *,
    expiry: date,
    anchor: Decimal | None,
    interval: Decimal,
    steps_each_side: int = STRIKE_STEPS_EACH_SIDE,
    include_atm: bool = INCLUDE_ATM,
) -> WindowSelection:
    """Select CE and PE for ATM +/- steps. Missing counterparts exclude the whole strike; ATM gaps fail closed."""
    anchor_value = _as_decimal(anchor)
    if anchor_value is None or anchor_value <= 0:
        raise S0Failure("ANCHOR_INVALID", "index anchor price must be a positive number")
    ladder = sorted({c.strike for c in contracts if c.expiry == expiry})
    if not ladder:
        raise S0Failure("NO_STRIKES", "no listed strikes for the selected expiry")
    interval_value = _as_decimal(interval)
    if interval_value is None or interval_value <= 0:
        raise S0Failure("INTERVAL_UNRESOLVABLE", "interval must be positive")

    atm = min(ladder, key=lambda s: (abs(s - anchor_value), s))
    offsets = [k for k in range(-steps_each_side, steps_each_side + 1) if include_atm or k != 0]
    window = tuple(atm + k * interval_value for k in offsets)
    target = 2 * len(offsets)
    by_key = {(c.strike, c.option_type): c for c in contracts if c.expiry == expiry}

    selected: list[OptionContract] = []
    exclusions: list[dict[str, Any]] = []
    for offset in offsets:
        strike = atm + offset * interval_value
        ce = by_key.get((strike, "CE"))
        pe = by_key.get((strike, "PE"))
        if ce is not None and pe is not None:
            selected.extend([ce, pe])
            continue
        missing = [side for side, contract in (("CE", ce), ("PE", pe)) if contract is None]
        if offset == 0:
            return WindowSelection(
                status=STATUS_FAILED_CLOSED,
                reason="ATM_CONTRACT_MISSING:" + "+".join(missing),
                expiry=expiry,
                atm_strike=atm,
                interval=interval_value,
                target_contracts=target,
                selected=(),
                exclusions=({"strike": str(strike), "missing_sides": missing,
                             "reason": "ATM_CONTRACT_MISSING", "excluded_sides": ["CE", "PE"]},),
                window_strikes=window,
            )
        exclusions.append({
            "strike": str(strike),
            "missing_sides": missing,
            "reason": "STRIKE_NOT_LISTED" if len(missing) == 2 else "MISSING_COUNTERPART",
            "excluded_sides": ["CE", "PE"],
        })

    status = STATUS_DEGRADED if exclusions else STATUS_COMPLETE
    return WindowSelection(
        status=status,
        reason=None if not exclusions else f"{len(exclusions)} strike(s) excluded",
        expiry=expiry,
        atm_strike=atm,
        interval=interval_value,
        target_contracts=target,
        selected=tuple(sorted(selected, key=lambda c: (c.strike, c.option_type))),
        exclusions=tuple(exclusions),
        window_strikes=window,
    )


# ---- 4. book quality and freshness (pure) -----------------------------------------------------------------------


def book_verdict(bid: Any, ask: Any) -> str | None:
    """Zero-tolerance book rules R1-R5. Returns None when the book is valid, otherwise the rejection reason."""
    if bid is None:
        return "BID_MISSING"
    if ask is None:
        return "ASK_MISSING"
    bid_value = _as_decimal(bid)
    ask_value = _as_decimal(ask)
    if bid_value is None:
        return "BID_MISSING"
    if ask_value is None:
        return "ASK_MISSING"
    if bid_value <= 0:
        return "BID_NON_POSITIVE"
    if ask_value <= 0:
        return "ASK_NON_POSITIVE"
    if ask_value < bid_value:
        return "CROSSED_BOOK"
    return None


def freshness_verdict(
    exchange_timestamp: datetime | None,
    received_at: datetime | None,
    now: datetime,
    max_age_seconds: float = MAX_QUOTE_AGE_SECONDS,
) -> str | None:
    """Staleness from exchange time and receipt time. None when fresh. Missing or naive timestamps fail closed."""
    if exchange_timestamp is None:
        return "EXCHANGE_TIMESTAMP_MISSING"
    if exchange_timestamp.tzinfo is None or now.tzinfo is None:
        return "EXCHANGE_TIMESTAMP_NAIVE"
    exchange_age = (now - exchange_timestamp).total_seconds()
    if exchange_age > max_age_seconds:
        return "STALE_EXCHANGE_TIME"
    if exchange_age < -max_age_seconds:
        return "EXCHANGE_TIMESTAMP_IN_FUTURE"
    if received_at is not None and (now - received_at).total_seconds() > max_age_seconds:
        return "STALE_RECEIPT_TIME"
    return None


def _levels(side: Any) -> list[Mapping[str, Any]]:
    """Depth entries of one side as mappings. Anything else is ignored, never guessed."""
    if not isinstance(side, list):
        return []
    return [level for level in side if isinstance(level, Mapping)]


def extract_quote(raw: Mapping[str, Any], received_at: datetime | None = None) -> QuoteObservation:
    """Read one raw packet as the SDK delivers it. Missing values stay None or zero, never invented.

    Depth levels are counted separately from the top-of-book price, and open interest is recorded only when the
    packet carries an integer ``oi``. The SDK sets ``mode`` from the packet length (44 quote, 184 full), so the
    packet mode is evidence of the streaming mode actually delivered.
    """
    token = _parse_positive_int(raw.get("instrument_token"), "instrument_token")
    depth = raw.get("depth")
    depth = depth if isinstance(depth, Mapping) else {}
    buy = _levels(depth.get("buy"))
    sell = _levels(depth.get("sell"))
    oi_raw = raw.get("oi")
    oi_present = isinstance(oi_raw, int) and not isinstance(oi_raw, bool) and oi_raw >= 0
    return QuoteObservation(
        instrument_token=token,
        bid=_as_decimal(buy[0].get("price")) if buy else None,
        ask=_as_decimal(sell[0].get("price")) if sell else None,
        open_interest=oi_raw if oi_present else None,
        exchange_timestamp=_ist_timestamp(raw.get("exchange_timestamp")),
        received_at=received_at,
        raw_last_price=raw.get("last_price"),
        packet_mode=raw.get("mode") if isinstance(raw.get("mode"), str) else None,
        bid_levels=sum(1 for level in buy if _as_decimal(level.get("price")) is not None),
        ask_levels=sum(1 for level in sell if _as_decimal(level.get("price")) is not None),
        oi_present=oi_present,
    )


# ---- 5. coverage and assessment (pure) ---------------------------------------------------------------------------


def assess_selection(
    selection: WindowSelection,
    quotes: Mapping[int, QuoteObservation],
    *,
    now: datetime,
    max_age_seconds: float = MAX_QUOTE_AGE_SECONDS,
) -> CoverageReport:
    """Apply the book and freshness rules to each selected contract. Subscribed and valid coverage are separate."""
    if selection.status == STATUS_FAILED_CLOSED:
        return CoverageReport(
            status=STATUS_FAILED_CLOSED, reason=selection.reason, target_contracts=selection.target_contracts,
            subscribed_contracts=0, valid_quote_contracts=0,
            subscribed_coverage=f"0 of {selection.target_contracts}",
            valid_quote_coverage=f"0 of {selection.target_contracts}",
            verdicts=(), rejections=(),
        )

    verdicts: list[ContractVerdict] = []
    rejections: list[dict[str, Any]] = []
    for contract in selection.selected:
        quote = quotes.get(contract.instrument_token)
        if quote is None:
            verdicts.append(ContractVerdict(contract, False, False, "QUOTE_NOT_RECEIVED"))
            rejections.append(_rejection(contract, "QUOTE_NOT_RECEIVED", None, None))
            continue
        reason = book_verdict(quote.bid, quote.ask) or freshness_verdict(
            quote.exchange_timestamp, quote.received_at, now, max_age_seconds)
        verdicts.append(ContractVerdict(contract, True, reason is None, reason))
        if reason is not None:
            rejections.append(_rejection(contract, reason, quote.exchange_timestamp, quote.received_at))

    atm_invalid = [
        v for v in verdicts
        if v.contract.strike == selection.atm_strike and not v.valid
    ]
    valid_count = sum(1 for v in verdicts if v.valid)
    target = selection.target_contracts
    if atm_invalid:
        return CoverageReport(
            status=STATUS_FAILED_CLOSED,
            reason="ATM_QUOTE_INVALID:" + ",".join(f"{v.contract.option_type}={v.reason}" for v in atm_invalid),
            target_contracts=target,
            subscribed_contracts=len(selection.selected),
            valid_quote_contracts=valid_count,
            subscribed_coverage=f"{len(selection.selected)} of {target}",
            valid_quote_coverage=f"{valid_count} of {target}",
            verdicts=tuple(verdicts),
            rejections=tuple(rejections),
        )
    status = STATUS_COMPLETE if (selection.status == STATUS_COMPLETE and valid_count == target) else STATUS_DEGRADED
    return CoverageReport(
        status=status,
        reason=None if status == STATUS_COMPLETE else selection.reason or f"{target - valid_count} contract(s) not valid",
        target_contracts=target,
        subscribed_contracts=len(selection.selected),
        valid_quote_contracts=valid_count,
        subscribed_coverage=f"{len(selection.selected)} of {target}",
        valid_quote_coverage=f"{valid_count} of {target}",
        verdicts=tuple(verdicts),
        rejections=tuple(rejections),
    )


def _rejection(contract: OptionContract, reason: str, exchange_ts: datetime | None,
               received_at: datetime | None) -> dict[str, Any]:
    return {
        "instrument_token": contract.instrument_token,
        "tradingsymbol": contract.tradingsymbol,
        "strike": str(contract.strike),
        "side": contract.option_type,
        "reason": reason,
        "exchange_timestamp": exchange_ts,
        "received_at": received_at,
    }


# ---- 6. evidence writer (restricted to one new run folder under the evidence root) --------------------------------


class EvidenceWriter:
    """Writes only inside a new run folder under the evidence root. Never overwrites an existing file or run."""

    def __init__(self, root: Path, phase: str, now: datetime) -> None:
        if phase not in ("offline", "market"):
            raise ValueError("phase must be offline or market")
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        stamp = now.astimezone(IST).strftime("%Y%m%dT%H%M%S%z")
        self.run_dir = self.root / f"run_{stamp}_{phase}"
        self._require_inside(self.run_dir)
        self.run_dir.mkdir(exist_ok=False)  # refuses to reuse an existing run folder
        self.files: list[str] = []

    def _require_inside(self, path: Path) -> Path:
        resolved = path.resolve()
        if self.root not in resolved.parents and resolved != self.root:
            raise PermissionError("path is outside the S0 evidence root")
        return resolved

    def contained(self) -> bool:
        """True when every file written so far resolves directly inside the run folder (S0-13 evidence)."""
        run = self.run_dir.resolve()
        return all((run / name).resolve().parent == run for name in self.files)

    def _target(self, filename: str) -> Path:
        if not filename or Path(filename).name != filename or filename in (".", ".."):
            raise ValueError("evidence file name must be a plain file name")
        return self._require_inside(self.run_dir / filename)

    def write_json(self, filename: str, payload: Any) -> None:
        path = self._target(filename)
        with path.open("x", encoding="utf-8") as handle:
            json.dump(_jsonable(payload), handle, indent=2, sort_keys=True)
        self.files.append(filename)

    def write_jsonl(self, filename: str, records: Sequence[Any]) -> None:
        path = self._target(filename)
        with path.open("x", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(_jsonable(record), sort_keys=True) + "\n")
        self.files.append(filename)

    def write_csv(self, filename: str, fieldnames: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> None:
        path = self._target(filename)
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: _jsonable(row.get(k)) for k in fieldnames})
        with path.open("x", encoding="utf-8", newline="") as handle:
            handle.write(buffer.getvalue())
        self.files.append(filename)


# ---- 7. network: master fetch and bounded quote capture (no orders, no database) --------------------------------


def fetch_nfo_master(config, *, token_store, kite_factory: Callable[[str], Any] | None = None) -> list[dict]:
    """Fetch the NFO instrument master with the stored session. Errors are redacted. No token is returned to callers."""
    session = token_store.load()
    if session is None:
        raise KiteSessionExpiredError("No stored Kite session. Run `python -m src.integrations.kite` first.")
    kite = (kite_factory or _default_kite_factory)(config.api_key)
    kite.set_access_token(session.access_token)
    secrets = (config.api_secret, session.access_token)
    try:
        rows = kite.instruments("NFO")
    except Exception as error:  # noqa: BLE001 - classified below; text is redacted
        if _is_token_error(error):
            raise KiteSessionExpiredError("Kite access token is invalid or expired.") from error
        if _is_network_error(error):
            raise KiteNetworkError(f"Network error fetching NFO master: {safe_error_text(error, secrets)}") from error
        raise KiteMappingError(f"Failed to fetch NFO master: {safe_error_text(error, secrets)}") from error
    if not isinstance(rows, (list, tuple)):
        raise KiteMappingError("NFO instruments response must be a sequence")
    return [dict(r) for r in rows]


@dataclass
class CaptureResult:
    connected: bool = False
    connect_error: str | None = None
    requested_mode: str | None = None
    request_errors: list[str] = field(default_factory=list)
    # Local SDK bookkeeping only: what this client asked for. The SDK receives no server acknowledgement.
    local_request_state_ok: bool = False
    # Every subscribe/set_mode request, in order: ("index" | "options", tokens). Proves index-first ordering.
    subscribe_calls: list[tuple[str, tuple[int, ...]]] = field(default_factory=list)
    # Authoritative anchor: the first index tick that passed validation, and the window resolved from it.
    index_observation: QuoteObservation | None = None
    index_ticks: list[dict[str, Any]] = field(default_factory=list)
    index_rejections: list[dict[str, Any]] = field(default_factory=list)
    index_failure: str | None = None
    selection: WindowSelection | None = None
    options_requested: tuple[int, ...] = ()
    packets: list[dict[str, Any]] = field(default_factory=list)
    observations: list[QuoteObservation] = field(default_factory=list)
    latest: dict[int, QuoteObservation] = field(default_factory=dict)
    close_events: list[dict[str, Any]] = field(default_factory=list)
    close_requested: bool = False
    close_error: str | None = None
    closed_event_seen: bool = False
    stopped_cleanly: bool = False


def index_tick_verdict(obs: QuoteObservation, now: datetime, index_token: int) -> str | None:
    """Validate one index tick as the authoritative anchor. None means valid; otherwise the rejection reason.

    Requires the expected token, full-mode packet (only full mode carries the exchange timestamp), a finite positive
    last price, and an exchange timestamp that is fresh by the existing 15-second rule. Naive SDK times are read as IST
    by ``_ist_timestamp``; the host must be IST (checked before connection).
    """
    if obs.instrument_token != index_token:
        return "WRONG_TOKEN"
    if obs.packet_mode != "full":
        return "PACKET_NOT_FULL_MODE"
    price = _as_decimal(obs.raw_last_price)
    if price is None or price <= 0:
        return "PRICE_INVALID"
    return freshness_verdict(obs.exchange_timestamp, obs.received_at, now)


def _live_anchor_record(capture: CaptureResult) -> dict[str, Any]:
    obs = capture.index_observation
    if obs is None:
        return {"source": ANCHOR_SOURCE_LIVE, "status": "NOT_OBTAINED", "index_failure": capture.index_failure}
    return {
        "source": ANCHOR_SOURCE_LIVE,
        "status": "VALIDATED",
        "price": _as_decimal(obs.raw_last_price),
        "exchange_timestamp": obs.exchange_timestamp,
        "received_at": obs.received_at,
        "packet_mode": obs.packet_mode,
        "age_seconds": round((obs.received_at - obs.exchange_timestamp).total_seconds(), 1),
    }


@dataclass
class CaptureResult:
    connected: bool = False
    connect_error: str | None = None
    requested_mode: str | None = None
    request_errors: list[str] = field(default_factory=list)
    # Local SDK bookkeeping only: what this client asked for. The SDK receives no server acknowledgement.
    local_request_state_ok: bool = False
    # Every subscribe/set_mode request, in order: ("index" | "options", tokens). Proves index-first ordering.
    subscribe_calls: list[tuple[str, tuple[int, ...]]] = field(default_factory=list)
    # Authoritative anchor: the first index tick that passed validation, and the window resolved from it.
    index_observation: QuoteObservation | None = None
    index_ticks: list[dict[str, Any]] = field(default_factory=list)
    index_rejections: list[dict[str, Any]] = field(default_factory=list)
    index_failure: str | None = None
    selection: WindowSelection | None = None
    options_requested: tuple[int, ...] = ()
    packets: list[dict[str, Any]] = field(default_factory=list)
    observations: list[QuoteObservation] = field(default_factory=list)
    latest: dict[int, QuoteObservation] = field(default_factory=dict)
    close_events: list[dict[str, Any]] = field(default_factory=list)
    close_requested: bool = False
    close_error: str | None = None
    closed_event_seen: bool = False
    stopped_cleanly: bool = False


def index_tick_verdict(obs: QuoteObservation, now: datetime, index_token: int) -> str | None:
    """Validate one index tick as the authoritative anchor. None means valid; otherwise the rejection reason.

    Requires the expected token, full-mode packet (only full mode carries the exchange timestamp), a finite positive
    last price, and an exchange timestamp that is fresh by the existing 15-second rule. Naive SDK times are read as IST
    by ``_ist_timestamp``; the host must be IST (checked before connection).
    """
    if obs.instrument_token != index_token:
        return "WRONG_TOKEN"
    if obs.packet_mode != "full":
        return "PACKET_NOT_FULL_MODE"
    price = _as_decimal(obs.raw_last_price)
    if price is None or price <= 0:
        return "PRICE_INVALID"
    return freshness_verdict(obs.exchange_timestamp, obs.received_at, now)


def _live_anchor_record(capture: CaptureResult) -> dict[str, Any]:
    obs = capture.index_observation
    if obs is None:
        return {"source": ANCHOR_SOURCE_LIVE, "status": "NOT_OBTAINED", "index_failure": capture.index_failure}
    return {
        "source": ANCHOR_SOURCE_LIVE,
        "status": "VALIDATED",
        "price": _as_decimal(obs.raw_last_price),
        "exchange_timestamp": obs.exchange_timestamp,
        "received_at": obs.received_at,
        "packet_mode": obs.packet_mode,
        "age_seconds": round((obs.received_at - obs.exchange_timestamp).total_seconds(), 1),
    }


def _invoke_on_reactor(ticker, action) -> None:
    """Run a close on the Twisted reactor thread when it is running, as the existing live feed does."""
    ws_thread = getattr(ticker, "websocket_thread", None)
    if ws_thread is not None and ws_thread.is_alive():
        try:
            from twisted.internet import reactor
        except ImportError:
            reactor = None
        if reactor is not None and reactor.running:
            reactor.callFromThread(action)
            return
    action()


def _close_ticker(ticker, closed: threading.Event, result: CaptureResult, timeout_seconds: float) -> bool:
    """Close the WebSocket (code 1000) and wait for the SDK's on_close. Not stop(): that only stops the reactor."""
    close_fn = getattr(ticker, "close", None)
    if not callable(close_fn):
        result.close_error = "NO_CLOSE_METHOD"
        return False
    closed.clear()
    result.close_requested = True
    try:
        _invoke_on_reactor(ticker, lambda: close_fn(1000, "S0 probe complete"))
    except Exception as error:  # noqa: BLE001 - recorded by type only
        result.close_error = type(error).__name__
        return False
    if not closed.wait(timeout_seconds):
        result.close_error = "CLOSE_TIMEOUT"
        return False
    return True


def capture_quotes(
    *,
    ticker_factory: Callable[[str, str], Any],
    api_key: str,
    access_token: str,
    index_token: int,
    resolve_window: Callable[[QuoteObservation], WindowSelection],
    duration_seconds: float,
    index_wait_seconds: float = INDEX_TICK_WAIT_SECONDS,
    clock: Callable[[], datetime] | None = None,
    stop_event: threading.Event | None = None,
    secrets: Sequence[str] = (),
    close_timeout_seconds: float = CLOSE_TIMEOUT_SECONDS,
) -> CaptureResult:
    """Index first, then options. Subscribe the index in full mode; on the first valid, fresh index tick resolve the
    ATM window from it and subscribe the options in full mode; then collect for the bounded duration and close.

    Subscription requests and tick handling all run on the SDK's callback thread, so the SDK is never called from two
    threads. If no valid index tick arrives within ``index_wait_seconds``, no option is subscribed and the run fails
    closed with ``INDEX_TICK_TIMEOUT``. Subscription acceptance is inferred from received full-mode packets, because the
    SDK provides no server acknowledgement.
    """
    now = clock or (lambda: datetime.now(IST))
    stop = stop_event or threading.Event()
    result = CaptureResult()
    accepting = threading.Event()
    accepting.set()
    closed = threading.Event()
    index_done = threading.Event()
    requested: set[int] = {index_token}
    redacted = tuple(secrets)
    ticker = ticker_factory(api_key, access_token)

    def subscribe_and_mode(ws, tokens: Sequence[int], label: str, mode: str) -> None:
        tokens = [int(t) for t in tokens]
        result.subscribe_calls.append((label, tuple(tokens)))
        try:
            ws.subscribe(tokens)
        except Exception as error:  # noqa: BLE001 - recorded by type only
            result.request_errors.append(f"{label}.subscribe:{type(error).__name__}")
            return
        try:
            ws.set_mode(mode, tokens)
        except Exception as error:  # noqa: BLE001 - recorded by type only
            result.request_errors.append(f"{label}.set_mode:{type(error).__name__}")
            return
        local = getattr(ws, "subscribed_tokens", None) or {}
        result.local_request_state_ok = all(local.get(t) == mode for t in tokens)

    def on_connect(ws, _response):
        result.connected = True
        mode = getattr(ws, "MODE_FULL", "full")
        result.requested_mode = mode
        subscribe_and_mode(ws, [index_token], "index", mode)

    def on_index(ws, obs: QuoteObservation, received: datetime) -> None:
        if result.index_observation is not None:
            result.index_ticks.append({"received_at": received, "exchange_timestamp": obs.exchange_timestamp,
                                       "last_price": obs.raw_last_price, "packet_mode": obs.packet_mode,
                                       "verdict": "ANCHORED_EARLIER"})
            return
        verdict = index_tick_verdict(obs, received, index_token)
        result.index_ticks.append({"received_at": received, "exchange_timestamp": obs.exchange_timestamp,
                                   "last_price": obs.raw_last_price, "packet_mode": obs.packet_mode,
                                   "verdict": verdict or "VALID"})
        if verdict is not None:
            result.index_rejections.append({"reason": verdict, "exchange_timestamp": obs.exchange_timestamp,
                                            "received_at": received})
            return
        result.index_observation = obs
        try:
            selection = resolve_window(obs)
        except Exception as error:  # noqa: BLE001 - recorded by type only; never leaves the callback hung
            result.index_failure = f"WINDOW_RESOLUTION:{getattr(error, 'code', type(error).__name__)}"
            index_done.set()
            return
        result.selection = selection
        if selection.status == STATUS_FAILED_CLOSED:
            result.index_failure = f"ATM_WINDOW_FAILED_CLOSED:{selection.reason}"
            index_done.set()
            return
        tokens = selection.option_tokens()
        requested.update(tokens)
        result.options_requested = tuple(tokens)
        subscribe_and_mode(ws, tokens, "options", getattr(ws, "MODE_FULL", "full"))
        index_done.set()

    def on_ticks(ws, ticks):
        if not accepting.is_set():
            return
        received = now()
        for raw in ticks or []:
            if not isinstance(raw, Mapping):
                continue
            try:
                token = int(raw.get("instrument_token"))
            except (TypeError, ValueError):
                continue
            if token not in requested:
                continue
            record = dict(raw)  # SDK fields kept as delivered; receipt and normalised exchange time added alongside
            record["received_at"] = _iso_or_none(received)
            record["exchange_timestamp_ist"] = _iso_or_none(_ist_timestamp(raw.get("exchange_timestamp")))
            result.packets.append(record)
            observation = extract_quote(raw, received_at=received)
            result.observations.append(observation)
            result.latest[token] = observation
            if token == index_token:
                on_index(ws, observation, received)

    def on_close(_ws, code, reason):
        result.closed_event_seen = True
        result.close_events.append({"event": "close", "code": code,
                                    "reason": redact_text(str(reason), secrets=redacted)[:200]})
        closed.set()

    def on_error(_ws, code, reason):
        result.close_events.append({"event": "error", "code": code,
                                    "reason": redact_text(str(reason), secrets=redacted)[:200]})

    ticker.on_connect = on_connect
    ticker.on_ticks = on_ticks
    ticker.on_close = on_close
    ticker.on_error = on_error
    connect_error: str | None = None
    try:
        ticker.connect(threaded=True)
    except Exception as error:  # noqa: BLE001 - recorded by type only
        connect_error = type(error).__name__
        result.connect_error = connect_error
    try:
        if connect_error is None:
            if index_done.wait(index_wait_seconds):
                if result.options_requested:
                    stop.wait(duration_seconds)
            else:
                result.index_failure = "INDEX_TICK_TIMEOUT"
    finally:
        accepting.clear()
        result.stopped_cleanly = _close_ticker(ticker, closed, result, close_timeout_seconds)
    return result


def live_ticker_factory(api_key: str, access_token: str):
    return KiteTicker(api_key=api_key, access_token=access_token)


# ---- 7b. master and index access (network reads only; nothing written outside the run folder) ----------------------


def fetch_nfo_master(config, *, token_store, kite_factory: Callable[[str], Any] | None = None) -> list[dict]:
    """Fetch the NFO instrument master with the stored session. Errors are redacted. No token is returned to callers."""
    session = token_store.load()
    if session is None:
        raise KiteSessionExpiredError("No stored Kite session. Run `python -m src.integrations.kite` first.")
    kite = (kite_factory or _default_kite_factory)(config.api_key)
    kite.set_access_token(session.access_token)
    secrets = (config.api_secret, session.access_token)
    try:
        rows = kite.instruments("NFO")
    except Exception as error:  # noqa: BLE001 - classified below; text is redacted
        if _is_token_error(error):
            raise KiteSessionExpiredError("Kite access token is invalid or expired.") from error
        if _is_network_error(error):
            raise KiteNetworkError(f"Network error fetching NFO master: {safe_error_text(error, secrets)}") from error
        raise KiteMappingError(f"Failed to fetch NFO master: {safe_error_text(error, secrets)}") from error
    if not isinstance(rows, (list, tuple)):
        raise KiteMappingError("NFO instruments response must be a sequence")
    return [dict(r) for r in rows]


INDEX_TRADINGSYMBOL = "NIFTY 50"
INDEX_SEGMENT = "INDICES"


def resolve_index_token(nse_rows: Sequence[Mapping[str, Any]]) -> int:
    """Find the NIFTY 50 index token in the in-memory NSE master. Exactly one match, else fail closed."""
    matches = [
        r for r in nse_rows
        if isinstance(r, Mapping)
        and str(r.get("tradingsymbol") or "").strip().upper() == INDEX_TRADINGSYMBOL
        and str(r.get("segment") or "").strip().upper() == INDEX_SEGMENT
        and str(r.get("exchange") or "").strip().upper() == "NSE"
    ]
    if len(matches) != 1:
        raise S0Failure("INDEX_TOKEN_AMBIGUOUS", f"{len(matches)} NIFTY 50 index rows in the NSE master")
    return _parse_positive_int(matches[0].get("instrument_token"), "instrument_token")


def fetch_nse_rows(config, *, token_store) -> list[dict]:
    """Fetch the NSE master in memory for the index token only. Reuses the existing service fetch; writes nothing."""
    from src.integrations.kite.instruments import KiteInstrumentService

    service = KiteInstrumentService(config, token_store=token_store)
    return [dict(r) for r in service.fetch_nse_master()]


# ---- 8. anchor, host and orchestration --------------------------------------------------------------------------------


def _check(status: str, detail: str) -> dict[str, str]:
    return {"status": status, "detail": detail}


def host_utc_offset_seconds() -> int:
    offset = datetime.now().astimezone().utcoffset()
    return int(offset.total_seconds()) if offset is not None else 0


def validate_anchor(anchor_price: Any, anchor_time: Any, now: datetime,
                    max_age_seconds: float = ANCHOR_MAX_AGE_SECONDS) -> dict[str, Any]:
    """Validate the manually supplied NIFTY anchor: finite positive price, timezone-aware time, recent, not future."""
    price = _as_decimal(anchor_price)
    if price is None or price <= 0:
        raise S0Failure("ANCHOR_INVALID", "anchor price must be a finite positive number")
    if not isinstance(anchor_time, datetime) or anchor_time.tzinfo is None:
        raise S0Failure("ANCHOR_TIME_INVALID", "anchor time must be timezone-aware")
    age = (now - anchor_time).total_seconds()
    if age < -ANCHOR_FUTURE_TOLERANCE_SECONDS:
        raise S0Failure("ANCHOR_TIME_IN_FUTURE", f"anchor time is {-age:.0f}s after the run clock")
    if age > max_age_seconds:
        raise S0Failure("ANCHOR_STALE", f"anchor is {age:.0f}s old; limit is {max_age_seconds:.0f}s")
    return {"price": price, "time": anchor_time.astimezone(IST), "source": ANCHOR_SOURCE,
            "age_seconds": round(age, 1)}


def _select(validation: MasterValidation, *, today: date, anchor: Decimal):
    expiry = resolve_expiry(validation.contracts, today)
    interval = derive_strike_interval(validation.contracts, expiry)
    selection = select_window(validation.contracts, expiry=expiry, anchor=anchor, interval=interval)
    return expiry, interval, selection


def _offline_checks(validation: MasterValidation, expiry: date, interval: Decimal,
                    selection: WindowSelection) -> dict[str, Any]:
    s0_1 = _check(CHECK_PASS if validation.contracts else CHECK_FAIL,
                  f"{len(validation.contracts)} valid NIFTY option contracts; "
                  f"{validation.nifty_option_rows} NIFTY option rows examined")
    listed = len({c.expiry for c in validation.contracts})
    s0_2 = _check(CHECK_PASS, f"one expiry selected: {expiry.isoformat()}; {listed} valid expiries listed")
    s0_3 = _check(CHECK_PASS, f"strike interval derived from master: {interval}")
    if selection.status == STATUS_FAILED_CLOSED:
        s0_4 = _check(CHECK_FAIL, f"ATM pairing failed closed: {selection.reason}")
    elif selection.status == STATUS_DEGRADED:
        s0_4 = _check(CHECK_DEGRADED, f"{len(selection.exclusions)} strike(s) excluded for missing counterparts")
    else:
        s0_4 = _check(CHECK_PASS, "every strike in the ATM +/- 10 window has CE and PE")
    planned = len(selection.option_tokens())
    s0_11 = _check(CHECK_PASS if planned <= KITE_TOKENS_PER_CONNECTION_LIMIT else CHECK_FAIL,
                   f"planned option tokens {planned} against documented limit "
                   f"{KITE_TOKENS_PER_CONNECTION_LIMIT} per connection")
    return {"S0-1": s0_1, "S0-2": s0_2, "S0-3": s0_3, "S0-4": s0_4, "S0-11_planned": s0_11}


def _base_checks(validation, expiry, interval, selection, failure) -> dict[str, Any]:
    if validation is None or selection is None:
        code = failure["code"] if failure else "NOT_EVALUATED"
        return {key: _check(CHECK_FAIL, code) for key in ("S0-1", "S0-2", "S0-3", "S0-4")}
    return _offline_checks(validation, expiry, interval, selection)


def _selection_payload(selection: WindowSelection | None) -> dict[str, Any] | None:
    if selection is None:
        return None
    return {
        "status": selection.status,
        "reason": selection.reason,
        "expiry": selection.expiry,
        "atm_strike": selection.atm_strike,
        "interval": selection.interval,
        "target_contracts": selection.target_contracts,
        "subscribed_contracts": len(selection.selected),
        "subscribed_coverage": f"{len(selection.selected)} of {selection.target_contracts}",
        "exclusions": list(selection.exclusions),
        "selected_tokens": list(selection.option_tokens()),
        "window_strikes": list(selection.window_strikes),
    }


def _parameters() -> dict[str, Any]:
    return {
        "strike_steps_each_side": STRIKE_STEPS_EACH_SIDE,
        "include_atm": INCLUDE_ATM,
        "expiry_count": EXPIRY_COUNT_FIXED,
        "max_quote_age_seconds": MAX_QUOTE_AGE_SECONDS,
        "anchor_max_age_seconds": ANCHOR_MAX_AGE_SECONDS,
        "required_depth_levels": REQUIRED_DEPTH_LEVELS,
        "target_contracts": TARGET_CONTRACTS,
    }


def run_offline(*, rows: Sequence[Mapping[str, Any]], anchor: Any, anchor_time: Any, now: datetime,
                root: Path = EVIDENCE_ROOT) -> dict[str, Any]:
    """Validate a master snapshot and select the window. Writes evidence only. No network, no database.

    The ATM is computed from the manual anchor, which cannot be checked against a live index offline. A selection
    that would otherwise be complete is therefore reported as DEGRADED and PROVISIONAL, never as full coverage.
    """
    writer = EvidenceWriter(root, "offline", now)
    today = now.astimezone(IST).date()
    failure: dict[str, Any] | None = None
    anchor_record: dict[str, Any] | None = None
    validation: MasterValidation | None = None
    expiry = interval = selection = None
    try:
        anchor_record = validate_anchor(anchor, anchor_time, now)
        validation = validate_master_rows(rows)
        expiry, interval, selection = _select(validation, today=today, anchor=anchor_record["price"])
    except S0Failure as error:
        failure = {"code": error.code, "detail": error.detail}
    writer.write_csv("nfo_master_rejections.csv", ["row", "tradingsymbol", "reason"],
                     list(validation.rejections) if validation else [])
    if validation is not None:
        writer.write_csv("nifty_option_contracts.csv",
                         ["instrument_token", "tradingsymbol", "option_type", "expiry", "strike", "lot_size",
                          "tick_size", "exchange", "segment"],
                         [c.__dict__ for c in validation.contracts])

    if failure is None and selection is not None and selection.status == STATUS_FAILED_CLOSED:
        failure = {"code": "SELECTION_FAILED_CLOSED", "detail": selection.reason}
    if failure is not None:
        outcome, reason = STATUS_FAILED_CLOSED, failure["detail"]
    elif selection.status == STATUS_COMPLETE:
        outcome = STATUS_DEGRADED
        reason = "PROVISIONAL: ATM is not verified against a live index offline; run the market phase to verify"
    else:
        outcome = STATUS_DEGRADED
        reason = "PROVISIONAL: " + (selection.reason or "partial window") + "; ATM not verified offline"

    checks = _base_checks(validation, expiry, interval, selection, failure)
    checks["S0-13"] = _check(CHECK_PASS if writer.contained() else CHECK_FAIL,
                             "all files written directly inside the run folder under the S0 root")
    summary = {
        "phase": "offline",
        "generated_at": now,
        "outcome": outcome,
        "outcome_reason": reason,
        "anchor": anchor_record or {"status": "REJECTED", "code": (failure or {}).get("code")},
        "parameters": _parameters(),
        "master": {"option_rows_examined": validation.nifty_option_rows if validation else 0,
                   "other_underlying_option_rows": validation.other_underlying_option_rows if validation else 0,
                   "rejected_rows": len(validation.rejections) if validation else 0},
        "selection": _selection_payload(selection),
        "checks": checks,
        "failure": failure,
        "storage": {"run_dir": str(writer.run_dir)},
    }
    writer.write_json("s0_summary.json", summary)
    return {"summary": summary, "run_dir": writer.run_dir, "outcome": outcome}


def _close_check(capture: CaptureResult) -> dict[str, str]:
    clean = (capture.connected and capture.connect_error is None and capture.close_requested
             and capture.closed_event_seen and capture.close_error is None and capture.stopped_cleanly)
    if clean:
        return _check(CHECK_PASS, "socket closed with code 1000 and on_close observed")
    return _check(CHECK_FAIL, f"clean close not confirmed (close_error={capture.close_error}, "
                              f"closed_event_seen={capture.closed_event_seen})")


def _market_base_checks(validation, expiry, interval, selection, index_reason: str | None) -> dict[str, Any]:
    """S0-1 to S0-4. With no live window, S0-4 cannot be evaluated and fails closed with the reason."""
    if selection is not None and validation is not None:
        return _offline_checks(validation, expiry, interval, selection)
    checks = {
        "S0-1": _check(CHECK_PASS if validation is not None and validation.contracts else CHECK_FAIL,
                       f"{len(validation.contracts) if validation else 0} valid NIFTY option contracts"),
        "S0-2": _check(CHECK_PASS if expiry is not None else CHECK_FAIL,
                       f"expiry {expiry.isoformat() if expiry else 'unresolved'}"),
        "S0-3": _check(CHECK_PASS if interval is not None else CHECK_FAIL,
                       f"interval {interval if interval is not None else 'unresolved'}"),
        "S0-4": _check(CHECK_FAIL, f"no live ATM window: {index_reason or 'not resolved'}"),
    }
    return checks


def _no_subscription_checks(capture: CaptureResult, reason: str) -> dict[str, Any]:
    """S0-5 to S0-10 when no option was subscribed. Each is reported as failed, never as a silent pass."""
    return {
        "S0-5": _check(CHECK_FAIL, f"options not subscribed: {reason}"),
        "S0-6": _check(CHECK_FAIL, f"no option packets: {reason}"),
        "S0-7": _check(CHECK_RECORDED, "0 option quotes examined"),
        "S0-8": _check(CHECK_FAIL, "no option packets"),
        "S0-9": _check(CHECK_RECORDED, "0 option quotes examined"),
        "S0-10": _check(CHECK_FAIL, f"subscribed 0 of {TARGET_CONTRACTS}; valid quote 0 of {TARGET_CONTRACTS}"),
        "S0-11": _check(CHECK_PASS if TARGET_CONTRACTS + 1 <= KITE_TOKENS_PER_CONNECTION_LIMIT else CHECK_FAIL,
                        f"index plus {TARGET_CONTRACTS} option tokens planned; documented limit "
                        f"{KITE_TOKENS_PER_CONNECTION_LIMIT} per connection"),
    }


def _market_checks(capture: CaptureResult, selection: WindowSelection, report: CoverageReport,
                   option_tokens: set[int], option_packets: list[QuoteObservation], index_token: int) -> dict[str, Any]:
    option_tokens = set(option_tokens)
    full_tokens = {p.instrument_token for p in option_packets if p.packet_mode == "full"}
    index_ok = capture.index_observation is not None and capture.index_observation.packet_mode == "full"

    # S0-5: acceptance is inferred from full-mode packets, because the SDK gives no server acknowledgement.
    if not capture.connected or capture.connect_error is not None:
        s5 = _check(CHECK_FAIL, f"connection not established ({capture.connect_error or 'no on_connect'})")
    elif capture.request_errors:
        s5 = _check(CHECK_FAIL, "subscription or mode request raised: " + ",".join(capture.request_errors))
    elif option_tokens <= full_tokens and index_ok:
        s5 = _check(CHECK_PASS,
                    f"index tick validated; {len(option_tokens)} option tokens observed in packets reporting mode "
                    f"'full'; requested mode {capture.requested_mode}; acceptance inferred from packets, the SDK "
                    f"gives no acknowledgement")
    else:
        s5 = _check(CHECK_FAIL,
                    f"{len(option_tokens - full_tokens)} option token(s) without full-mode packets; "
                    f"index validated={index_ok}")

    # S0-6: depth verified by levels, not top-of-book. Each property is counted separately.
    latest = [capture.latest.get(t) for t in sorted(option_tokens)]
    n = len(option_tokens)
    seen = [q for q in latest if q is not None]
    bid_levels = [q.bid_levels for q in seen]
    ask_levels = [q.ask_levels for q in seen]
    depth5_bid = sum(1 for q in seen if q.bid_levels >= REQUIRED_DEPTH_LEVELS)
    depth5_ask = sum(1 for q in seen if q.ask_levels >= REQUIRED_DEPTH_LEVELS)
    top_of_book = sum(1 for q in seen if q.bid is not None and q.ask is not None)
    oi_count = sum(1 for q in seen if q.oi_present)
    full_count = sum(1 for q in seen if q.packet_mode == "full")
    levels_note = (f"levels per side min {min(bid_levels + ask_levels)} max {max(bid_levels + ask_levels)}"
                   if seen else "no contracts observed")
    s6_pass = (n > 0 and depth5_bid == n and depth5_ask == n and top_of_book == n
               and oi_count == n and full_count == n)
    s6 = _check(CHECK_PASS if s6_pass else CHECK_FAIL,
                f"option contracts {n}: full-mode packets {full_count}; {REQUIRED_DEPTH_LEVELS}+ bid levels "
                f"{depth5_bid}; {REQUIRED_DEPTH_LEVELS}+ ask levels {depth5_ask}; top-of-book bid and ask "
                f"{top_of_book}; open interest {oi_count}; {levels_note}")

    book_reasons = Counter(r["reason"] for r in report.rejections)
    s7 = _check(CHECK_RECORDED, f"{len(report.rejections)} rejection(s) recorded; reasons {dict(book_reasons)}")
    missing_ts = sum(1 for p in option_packets if p.exchange_timestamp is None)
    s8 = (_check(CHECK_PASS, f"exchange timestamp present on all {len(option_packets)} option packets")
          if option_packets and missing_ts == 0
          else _check(CHECK_FAIL, f"{missing_ts} option packet(s) without exchange timestamp"))
    stale = [v for v in report.verdicts if v.reason in ("STALE_EXCHANGE_TIME", "STALE_RECEIPT_TIME")]
    s9 = _check(CHECK_RECORDED, f"{len(stale)} stale latest quote(s) at the {MAX_QUOTE_AGE_SECONDS}-second limit")
    s10_status = {STATUS_COMPLETE: CHECK_PASS, STATUS_FAILED_CLOSED: CHECK_FAIL}.get(report.status, CHECK_DEGRADED)
    s10 = _check(s10_status, f"subscribed coverage {report.subscribed_coverage}; "
                             f"valid quote coverage {report.valid_quote_coverage}")
    within = (n + 1) <= KITE_TOKENS_PER_CONNECTION_LIMIT
    s11 = _check(CHECK_PASS if within else CHECK_FAIL,
                 f"{n + 1} tokens on one connection (by construction); documented limit "
                 f"{KITE_TOKENS_PER_CONNECTION_LIMIT} tokens per connection")
    return {"S0-5": s5, "S0-6": s6, "S0-7": s7, "S0-8": s8, "S0-9": s9, "S0-10": s10, "S0-11": s11,
            "S0-12": _close_check(capture)}


def run_market(*, rows: Sequence[Mapping[str, Any]], now: datetime, index_token: int, access_token: str,
               api_key: str, minutes: float, ticker_factory: Callable[[str, str], Any],
               clock: Callable[[], datetime] | None = None, stop_event: threading.Event | None = None,
               root: Path = EVIDENCE_ROOT, secrets: Sequence[str] = (),
               host_offset_seconds: int | None = None,
               close_timeout_seconds: float = CLOSE_TIMEOUT_SECONDS,
               index_wait_seconds: float = INDEX_TICK_WAIT_SECONDS) -> dict[str, Any]:
    """Market phase, index first. The live NIFTY index tick is the only ATM anchor; no manual anchor is accepted.

    Order: host check, master validation, expiry and interval from the master, index subscription, validated index tick,
    ATM window from that tick, option subscription, bounded collection, acknowledged close, evidence.
    Outcome is FAILED_CLOSED when no valid index tick arrives in time, when the window fails closed, when options were
    not subscribed, when S0-5, S0-6 or S0-12 fails. Otherwise the coverage status applies.
    """
    if not PERSISTENT_KITE_STORAGE_ENABLED:
        raise KiteDataPolicyViolation(
            "persistent storage of Kite market data is prohibited (sink=s0_probe.market_evidence)"
        )
    if not (0 < minutes <= 60):
        raise ValueError("minutes must be between 0 and 60")
    writer = EvidenceWriter(root, "market", now)
    today = now.astimezone(IST).date()
    host_offset = host_utc_offset_seconds() if host_offset_seconds is None else host_offset_seconds
    failure: dict[str, Any] | None = None
    validation: MasterValidation | None = None
    expiry: date | None = None
    interval: Decimal | None = None
    try:
        if host_offset != IST_UTC_OFFSET_SECONDS:
            raise S0Failure("HOST_TIMEZONE_NOT_IST",
                            f"host UTC offset is {host_offset}s; packet times are read as IST")
        validation = validate_master_rows(rows)
        expiry = resolve_expiry(validation.contracts, today)
        interval = derive_strike_interval(validation.contracts, expiry)
    except S0Failure as error:
        failure = {"code": error.code, "detail": error.detail}
    writer.write_csv("nfo_master_rejections.csv", ["row", "tradingsymbol", "reason"],
                     list(validation.rejections) if validation else [])
    if validation is not None:
        writer.write_csv("nifty_option_contracts.csv",
                         ["instrument_token", "tradingsymbol", "option_type", "expiry", "strike", "lot_size",
                          "tick_size", "exchange", "segment"],
                         [c.__dict__ for c in validation.contracts])

    if failure is not None:
        checks = _market_base_checks(validation, expiry, interval, None, failure["code"])
        checks.update(_no_subscription_checks(CaptureResult(), failure["code"]))
        checks["S0-12"] = _check(CHECK_NOT_RUN, "no connection made")
        checks["S0-13"] = _check(CHECK_PASS if writer.contained() else CHECK_FAIL,
                                 "all files written directly inside the run folder under the S0 root")
        summary = {"phase": "market", "generated_at": now, "outcome": STATUS_FAILED_CLOSED,
                   "outcome_reason": failure["detail"], "failure": failure,
                   "anchor": {"source": ANCHOR_SOURCE_LIVE, "status": "NOT_OBTAINED"},
                   "index_token": index_token, "parameters": _parameters(),
                   "selection": None, "checks": checks, "storage": {"run_dir": str(writer.run_dir)}}
        writer.write_json("s0_summary.json", summary)
        return {"summary": summary, "run_dir": writer.run_dir, "outcome": STATUS_FAILED_CLOSED}

    contracts = validation.contracts

    def resolve_window(index_obs: QuoteObservation) -> WindowSelection:
        # The live index price is the authoritative anchor. ATM is the listed strike nearest to it.
        return select_window(contracts, expiry=expiry, anchor=_as_decimal(index_obs.raw_last_price),
                             interval=interval)

    capture = capture_quotes(
        ticker_factory=ticker_factory, api_key=api_key, access_token=access_token, index_token=index_token,
        resolve_window=resolve_window, duration_seconds=minutes * 60, index_wait_seconds=index_wait_seconds,
        clock=clock, stop_event=stop_event, secrets=secrets, close_timeout_seconds=close_timeout_seconds,
    )
    end = (clock or (lambda: datetime.now(IST)))()
    selection = capture.selection
    option_tokens = set(capture.options_requested)
    option_packets = [p for p in capture.observations if p.instrument_token in option_tokens]
    report: CoverageReport | None = None
    if selection is not None and option_tokens:
        report = assess_selection(selection, capture.latest, now=end)

    writer.write_json("s0_subscribe.json", {
        "index_token": index_token,
        "connections_used": 1,
        "connected": capture.connected,
        "connect_error": capture.connect_error,
        "requested_mode": capture.requested_mode,
        "subscribe_calls": [{"label": label, "tokens": len(tokens),  # count kept for older readers
                             "token_list": sorted(int(t) for t in tokens)}
                            for label, tokens in capture.subscribe_calls],
        "request_errors": capture.request_errors,
        "local_request_state_ok": capture.local_request_state_ok,
        "server_acknowledgement": "not provided by the SDK; acceptance inferred from packets",
        "index_failure": capture.index_failure,
        "index_rejections": capture.index_rejections,
        "close_requested": capture.close_requested,
        "close_error": capture.close_error,
        "closed_event_seen": capture.closed_event_seen,
        "stopped_cleanly": capture.stopped_cleanly,
        "close_events": capture.close_events,
    })
    writer.write_jsonl("s0_index_ticks.jsonl", capture.index_ticks)
    writer.write_jsonl("s0_packets.jsonl", capture.packets)
    if report is not None and selection is not None:
        decisions = reproduce_quote_decisions(capture.packets, sorted(option_tokens), end, MAX_QUOTE_AGE_SECONDS)
        probe_verdicts = {v.contract.instrument_token: v.reason for v in report.verdicts}
        mismatched = sorted(t for t, reason in probe_verdicts.items() if decisions.get(t, {}).get("verdict") != reason)
        writer.write_json("s0_quote_assessment.json", {
            "assessment_time": end.isoformat(),
            "max_quote_age_seconds": MAX_QUOTE_AGE_SECONDS,
            "method": ("latest record per option token in s0_packets.jsonl (file order is arrival order); "
                       "verdict = book rule, else freshness at assessment_time using exchange_timestamp_ist and "
                       "received_at; a record without receipt time is RECEIPT_TIME_MISSING"),
            "option_tokens": sorted(option_tokens),
            "probe_verdicts_reproduced": not mismatched,
            "mismatched_tokens": mismatched,
            "decisions": {str(t): decisions[t] for t in sorted(decisions)},
        })
    writer.write_jsonl("s0_book_rejections.jsonl", list(report.rejections) if report else [])

    if not option_tokens:
        reason = capture.index_failure or "no valid index tick"
        checks = _market_base_checks(validation, expiry, interval, selection, reason)
        checks.update(_no_subscription_checks(capture, reason))
        checks["S0-12"] = _close_check(capture)
        outcome = STATUS_FAILED_CLOSED
        outcome_reason = reason
        coverage = {"subscribed": f"0 of {TARGET_CONTRACTS}", "valid_quote": f"0 of {TARGET_CONTRACTS}",
                    "status": STATUS_FAILED_CLOSED, "reason": reason}
    else:
        checks = _offline_checks(validation, expiry, interval, selection)
        checks.update(_market_checks(capture, selection, report, option_tokens, option_packets, index_token))
        gated = [checks[k]["status"] for k in ("S0-5", "S0-6", "S0-12")]
        outcome = STATUS_FAILED_CLOSED if CHECK_FAIL in gated else report.status
        outcome_reason = None if outcome == STATUS_COMPLETE else (
            "a required market check failed; see checks" if CHECK_FAIL in gated
            else report.reason or "coverage not complete")
        coverage = {"subscribed": report.subscribed_coverage, "valid_quote": report.valid_quote_coverage,
                    "status": report.status, "reason": report.reason}

    checks["S0-13"] = _check(CHECK_PASS if writer.contained() else CHECK_FAIL,
                             "all files written directly inside the run folder under the S0 root")
    summary = {
        "phase": "market",
        "generated_at": now,
        "ended_at": end,
        "duration_minutes": minutes,
        "outcome": outcome,
        "outcome_reason": outcome_reason,
        "index_token": index_token,
        "anchor": _live_anchor_record(capture),
        "parameters": _parameters(),
        "failure": None,
        "selection": _selection_payload(selection),
        "coverage": coverage,
        "counts": {"index_ticks": len(capture.index_ticks),
                   "index_rejections": len(capture.index_rejections),
                   "packets_total": len(capture.packets), "option_packets": len(option_packets),
                   "book_rejections": len(report.rejections) if report else 0},
        "checks": checks,
        "storage": {"run_dir": str(writer.run_dir)},
    }
    writer.write_json("s0_summary.json", summary)
    return {"summary": summary, "run_dir": writer.run_dir, "outcome": outcome}


# ---- 9. command line ------------------------------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    """Run the S0 probe. Prints outcome and evidence folder only. Exit 0 = complete or degraded, 1 = failed, 2 = error.

    The offline phase is master-only and takes a manual, timestamped anchor, which makes its selection provisional.
    The market phase takes no anchor: the live NIFTY index tick is the authoritative anchor.
    """
    parser = argparse.ArgumentParser(prog="python -m src.integrations.kite.s0_probe",
                                     description="L12.2 S0 read-only NIFTY options probe (data only).")
    parser.add_argument("--phase", required=True, choices=("offline", "market"))
    parser.add_argument("--anchor-price", default=None,
                        help="Offline phase only: NIFTY index price (positive number).")
    parser.add_argument("--anchor-time", default=None,
                        help="Offline phase only: timezone-aware time the price was read, e.g. 2026-12-14T13:41:00+05:30.")
    parser.add_argument("--minutes", type=float, default=15.0, help="Market capture duration (0 < m <= 60).")
    args = parser.parse_args(argv)
    if args.phase == "offline":
        if args.anchor_price is None or args.anchor_time is None:
            parser.error("the offline phase requires --anchor-price and --anchor-time")
    elif args.anchor_price is not None or args.anchor_time is not None:
        parser.error("the market phase takes its anchor from the live NIFTY index tick; do not pass anchor options")
    try:
        config = load_kite_config()
        store = LocalTokenStore(config.token_store_path)
        rows = fetch_nfo_master(config, token_store=store)
        now = datetime.now(IST)
        if args.phase == "offline":
            anchor_time = datetime.fromisoformat(args.anchor_time)
            result = run_offline(rows=rows, anchor=args.anchor_price, anchor_time=anchor_time, now=now)
        else:
            index_token = resolve_index_token(fetch_nse_rows(config, token_store=store))
            session = store.load()
            if session is None:
                raise KiteSessionExpiredError("No stored Kite session.")
            result = run_market(rows=rows, now=now, index_token=index_token, access_token=session.access_token,
                                api_key=config.api_key, minutes=args.minutes,
                                ticker_factory=live_ticker_factory,
                                secrets=(config.api_secret, session.access_token))
    except S0Failure as error:
        print(f"S0 error: {error.code}")
        return 2
    except Exception as error:  # noqa: BLE001 - only the exception type is printed, never its message
        print(f"S0 error: {type(error).__name__}")
        return 2
    outcome = result["outcome"]
    print(f"S0 {args.phase} outcome: {outcome}")
    print(f"evidence folder: {result['run_dir']}")
    return 1 if outcome == STATUS_FAILED_CLOSED else 0


if __name__ == "__main__":
    raise SystemExit(main())
