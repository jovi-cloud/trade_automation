"""Transaction cost and slippage helpers integrating src.risk.TradeCosts."""

from dataclasses import dataclass
from decimal import Decimal

from src.backtest.exceptions import BacktestConfigError
from src.risk.config import TradeCosts


@dataclass(frozen=True)
class PointCostModel:
    """Index-point cost and slippage model for L9 index-level backtesting.

    Note: These figures are denominated in NIFTY index points, NOT INR,
    because index OHLC backtests have no lot size or rupee contract multiplier.
    They integrate with src.risk.TradeCosts when an explicit rupee conversion
    or options contract multiplier is supplied in later stages.
    """

    cost_per_side: Decimal = Decimal("0")
    slippage_per_side: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        if self.cost_per_side < 0 or self.slippage_per_side < 0:
            raise BacktestConfigError("cost_per_side and slippage_per_side must be >= 0")

    @property
    def round_trip_cost_points(self) -> Decimal:
        return self.cost_per_side * Decimal("2")

    @property
    def round_trip_slippage_points(self) -> Decimal:
        return self.slippage_per_side * Decimal("2")

    def to_trade_costs(self, point_multiplier: Decimal = Decimal("1")) -> TradeCosts:
        """Convert point-denominated costs into src.risk.TradeCosts."""
        if point_multiplier < 0:
            raise BacktestConfigError("point_multiplier must be >= 0")
        return TradeCosts(
            transaction_costs=self.round_trip_cost_points * point_multiplier,
            slippage=self.round_trip_slippage_points * point_multiplier,
        )

    def scaled(self, factor: Decimal) -> "PointCostModel":
        """Return a scaled cost model for 1x / 2x / 3x cost sensitivity stress tests."""
        if factor < 0:
            raise BacktestConfigError("Sensitivity scale factor must be >= 0")
        return PointCostModel(
            cost_per_side=self.cost_per_side * factor,
            slippage_per_side=self.slippage_per_side * factor,
        )
