"""M14 NIFTY options PAPER lifecycle — coherent wiring over existing components.

State machine (explicit, auditable transitions):

  FLAT
    → CANDIDATE_EVALUATED   (DeskRuntime.evaluate; M13 options gate first when assess() exists)
    → RISK_REJECTED | BLOCKED | DUPLICATE
    → PAPER_ADMITTED        (OptionsPaperService.admit inside pipeline)
    → OPEN
    → MARKED                (on_mark; stop / target / EOD rules)
    → CLOSED                (simulated exit + P&L + journal events)
    → REPORTED              (daily_report / analytics)

Safety invariants (unchanged):
- PAPER only — no broker order API calls.
- Risk sizing remains deterministic; LLM cannot approve risk.
- Health-gate / options-market failures block new admission.
- Open positions are never force-closed by feed health gates.
- Marks for an open trade must use that contract's premium when a symbol is known.
- SQLite (or in-memory) journal only for M14 — no production Postgres.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

# Lifecycle phase labels for reports / tests (not a second state machine).
PHASE_FLAT = "FLAT"
PHASE_CANDIDATE = "CANDIDATE_EVALUATED"
PHASE_RISK_REJECTED = "RISK_REJECTED"
PHASE_BLOCKED = "BLOCKED"
PHASE_ADMITTED = "PAPER_ADMITTED"
PHASE_OPEN = "OPEN"
PHASE_MARKED = "MARKED"
PHASE_CLOSED = "CLOSED"
PHASE_REPORTED = "REPORTED"


@dataclass(frozen=True)
class LifecycleSnapshot:
    """Redacted view of where the PAPER desk is in the lifecycle."""

    phase: str
    runtime_state: str
    open_trade_id: str | None
    open_symbol: str | None
    last_trace_status: str | None
    last_trace_reason: str | None
    last_exit_reason: str | None
    last_net_pnl: Decimal | None
    trade_count: int
    options_market_allowed: bool | None
    options_market_reason: str | None


def lifecycle_snapshot(
    runtime: Any,
    *,
    last_trace: Any | None = None,
    last_exit: Any | None = None,
) -> LifecycleSnapshot:
    """Build an observability snapshot without secrets or account identifiers."""
    open_pos = runtime.ledger.open
    options_allowed = None
    options_reason = None
    status = getattr(runtime, "last_options_market_status", None)
    if callable(status):
        payload = status()
        if payload is not None:
            options_allowed = bool(payload.get("allowed"))
            options_reason = payload.get("reason_code")
    if open_pos is not None:
        phase = PHASE_OPEN
    elif last_exit is not None:
        phase = PHASE_CLOSED
    elif last_trace is not None and getattr(last_trace, "status", None) == "ADMITTED":
        phase = PHASE_ADMITTED
    elif last_trace is not None and getattr(last_trace, "status", None) in ("BLOCKED", "REJECTED"):
        phase = PHASE_BLOCKED if last_trace.status == "BLOCKED" else PHASE_RISK_REJECTED
    else:
        phase = PHASE_FLAT
    return LifecycleSnapshot(
        phase=phase,
        runtime_state=str(runtime.state),
        open_trade_id=None if open_pos is None else open_pos.trade_id,
        open_symbol=None if open_pos is None else open_pos.symbol,
        last_trace_status=None if last_trace is None else getattr(last_trace, "status", None),
        last_trace_reason=None if last_trace is None else getattr(last_trace, "reason_code", None),
        last_exit_reason=None if last_exit is None else getattr(last_exit, "exit_reason", None),
        last_net_pnl=None if last_exit is None else getattr(last_exit, "net_pnl", None),
        trade_count=int(runtime.ledger.trade_count),
        options_market_allowed=options_allowed,
        options_market_reason=options_reason,
    )


def observation_matches_open(observation: Any, open_symbol: str | None) -> bool:
    """True when the observation may mark the open position (or desk is flat)."""
    if open_symbol is None:
        return True
    symbol = getattr(observation, "symbol", None)
    if symbol is None:
        # Synthetic fixtures without symbol remain allowed (offline PAPER).
        return True
    return symbol == open_symbol


def run_evaluate_and_mark(
    runtime: Any,
    *,
    now: datetime,
    stop: Any,
    target: Any | None,
    mark_premium: Decimal | None = None,
    mark_at: datetime | None = None,
) -> tuple[Any | None, Any | None]:
    """One explicit PAPER step matching ContinuousSession._apply order.

    Mark open positions first; then evaluate unless this mark closed the trade.
    Always uses DeskRuntime.evaluate (M13 options health gate included when assess exists).
    Never calls admit/pipeline outside that path.
    """
    was_open = runtime.ledger.open is not None
    exit_result = None
    if was_open and mark_premium is not None and mark_at is not None:
        exit_result = runtime.on_mark(mark_premium, mark_at)
    closed_by_mark = exit_result is not None
    trace = None
    if not (was_open and closed_by_mark):
        trace = runtime.evaluate(now=now, stop=stop, target=target)
    return trace, exit_result
