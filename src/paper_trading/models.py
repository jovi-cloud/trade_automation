"""Models for L10.4 NIFTY index-point shadow paper trading.

Every price and P&L value here is in NIFTY INDEX POINTS. Nothing in this
package converts points into rupees. The L10.2 monetary risk guard is not
used for sizing, because NIFTY index points have no verified tradable spec.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from src.paper_trading.errors import InvalidPaperSignalError
from src.paper_trading.instrument import CANONICAL_SYMBOL

IST = ZoneInfo("Asia/Kolkata")

UNIT_INDEX_POINTS = "INDEX_POINTS"
# Stored instrument key. The display form NSE:NIFTY 50 is never stored (see instrument.py).
SYMBOL_NIFTY_50 = CANONICAL_SYMBOL

DIRECTION_LONG = "LONG"
DIRECTION_SHORT = "SHORT"
VALID_DIRECTIONS = frozenset({DIRECTION_LONG, DIRECTION_SHORT})

EXIT_STOP = "STOP"
EXIT_TARGET = "TARGET"
EXIT_GAP_STOP = "GAP_STOP"
EXIT_GAP_TARGET = "GAP_TARGET"
EXIT_EOD = "EOD"
EXIT_DATA_END = "DATA_END"

# Same EOD cutoff used by the L9 backtest engine (avoids the 15:15-15:29 zero-range anomaly).
DEFAULT_EOD_CUTOFF = time(15, 10)

REJECT_NO_ENTRY_BAR = "NO_ENTRY_BAR"
REJECT_AFTER_EOD_CUTOFF = "AFTER_EOD_CUTOFF"
REJECT_ENTRY_OPEN_BEYOND_STOP = "ENTRY_OPEN_BEYOND_STOP"
REJECT_POSITION_OPEN = "POSITION_OPEN"
REJECT_MAX_TRADES_PER_DAY = "MAX_TRADES_PER_DAY"
REJECT_SESSION_MISMATCH = "SESSION_MISMATCH"


def _require_aware(value: datetime, name: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise InvalidPaperSignalError(f"{name} must be a timezone-aware datetime")


def _require_positive(value: Decimal, name: str) -> None:
    if not isinstance(value, Decimal) or value <= 0:
        raise InvalidPaperSignalError(f"{name} must be a positive Decimal in index points")


@dataclass(frozen=True)
class PaperSignal:
    """A directional signal in NIFTY index points.

    signal_time is when the signal becomes actionable (timezone-aware).
    stop_distance_points and target_distance_points are measured from the
    simulated entry fill price.
    """

    signal_id: str
    session_date: date
    direction: str
    signal_time: datetime
    stop_distance_points: Decimal
    target_distance_points: Decimal

    def __post_init__(self) -> None:
        if not self.signal_id or not isinstance(self.signal_id, str):
            raise InvalidPaperSignalError("signal_id must be a non-empty string")
        if self.direction not in VALID_DIRECTIONS:
            raise InvalidPaperSignalError(f"direction must be one of {sorted(VALID_DIRECTIONS)}")
        _require_aware(self.signal_time, "signal_time")
        _require_positive(self.stop_distance_points, "stop_distance_points")
        _require_positive(self.target_distance_points, "target_distance_points")


@dataclass(frozen=True)
class PaperTradeResult:
    """One closed shadow trade. All values are index points."""

    signal_id: str
    session_date: date
    direction: str
    signal_time: datetime
    entry_time: datetime
    entry_price: Decimal
    stop_price: Decimal
    target_price: Decimal
    exit_time: datetime
    exit_price: Decimal
    exit_reason: str
    gross_points: Decimal
    cost_points: Decimal
    net_points: Decimal
    same_bar_conflict: bool
    symbol: str = SYMBOL_NIFTY_50
    unit: str = UNIT_INDEX_POINTS


@dataclass(frozen=True)
class PaperRejection:
    signal_id: str
    session_date: date
    signal_time: datetime
    reason: str
