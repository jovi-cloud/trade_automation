"""Owner-controlled desk configuration.

Owner-approved values (risk ranges, trade limits, charges, slippage, stop freshness,
monitoring thresholds) are mandatory inputs with NO defaults. A missing value does not
stop the application from starting in monitor-only mode; it blocks trade admission and
is reported by name. Tests use only SYNTHETIC_TEST values.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from src.operational_risk import option_sizing as sz
from src.risk.config import TradeCosts

OWNER_PARAMETERS = (
    "stop_freshness_seconds",
    "risk_settings",
    "risk_bounds",
    "cost_per_lot",
    "max_underlying_age_seconds",
    "max_quote_age_seconds",
    "max_collector_evidence_age_seconds",
)


@dataclass(frozen=True)
class DeskConfig:
    stop_freshness_seconds: int | None = None
    risk_settings: sz.RiskSettings | None = None
    risk_bounds: sz.RiskSettingBounds | None = None
    cost_per_lot: TradeCosts | None = None
    max_underlying_age_seconds: int | None = None
    max_quote_age_seconds: int | None = None
    # Owner-controlled. Missing = UNKNOWN collector evidence = no new admission. No default.
    max_collector_evidence_age_seconds: int | None = None
    environment: str = "UNSPECIFIED"
    # Optional M16.6 profile identity (from desk_config.json). Not monetary defaults.
    risk_profile_id: str | None = None
    risk_profile_approved_at: str | None = None
    issues: list[str] = field(default_factory=list)
    # True only when loaded from an owner-approved desk_config.json; never defaulted on.
    owner_approved: bool = False

    def __post_init__(self) -> None:
        if self.stop_freshness_seconds is not None and (
            isinstance(self.stop_freshness_seconds, bool) or not isinstance(self.stop_freshness_seconds, int)
            or self.stop_freshness_seconds <= 0
        ):
            raise ValueError("stop_freshness_seconds must be a positive int when set")
        if self.cost_per_lot is not None and not isinstance(self.cost_per_lot, TradeCosts):
            raise ValueError("cost_per_lot must be a TradeCosts instance when set")
        if self.max_collector_evidence_age_seconds is not None and (
            isinstance(self.max_collector_evidence_age_seconds, bool)
            or not isinstance(self.max_collector_evidence_age_seconds, int)
            or self.max_collector_evidence_age_seconds <= 0
        ):
            raise ValueError("max_collector_evidence_age_seconds must be a positive int when set")

    def missing_owner_parameters(self) -> list[str]:
        """Names of owner-approved values that are not set. Empty means all are present."""
        missing = []
        for name in OWNER_PARAMETERS:
            if getattr(self, name) is None:
                missing.append(name)
        return missing

    def is_complete(self) -> bool:
        return not self.missing_owner_parameters()

    def admission_blockers(self) -> list[str]:
        return [f"missing owner parameter: {name}" for name in self.missing_owner_parameters()]


def synthetic_test_config() -> DeskConfig:
    """SYNTHETIC_TEST_CONFIG_NOT_OPERATIONAL. For offline tests only; never an approved limit."""
    return DeskConfig(
        stop_freshness_seconds=300,
        risk_settings=sz.RiskSettings(
            per_trade_risk=Decimal("1000"), daily_loss_ceiling=Decimal("3000"), max_trades_per_day=3,
            max_open_positions=1, max_exposure=Decimal("100000"), max_spread_pct=Decimal("2"),
            min_volume=100, max_quote_age_seconds=10, max_metadata_age_days=7,
        ),
        risk_bounds=sz.RiskSettingBounds(
            per_trade_risk=(Decimal("100"), Decimal("5000")),
            daily_loss_ceiling=(Decimal("500"), Decimal("10000")),
            max_trades_per_day=(1, 10), max_open_positions=(1, 3),
            max_exposure=(Decimal("10000"), Decimal("500000")), max_spread_pct=(Decimal("0.5"), Decimal("5")),
            min_volume=(1, 1000), max_quote_age_seconds=(1, 30), max_metadata_age_days=(1, 30),
        ),
        cost_per_lot=TradeCosts(Decimal("10"), Decimal("5")),
        max_underlying_age_seconds=120,
        max_quote_age_seconds=10,
        max_collector_evidence_age_seconds=120,
        environment="SYNTHETIC_TEST",
    )


def paper_live_data_config() -> DeskConfig:
    """Owner-shaped DeskConfig labelled PAPER_LIVE_DATA for live-market-data PAPER tests.

    Values mirror synthetic fixtures for offline verification only. They are not
    production-approved operational limits. Broker LIVE remains unavailable.
    """
    from dataclasses import replace

    return replace(synthetic_test_config(), environment="PAPER_LIVE_DATA")
