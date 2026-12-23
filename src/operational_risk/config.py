"""Approved provisional risk configuration for NIFTY operational paper trading."""

from dataclasses import dataclass
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.operational_risk.errors import InvalidRiskConfigError


def _require_positive_decimal(value: Decimal, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise InvalidRiskConfigError(f"{name} must be a positive finite Decimal")
    return value


@dataclass(frozen=True)
class OperationalRiskConfig:
    """Provisional L10.2 operational risk limits using exact Decimal rupees."""

    starting_capital: Decimal = Decimal("10000.00")
    max_risk_per_trade: Decimal = Decimal("100.00")
    max_daily_net_loss: Decimal = Decimal("400.00")
    max_trades_per_day: int = 3
    max_open_positions: int = 1
    timezone_name: str = "Asia/Kolkata"
    max_data_age_seconds: int = 30
    max_signal_age_seconds: int = 60

    def __post_init__(self) -> None:
        _require_positive_decimal(self.starting_capital, "starting_capital")
        _require_positive_decimal(self.max_risk_per_trade, "max_risk_per_trade")
        _require_positive_decimal(self.max_daily_net_loss, "max_daily_net_loss")
        if self.max_risk_per_trade > self.max_daily_net_loss:
            raise InvalidRiskConfigError(
                "max_risk_per_trade cannot exceed max_daily_net_loss"
            )
        if isinstance(self.max_trades_per_day, bool) or not isinstance(
            self.max_trades_per_day, int
        ) or self.max_trades_per_day < 1:
            raise InvalidRiskConfigError("max_trades_per_day must be a positive int")
        if isinstance(self.max_open_positions, bool) or not isinstance(
            self.max_open_positions, int
        ) or self.max_open_positions < 1:
            raise InvalidRiskConfigError("max_open_positions must be a positive int")
        if self.max_data_age_seconds < 0 or self.max_signal_age_seconds < 0:
            raise InvalidRiskConfigError("Freshness thresholds must be non-negative")
        try:
            ZoneInfo(self.timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise InvalidRiskConfigError(
                f"Unknown timezone: {self.timezone_name}"
            ) from exc

    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)


DEFAULT_OPERATIONAL_RISK_CONFIG = OperationalRiskConfig()
