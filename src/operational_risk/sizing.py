"""Instrument sizing interface and fail-closed verification for operational risk.

NIFTY 50 index points cannot be converted directly into rupee risk without a
verified tradable instrument and sizing model. Unregistered or unverified
instruments (including raw index symbols) are rejected fail-closed.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from src.risk.config import TradeCosts


INDEX_ONLY_SYMBOLS = frozenset({"NSE:NIFTY 50", "NIFTY 50", "NIFTY50"})


def _to_decimal(value: Any, name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f"{name} must be Decimal, int, or str, not {type(value).__name__}")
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
class TradableInstrumentSpec:
    """Verified sizing specification for a tradable instrument."""

    symbol: str
    lot_size: int
    contract_multiplier: Decimal = Decimal("1")
    is_verified: bool = True
    instrument_kind: str = "VERIFIED_CONTRACT"

    def __post_init__(self) -> None:
        if not self.symbol or not isinstance(self.symbol, str):
            raise ValueError("symbol must be a non-empty string")
        if isinstance(self.lot_size, bool) or not isinstance(self.lot_size, int) or self.lot_size <= 0:
            raise ValueError("lot_size must be a positive integer")
        if (
            not isinstance(self.contract_multiplier, Decimal)
            or not self.contract_multiplier.is_finite()
            or self.contract_multiplier <= 0
        ):
            raise ValueError("contract_multiplier must be a positive finite Decimal")


@dataclass(frozen=True)
class SizedTradeRisk:
    """Verified rupee risk breakdown for a candidate paper trade."""

    symbol: str
    direction: str
    quantity: int
    entry_price: Decimal
    stop_price: Decimal
    stop_distance: Decimal
    gross_worst_case_loss: Decimal
    estimated_costs: Decimal
    worst_case_total_loss: Decimal


@dataclass(frozen=True)
class SizingEvaluation:
    """Result of instrument and position-sizing validation."""

    is_valid: bool
    reason_code: str
    reason_detail: str
    sized_risk: SizedTradeRisk | None = None


class InstrumentSizingRegistry:
    """Registry of explicitly verified tradable instruments.

    By default contains no invented lot sizes, multipliers, or spreads.
    Index symbols such as NSE:NIFTY 50 are always rejected as non-tradable
    index series.
    """

    def __init__(self, specs: dict[str, TradableInstrumentSpec] | None = None) -> None:
        self._specs: dict[str, TradableInstrumentSpec] = {}
        if specs:
            for symbol, spec in specs.items():
                self.register(spec if spec.symbol == symbol else TradableInstrumentSpec(
                    symbol=symbol,
                    lot_size=spec.lot_size,
                    contract_multiplier=spec.contract_multiplier,
                    is_verified=spec.is_verified,
                    instrument_kind=spec.instrument_kind,
                ))

    def register(self, spec: TradableInstrumentSpec) -> None:
        if spec.symbol.upper() in INDEX_ONLY_SYMBOLS:
            raise ValueError(
                f"Cannot register index-only symbol {spec.symbol!r} as directly tradable"
            )
        self._specs[spec.symbol] = spec

    def evaluate(
        self,
        *,
        symbol: str,
        direction: str,
        quantity: int,
        entry_price: Any,
        stop_price: Any,
        estimated_costs: TradeCosts | None,
    ) -> SizingEvaluation:
        if not symbol or symbol.upper() in INDEX_ONLY_SYMBOLS:
            return SizingEvaluation(
                is_valid=False,
                reason_code="UNSUPPORTED_INSTRUMENT",
                reason_detail=(
                    f"Instrument {symbol!r} is an index series without a verified "
                    "tradable contract and rupee sizing model"
                ),
            )

        spec = self._specs.get(symbol)
        if spec is None or not spec.is_verified:
            return SizingEvaluation(
                is_valid=False,
                reason_code="UNVERIFIED_INSTRUMENT_SIZING",
                reason_detail=f"No verified sizing model registered for {symbol!r}",
            )

        if direction not in ("LONG", "SHORT"):
            return SizingEvaluation(
                is_valid=False,
                reason_code="INVALID_POSITION_SIZING",
                reason_detail=f"Invalid direction {direction!r}; expected LONG or SHORT",
            )

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            return SizingEvaluation(
                is_valid=False,
                reason_code="INVALID_POSITION_SIZING",
                reason_detail="Quantity must be a positive integer",
            )

        if quantity % spec.lot_size != 0:
            return SizingEvaluation(
                is_valid=False,
                reason_code="INVALID_POSITION_SIZING",
                reason_detail=(
                    f"Quantity {quantity} is not a multiple of verified lot size {spec.lot_size}"
                ),
            )

        if not isinstance(estimated_costs, TradeCosts):
            return SizingEvaluation(
                is_valid=False,
                reason_code="INVALID_POSITION_SIZING",
                reason_detail="Explicit TradeCosts instance is required",
            )

        try:
            entry_dec = _to_decimal(entry_price, "entry_price")
            stop_dec = _to_decimal(stop_price, "stop_price")
        except ValueError as exc:
            return SizingEvaluation(
                is_valid=False,
                reason_code="INVALID_POSITION_SIZING",
                reason_detail=str(exc),
            )

        if entry_dec <= 0 or stop_dec <= 0:
            return SizingEvaluation(
                is_valid=False,
                reason_code="INVALID_POSITION_SIZING",
                reason_detail="Entry and stop prices must be positive",
            )

        if direction == "LONG" and stop_dec >= entry_dec:
            return SizingEvaluation(
                is_valid=False,
                reason_code="INVALID_POSITION_SIZING",
                reason_detail="LONG stop_price must be strictly below entry_price",
            )
        if direction == "SHORT" and stop_dec <= entry_dec:
            return SizingEvaluation(
                is_valid=False,
                reason_code="INVALID_POSITION_SIZING",
                reason_detail="SHORT stop_price must be strictly above entry_price",
            )

        stop_distance = abs(entry_dec - stop_dec)
        gross_loss = (stop_distance * Decimal(quantity) * spec.contract_multiplier).quantize(
            Decimal("0.01")
        )
        costs_total = (
            estimated_costs.transaction_costs + estimated_costs.slippage
        ).quantize(Decimal("0.01"))
        worst_case_total = (gross_loss + costs_total).quantize(Decimal("0.01"))

        return SizingEvaluation(
            is_valid=True,
            reason_code="SIZING_VERIFIED",
            reason_detail="Verified instrument sizing and rupee risk computed",
            sized_risk=SizedTradeRisk(
                symbol=symbol,
                direction=direction,
                quantity=quantity,
                entry_price=entry_dec,
                stop_price=stop_dec,
                stop_distance=stop_distance,
                gross_worst_case_loss=gross_loss,
                estimated_costs=costs_total,
                worst_case_total_loss=worst_case_total,
            ),
        )
