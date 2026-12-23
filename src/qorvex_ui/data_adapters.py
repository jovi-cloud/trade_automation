"""Read-only data adapters for PySide6 charts and analytics (no fabricated prices or P&L)."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence
from zoneinfo import ZoneInfo

from src.desk_ops.analytics import (
    AnalyticsError,
    EquityPoint,
    PerformanceReport,
    analyze_sqlite_journal,
    analyze_trades,
)
from src.desktop_app.models import DATA_SOURCE_READ_ONLY, PerformanceSnapshot
from src.options_paper.sqlite_repository import PaperJournalError, SqliteOptionsPaperRepository

IST = ZoneInfo("Asia/Kolkata")


def load_completed_bar_closes(project_root: Path, timeframe: str = "1m") -> list[float]:
    """Read genuine NIFTY closes from config/operator/completed_bars.json if present."""
    bars_path = project_root / "config" / "operator" / "completed_bars.json"
    if not bars_path.exists():
        return []
    try:
        payload = json.loads(bars_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    raw_bars = payload.get("bars") if isinstance(payload, dict) else payload
    if not isinstance(raw_bars, list):
        return []
    closes: list[float] = []
    for item in raw_bars:
        if not isinstance(item, dict):
            continue
        tf = item.get("timeframe")
        if tf and str(tf) != timeframe:
            continue
        raw_close = item.get("close")
        if raw_close is None:
            continue
        try:
            closes.append(float(str(raw_close)))
        except ValueError:
            continue
    return closes


def aggregate_daily_net_pnl(equity_curve: Sequence[EquityPoint]) -> list[tuple[str, float]]:
    """Aggregate closed-trade net P&L by IST trading date, sorted chronologically."""
    if not equity_curve:
        return []
    totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    for pt in equity_curve:
        dt = pt.exit_time
        ist_dt = dt.replace(tzinfo=IST) if dt.tzinfo is None else dt.astimezone(IST)
        date_key = ist_dt.date().isoformat()
        totals[date_key] += Decimal(str(pt.net_pnl))
    return [(day, float(totals[day])) for day in sorted(totals.keys())]


def load_equity_curve_points(journal_path: Path | None) -> list[float]:
    """Read cumulative net P&L points from the authoritative SQLite paper journal."""
    eq, _, _ = load_analytics_series(journal_path)
    return eq


def load_analytics_series(
    journal_path: Path | None,
) -> tuple[list[float], list[str], list[float]]:
    """Return (equity_points, ist_dates, daily_net_pnl_values) from SQLite paper journal."""
    if journal_path is None or not journal_path.exists():
        return [], [], []
    try:
        report = analyze_sqlite_journal(journal_path)
    except (PaperJournalError, AnalyticsError, Exception):  # noqa: BLE001
        return [], [], []
    equity = [float(pt.equity) for pt in report.equity_curve]
    daily = aggregate_daily_net_pnl(report.equity_curve)
    dates = [d for d, _ in daily]
    daily_pnls = [v for _, v in daily]
    return equity, dates, daily_pnls


def _report_to_snapshot(report: PerformanceReport, period_label: str) -> PerformanceSnapshot:
    return PerformanceSnapshot(
        refreshed_at=datetime.now(IST),
        mode=report.mode,
        period_label=period_label,
        closed_trades=report.closed_trades,
        open_trades_excluded=report.open_trades_excluded,
        winning_trades=report.winning_trades,
        losing_trades=report.losing_trades,
        breakeven_trades=report.breakeven_trades,
        win_rate=(
            f"{(report.win_rate * Decimal('100')).quantize(Decimal('0.01'))}%"
            if report.win_rate is not None
            else "NOT AVAILABLE"
        ),
        total_gross_pnl=str(report.total_gross_pnl),
        total_charges=str(report.total_charges),
        total_net_pnl=str(report.total_net_pnl),
        average_win=str(report.average_win) if report.average_win is not None else "NOT AVAILABLE",
        average_loss=str(report.average_loss) if report.average_loss is not None else "NOT AVAILABLE",
        largest_winner=str(report.largest_winner) if report.largest_winner is not None else "NOT AVAILABLE",
        largest_loser=str(report.largest_loser) if report.largest_loser is not None else "NOT AVAILABLE",
        max_drawdown=str(report.max_drawdown),
        profit_factor=str(report.profit_factor) if report.profit_factor is not None else "NOT AVAILABLE",
        data_source=DATA_SOURCE_READ_ONLY,
        error=None,
    )


def load_filtered_performance_analytics(
    journal_path: Path | None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[PerformanceSnapshot | None, list[float], list[str], list[float], str | None]:
    """Compute PAPER analytics filtered by inclusive IST trading dates without mutating SQLite."""
    s_raw = (start_date or "").strip()
    e_raw = (end_date or "").strip()
    s_date: date | None = None
    e_date: date | None = None
    try:
        if s_raw:
            s_date = date.fromisoformat(s_raw)
        if e_raw:
            e_date = date.fromisoformat(e_raw)
    except ValueError:
        return None, [], [], [], "Dates must use YYYY-MM-DD format."
    if s_date is not None and e_date is not None and s_date > e_date:
        return None, [], [], [], "Start date must be on or before end date."

    if journal_path is None or not journal_path.exists():
        return None, [], [], [], "PAPER SQLite journal file is not available."

    if s_date is None and e_date is None:
        try:
            report = analyze_sqlite_journal(journal_path)
        except (PaperJournalError, AnalyticsError, Exception) as exc:  # noqa: BLE001
            return None, [], [], [], f"{type(exc).__name__}: {exc}"
        equity = [float(pt.equity) for pt in report.equity_curve]
        daily = aggregate_daily_net_pnl(report.equity_curve)
        period = "PAPER-only (all closed trades)" if report.closed_trades > 0 else "PAPER-only (no closed trades)"
        return _report_to_snapshot(report, period), equity, [d for d, _ in daily], [v for _, v in daily], None

    repo = SqliteOptionsPaperRepository(journal_path)
    try:
        trades = repo.list_trades()
    except (PaperJournalError, Exception) as exc:  # noqa: BLE001
        return None, [], [], [], f"{type(exc).__name__}: {exc}"
    finally:
        repo.close()

    filtered: list[dict[str, Any]] = []
    for t in trades:
        if t.get("status") != "CLOSED":
            continue
        exit_raw = t.get("exit_time")
        if not isinstance(exit_raw, str) or not exit_raw:
            continue
        try:
            dt = datetime.fromisoformat(exit_raw)
        except ValueError:
            continue
        ist_day = (dt.replace(tzinfo=IST) if dt.tzinfo is None else dt.astimezone(IST)).date()
        if s_date is not None and ist_day < s_date:
            continue
        if e_date is not None and ist_day > e_date:
            continue
        filtered.append(t)

    try:
        report = analyze_trades(filtered)
    except (AnalyticsError, Exception) as exc:  # noqa: BLE001
        return None, [], [], [], f"{type(exc).__name__}: {exc}"

    label_s = s_raw or "beginning"
    label_e = e_raw or "latest"
    period = f"PAPER-only ({label_s} to {label_e})"
    equity = [float(pt.equity) for pt in report.equity_curve]
    daily = aggregate_daily_net_pnl(report.equity_curve)
    return _report_to_snapshot(report, period), equity, [d for d, _ in daily], [v for _, v in daily], None
