"""Daily and multi-day NIFTY index-point shadow performance reporter (L10.4).

Every figure is in INDEX POINTS. These are not rupee profits: no rupee
brokerage, STT, exchange, or GST charges are applied, and no lot size or
contract multiplier is used.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Iterable

from src.paper_trading.instrument import to_display
from src.paper_trading.models import UNIT_INDEX_POINTS, PaperRejection, PaperTradeResult

POINTS_DISCLAIMER = (
    "All figures are NIFTY INDEX POINTS, not rupees. No rupee brokerage, "
    "STT, exchange, or GST charges are applied. Shadow trades only: no orders are placed."
)

ZERO = Decimal("0")


@dataclass(frozen=True)
class PointsPerformanceReport:
    session_date: date | None
    trades: int
    wins: int
    losses: int
    breakevens: int
    gross_points: Decimal
    cost_points: Decimal
    net_points: Decimal
    win_rate: Decimal | None
    expectancy_net_points: Decimal | None
    max_drawdown_points: Decimal
    rejections_by_reason: dict[str, int] = field(default_factory=dict)
    unit: str = UNIT_INDEX_POINTS
    disclaimer: str = POINTS_DISCLAIMER


def build_points_report(
    results: Iterable[PaperTradeResult],
    rejections: Iterable[PaperRejection] = (),
    *,
    session_date: date | None = None,
) -> PointsPerformanceReport:
    """Summarise closed shadow trades in index points. Results are taken in entry order."""
    ordered = sorted(results, key=lambda r: r.entry_time)
    trades = len(ordered)

    wins = sum(1 for r in ordered if r.net_points > ZERO)
    losses = sum(1 for r in ordered if r.net_points < ZERO)
    breakevens = trades - wins - losses

    gross = sum((r.gross_points for r in ordered), ZERO)
    costs = sum((r.cost_points for r in ordered), ZERO)
    net = sum((r.net_points for r in ordered), ZERO)

    running = ZERO
    peak = ZERO
    max_drawdown = ZERO
    for r in ordered:
        running += r.net_points
        peak = max(peak, running)
        max_drawdown = max(max_drawdown, peak - running)

    rejection_counts = Counter(rej.reason for rej in rejections)

    return PointsPerformanceReport(
        session_date=session_date,
        trades=trades,
        wins=wins,
        losses=losses,
        breakevens=breakevens,
        gross_points=gross,
        cost_points=costs,
        net_points=net,
        win_rate=(Decimal(wins) / Decimal(trades)) if trades else None,
        expectancy_net_points=(net / Decimal(trades)) if trades else None,
        max_drawdown_points=max_drawdown,
        rejections_by_reason=dict(sorted(rejection_counts.items())),
    )


def format_points_report(report: PointsPerformanceReport) -> str:
    """Render a plain-text report. Every money-like figure is labelled as points."""
    scope = report.session_date.isoformat() if report.session_date else "multi-day"
    win_rate = f"{report.win_rate * 100:.1f}%" if report.win_rate is not None else "n/a"
    expectancy = (
        f"{report.expectancy_net_points:+.2f} pts" if report.expectancy_net_points is not None else "n/a"
    )
    lines = [
        f"{to_display()} shadow paper report ({scope}) - unit: {report.unit}",
        f"  Trades: {report.trades} (wins {report.wins}, losses {report.losses}, breakeven {report.breakevens})",
        f"  Gross: {report.gross_points:+.2f} pts",
        f"  Costs: {report.cost_points:.2f} pts",
        f"  Net: {report.net_points:+.2f} pts",
        f"  Win rate: {win_rate}",
        f"  Expectancy per trade (net): {expectancy}",
        f"  Max drawdown (net): {report.max_drawdown_points:.2f} pts",
    ]
    if report.rejections_by_reason:
        rejected = ", ".join(f"{k}={v}" for k, v in report.rejections_by_reason.items())
        lines.append(f"  Rejected signals: {rejected}")
    lines.append(f"  {report.disclaimer}")
    return "\n".join(lines)
