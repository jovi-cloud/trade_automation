"""Paper-trading performance analytics from the durable SQLite journal.

SQLite trade rows are the only source of truth. Metrics use CLOSED trades and
their persisted gross P&L, charges, and net P&L. This module does not admit
trades, mark positions, invent exits, or open PostgreSQL.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Sequence

from src.options_paper.sqlite_repository import PaperJournalError, SqliteOptionsPaperRepository

ZERO = Decimal("0")


class AnalyticsError(Exception):
    """Persisted trade data cannot support a performance report."""


@dataclass(frozen=True)
class EquityPoint:
    trade_id: str
    exit_time: datetime
    net_pnl: Decimal
    equity: Decimal


@dataclass(frozen=True)
class PerformanceReport:
    """Realized PAPER performance. Open trades are counted only as exclusions."""

    mode: str
    closed_trades: int
    open_trades_excluded: int
    winning_trades: int
    losing_trades: int
    breakeven_trades: int
    win_rate: Decimal | None
    average_win: Decimal | None
    average_loss: Decimal | None
    largest_winner: Decimal | None
    largest_loser: Decimal | None
    total_gross_pnl: Decimal
    total_charges: Decimal
    total_net_pnl: Decimal
    average_net_pnl: Decimal | None
    profit_factor: Decimal | None
    equity_curve: tuple[EquityPoint, ...]
    max_drawdown: Decimal
    max_drawdown_pct: Decimal | None
    starting_equity: Decimal | None


@dataclass(frozen=True)
class _ClosedTrade:
    trade_id: str
    exit_time: datetime
    gross_pnl: Decimal
    costs: Decimal
    net_pnl: Decimal


def analyze_sqlite_journal(
    path: Path,
    *,
    starting_equity: Decimal | None = None,
) -> PerformanceReport:
    """Read an existing SQLite paper journal without opening a trading session."""
    journal = Path(path)
    if not journal.exists():
        raise PaperJournalError("paper journal file is missing")
    repo = SqliteOptionsPaperRepository(journal)
    try:
        return analyze_trades(repo.list_trades(), starting_equity=starting_equity)
    finally:
        repo.close()


def analyze_trades(
    trades: Sequence[dict[str, Any]],
    *,
    starting_equity: Decimal | None = None,
) -> PerformanceReport:
    """Compute realized performance from trade payloads. Events are not counted."""
    if starting_equity is not None and starting_equity <= ZERO:
        raise AnalyticsError("starting equity must be a positive amount when supplied")

    open_excluded = 0
    closed: list[_ClosedTrade] = []
    for trade in trades:
        status = trade.get("status")
        if status == "OPEN":
            open_excluded += 1
            continue
        if status != "CLOSED":
            trade_id = trade.get("trade_id", "<unknown>")
            raise AnalyticsError(f"{trade_id}: unsupported trade status {status!r}")
        closed.append(_closed_trade(trade))

    closed.sort(key=_closed_sort_key)

    wins = [row.net_pnl for row in closed if row.net_pnl > ZERO]
    losses = [row.net_pnl for row in closed if row.net_pnl < ZERO]
    breakevens = [row.net_pnl for row in closed if row.net_pnl == ZERO]

    total_gross = sum((row.gross_pnl for row in closed), ZERO)
    total_costs = sum((row.costs for row in closed), ZERO)
    total_net = sum((row.net_pnl for row in closed), ZERO)
    win_sum = sum(wins, ZERO)
    loss_sum = sum(losses, ZERO)

    if loss_sum == ZERO:
        profit_factor = None
    else:
        profit_factor = (win_sum / abs(loss_sum)).quantize(Decimal("0.0001"))

    equity_curve, max_drawdown = _drawdown(closed, starting_equity=starting_equity)
    max_drawdown_pct = None
    if starting_equity is not None and closed:
        max_drawdown_pct = (max_drawdown / starting_equity * Decimal("100")).quantize(Decimal("0.01"))
    elif starting_equity is not None and not closed:
        max_drawdown_pct = ZERO

    count = len(closed)
    return PerformanceReport(
        mode="PAPER",
        closed_trades=count,
        open_trades_excluded=open_excluded,
        winning_trades=len(wins),
        losing_trades=len(losses),
        breakeven_trades=len(breakevens),
        win_rate=None if count == 0 else (Decimal(len(wins)) / Decimal(count)).quantize(Decimal("0.0001")),
        average_win=None if not wins else (win_sum / Decimal(len(wins))).quantize(Decimal("0.01")),
        average_loss=None if not losses else (loss_sum / Decimal(len(losses))).quantize(Decimal("0.01")),
        largest_winner=None if not wins else max(wins),
        largest_loser=None if not losses else min(losses),
        total_gross_pnl=total_gross,
        total_charges=total_costs,
        total_net_pnl=total_net,
        average_net_pnl=None if count == 0 else (total_net / Decimal(count)).quantize(Decimal("0.01")),
        profit_factor=profit_factor,
        equity_curve=equity_curve,
        max_drawdown=max_drawdown,
        max_drawdown_pct=max_drawdown_pct,
        starting_equity=starting_equity,
    )


def format_performance_report(report: PerformanceReport) -> list[str]:
    """Operator lines for the analytics command."""
    lines = [
        "report=PAPER_PERFORMANCE",
        "execution_mode=PAPER",
        "autonomous_execution=disabled",
        "orders_placed=0",
        f"closed_trades={report.closed_trades}",
        f"open_trades_excluded={report.open_trades_excluded}",
        f"winning_trades={report.winning_trades}",
        f"losing_trades={report.losing_trades}",
        f"breakeven_trades={report.breakeven_trades}",
        f"win_rate={_rate(report.win_rate)}",
        f"average_win={_money(report.average_win)}",
        f"average_loss={_money(report.average_loss)}",
        f"largest_winner={_money(report.largest_winner)}",
        f"largest_loser={_money(report.largest_loser)}",
        f"total_gross_pnl={report.total_gross_pnl}",
        f"total_charges={report.total_charges}",
        f"total_net_pnl={report.total_net_pnl}",
        f"average_net_pnl={_money(report.average_net_pnl)}",
        f"profit_factor={_factor(report.profit_factor)}",
        f"max_drawdown={report.max_drawdown}",
        f"max_drawdown_pct={_pct(report.max_drawdown_pct)}",
        f"starting_equity={_money(report.starting_equity)}",
        f"equity_points={len(report.equity_curve)}",
    ]
    for index, point in enumerate(report.equity_curve, start=1):
        lines.append(
            f"equity_point={index} trade_id={point.trade_id} "
            f"exit_time={point.exit_time.isoformat()} "
            f"net_pnl={point.net_pnl} equity={point.equity}"
        )
    return lines


def _closed_trade(trade: dict[str, Any]) -> _ClosedTrade:
    trade_id = trade.get("trade_id")
    if not isinstance(trade_id, str) or not trade_id:
        raise AnalyticsError("closed trade is missing trade_id")
    exit_raw = trade.get("exit_time")
    if not isinstance(exit_raw, str) or not exit_raw:
        raise AnalyticsError(f"{trade_id}: closed trade is missing exit_time")
    try:
        exit_time = datetime.fromisoformat(exit_raw)
    except ValueError as error:
        raise AnalyticsError(f"{trade_id}: exit_time is not a valid timestamp") from error
    if exit_time.tzinfo is None:
        raise AnalyticsError(f"{trade_id}: exit_time must be timezone-aware")
    return _ClosedTrade(
        trade_id=trade_id,
        exit_time=exit_time,
        gross_pnl=_required_money(trade, "gross_pnl", trade_id),
        costs=_required_money(trade, "costs", trade_id),
        net_pnl=_required_money(trade, "net_pnl", trade_id),
    )


def _required_money(trade: dict[str, Any], field: str, trade_id: str) -> Decimal:
    raw = trade.get(field)
    if raw is None or raw == "":
        raise AnalyticsError(f"{trade_id}: closed trade is missing {field}")
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError) as error:
        raise AnalyticsError(f"{trade_id}: {field} is not a valid decimal") from error
    if not value.is_finite():
        raise AnalyticsError(f"{trade_id}: {field} is not a finite decimal")
    return value


def _closed_sort_key(row: _ClosedTrade) -> tuple[datetime, str]:
    """Chronological realized equity. Equal exit times break ties by trade_id."""
    return row.exit_time, row.trade_id


def _drawdown(
    closed: Sequence[_ClosedTrade],
    *,
    starting_equity: Decimal | None,
) -> tuple[tuple[EquityPoint, ...], Decimal]:
    """Peak-to-trough drawdown on the realized net-P&L equity curve.

    When starting_equity is omitted, the curve begins at zero realized P&L.
    That zero is not treated as starting capital for percentage drawdown.
    """
    equity = ZERO if starting_equity is None else starting_equity
    peak = equity
    max_drawdown = ZERO
    points: list[EquityPoint] = []
    for row in closed:
        equity = equity + row.net_pnl
        if equity > peak:
            peak = equity
        drawdown = peak - equity
        if drawdown > max_drawdown:
            max_drawdown = drawdown
        points.append(
            EquityPoint(
                trade_id=row.trade_id,
                exit_time=row.exit_time,
                net_pnl=row.net_pnl,
                equity=equity,
            )
        )
    return tuple(points), max_drawdown


def _money(value: Decimal | None) -> str:
    return "none" if value is None else str(value)


def _rate(value: Decimal | None) -> str:
    return "none" if value is None else str(value)


def _factor(value: Decimal | None) -> str:
    return "undefined" if value is None else str(value)


def _pct(value: Decimal | None) -> str:
    return "unavailable" if value is None else str(value)
