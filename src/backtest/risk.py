"""Session-level daily risk controls for L9 NIFTY index backtesting."""

from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal

from src.backtest.models import TradeRecord


@dataclass
class DailyRiskState:
    """Mutable per-session risk state tracked deterministically during simulation."""

    session_date: date
    max_trades_per_day: int
    max_daily_loss_points: Decimal | None
    max_daily_loss_r: Decimal | None
    eod_cutoff: time
    trades_taken: int = 0
    realized_net_points: Decimal = Decimal("0")
    realized_net_r: Decimal = Decimal("0")
    daily_limit_hit: bool = False
    _closed_trades: list[TradeRecord] = field(default_factory=list)

    def can_enter(self, bar_time_ist: time) -> tuple[bool, str | None]:
        """Check whether a new entry is permitted at bar_time_ist."""
        if bar_time_ist >= self.eod_cutoff:
            return False, "after_eod_cutoff"
        if self.daily_limit_hit:
            return False, "daily_loss_limit_reached"
        if self.trades_taken >= self.max_trades_per_day:
            return False, "max_trades_per_day_reached"
        return True, None

    def record_trade(self, trade: TradeRecord) -> None:
        """Update daily counters and check whether loss limits have been breached."""
        self.trades_taken += 1
        self.realized_net_points += trade.net_points
        self.realized_net_r += trade.r_multiple
        self._closed_trades.append(trade)

        if self.max_daily_loss_points is not None and self.realized_net_points <= -self.max_daily_loss_points:
            self.daily_limit_hit = True
        if self.max_daily_loss_r is not None and self.realized_net_r <= -self.max_daily_loss_r:
            self.daily_limit_hit = True
