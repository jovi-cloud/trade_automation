"""Performance metrics and deterministic result fingerprinting."""

from decimal import Decimal
from typing import Sequence

from src.backtest.models import PerformanceMetrics, SessionResult, TradeRecord, _hash_payload


def compute_performance_metrics(
    *,
    trades: Sequence[TradeRecord],
    sessions: Sequence[SessionResult],
) -> PerformanceMetrics:
    """Compute trade-level and session-level backtest performance metrics."""
    n = len(trades)
    eligible_sessions = sum(1 for s in sessions if s.excluded_reason is None)

    wins = [t for t in trades if t.net_points > 0]
    losses = [t for t in trades if t.net_points < 0]
    breakevens = [t for t in trades if t.net_points == 0]

    gross_total = sum((t.gross_points for t in trades), Decimal("0"))
    net_total = sum((t.net_points for t in trades), Decimal("0"))
    costs_total = sum(
        (t.entry_cost_points + t.exit_cost_points + t.slippage_points for t in trades),
        Decimal("0"),
    )
    r_total = sum((t.r_multiple for t in trades), Decimal("0"))

    win_rate = Decimal(len(wins)) / Decimal(n) if n > 0 else Decimal("0")
    avg_win = sum((t.net_points for t in wins), Decimal("0")) / Decimal(len(wins)) if wins else Decimal("0")
    avg_loss = sum((t.net_points for t in losses), Decimal("0")) / Decimal(len(losses)) if losses else Decimal("0")
    expectancy_pts = net_total / Decimal(n) if n > 0 else Decimal("0")
    expectancy_r = r_total / Decimal(n) if n > 0 else Decimal("0")

    gross_wins = sum((t.net_points for t in wins), Decimal("0"))
    gross_losses_abs = abs(sum((t.net_points for t in losses), Decimal("0")))
    profit_factor = (gross_wins / gross_losses_abs) if gross_losses_abs > 0 else None

    # Max drawdown (points and R) and max consecutive losses
    cum_pts = Decimal("0")
    peak_pts = Decimal("0")
    max_dd_pts = Decimal("0")

    cum_r = Decimal("0")
    peak_r = Decimal("0")
    max_dd_r = Decimal("0")

    cur_loss_streak = 0
    max_loss_streak = 0
    conflicts = 0

    for t in trades:
        cum_pts += t.net_points
        if cum_pts > peak_pts:
            peak_pts = cum_pts
        dd_pts = peak_pts - cum_pts
        if dd_pts > max_dd_pts:
            max_dd_pts = dd_pts

        cum_r += t.r_multiple
        if cum_r > peak_r:
            peak_r = cum_r
        dd_r = peak_r - cum_r
        if dd_r > max_dd_r:
            max_dd_r = dd_r

        if t.net_points < 0:
            cur_loss_streak += 1
            if cur_loss_streak > max_loss_streak:
                max_loss_streak = cur_loss_streak
        else:
            cur_loss_streak = 0

        if t.same_bar_conflict:
            conflicts += 1

    return PerformanceMetrics(
        trade_count=n,
        session_count=len(sessions),
        eligible_session_count=eligible_sessions,
        win_count=len(wins),
        loss_count=len(losses),
        breakeven_count=len(breakevens),
        win_rate=win_rate,
        gross_points=gross_total,
        net_points=net_total,
        total_costs_points=costs_total,
        avg_win_points=avg_win,
        avg_loss_points=avg_loss,
        expectancy_points=expectancy_pts,
        expectancy_r=expectancy_r,
        max_drawdown_points=max_dd_pts,
        max_drawdown_r=max_dd_r,
        profit_factor=profit_factor,
        max_consecutive_losses=max_loss_streak,
        same_bar_conflict_count=conflicts,
    )


def compute_result_fingerprint(
    *,
    config_hash: str,
    dataset_5m_sha256: str,
    dataset_1m_sha256: str,
    trades: Sequence[TradeRecord],
) -> str:
    """Compute a deterministic SHA-256 fingerprint for a backtest run."""
    return _hash_payload(
        {
            "config_hash": config_hash,
            "dataset_5m_sha256": dataset_5m_sha256,
            "dataset_1m_sha256": dataset_1m_sha256,
            "trades": [t.canonical_dict() for t in trades],
        }
    )
