"""Models and rejection reason codes for the Persistent Operational Risk Guard."""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from src.operational_risk.sizing import SizedTradeRisk
from src.risk.config import TradeCosts

# Machine-readable authorization/rejection codes
APPROVED = "APPROVED"
IDEMPOTENT_REPLAY = "IDEMPOTENT_REPLAY"
INVALID_NSE_SESSION = "INVALID_NSE_SESSION"
STALE_MARKET_DATA = "STALE_MARKET_DATA"
STALE_SIGNAL = "STALE_SIGNAL"
UNSUPPORTED_INSTRUMENT = "UNSUPPORTED_INSTRUMENT"
UNVERIFIED_INSTRUMENT_SIZING = "UNVERIFIED_INSTRUMENT_SIZING"
INVALID_POSITION_SIZING = "INVALID_POSITION_SIZING"
TRADE_RISK_LIMIT_EXCEEDED = "TRADE_RISK_LIMIT_EXCEEDED"
DAILY_LOSS_LIMIT_EXCEEDED = "DAILY_LOSS_LIMIT_EXCEEDED"
MAX_DAILY_TRADES_REACHED = "MAX_DAILY_TRADES_REACHED"
OPEN_POSITION_EXISTS = "OPEN_POSITION_EXISTS"
DAILY_RISK_LOCKED = "DAILY_RISK_LOCKED"
DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE"
INCONSISTENT_RISK_STATE = "INCONSISTENT_RISK_STATE"


@dataclass(frozen=True)
class DailyRiskState:
    """Persisted per-session operational risk state."""

    session_date: date
    starting_capital: Decimal
    realized_gross_pnl: Decimal
    realized_charges: Decimal
    realized_net_pnl: Decimal
    open_risk_reserved: Decimal
    entries_count: int
    open_positions_count: int
    active_trade_id: int | None
    is_locked: bool
    lock_reason: str | None
    updated_at: datetime


@dataclass(frozen=True)
class EntryAuthorizationRequest:
    """Candidate paper-trade entry request evaluated by the risk guard."""

    request_id: str
    client_trade_id: str
    symbol: str
    direction: str
    quantity: int
    entry_price: Decimal
    stop_price: Decimal
    target_price: Decimal | None
    estimated_costs: TradeCosts
    timestamp: datetime
    data_age_seconds: int | None
    signal_age_seconds: int | None
    signal_id: int | None = None
    setup_name: str | None = None
    rationale: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EntryAuthorizationDecision:
    """Explicit authorization or rejection decision from the risk guard."""

    approved: bool
    reason_code: str
    reason_detail: str
    session_date: date
    sized_risk: SizedTradeRisk | None = None
    daily_state: DailyRiskState | None = None
    trade_id: int | None = None
    idempotent_replay: bool = False
