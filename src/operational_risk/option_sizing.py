"""Underlying-led NIFTY option sizing with fail-closed validation.

Deterministic only. No AI input, no defaults for lot size, multiplier, costs,
or user risk bounds. Every value must be supplied by the caller from contract
metadata, approved configuration, or explicit cost inputs.

Synthetic and offline use only in this module; live contract metadata and live
quotes are verified separately.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_DOWN
from typing import Any

from src.risk.config import TradeCosts

OPTION_TYPES = frozenset({"CE", "PE"})

# Reason codes (fail-closed)
APPROVED = "APPROVED"
CONTRACT_METADATA_MISSING = "CONTRACT_METADATA_MISSING"
CONTRACT_METADATA_STALE = "CONTRACT_METADATA_STALE"
CONTRACT_METADATA_INCONSISTENT = "CONTRACT_METADATA_INCONSISTENT"
CONTRACT_EXPIRED = "CONTRACT_EXPIRED"
QUOTE_MISSING = "QUOTE_MISSING"
QUOTE_STALE = "QUOTE_STALE"
QUOTE_INVALID = "QUOTE_INVALID"
SPREAD_TOO_WIDE = "SPREAD_TOO_WIDE"
LIQUIDITY_INSUFFICIENT = "LIQUIDITY_INSUFFICIENT"
STOP_INVALID = "STOP_INVALID"
RISK_RANGE_NOT_APPROVED = "RISK_RANGE_NOT_APPROVED"
RISK_SETTING_OUT_OF_RANGE = "RISK_SETTING_OUT_OF_RANGE"
MIN_LOT_EXCEEDS_RISK = "MIN_LOT_EXCEEDS_RISK"
TRADE_RISK_LIMIT_EXCEEDED = "TRADE_RISK_LIMIT_EXCEEDED"
DAILY_LOSS_LIMIT_EXCEEDED = "DAILY_LOSS_LIMIT_EXCEEDED"
MAX_DAILY_TRADES_REACHED = "MAX_DAILY_TRADES_REACHED"
MAX_OPEN_POSITIONS_REACHED = "MAX_OPEN_POSITIONS_REACHED"
EXPOSURE_LIMIT_EXCEEDED = "EXPOSURE_LIMIT_EXCEEDED"
INVALID_INPUT = "INVALID_INPUT"


def _dec(value: Any, name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f"{name} must be Decimal, int, or str")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, (int, str)):
        result = Decimal(value)
    else:
        raise ValueError(f"{name} must be Decimal, int, or str")
    if not result.is_finite():
        raise ValueError(f"{name} must be finite")
    return result


@dataclass(frozen=True)
class ContractMetadata:
    """Option contract metadata from an explicitly supplied contract master.

    Nothing here is defaulted: lot_size, multiplier and as_of must come from the
    source of record.
    """

    symbol: str
    underlying: str
    option_type: str
    expiry: date
    strike: Decimal
    lot_size: int
    multiplier: Decimal
    tick_size: Decimal
    as_of: datetime


@dataclass(frozen=True)
class OptionQuote:
    """Single premium quote. Bid/ask/volume/OI come from the live feed when available."""

    symbol: str
    bid: Decimal
    ask: Decimal
    quote_time: datetime
    volume: int | None = None
    open_interest: int | None = None


@dataclass(frozen=True)
class RiskSettings:
    """User-selected risk settings. Each value must lie inside approved bounds."""

    per_trade_risk: Decimal
    daily_loss_ceiling: Decimal
    max_trades_per_day: int
    max_open_positions: int
    max_exposure: Decimal
    max_spread_pct: Decimal
    min_volume: int
    max_quote_age_seconds: int
    max_metadata_age_days: int


@dataclass(frozen=True)
class RiskSettingBounds:
    """Approved min/max for each setting. A value of None means NOT APPROVED.

    Deliberately has no defaults: an unapproved bound blocks all trading.
    """

    per_trade_risk: tuple[Decimal, Decimal] | None
    daily_loss_ceiling: tuple[Decimal, Decimal] | None
    max_trades_per_day: tuple[int, int] | None
    max_open_positions: tuple[int, int] | None
    max_exposure: tuple[Decimal, Decimal] | None
    max_spread_pct: tuple[Decimal, Decimal] | None
    min_volume: tuple[int, int] | None
    max_quote_age_seconds: tuple[int, int] | None
    max_metadata_age_days: tuple[int, int] | None


@dataclass(frozen=True)
class SettingChange:
    """Audit record for one accepted or rejected settings change."""

    field_name: str
    old_value: Any
    new_value: Any
    changed_at: datetime
    reason: str


@dataclass(frozen=True)
class SizingDecision:
    """Deterministic outcome; every rejection carries a reason code and detail."""

    approved: bool
    reason_code: str
    reason_detail: str
    candidate_id: str
    symbol: str | None = None
    lots: int = 0
    quantity: int = 0
    per_lot_worst_loss: Decimal | None = None
    worst_case_total_loss: Decimal | None = None
    exposure: Decimal | None = None
    trace: dict[str, Any] = field(default_factory=dict)


def _reject(candidate_id: str, code: str, detail: str, symbol: str | None = None) -> SizingDecision:
    return SizingDecision(False, code, detail, candidate_id, symbol=symbol)


def validate_settings(settings: RiskSettings, bounds: RiskSettingBounds) -> tuple[bool, str, str]:
    """Return (ok, reason_code, detail). Fail-closed on any missing or out-of-range bound."""
    for name in RiskSettings.__dataclass_fields__:
        bound = getattr(bounds, name)
        if bound is None:
            return False, RISK_RANGE_NOT_APPROVED, f"Approved range for {name} has not been set"
        low, high = bound
        value = getattr(settings, name)
        if value < low or value > high:
            return (
                False,
                RISK_SETTING_OUT_OF_RANGE,
                f"{name}={value} is outside approved range [{low}, {high}]",
            )
    return True, APPROVED, "Settings within approved bounds"


def apply_setting_change(
    current: RiskSettings,
    bounds: RiskSettingBounds,
    field_name: str,
    new_value: Any,
    *,
    changed_at: datetime,
    reason: str,
) -> tuple[RiskSettings | None, SettingChange | None, str]:
    """Return (new_settings, audit_record, detail). Rejected changes return (None, None, detail)."""
    if field_name not in RiskSettings.__dataclass_fields__:
        return None, None, f"Unknown setting {field_name!r}"
    if not reason or not reason.strip():
        return None, None, "A change reason is required for the audit trail"
    bound = getattr(bounds, field_name)
    if bound is None:
        return None, None, f"Approved range for {field_name} has not been set"
    low, high = bound
    if new_value < low or new_value > high:
        return None, None, f"{field_name}={new_value} is outside approved range [{low}, {high}]"
    candidate = replace(current, **{field_name: new_value})
    ok, code, detail = validate_settings(candidate, bounds)
    if not ok:
        return None, None, detail
    record = SettingChange(
        field_name=field_name,
        old_value=getattr(current, field_name),
        new_value=new_value,
        changed_at=changed_at,
        reason=reason.strip(),
    )
    return candidate, record, "Change accepted"


def validate_contract(
    contract: ContractMetadata | None,
    *,
    now: datetime,
    max_metadata_age_days: int,
) -> tuple[bool, str, str]:
    if contract is None:
        return False, CONTRACT_METADATA_MISSING, "No contract metadata supplied"
    if not isinstance(contract, ContractMetadata):
        return False, CONTRACT_METADATA_INCONSISTENT, "Contract metadata has wrong type"
    if contract.option_type not in OPTION_TYPES:
        return False, CONTRACT_METADATA_INCONSISTENT, f"option_type {contract.option_type!r} not CE/PE"
    if contract.underlying != "NIFTY":
        return False, CONTRACT_METADATA_INCONSISTENT, f"underlying {contract.underlying!r} is not NIFTY"
    if isinstance(contract.lot_size, bool) or not isinstance(contract.lot_size, int) or contract.lot_size <= 0:
        return False, CONTRACT_METADATA_INCONSISTENT, "lot_size must be a positive integer"
    try:
        strike = _dec(contract.strike, "strike")
        multiplier = _dec(contract.multiplier, "multiplier")
        tick = _dec(contract.tick_size, "tick_size")
    except ValueError as exc:
        return False, CONTRACT_METADATA_INCONSISTENT, str(exc)
    if strike <= 0 or multiplier <= 0 or tick <= 0:
        return False, CONTRACT_METADATA_INCONSISTENT, "strike, multiplier and tick_size must be positive"
    if contract.expiry < now.date():
        return False, CONTRACT_EXPIRED, f"Contract {contract.symbol} expired on {contract.expiry}"
    if now.tzinfo is None or contract.as_of.tzinfo is None:
        return False, CONTRACT_METADATA_INCONSISTENT, "Timestamps must be timezone-aware"
    if contract.as_of > now:
        return False, CONTRACT_METADATA_INCONSISTENT, "Metadata as_of is in the future"
    if now - contract.as_of > timedelta(days=max_metadata_age_days):
        return False, CONTRACT_METADATA_STALE, f"Metadata older than {max_metadata_age_days} days"
    return True, APPROVED, "Contract metadata valid"


def validate_quote(
    quote: OptionQuote | None,
    *,
    now: datetime,
    max_quote_age_seconds: int,
    max_spread_pct: Decimal,
    min_volume: int,
) -> tuple[bool, str, str]:
    if quote is None:
        return False, QUOTE_MISSING, "No quote supplied"
    try:
        bid = _dec(quote.bid, "bid")
        ask = _dec(quote.ask, "ask")
    except ValueError as exc:
        return False, QUOTE_INVALID, str(exc)
    if bid <= 0 or ask <= 0 or ask < bid:
        return False, QUOTE_INVALID, f"Invalid bid/ask {bid}/{ask}"
    if quote.quote_time.tzinfo is None:
        return False, QUOTE_INVALID, "quote_time must be timezone-aware"
    if now - quote.quote_time > timedelta(seconds=max_quote_age_seconds):
        return False, QUOTE_STALE, f"Quote older than {max_quote_age_seconds} seconds"
    mid = (bid + ask) / 2
    spread_pct = (ask - bid) / mid * 100
    if spread_pct > max_spread_pct:
        return False, SPREAD_TOO_WIDE, f"Spread {spread_pct.quantize(Decimal('0.01'))}% exceeds {max_spread_pct}%"
    if quote.volume is None or quote.volume < min_volume:
        return False, LIQUIDITY_INSUFFICIENT, f"Volume {quote.volume} below minimum {min_volume}"
    return True, APPROVED, "Quote valid"


def size_option_trade(
    *,
    candidate_id: str,
    contract: ContractMetadata | None,
    quote: OptionQuote | None,
    entry_premium: Any,
    stop_premium: Any,
    settings: RiskSettings,
    bounds: RiskSettingBounds,
    cost_per_lot: TradeCosts | None,
    now: datetime,
    trades_today: int,
    open_positions: int,
    daily_realized_loss: Decimal,
    open_exposure: Decimal,
) -> SizingDecision:
    """Long-premium option sizing (buy CE or PE).

    Costs are supplied per lot by the caller; they are scaled linearly by lot
    count. If the actual cost model is not linear, that must be approved first.
    """
    symbol = contract.symbol if isinstance(contract, ContractMetadata) else None

    ok, code, detail = validate_settings(settings, bounds)
    if not ok:
        return _reject(candidate_id, code, detail, symbol)

    ok, code, detail = validate_contract(
        contract, now=now, max_metadata_age_days=settings.max_metadata_age_days
    )
    if not ok:
        return _reject(candidate_id, code, detail, symbol)

    ok, code, detail = validate_quote(
        quote,
        now=now,
        max_quote_age_seconds=settings.max_quote_age_seconds,
        max_spread_pct=settings.max_spread_pct,
        min_volume=settings.min_volume,
    )
    if not ok:
        return _reject(candidate_id, code, detail, symbol)
    if quote.symbol != contract.symbol:
        return _reject(candidate_id, QUOTE_INVALID, "Quote symbol does not match contract", symbol)

    try:
        entry = _dec(entry_premium, "entry_premium")
        stop = _dec(stop_premium, "stop_premium")
    except ValueError as exc:
        return _reject(candidate_id, INVALID_INPUT, str(exc), symbol)
    if entry <= 0 or stop <= 0 or stop >= entry:
        return _reject(candidate_id, STOP_INVALID, "Long premium needs 0 < stop < entry", symbol)
    if entry < quote.bid or entry > quote.ask:
        return _reject(candidate_id, QUOTE_INVALID, "Entry premium is outside the bid/ask", symbol)

    if cost_per_lot is None:
        return _reject(candidate_id, INVALID_INPUT, "Explicit per-lot cost inputs are required", symbol)

    per_lot_gross = ((entry - stop) * Decimal(contract.lot_size) * contract.multiplier).quantize(
        Decimal("0.01")
    )
    per_lot_costs = (cost_per_lot.transaction_costs + cost_per_lot.slippage).quantize(Decimal("0.01"))
    per_lot_worst = (per_lot_gross + per_lot_costs).quantize(Decimal("0.01"))
    if per_lot_worst <= 0:
        return _reject(candidate_id, INVALID_INPUT, "Per-lot worst-case loss must be positive", symbol)

    lots = int((settings.per_trade_risk / per_lot_worst).to_integral_value(rounding=ROUND_DOWN))
    if lots < 1:
        return _reject(
            candidate_id,
            MIN_LOT_EXCEEDS_RISK,
            f"One lot risks {per_lot_worst} which exceeds per-trade risk {settings.per_trade_risk}",
            symbol,
        )

    quantity = lots * contract.lot_size
    worst_total = (per_lot_worst * lots).quantize(Decimal("0.01"))
    exposure = (entry * Decimal(quantity) * contract.multiplier).quantize(Decimal("0.01"))

    if trades_today >= settings.max_trades_per_day:
        return _reject(candidate_id, MAX_DAILY_TRADES_REACHED, "Daily trade limit reached", symbol)
    if open_positions >= settings.max_open_positions:
        return _reject(candidate_id, MAX_OPEN_POSITIONS_REACHED, "Open position limit reached", symbol)
    if daily_realized_loss + worst_total > settings.daily_loss_ceiling:
        return _reject(
            candidate_id,
            DAILY_LOSS_LIMIT_EXCEEDED,
            f"Daily loss {daily_realized_loss} plus trade risk {worst_total} exceeds ceiling {settings.daily_loss_ceiling}",
            symbol,
        )
    if open_exposure + exposure > settings.max_exposure:
        return _reject(
            candidate_id,
            EXPOSURE_LIMIT_EXCEEDED,
            f"Exposure {open_exposure + exposure} exceeds limit {settings.max_exposure}",
            symbol,
        )
    if worst_total > settings.per_trade_risk:
        return _reject(candidate_id, TRADE_RISK_LIMIT_EXCEEDED, "Trade risk exceeds per-trade limit", symbol)

    return SizingDecision(
        approved=True,
        reason_code=APPROVED,
        reason_detail="Deterministic sizing accepted",
        candidate_id=candidate_id,
        symbol=contract.symbol,
        lots=lots,
        quantity=quantity,
        per_lot_worst_loss=per_lot_worst,
        worst_case_total_loss=worst_total,
        exposure=exposure,
        trace={
            "entry_premium": str(entry),
            "stop_premium": str(stop),
            "lot_size": contract.lot_size,
            "multiplier": str(contract.multiplier),
            "quote_time": quote.quote_time.isoformat(),
            "metadata_as_of": contract.as_of.isoformat(),
        },
    )
