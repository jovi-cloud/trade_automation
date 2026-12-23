"""Domain models and lifecycle constants for the PostgreSQL trade journal."""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from src.trade_journal.errors import (
    InvalidJournalInputError,
    InvalidLifecycleTransitionError,
)

IST = ZoneInfo("Asia/Kolkata")

# Paper-trade lifecycle states
SIGNAL_CREATED = "SIGNAL_CREATED"
RISK_APPROVED = "RISK_APPROVED"
PAPER_ENTRY = "PAPER_ENTRY"
PAPER_EXIT = "PAPER_EXIT"
JOURNALED = "JOURNALED"
REJECTED = "REJECTED"
CANCELLED = "CANCELLED"
FAILED = "FAILED"

VALID_LIFECYCLE_STATES = frozenset(
    {
        SIGNAL_CREATED,
        RISK_APPROVED,
        PAPER_ENTRY,
        PAPER_EXIT,
        JOURNALED,
        REJECTED,
        CANCELLED,
        FAILED,
    }
)

VALID_LIFECYCLE_TRANSITIONS = {
    SIGNAL_CREATED: frozenset({RISK_APPROVED, REJECTED, CANCELLED, FAILED}),
    RISK_APPROVED: frozenset({PAPER_ENTRY, REJECTED, CANCELLED, FAILED}),
    PAPER_ENTRY: frozenset({PAPER_EXIT, CANCELLED, FAILED}),
    PAPER_EXIT: frozenset({JOURNALED, FAILED}),
    JOURNALED: frozenset(),
    REJECTED: frozenset(),
    CANCELLED: frozenset(),
    FAILED: frozenset(),
}

VALID_DIRECTIONS = frozenset({"LONG", "SHORT"})
VALID_SIGNAL_STATUSES = frozenset({"WAIT", "READY", "APPROVED", "REJECTED", "EXPIRED"})
VALID_TRADE_STATUSES = frozenset({"OPEN", "CLOSED", "CANCELLED"})


def require_decimal(value: Any, name: str, *, allow_none: bool = False) -> Decimal | None:
    """Validate and coerce an exact numeric value to a finite Decimal (no floats)."""
    if value is None:
        if allow_none:
            return None
        raise InvalidJournalInputError(f"{name} must not be None")
    if isinstance(value, bool) or isinstance(value, float):
        raise InvalidJournalInputError(f"{name} must be a Decimal, int, or str, not {type(value).__name__}")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, (int, str)):
        try:
            result = Decimal(value)
        except Exception as exc:
            raise InvalidJournalInputError(f"{name} is not a valid Decimal: {value!r}") from exc
    else:
        raise InvalidJournalInputError(f"{name} must be a Decimal, int, or str")
    if not result.is_finite():
        raise InvalidJournalInputError(f"{name} must be finite")
    return result


def require_aware_datetime(value: datetime, name: str) -> datetime:
    """Ensure a datetime is timezone-aware."""
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise InvalidJournalInputError(f"{name} must be a timezone-aware datetime")
    return value


def validate_lifecycle_transition(current_state: str, next_state: str) -> None:
    """Validate that a paper-trade lifecycle state transition is allowed."""
    if current_state not in VALID_LIFECYCLE_STATES:
        raise InvalidLifecycleTransitionError(f"Unknown current lifecycle state: {current_state!r}")
    if next_state not in VALID_LIFECYCLE_STATES:
        raise InvalidLifecycleTransitionError(f"Unknown next lifecycle state: {next_state!r}")
    allowed = VALID_LIFECYCLE_TRANSITIONS[current_state]
    if next_state not in allowed:
        raise InvalidLifecycleTransitionError(
            f"Invalid lifecycle transition {current_state} -> {next_state}"
        )


@dataclass(frozen=True)
class TradeSignalRecord:
    """Persisted record from trade_signals."""

    signal_id: int
    created_at: datetime
    symbol: str
    timeframe: str
    direction: str
    setup_name: str | None
    entry_price: Decimal | None
    stop_price: Decimal | None
    target_price: Decimal | None
    status: str
    human_approved: bool
    rationale: str | None
    agent_run_id: int | None
    idempotency_key: str | None = None
    session_date: date | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TradeRecord:
    """Persisted paper or live trade record from trades."""

    trade_id: int
    signal_id: int | None
    client_trade_id: str | None
    symbol: str
    direction: str
    quantity: int
    entry_time: datetime
    entry_price: Decimal
    stop_price: Decimal | None
    target_price: Decimal | None
    exit_time: datetime | None
    exit_price: Decimal | None
    gross_pnl: Decimal | None
    total_costs: Decimal | None
    net_pnl: Decimal | None
    status: str
    lifecycle_state: str
    session_date: date | None
    risk_at_entry: Decimal | None
    setup_name: str | None
    rationale: str | None
    is_paper: bool
    created_at: datetime
    updated_at: datetime
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TradeEventRecord:
    """Auditable event row from trade_events."""

    event_id: int
    trade_id: int
    event_time: datetime
    event_type: str
    event_price: Decimal | None
    lifecycle_state: str | None
    idempotency_key: str | None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DailyTradeSummary:
    """Aggregated daily trading summary for a session date."""

    session_date: date
    total_trades: int
    open_trades: int
    closed_trades: int
    cancelled_trades: int
    realized_gross_pnl: Decimal
    realized_charges: Decimal
    realized_net_pnl: Decimal
    total_risk_at_entry: Decimal
