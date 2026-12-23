"""Immutable data models and configuration for L9 NIFTY index backtesting."""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
import hashlib
import json
from typing import Any

from src.backtest.exceptions import BacktestConfigError
from src.risk.config import TradeCosts
from src.risk.engine import LONG, SHORT

EXIT_STOP = "STOP_LOSS"
EXIT_TARGET = "TARGET"
EXIT_EOD = "EOD_LIQUIDATION"
EXIT_GAP_STOP = "GAP_STOP_LOSS"
EXIT_GAP_TARGET = "GAP_TARGET"

CONFLICT_STOP_FIRST = "stop_first"
VALID_CONFLICT_POLICIES = frozenset({CONFLICT_STOP_FIRST})


def _hash_payload(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class BacktestConfig:
    """Reproducible configuration for a NIFTY 50 index-level backtest."""

    experiment_id: str
    hypothesis_id: str
    strategy_name: str
    split_name: str
    start_date: date
    end_date: date
    max_trades_per_day: int = 3
    max_daily_loss_points: Decimal | None = None
    max_daily_loss_r: Decimal | None = Decimal("4")
    eod_cutoff: time = time(15, 10)
    point_cost_per_side: Decimal = Decimal("0")
    point_slippage_per_side: Decimal = Decimal("0")
    same_bar_conflict_policy: str = CONFLICT_STOP_FIRST
    allow_same_bar_exit_on_entry: bool = True
    require_complete_sessions: bool = True
    expected_5m_bars_per_session: int = 75
    strategy_params: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.experiment_id or not self.hypothesis_id or not self.strategy_name:
            raise BacktestConfigError("experiment_id, hypothesis_id, and strategy_name are required")
        if self.split_name not in ("exploratory", "confirmation", "synthetic"):
            raise BacktestConfigError(f"Unsupported split_name: {self.split_name!r}")
        if self.start_date > self.end_date:
            raise BacktestConfigError("start_date must be <= end_date")
        if isinstance(self.max_trades_per_day, bool) or self.max_trades_per_day < 1:
            raise BacktestConfigError("max_trades_per_day must be a positive int")
        if self.max_daily_loss_points is not None and self.max_daily_loss_points <= 0:
            raise BacktestConfigError("max_daily_loss_points must be > 0 when set")
        if self.max_daily_loss_r is not None and self.max_daily_loss_r <= 0:
            raise BacktestConfigError("max_daily_loss_r must be > 0 when set")
        if self.point_cost_per_side < 0 or self.point_slippage_per_side < 0:
            raise BacktestConfigError("point_cost_per_side and point_slippage_per_side must be >= 0")
        if self.same_bar_conflict_policy not in VALID_CONFLICT_POLICIES:
            raise BacktestConfigError(f"Unsupported same_bar_conflict_policy: {self.same_bar_conflict_policy!r}")

    def canonical_dict(self) -> dict[str, Any]:
        return {
            "experiment_id": self.experiment_id,
            "hypothesis_id": self.hypothesis_id,
            "strategy_name": self.strategy_name,
            "split_name": self.split_name,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "max_trades_per_day": self.max_trades_per_day,
            "max_daily_loss_points": str(self.max_daily_loss_points) if self.max_daily_loss_points is not None else None,
            "max_daily_loss_r": str(self.max_daily_loss_r) if self.max_daily_loss_r is not None else None,
            "eod_cutoff": self.eod_cutoff.isoformat(),
            "point_cost_per_side": str(self.point_cost_per_side),
            "point_slippage_per_side": str(self.point_slippage_per_side),
            "same_bar_conflict_policy": self.same_bar_conflict_policy,
            "allow_same_bar_exit_on_entry": self.allow_same_bar_exit_on_entry,
            "require_complete_sessions": self.require_complete_sessions,
            "expected_5m_bars_per_session": self.expected_5m_bars_per_session,
            "strategy_params": self.strategy_params,
        }

    @property
    def config_hash(self) -> str:
        return _hash_payload(self.canonical_dict())


@dataclass(frozen=True)
class SignalEvent:
    """Actionable signal emitted at the completion of a 5-minute bar."""

    signal_id: str
    hypothesis_id: str
    signal_time: datetime
    signal_complete_time: datetime
    direction: str
    stop_price: Decimal
    target_price: Decimal
    initial_risk_points: Decimal
    reason: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.direction not in (LONG, SHORT):
            raise BacktestConfigError(f"Invalid direction: {self.direction!r}")
        if self.signal_complete_time <= self.signal_time:
            raise BacktestConfigError("signal_complete_time must be strictly after signal_time")
        if self.initial_risk_points <= 0:
            raise BacktestConfigError("initial_risk_points must be > 0")


@dataclass(frozen=True)
class TradeRecord:
    """Immutable executed trade record in index points and R-multiples."""

    trade_id: str
    hypothesis_id: str
    session_date: date
    direction: str
    signal_time: datetime
    signal_complete_time: datetime
    entry_time: datetime
    entry_price: Decimal
    exit_time: datetime
    exit_price: Decimal
    stop_price: Decimal
    target_price: Decimal
    initial_risk_points: Decimal
    exit_reason: str
    gross_points: Decimal
    entry_cost_points: Decimal
    exit_cost_points: Decimal
    slippage_points: Decimal
    net_points: Decimal
    r_multiple: Decimal
    same_bar_conflict: bool = False
    rupee_costs: TradeCosts | None = None

    def canonical_dict(self) -> dict[str, Any]:
        return {
            "trade_id": self.trade_id,
            "hypothesis_id": self.hypothesis_id,
            "session_date": self.session_date.isoformat(),
            "direction": self.direction,
            "signal_time": self.signal_time.isoformat(),
            "signal_complete_time": self.signal_complete_time.isoformat(),
            "entry_time": self.entry_time.isoformat(),
            "entry_price": str(self.entry_price),
            "exit_time": self.exit_time.isoformat(),
            "exit_price": str(self.exit_price),
            "stop_price": str(self.stop_price),
            "target_price": str(self.target_price),
            "initial_risk_points": str(self.initial_risk_points),
            "exit_reason": self.exit_reason,
            "gross_points": str(self.gross_points),
            "entry_cost_points": str(self.entry_cost_points),
            "exit_cost_points": str(self.exit_cost_points),
            "slippage_points": str(self.slippage_points),
            "net_points": str(self.net_points),
            "r_multiple": str(self.r_multiple),
            "same_bar_conflict": self.same_bar_conflict,
        }


@dataclass(frozen=True)
class SignalRejection:
    """Audit record for a rejected or unfillable signal."""

    signal_id: str
    session_date: date
    signal_time: datetime
    reason: str


@dataclass(frozen=True)
class SessionResult:
    """Per-session backtest summary."""

    session_date: date
    calendar_classification: str
    trades_taken: int
    signals_rejected: int
    gross_points: Decimal
    net_points: Decimal
    net_r: Decimal
    daily_limit_hit: bool
    excluded_reason: str | None = None


@dataclass(frozen=True)
class PerformanceMetrics:
    """Aggregate trade-level and session-level performance metrics."""

    trade_count: int
    session_count: int
    eligible_session_count: int
    win_count: int
    loss_count: int
    breakeven_count: int
    win_rate: Decimal
    gross_points: Decimal
    net_points: Decimal
    total_costs_points: Decimal
    avg_win_points: Decimal
    avg_loss_points: Decimal
    expectancy_points: Decimal
    expectancy_r: Decimal
    max_drawdown_points: Decimal
    max_drawdown_r: Decimal
    profit_factor: Decimal | None
    max_consecutive_losses: int
    same_bar_conflict_count: int


@dataclass(frozen=True)
class BacktestResult:
    """Complete deterministic backtest result with provenance."""

    experiment_id: str
    hypothesis_id: str
    config_hash: str
    dataset_5m_id: str
    dataset_5m_sha256: str
    dataset_1m_id: str
    dataset_1m_sha256: str
    split_name: str
    start_date: date
    end_date: date
    trades: tuple[TradeRecord, ...]
    sessions: tuple[SessionResult, ...]
    rejections: tuple[SignalRejection, ...]
    metrics: PerformanceMetrics
    result_fingerprint: str
