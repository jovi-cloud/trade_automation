"""Read-only daily performance report for the NIFTY index-point shadow runner (L10.4.3).

Every figure is in NIFTY INDEX POINTS. Nothing is converted to rupees, no lot size or
premium is used, and no order, signal or runner step is created here.

Sources (existing persistence contract only; no schema change):
- paper_runner_state     session status (ACTIVE / COMPLETED), feed and reconciliation state
- paper_signals, paper_signal_decisions   registered signals and their final decisions
- paper_positions        open and closed positions
- paper_shadow_trades    completed trades (read through PostgresPaperTradeRepository)
- paper_trade_events     ENTRY, EXIT, RECONCILE_REQUIRED and RECONCILED events
- paper_feed_incidents   feed-health and reconciliation incidents
- paper_daily_reports    one immutable row per session, written only for FINAL reports

Lifecycle
- PROVISIONAL: the session has not been finalised (runner status ACTIVE). Shown, never stored.
- FINAL: the session is COMPLETED, every required record is present and consistent, and there are
  no blockers. Stored once in paper_daily_reports. Market hours ending is not enough.
- INCOMPLETE: a required record is missing or inconsistent (for example no runner record, an
  undecided signal in a completed session, or a trade not matched to its closed position).
- BLOCKED: an unresolved feed incident, a RECONCILE_REQUIRED or ABANDONED position, or a
  reconciliation problem. Shown, never stored.

Metric definitions (all in index points, net of the paper cost model)
- completed_trades: number of rows in paper_shadow_trades for the session.
- wins / losses / breakevens: net_points > 0, < 0, = 0.
- total_realised_net_points: sum of net_points. Gross and costs are reported alongside.
- average_net_points_per_trade: total / completed_trades. Unavailable (None) with no trades.
- gross_winning_points: sum of the positive net_points. gross_losing_points: sum of the negative
  net_points (a negative number).
- max_realised_drawdown_points: trades ordered by (exit_time, signal_id); cumulative net is tracked
  from a starting value of 0; drawdown is the largest fall from a running peak (the peak starts at 0,
  so an initial loss counts). Unavailable (None) with no trades.
- Open positions are listed with their state and prices. No exit price, no unrealised figure and no
  realised figure is reported for them.
- blocked_observation_count is unavailable: blocked observations are not persisted by L10.4.2.
  It is reported as None, never as zero.

Never fabricated: a value is None when the persisted data that defines it is absent. A
completed session with no trades reports real zeros for trade counts and totals, because the
session was completed and no trade occurred.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from src.paper_trading.errors import PaperTradingError, PaperTradingPersistenceError
from src.paper_trading.instrument import to_display
from src.paper_trading.models import UNIT_INDEX_POINTS, PaperTradeResult
from src.paper_trading.reporter import POINTS_DISCLAIMER
from src.paper_trading.repository import PostgresPaperTradeRepository

REPORT_VERSION = 1
STATUS_PROVISIONAL = "PROVISIONAL"
STATUS_FINAL = "FINAL"
STATUS_INCOMPLETE = "INCOMPLETE"
STATUS_BLOCKED = "BLOCKED"

ZERO = Decimal("0")


class ReportConflictError(PaperTradingError):
    """A FINAL report already exists for the session with a different source fingerprint. Not overwritten."""


@dataclass(frozen=True)
class TradeLine:
    signal_id: str
    direction: str
    entry_time: datetime
    exit_time: datetime
    entry_price: Decimal
    exit_price: Decimal
    exit_reason: str
    gross_points: Decimal
    cost_points: Decimal
    net_points: Decimal
    outcome: str


@dataclass(frozen=True)
class OpenPositionLine:
    signal_id: str
    direction: str
    state: str
    entry_time: datetime
    entry_price: Decimal
    stop_price: Decimal
    target_price: Decimal
    last_observation_time: datetime


@dataclass(frozen=True)
class IncidentLine:
    incident_kind: str
    incident_type: str
    status: str
    started_at: datetime
    resolved_at: datetime | None


@dataclass(frozen=True)
class EventLine:
    event_type: str
    signal_id: str
    event_time: datetime


@dataclass(frozen=True)
class TradeSummary:
    completed_trades: int
    wins: int
    losses: int
    breakevens: int
    total_gross_points: Decimal | None
    total_cost_points: Decimal | None
    total_net_points: Decimal | None
    average_net_points_per_trade: Decimal | None
    gross_winning_points: Decimal | None
    gross_losing_points: Decimal | None
    max_realised_drawdown_points: Decimal | None


def classify(net_points: Decimal) -> str:
    if net_points > ZERO:
        return "WIN"
    if net_points < ZERO:
        return "LOSS"
    return "BREAKEVEN"


def order_trades(trades) -> list:
    """Deterministic order for cumulative metrics: exit time, then signal id."""
    return sorted(trades, key=lambda t: (t.exit_time, t.signal_id))


def summarise_trades(trades) -> TradeSummary:
    """Pure aggregate over completed trades. Returns None for values with no trades."""
    ordered = order_trades(trades)
    n = len(ordered)
    if n == 0:
        # A completed session with no trades: counts and totals are real zeros. Average and
        # drawdown are undefined without trades and are None.
        return TradeSummary(0, 0, 0, 0, ZERO, ZERO, ZERO, None, ZERO, ZERO, None)
    net = [t.net_points for t in ordered]
    total_net = sum(net, ZERO)
    running = ZERO
    peak = ZERO
    drawdown = ZERO
    for value in net:
        running += value
        peak = max(peak, running)
        drawdown = max(drawdown, peak - running)
    return TradeSummary(
        completed_trades=n,
        wins=sum(1 for v in net if v > ZERO),
        losses=sum(1 for v in net if v < ZERO),
        breakevens=sum(1 for v in net if v == ZERO),
        total_gross_points=sum((t.gross_points for t in ordered), ZERO),
        total_cost_points=sum((t.cost_points for t in ordered), ZERO),
        total_net_points=total_net,
        average_net_points_per_trade=total_net / Decimal(n),
        gross_winning_points=sum((v for v in net if v > ZERO), ZERO),
        gross_losing_points=sum((v for v in net if v < ZERO), ZERO),
        max_realised_drawdown_points=drawdown,
    )


@dataclass(frozen=True)
class DailyReport:
    session_date: date
    status: str
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]
    runner_status: str | None
    last_processed_bar_time: datetime | None
    feed_state: str | None
    reconciliation_state: str | None
    summary: TradeSummary | None
    trades: tuple[TradeLine, ...]
    open_positions: tuple[OpenPositionLine, ...]
    incidents: tuple[IncidentLine, ...]
    events: tuple[EventLine, ...]
    signals_registered: int | None
    signals_undecided: int | None
    source_fingerprint: str
    blocked_observation_count: None = None
    unit: str = UNIT_INDEX_POINTS
    disclaimer: str = POINTS_DISCLAIMER
    report_version: int = REPORT_VERSION
    persisted: bool = False
    metric_definitions: dict[str, str] = field(default_factory=dict)

    @property
    def is_final(self) -> bool:
        return self.status == STATUS_FINAL

    def to_payload(self) -> dict[str, Any]:
        """Deterministic JSON-safe content. Excludes the persisted flag and storage timestamps."""
        s = self.summary
        return {
            "report_version": self.report_version,
            "unit": self.unit,
            "session_date": self.session_date.isoformat(),
            "status": self.status,
            "blockers": list(self.blockers),
            "warnings": list(self.warnings),
            "runner_status": self.runner_status,
            "last_processed_bar_time": _iso(self.last_processed_bar_time),
            "feed_state": self.feed_state,
            "reconciliation_state": self.reconciliation_state,
            "signals_registered": self.signals_registered,
            "signals_undecided": self.signals_undecided,
            "completed_trades": s.completed_trades if s else None,
            "wins": s.wins if s else None,
            "losses": s.losses if s else None,
            "breakevens": s.breakevens if s else None,
            "total_gross_points": _dec(s.total_gross_points) if s else None,
            "total_cost_points": _dec(s.total_cost_points) if s else None,
            "total_net_points": _dec(s.total_net_points) if s else None,
            "average_net_points_per_trade": _dec(s.average_net_points_per_trade) if s else None,
            "gross_winning_points": _dec(s.gross_winning_points) if s else None,
            "gross_losing_points": _dec(s.gross_losing_points) if s else None,
            "max_realised_drawdown_points": _dec(s.max_realised_drawdown_points) if s else None,
            "blocked_observation_count": None,
            "trades": [
                {"signal_id": t.signal_id, "direction": t.direction, "entry_time": _iso(t.entry_time),
                 "exit_time": _iso(t.exit_time), "entry_price": _dec(t.entry_price),
                 "exit_price": _dec(t.exit_price), "exit_reason": t.exit_reason,
                 "gross_points": _dec(t.gross_points), "cost_points": _dec(t.cost_points),
                 "net_points": _dec(t.net_points), "outcome": t.outcome}
                for t in self.trades
            ],
            "open_positions": [
                {"signal_id": p.signal_id, "direction": p.direction, "state": p.state,
                 "entry_time": _iso(p.entry_time), "entry_price": _dec(p.entry_price),
                 "stop_price": _dec(p.stop_price), "target_price": _dec(p.target_price),
                 "last_observation_time": _iso(p.last_observation_time), "unrealised": "not reported"}
                for p in self.open_positions
            ],
            "incidents": [
                {"incident_kind": i.incident_kind, "incident_type": i.incident_type, "status": i.status,
                 "started_at": _iso(i.started_at), "resolved_at": _iso(i.resolved_at)}
                for i in self.incidents
            ],
            "events": [
                {"event_type": e.event_type, "signal_id": e.signal_id, "event_time": _iso(e.event_time)}
                for e in self.events
            ],
            "metric_definitions": dict(sorted(self.metric_definitions.items())),
        }


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


_FOUR_DP = Decimal("0.0001")


def _dec(value: Decimal | None) -> str | None:
    """Fixed four decimal places, matching the NUMERIC(18,4) storage. Deterministic text."""
    return None if value is None else format(value.quantize(_FOUR_DP), "f")


def _fingerprint(obj: Any) -> str:
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


METRIC_DEFINITIONS = {
    "completed_trades": "rows in paper_shadow_trades for the session",
    "wins_losses_breakevens": "net_points > 0, < 0, = 0 (net of paper costs)",
    "total_net_points": "sum of net_points (index points)",
    "average_net_points_per_trade": "total_net_points / completed_trades; None with no trades",
    "gross_winning_points": "sum of positive net_points",
    "gross_losing_points": "sum of negative net_points",
    "max_realised_drawdown_points": "trades ordered by (exit_time, signal_id); running net from 0; largest fall from running peak; None with no trades",
    "open_positions": "listed with state and prices; no exit, unrealised or realised figure",
    "blocked_observation_count": "unavailable: blocked observations are not persisted",
}


# ---------------------------------------------------------------------------- reading

_READ_ONLY = "SET TRANSACTION READ ONLY"
_RUNNER = """
SELECT last_processed_bar_time, run_status, feed_state, reconciliation_state
FROM paper_runner_state WHERE session_date = %s
"""
_SIGNALS = """
SELECT count(*), count(*) FILTER (WHERE d.decision_id IS NULL)
FROM paper_signals s LEFT JOIN paper_signal_decisions d ON d.signal_key = s.signal_key
WHERE s.session_date = %s
"""
_POSITIONS = """
SELECT signal_key, direction, state, entry_time, entry_price, stop_price, target_price,
       last_observation_time, closed_trade_id
FROM paper_positions WHERE session_date = %s ORDER BY entry_time, signal_key
"""
_TRADE_IDS = "SELECT trade_id, signal_id FROM paper_shadow_trades WHERE session_date = %s ORDER BY trade_id"
_EVENTS = """
SELECT e.event_type, e.signal_key, e.event_time
FROM paper_trade_events e JOIN paper_positions p ON p.signal_key = e.signal_key
WHERE p.session_date = %s ORDER BY e.event_time, e.event_id
"""
_INCIDENTS = """
SELECT incident_kind, incident_type, status, started_at, resolved_at
FROM paper_feed_incidents WHERE session_date = %s ORDER BY started_at, incident_id
"""
_EXIT_EVENTS = """
SELECT count(*) FROM paper_trade_events e JOIN paper_positions p ON p.signal_key = e.signal_key
WHERE p.session_date = %s AND e.event_type = 'EXIT'
"""


def build_report(connection: psycopg.Connection, session_date: date) -> DailyReport:
    """Read the persisted records for one session and build the report. Never writes."""
    try:
        with connection.transaction():
            with connection.cursor() as cur:
                cur.execute(_READ_ONLY)
                cur.execute(_RUNNER, (session_date,))
                runner = cur.fetchone()
                cur.execute(_SIGNALS, (session_date,))
                registered, undecided = cur.fetchone()
                cur.execute(_POSITIONS, (session_date,))
                position_rows = cur.fetchall()
                cur.execute(_TRADE_IDS, (session_date,))
                trade_ids = {row[1]: row[0] for row in cur.fetchall()}
                cur.execute(_EVENTS, (session_date,))
                event_rows = cur.fetchall()
                cur.execute(_INCIDENTS, (session_date,))
                incident_rows = cur.fetchall()
                cur.execute(_EXIT_EVENTS, (session_date,))
                exit_events = cur.fetchone()[0]
                results = PostgresPaperTradeRepository(connection).list_session_results(session_date)
    except psycopg.Error as exc:
        raise PaperTradingPersistenceError(f"failed to read paper records for {session_date}: {exc}") from exc

    trades = order_trades(results)
    summary = summarise_trades(trades)
    trade_lines = tuple(
        TradeLine(
            signal_id=t.signal_id, direction=t.direction, entry_time=t.entry_time, exit_time=t.exit_time,
            entry_price=t.entry_price, exit_price=t.exit_price, exit_reason=t.exit_reason,
            gross_points=t.gross_points, cost_points=t.cost_points, net_points=t.net_points,
            outcome=classify(t.net_points),
        )
        for t in trades
    )
    open_lines = tuple(
        OpenPositionLine(
            signal_id=row[0], direction=row[1], state=row[2], entry_time=row[3], entry_price=row[4],
            stop_price=row[5], target_price=row[6], last_observation_time=row[7],
        )
        for row in position_rows if row[2] in ("OPEN", "RECONCILE_REQUIRED", "ABANDONED")
    )
    incident_lines = tuple(
        IncidentLine(incident_kind=r[0], incident_type=r[1], status=r[2], started_at=r[3], resolved_at=r[4])
        for r in incident_rows
    )
    event_lines = tuple(EventLine(event_type=r[0], signal_id=r[1], event_time=r[2]) for r in event_rows)

    # Blockers stop a report being FINAL; incompleteness means required records are missing or inconsistent.
    blockers: list[str] = []
    incomplete: list[str] = []
    warnings: list[str] = []

    run_status = runner[1] if runner else None
    if runner is None:
        incomplete.append("NO_RUNNER_RECORD: no paper runner state exists for this session")
    else:
        if runner[3] == "RECONCILE_REQUIRED":
            blockers.append("RECONCILIATION_REQUIRED: runner reconciliation state is RECONCILE_REQUIRED")
        if run_status == "HALTED":
            blockers.append("RUNNER_HALTED: runner status is HALTED")

    open_incidents = [i for i in incident_lines if i.status == "OPEN"]
    for inc in open_incidents:
        blockers.append(f"OPEN_INCIDENT: {inc.incident_kind}/{inc.incident_type} started {inc.started_at.isoformat()}")

    for p in position_rows:
        if p[2] == "RECONCILE_REQUIRED":
            blockers.append(f"POSITION_RECONCILE_REQUIRED: {p[0]}")
        elif p[2] == "ABANDONED":
            blockers.append(f"POSITION_ABANDONED: {p[0]}")

    open_count = sum(1 for p in position_rows if p[2] == "OPEN")
    closed_positions = [p for p in position_rows if p[2] == "CLOSED"]
    if runner is not None and run_status == "COMPLETED" and open_count:
        incomplete.append(f"OPEN_POSITION_IN_COMPLETED_SESSION: {open_count}")
    elif open_count:
        warnings.append(f"OPEN_POSITIONS: {open_count} open position(s); no exit has been recorded")

    trade_count = len(results)
    matched = {p[8] for p in closed_positions if p[8] is not None}
    trade_ids_set = set(trade_ids.values())
    if trade_count != len(closed_positions) or matched != trade_ids_set or exit_events != trade_count:
        incomplete.append(
            f"TRADE_RECORD_MISMATCH: trades={trade_count} closed_positions={len(closed_positions)} "
            f"exit_events={exit_events} unmatched_trades={len(trade_ids_set - matched)}"
        )

    if registered is not None and undecided:
        if runner is not None and run_status == "COMPLETED":
            incomplete.append(f"UNDECIDED_SIGNALS: {undecided} signal(s) have no final decision")
        else:
            warnings.append(f"PENDING_SIGNALS: {undecided} signal(s) awaiting an entry bar")

    if runner is not None and run_status == "ACTIVE":
        warnings.append("SESSION_NOT_FINALISED: runner status is ACTIVE")
    warnings.append("BLOCKED_OBSERVATIONS_UNAVAILABLE: blocked observations are not persisted")

    if runner is None:
        status = STATUS_INCOMPLETE
    elif incomplete:
        status = STATUS_INCOMPLETE
    elif blockers:
        status = STATUS_BLOCKED
    elif run_status == "ACTIVE":
        status = STATUS_PROVISIONAL
    elif run_status == "COMPLETED":
        status = STATUS_FINAL
    else:
        status = STATUS_BLOCKED

    all_issues = tuple(incomplete) + tuple(blockers)
    # Missing-runner sessions report no metrics: there is no record that the session was run.
    if runner is None:
        summary = None
        trade_lines = ()
        open_lines = ()
        event_lines = ()
        incident_lines = ()
        registered = None
        undecided = None

    source = {
        "runner": None if runner is None else [_iso(runner[0]), runner[1], runner[2], runner[3]],
        "positions": [[p[0], p[2], _iso(p[3]), str(p[4]), str(p[5]), str(p[6]), p[8]] for p in position_rows],
        "trades": [[t.signal_id, _iso(t.entry_time), _iso(t.exit_time), str(t.net_points), str(t.gross_points),
                    str(t.cost_points)] for t in trades],
        "events": [[e[0], e[1], _iso(e[2])] for e in event_rows],
        "incidents": [[i[0], i[1], i[2], _iso(i[3]), _iso(i[4])] for i in incident_rows],
        "signals": [registered, undecided],
    }
    report = DailyReport(
        session_date=session_date,
        status=status,
        blockers=tuple(blockers),
        warnings=tuple(warnings),
        runner_status=run_status,
        last_processed_bar_time=runner[0] if runner else None,
        feed_state=runner[2] if runner else None,
        reconciliation_state=runner[3] if runner else None,
        summary=summary,
        trades=trade_lines,
        open_positions=open_lines,
        incidents=incident_lines,
        events=event_lines,
        signals_registered=registered,
        signals_undecided=undecided,
        source_fingerprint=_fingerprint(source),
        metric_definitions=METRIC_DEFINITIONS,
    )
    # Incomplete reasons come first and are shown with the blockers, so they are never lost.
    return replace(report, blockers=tuple(incomplete) + tuple(blockers))


# ---------------------------------------------------------------------- persistence

_SELECT_FINAL = "SELECT source_fingerprint, report_payload FROM paper_daily_reports WHERE session_date = %s"
_INSERT_FINAL = """
INSERT INTO paper_daily_reports (session_date, unit, report_payload, source_fingerprint)
VALUES (%s, %s, %s, %s)
ON CONFLICT (session_date) DO NOTHING
RETURNING session_date
"""


def persist_final_report(connection: psycopg.Connection, report: DailyReport) -> tuple[DailyReport, bool]:
    """Store a FINAL report once. Returns (report, newly_written).

    Idempotent: a repeat with the same source fingerprint writes nothing and returns the stored
    report. A different fingerprint for an existing FINAL report raises ReportConflictError; the
    stored report is never overwritten. Refuses any status other than FINAL.
    """
    if not report.is_final:
        raise PaperTradingPersistenceError(f"only FINAL reports are stored; this report is {report.status}")
    payload = report.to_payload()
    try:
        with connection.transaction():
            with connection.cursor() as cur:
                cur.execute(_INSERT_FINAL, (report.session_date, report.unit, Jsonb(payload),
                                            report.source_fingerprint))
                written = cur.fetchone() is not None
                if not written:
                    cur.execute(_SELECT_FINAL, (report.session_date,))
                    stored_fp, _stored_payload = cur.fetchone()
                    if stored_fp != report.source_fingerprint:
                        raise ReportConflictError(
                            f"a FINAL report for {report.session_date} exists with a different source fingerprint; "
                            "it is not overwritten"
                        )
    except psycopg.Error as exc:
        raise PaperTradingPersistenceError(f"failed to store final report: {exc}") from exc
    return replace(report, persisted=True), written


def load_stored_final(connection: psycopg.Connection, session_date: date) -> dict[str, Any] | None:
    """Return the stored FINAL payload for a session, or None."""
    with connection.cursor() as cur:
        cur.execute(_SELECT_FINAL, (session_date,))
        row = cur.fetchone()
    return None if row is None else row[1]


# ---------------------------------------------------------------------- formatting

def format_report(report: DailyReport) -> str:
    """Plain-text report. All money-like figures are labelled as index points."""
    lines = [
        f"{to_display()} paper report {report.session_date.isoformat()} - status: {report.status}",
        f"unit: {report.unit}",
    ]
    if report.blockers:
        lines.append("Incomplete / blocked:")
        lines += [f"  - {b}" for b in report.blockers]
    if report.warnings:
        lines.append("Warnings:")
        lines += [f"  - {w}" for w in report.warnings]
    s = report.summary
    if s is None:
        lines.append("Trades: unavailable (no runner record for this session)")
    else:
        lines += [
            f"Completed trades: {s.completed_trades} (wins {s.wins}, losses {s.losses}, breakeven {s.breakevens})",
            f"Total realised net: {s.total_net_points:+.2f} pts (gross {s.total_gross_points:+.2f}, costs {s.total_cost_points:.2f})",
            ("Average net per trade: unavailable (no trades)" if s.average_net_points_per_trade is None
             else f"Average net per trade: {s.average_net_points_per_trade:+.2f} pts"),
            f"Gross winning: {s.gross_winning_points:+.2f} pts; gross losing: {s.gross_losing_points:+.2f} pts",
            ("Max realised drawdown: unavailable (no trades)" if s.max_realised_drawdown_points is None
             else f"Max realised drawdown: {s.max_realised_drawdown_points:.2f} pts"),
        ]
    lines.append("Blocked observations: unavailable (not persisted)")
    if report.open_positions:
        lines.append("Open positions (no exit, no unrealised figure):")
        lines += [f"  - {p.signal_id} {p.direction} {p.state} entry {p.entry_price} @ {p.entry_time.isoformat()}"
                  for p in report.open_positions]
    if report.incidents:
        lines.append("Feed incidents:")
        lines += [f"  - {i.incident_kind}/{i.incident_type} {i.status} started {i.started_at.isoformat()}"
                  + (f" resolved {i.resolved_at.isoformat()}" if i.resolved_at else "")
                  for i in report.incidents]
    recon = [e for e in report.events if e.event_type in ("RECONCILE_REQUIRED", "RECONCILED")]
    if recon:
        lines.append("Recovery events:")
        lines += [f"  - {e.event_type} {e.signal_id} at {e.event_time.isoformat()}" for e in recon]
    lines.append(POINTS_DISCLAIMER)
    return "\n".join(lines)
