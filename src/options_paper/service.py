"""Options paper-trading lifecycle: candidate records, manual stop and optional target
validation, whole-lot entries, premium marks, exits, charges, P&L, journal and reports.

This component is separate from the index-point paper runner, which is unchanged.
It places no orders. Stops and targets are manually supplied premiums only: no
automatic stop or target strategy exists. Costs are explicit per-lot inputs.
Synthetic-only configurations are used in tests and must never be treated as approved limits.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime, time
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from src.operational_risk import option_sizing as sz
from src.options_paper.repository import InMemoryOptionsPaperRepository, OptionsPaperRepository
from src.risk.config import TradeCosts

IST = ZoneInfo("Asia/Kolkata")

STATUS_OPEN = "OPEN"
STATUS_CLOSED = "CLOSED"

# Stop and target rejection codes
STOP_MISSING = "STOP_PREMIUM_MISSING"
STOP_SOURCE_MISSING = "STOP_SOURCE_MISSING"
STOP_TIMESTAMP_MISSING = "STOP_TIMESTAMP_MISSING"
STOP_CONTRACT_MISSING = "STOP_CONTRACT_MISSING"
STOP_CONTRACT_MISMATCH = "STOP_CONTRACT_MISMATCH"
STOP_STALE = "STOP_STALE"
STOP_FRESHNESS_UNCONFIGURED = "STOP_FRESHNESS_UNCONFIGURED"
STOP_INVALID = "STOP_INVALID"
TARGET_INVALID_IGNORED = "TARGET_INVALID_IGNORED"

# Mark and exit reasons
MARK_INVALID = "MARK_INVALID"
MARK_DUPLICATE = "MARK_DUPLICATE"
MARK_BEFORE_ENTRY = "MARK_BEFORE_ENTRY"
MARK_OUT_OF_ORDER = "MARK_OUT_OF_ORDER"
EXIT_STOP_PREMIUM = "STOP_PREMIUM"
EXIT_TARGET_PREMIUM = "TARGET_PREMIUM"
EXIT_EOD_CUTOFF = "EOD_CUTOFF"
EXIT_PENDING = "EXIT_PENDING"

DUPLICATE_CANDIDATE = "DUPLICATE_CANDIDATE"
POSITION_ALREADY_OPEN = "POSITION_ALREADY_OPEN"
NOT_ADMITTABLE = "NOT_ADMITTABLE"


@dataclass(frozen=True)
class ManualStop:
    """Manually supplied stop premium. Every field is required for a valid stop."""

    stop_premium: Decimal | None
    source: str | None
    set_at: datetime | None
    contract_symbol: str | None


@dataclass(frozen=True)
class TargetInput:
    """Optional manually supplied target premium. Invalid targets are ignored and journaled."""

    target_premium: Decimal | None
    source: str | None


@dataclass(frozen=True)
class ExitResult:
    status: str
    trade_id: str
    trace_id: str
    exit_reason: str
    exit_premium: Decimal
    gross_pnl: Decimal
    costs: Decimal
    net_pnl: Decimal


def validate_stop(
    stop: ManualStop,
    *,
    contract_symbol: str,
    entry_premium: Decimal,
    now: datetime,
    max_age_seconds: int | None,
) -> tuple[bool, str | None, str | None]:
    if stop.stop_premium is None:
        return False, STOP_MISSING, "No stop premium supplied"
    if not stop.source:
        return False, STOP_SOURCE_MISSING, "Stop premium has no recorded source"
    if stop.set_at is None or stop.set_at.tzinfo is None:
        return False, STOP_TIMESTAMP_MISSING, "Stop needs a timezone-aware set_at timestamp"
    if not stop.contract_symbol:
        return False, STOP_CONTRACT_MISSING, "Stop has no contract identity"
    if stop.contract_symbol != contract_symbol:
        return False, STOP_CONTRACT_MISMATCH, f"Stop is for {stop.contract_symbol}, entry is {contract_symbol}"
    if max_age_seconds is None:
        return False, STOP_FRESHNESS_UNCONFIGURED, "No approved stop freshness bound supplied; fail closed"
    if stop.set_at > now:
        return False, STOP_INVALID, "Stop timestamp is in the future"
    if (now - stop.set_at).total_seconds() > max_age_seconds:
        return False, STOP_STALE, f"Stop older than {max_age_seconds} seconds"
    price = stop.stop_premium
    if not price.is_finite() or price <= 0 or price >= entry_premium:
        return False, STOP_INVALID, "Long-premium stop must be positive and below entry"
    return True, None, None


def validate_target(target: TargetInput, *, entry_premium: Decimal) -> tuple[Decimal | None, str | None]:
    """Return (valid_target_or_None, rejection_detail). Invalid targets are never used."""
    if target is None or target.target_premium is None:
        return None, None
    if not target.source:
        return None, "Target premium has no recorded source"
    price = target.target_premium
    if not price.is_finite() or price <= entry_premium:
        return None, "Long-premium target must be above entry"
    return price, None


def _dec_or_none(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(value)


def _check_price(price: Any) -> Decimal | None:
    if isinstance(price, bool) or isinstance(price, float):
        return None
    try:
        value = Decimal(price)
    except Exception:  # noqa: BLE001 - any parse failure is invalid market data
        return None
    if not value.is_finite() or value <= 0:
        return None
    return value


@dataclass(frozen=True)
class PositionView:
    trade_id: str
    trace_id: str
    symbol: str
    option_type: str
    entry_time: datetime
    entry_premium: Decimal
    stop_premium: Decimal
    target_premium: Decimal | None
    lots: int
    quantity: int
    multiplier: Decimal
    cost_per_lot: TradeCosts


class _JournalView:
    def __init__(self, repo: OptionsPaperRepository) -> None:
        self._repo = repo

    @property
    def events(self) -> list[dict[str, Any]]:
        return self._repo.list_events()


class OptionsPaperService:
    """Lifecycle over a repository. Idempotent for candidates, trades, events and marks."""

    def __init__(self, repository: OptionsPaperRepository | None = None, *, exit_executor: Any = None) -> None:
        self.repo: OptionsPaperRepository = repository or InMemoryOptionsPaperRepository()
        self.journal = _JournalView(self.repo)
        # None: exits close at the mark (direct PAPER). Set by an execution route (OMS PAPER): exits close
        # only at the price the route's fill returns; an unfilled exit leaves the position OPEN.
        self.exit_executor = exit_executor

    # ---- candidate records -------------------------------------------------
    def record_candidate(self, trace_id: str, record: dict[str, Any]) -> None:
        """Upsert the latest outcome for a candidate. Every outcome is traceable, including blocked ones."""
        self.repo.put_candidate(trace_id, record)

    # ---- admission ---------------------------------------------------------
    @property
    def seen(self) -> dict[str, str]:
        """Trace ids that have produced an entry (admitted or closed). Used for duplicate prevention."""
        out: dict[str, str] = {}
        for trade in self.repo.list_trades():
            out[trade["trace_id"]] = trade["status"]
        return out

    def can_admit(self, trace_id: str) -> tuple[bool, str | None, str | None]:
        if trace_id in self.seen:
            return False, DUPLICATE_CANDIDATE, "Trace id already produced a paper trade"
        if self.open is not None:
            return False, POSITION_ALREADY_OPEN, "A paper position is already open"
        return True, None, None

    def _admission_blocker(self, uow: Any, trace_id: str) -> tuple[bool, str | None, str | None]:
        """Duplicate and open-position checks, read inside the admission transaction."""
        if uow.find_trade_by_trace(trace_id) is not None:
            return False, DUPLICATE_CANDIDATE, "Trace id already produced a paper trade"
        if uow.find_open_trade() is not None:
            return False, POSITION_ALREADY_OPEN, "A paper position is already open"
        return True, None, None

    def admit(
        self,
        trace_id: str,
        decision: sz.SizingDecision,
        *,
        entry_time: datetime,
        stop: ManualStop,
        target: TargetInput | None,
        cost_per_lot: TradeCosts,
        option_type: str,
        max_stop_age_seconds: int | None,
        risk_snapshot: dict[str, Any] | None = None,
        execution: dict[str, Any] | None = None,
    ) -> tuple[bool, str, str | None]:
        """Create an open paper position. Returns (admitted, reason_code, trade_id).

        The candidate status, the trade, its ENTRY journal event and the candidate's paper_trade_id
        are written in ONE unit of work. Either all of them commit, or none does: any failure,
        including commit, rolls the whole unit back, so a retry never sees a partial admission.

        When ``risk_snapshot`` is provided it is stored immutably on the trade payload (additive).
        Rejected / non-approved decisions never create a trade or snapshot.
        """
        if not decision.approved:
            return False, NOT_ADMITTABLE, None
        symbol = decision.symbol
        entry = Decimal(decision.trace["entry_premium"])
        uow = self.repo.begin_admission()
        try:
            ok, code, _detail = self._admission_blocker(uow, trace_id)
            if not ok:
                uow.rollback()
                return False, code, None
            valid, scode, _sdetail = validate_stop(
                stop, contract_symbol=symbol, entry_premium=entry, now=entry_time, max_age_seconds=max_stop_age_seconds
            )
            if not valid:
                uow.rollback()
                return False, scode, None
            target_price, _tdetail = validate_target(target or TargetInput(None, None), entry_premium=entry)
            trade_id = f"PAPER-{uow.next_trade_number():05d}"
            trade = {
                "trade_id": trade_id,
                "trace_id": trace_id,
                "symbol": symbol,
                "option_type": option_type,
                "status": STATUS_OPEN,
                "entry_time": entry_time.isoformat(),
                "entry_premium": str(entry),
                "stop_premium": str(stop.stop_premium),
                "stop_source": stop.source,
                "stop_set_at": stop.set_at.isoformat(),
                "target_premium": None if target_price is None else str(target_price),
                "target_source": target.source if target_price is not None else None,
                "lots": decision.lots,
                "quantity": decision.quantity,
                "multiplier": decision.trace["multiplier"],
                "cost_tx": str(cost_per_lot.transaction_costs),
                "cost_slip": str(cost_per_lot.slippage),
                "last_mark_at": None,
                "exit_time": None,
                "exit_premium": None,
                "exit_reason": None,
                "net_pnl": None,
            }
            if risk_snapshot is not None:
                # Frozen copy — later config edits must not mutate this object graph.
                trade["risk_snapshot"] = json.loads(json.dumps(risk_snapshot, default=str))
            if execution is not None:
                trade["execution"] = json.loads(json.dumps(execution, default=str))
            # A trade references its candidate row, so the candidate must exist before the trade is written.
            if uow.get_candidate(trace_id) is None:
                uow.put_candidate(trace_id, {"status": "ADMITTED", "reason_code": None,
                                             "reason_detail": None, "selected_symbol": symbol,
                                             "bias": None, "paper_trade_id": None,
                                             "sizing_reason": None, "rejected": []})
            uow.put_trade(trade_id, trade)
            uow.append_event(f"{trade_id}:ENTRY", {"event": "ENTRY", "trace_id": trace_id,
                                                   "symbol": symbol, "quantity": decision.quantity,
                                                   "entry_premium": str(entry)})
            if target is not None and target.target_premium is not None and target_price is None:
                uow.append_event(f"{trade_id}:TARGET_REJECTED", {"event": TARGET_INVALID_IGNORED,
                                                                 "trace_id": trace_id, "detail": _tdetail})
            rec = uow.get_candidate(trace_id) or {}
            rec.update(status="ADMITTED", paper_trade_id=trade_id)
            uow.put_candidate(trace_id, rec)
            uow.commit()
        except BaseException:
            uow.rollback()
            raise
        return True, sz.APPROVED, trade_id

    # ---- marks and exits ---------------------------------------------------
    def mark(self, price: Any, at: datetime, *, eod_time: time | None = None) -> ExitResult | None:
        """Apply one premium mark. Invalid, duplicate or out-of-order marks never change position state."""
        pos = self.repo.open_trade()
        if pos is None:
            return None
        trade_id = pos["trade_id"]
        value = _check_price(price)
        if value is None or at.tzinfo is None:
            self.repo.append_event(f"{trade_id}:INVALID:{at.isoformat()}:{price}",
                                   {"event": MARK_INVALID, "trace_id": pos["trace_id"], "price": str(price)})
            return None
        entry_time = datetime.fromisoformat(pos["entry_time"])
        if at < entry_time:
            self.repo.append_event(f"{trade_id}:BEFORE:{at.isoformat()}:{value}",
                                   {"event": MARK_BEFORE_ENTRY, "trace_id": pos["trace_id"]})
            return None
        last = pos["last_mark_at"]
        if last is not None and at.isoformat() <= last:
            if at.isoformat() == last:
                self.repo.append_event(f"{trade_id}:DUP:{at.isoformat()}:{value}",
                                       {"event": MARK_DUPLICATE, "trace_id": pos["trace_id"]})
            else:
                self.repo.append_event(f"{trade_id}:OOO:{at.isoformat()}:{value}",
                                       {"event": MARK_OUT_OF_ORDER, "trace_id": pos["trace_id"]})
            return None

        pos["last_mark_at"] = at.isoformat()
        if eod_time is not None and at.astimezone(IST).time() >= eod_time:
            return self._exit(pos, value, at, EXIT_EOD_CUTOFF)
        if value <= Decimal(pos["stop_premium"]):
            return self._exit(pos, value, at, EXIT_STOP_PREMIUM)
        if pos["target_premium"] is not None and value >= Decimal(pos["target_premium"]):
            return self._exit(pos, value, at, EXIT_TARGET_PREMIUM)
        self.repo.append_event(
            f"{trade_id}:MARK:{at.isoformat()}",
            {"event": "MARK", "trace_id": pos["trace_id"], "price": str(value)},
        )
        self.repo.put_trade(trade_id, pos)  # no exit: record the mark, do not invent one
        return None

    def _exit(self, pos: dict[str, Any], price: Decimal, at: datetime, reason: str) -> ExitResult | None:
        if self.exit_executor is None:
            return self._close(pos, price, at, reason)
        fill = self.exit_executor(pos, price, at, reason)
        if fill is None:
            trade_id = pos["trade_id"]
            self.repo.append_event(f"{trade_id}:EXIT_PENDING:{at.isoformat()}",
                                   {"event": EXIT_PENDING, "trace_id": pos["trace_id"], "exit_reason": reason,
                                    "price": str(price)})
            self.repo.put_trade(trade_id, pos)
            return None
        pos["exit_execution"] = dict(fill.reference)
        return self._close(pos, fill.fill_price, at, reason)

    def _close(self, pos: dict[str, Any], price: Decimal, at: datetime, reason: str) -> ExitResult | None:
        """Close the trade and record its EXIT event in ONE unit of work.

        The trade update (including the mark timestamp), the EXIT journal event and the commit share one
        transaction. Any failure rolls all of it back, so the trade stays OPEN and a retry is clean.
        The trade is re-read inside the transaction: if it is no longer OPEN, nothing is written and
        None is returned, so a repeated or stale close can never create a second EXIT event.
        """
        trade_id = pos["trade_id"]
        uow = self.repo.begin_exit()
        try:
            current = uow.get_trade(trade_id)
            if current is None or current["status"] != STATUS_OPEN:
                uow.rollback()
                return None
            entry = Decimal(pos["entry_premium"])
            qty = Decimal(pos["quantity"])
            mult = Decimal(pos["multiplier"])
            costs = ((Decimal(pos["cost_tx"]) + Decimal(pos["cost_slip"])) * Decimal(pos["lots"])).quantize(Decimal("0.01"))
            gross = ((price - entry) * qty * mult).quantize(Decimal("0.01"))
            net = (gross - costs).quantize(Decimal("0.01"))
            pos.update(status=STATUS_CLOSED, exit_time=at.isoformat(), exit_premium=str(price),
                       exit_reason=reason, net_pnl=str(net), gross_pnl=str(gross), costs=str(costs))
            uow.put_trade(trade_id, pos)
            uow.append_event(f"{trade_id}:EXIT", {"event": "EXIT", "trace_id": pos["trace_id"],
                                                  "exit_premium": str(price), "exit_reason": reason,
                                                  "net_pnl": str(net)})
            uow.commit()
        except BaseException:
            uow.rollback()
            raise
        return ExitResult(STATUS_CLOSED, trade_id, pos["trace_id"], reason, price, gross, costs, net)

    def unrealised_pnl(self, price: Any) -> Decimal | None:
        """Unrealised net P&L at a valid price, or None when there is no open position or the price is invalid."""
        pos = self.repo.open_trade()
        value = _check_price(price)
        if pos is None or value is None:
            return None
        costs = ((Decimal(pos["cost_tx"]) + Decimal(pos["cost_slip"])) * Decimal(pos["lots"]))
        gross = (value - Decimal(pos["entry_premium"])) * Decimal(pos["quantity"]) * Decimal(pos["multiplier"])
        return (gross - costs).quantize(Decimal("0.01"))

    # ---- views and limits --------------------------------------------------
    @property
    def open(self) -> PositionView | None:
        pos = self.repo.open_trade()
        if pos is None:
            return None
        return PositionView(
            trade_id=pos["trade_id"], trace_id=pos["trace_id"], symbol=pos["symbol"], option_type=pos["option_type"],
            entry_time=datetime.fromisoformat(pos["entry_time"]), entry_premium=Decimal(pos["entry_premium"]),
            stop_premium=Decimal(pos["stop_premium"]),
            target_premium=_dec_or_none(pos["target_premium"]), lots=pos["lots"], quantity=pos["quantity"],
            multiplier=Decimal(pos["multiplier"]),
            cost_per_lot=TradeCosts(Decimal(pos["cost_tx"]), Decimal(pos["cost_slip"])),
        )

    @property
    def closed(self) -> list[dict[str, Any]]:
        out = []
        for t in self.repo.list_trades():
            if t["status"] == STATUS_CLOSED:
                out.append({"paper_trade_id": t["trade_id"], "trace_id": t["trace_id"],
                            "net_pnl": Decimal(t["net_pnl"]), "exit_reason": t["exit_reason"]})
        return out

    @property
    def trade_count(self) -> int:
        return len(self.repo.list_trades())

    def trades_today(self, day: str) -> int:
        return sum(1 for t in self.repo.list_trades() if t["entry_time"][:10] == day)

    def daily_loss(self, day: str) -> Decimal:
        loss = Decimal("0")
        for t in self.repo.list_trades():
            if t["status"] == STATUS_CLOSED and t["exit_time"] and t["exit_time"][:10] == day:
                net = Decimal(t["net_pnl"])
                if net < 0:
                    loss += -net
        return loss

    # ---- persistence -------------------------------------------------------
    def to_state(self) -> dict[str, Any]:
        return self.repo.snapshot()

    @classmethod
    def from_state(cls, state: dict[str, Any], journal: Any = None) -> "OptionsPaperService":
        repo = InMemoryOptionsPaperRepository()
        repo.restore(state)
        return cls(repo)

    # ---- reporting and consistency ------------------------------------------
    def daily_report(self, day: str) -> dict[str, Any]:
        """Counts, P&L and a journal consistency check. Unknown values are None, not zero."""
        problems: list[str] = []
        trades = self.repo.list_trades()
        events = self.repo.list_events()
        by_trade: dict[str, set[str]] = {}
        for e in events:
            if e["key"].count(":") and e["event"] in ("ENTRY", "EXIT"):
                by_trade.setdefault(e["key"].split(":")[0], set()).add(e["event"])
        for t in trades:
            tid = t["trade_id"]
            if "ENTRY" not in by_trade.get(tid, set()):
                problems.append(f"{tid}: missing ENTRY event")
            if t["status"] == STATUS_CLOSED and "EXIT" not in by_trade.get(tid, set()):
                problems.append(f"{tid}: closed without EXIT event")
            if t["status"] == STATUS_OPEN and "EXIT" in by_trade.get(tid, set()):
                problems.append(f"{tid}: EXIT recorded while still OPEN")
            if self.repo.get_candidate(t["trace_id"]) is None:
                problems.append(f"{tid}: no candidate record for trace {t['trace_id']}")
        candidates = self.repo.list_candidates()
        status_counts: dict[str, int] = {}
        for c in candidates:
            status_counts[c["status"]] = status_counts.get(c["status"], 0) + 1
        closed_today = [t for t in trades if t["status"] == STATUS_CLOSED and t["exit_time"] and t["exit_time"][:10] == day]
        realised = sum((Decimal(t["net_pnl"]) for t in closed_today), Decimal("0")) if closed_today else None
        return {
            "session_date": day,
            "candidates_by_status": status_counts,
            "trades_opened": self.trades_today(day),
            "trades_closed": len(closed_today),
            "open_trade_id": None if self.open is None else self.open.trade_id,
            "realised_net_pnl": realised,
            "unrealised_net_pnl": None,
            "journal_events": len(events),
            "journal_consistent": not problems,
            "journal_problems": problems,
        }
