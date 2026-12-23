"""NIFTY options expiry and strike-window selection (pure).

Rules from docs/research/L12_2_OPTIONS_INGESTION_DESIGN.md:
- One nearest non-expired expiry
- ATM ±10 strike steps, ATM included, CE and PE
- Missing non-ATM counterpart excludes the strike
- Missing ATM CE or PE fails the whole window closed

No network, no secrets, no order APIs.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Sequence

from src.integrations.kite.nfo_instruments import (
    InstrumentSelectionError,
    OptionContract,
    _as_decimal,
)

STRIKE_STEPS_EACH_SIDE = 10
INCLUDE_ATM = True
EXPIRY_COUNT = 1  # fixed design decision
STATUS_COMPLETE = "COMPLETE"
STATUS_DEGRADED = "DEGRADED"
STATUS_FAILED_CLOSED = "FAILED_CLOSED"

# O4 (owner-approved, M12.2): NIFTY options contract multiplier.
# Quantity = lots * lot_size; multiplier scales premium→INR exactly once and equals 1.
# Lot size must never be applied again through this field. Kite does not supply it.
APPROVED_NIFTY_OPTIONS_MULTIPLIER = Decimal("1")


def require_approved_nifty_multiplier(value: Decimal) -> Decimal:
    """Fail closed unless value is the owner-approved O4 multiplier."""
    if not isinstance(value, Decimal):
        raise ValueError("paper_multiplier must be a Decimal")
    if value != APPROVED_NIFTY_OPTIONS_MULTIPLIER:
        raise ValueError(
            "paper_multiplier must equal approved O4 NIFTY options multiplier "
            f"{APPROVED_NIFTY_OPTIONS_MULTIPLIER} (got {value})"
        )
    return value


@dataclass(frozen=True)
class SelectionConfig:
    """Explicit selection configuration. Defaults match the L12.2 design."""

    strike_steps_each_side: int = STRIKE_STEPS_EACH_SIDE
    include_atm: bool = INCLUDE_ATM
    expiry_count: int = EXPIRY_COUNT
    # O4 approved: Decimal("1"). Quantity = lots * lot_size; do not set to lot_size.
    paper_multiplier: Decimal = APPROVED_NIFTY_OPTIONS_MULTIPLIER
    max_quote_age_seconds: float = 15.0

    def __post_init__(self) -> None:
        if self.strike_steps_each_side < 0:
            raise ValueError("strike_steps_each_side must be non-negative")
        if self.expiry_count != 1:
            raise ValueError("expiry_count is fixed at 1 for this stage")
        require_approved_nifty_multiplier(self.paper_multiplier)
        if self.max_quote_age_seconds <= 0:
            raise ValueError("max_quote_age_seconds must be positive")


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
        return tuple(contract.instrument_token for contract in self.selected)


def resolve_expiry(contracts: Sequence[OptionContract], today: date) -> date:
    """Nearest valid, non-expired NIFTY expiry. Expiry equal to today remains valid."""
    valid = sorted({contract.expiry for contract in contracts if contract.expiry >= today})
    if not valid:
        raise InstrumentSelectionError(
            "NO_VALID_EXPIRY",
            "no non-expired NIFTY expiry in the validated master",
        )
    return valid[0]


def derive_strike_interval(contracts: Sequence[OptionContract], expiry: date) -> Decimal:
    """Most common consecutive strike difference. Ties fail closed."""
    strikes = sorted({contract.strike for contract in contracts if contract.expiry == expiry})
    if len(strikes) < 2:
        raise InstrumentSelectionError(
            "INTERVAL_UNRESOLVABLE",
            "fewer than two listed strikes for the expiry",
        )
    counts = Counter(right - left for left, right in zip(strikes, strikes[1:]))
    ranked = counts.most_common()
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        raise InstrumentSelectionError(
            "INTERVAL_AMBIGUOUS",
            "two strike differences occur equally often",
        )
    interval = ranked[0][0]
    if interval <= 0:
        raise InstrumentSelectionError(
            "INTERVAL_UNRESOLVABLE",
            "derived interval is not positive",
        )
    return interval


def select_window(
    contracts: Sequence[OptionContract],
    *,
    expiry: date,
    anchor: Decimal | None,
    interval: Decimal,
    config: SelectionConfig | None = None,
) -> WindowSelection:
    """Select CE and PE for ATM ± steps using the configured rules."""
    settings = SelectionConfig() if config is None else config
    anchor_value = _as_decimal(anchor)
    if anchor_value is None or anchor_value <= 0:
        raise InstrumentSelectionError(
            "ANCHOR_INVALID",
            "index anchor price must be a positive number",
        )
    ladder = sorted({contract.strike for contract in contracts if contract.expiry == expiry})
    if not ladder:
        raise InstrumentSelectionError("NO_STRIKES", "no listed strikes for the selected expiry")
    interval_value = _as_decimal(interval)
    if interval_value is None or interval_value <= 0:
        raise InstrumentSelectionError("INTERVAL_UNRESOLVABLE", "interval must be positive")

    atm = min(ladder, key=lambda strike: (abs(strike - anchor_value), strike))
    offsets = [
        step
        for step in range(-settings.strike_steps_each_side, settings.strike_steps_each_side + 1)
        if settings.include_atm or step != 0
    ]
    window = tuple(atm + step * interval_value for step in offsets)
    target = 2 * len(offsets)
    by_key = {
        (contract.strike, contract.option_type): contract
        for contract in contracts
        if contract.expiry == expiry
    }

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
                exclusions=(
                    {
                        "strike": str(strike),
                        "missing_sides": missing,
                        "reason": "ATM_CONTRACT_MISSING",
                        "excluded_sides": ["CE", "PE"],
                    },
                ),
                window_strikes=window,
            )
        exclusions.append(
            {
                "strike": str(strike),
                "missing_sides": missing,
                "reason": "STRIKE_NOT_LISTED" if len(missing) == 2 else "MISSING_COUNTERPART",
                "excluded_sides": ["CE", "PE"],
            }
        )

    status = STATUS_DEGRADED if exclusions else STATUS_COMPLETE
    return WindowSelection(
        status=status,
        reason=None if not exclusions else f"{len(exclusions)} strike(s) excluded",
        expiry=expiry,
        atm_strike=atm,
        interval=interval_value,
        target_contracts=target,
        selected=tuple(sorted(selected, key=lambda item: (item.strike, item.option_type))),
        exclusions=tuple(exclusions),
        window_strikes=window,
    )
