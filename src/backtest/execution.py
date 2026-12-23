"""Deterministic 1-minute bar-by-bar execution simulator for NIFTY index backtests."""

from datetime import date
from decimal import Decimal
from typing import Sequence

from src.backtest.costs import PointCostModel
from src.backtest.exceptions import BacktestExecutionError
from src.backtest.models import (
    CONFLICT_STOP_FIRST,
    EXIT_EOD,
    EXIT_GAP_STOP,
    EXIT_GAP_TARGET,
    EXIT_STOP,
    EXIT_TARGET,
    SignalEvent,
    SignalRejection,
    TradeRecord,
)
from src.backtest.risk import DailyRiskState
from src.market_data.models import MarketBar
from src.market_data.session import IST
from src.risk.engine import LONG, SHORT


def _apply_slippage_entry(price: Decimal, direction: str, slippage: Decimal) -> Decimal:
    return price + slippage if direction == LONG else price - slippage


def _apply_slippage_exit(price: Decimal, direction: str, slippage: Decimal) -> Decimal:
    return price - slippage if direction == LONG else price + slippage


def _resolve_exit_on_bar(
    *,
    bar_1m: MarketBar,
    direction: str,
    stop_price: Decimal,
    target_price: Decimal,
    conflict_policy: str,
) -> tuple[Decimal | None, str | None, bool]:
    """Check whether stop_price or target_price is hit on bar_1m.

    Gap rules:
    - If bar_1m.open opens beyond stop_price, fill at bar_1m.open (EXIT_GAP_STOP).
    - Else if bar_1m.open opens beyond target_price, fill at bar_1m.open (EXIT_GAP_TARGET).

    Same-bar conflict rule (both stop and target touched within bar_1m):
    - Under CONFLICT_STOP_FIRST, conservatively fill at stop_price and flag same_bar_conflict=True.
    """
    if direction == LONG:
        if bar_1m.open <= stop_price:
            return bar_1m.open, EXIT_GAP_STOP, False
        if bar_1m.open >= target_price:
            return bar_1m.open, EXIT_GAP_TARGET, False
        hit_stop = bar_1m.low <= stop_price
        hit_target = bar_1m.high >= target_price
    else:
        if bar_1m.open >= stop_price:
            return bar_1m.open, EXIT_GAP_STOP, False
        if bar_1m.open <= target_price:
            return bar_1m.open, EXIT_GAP_TARGET, False
        hit_stop = bar_1m.high >= stop_price
        hit_target = bar_1m.low <= target_price

    if hit_stop and hit_target:
        if conflict_policy == CONFLICT_STOP_FIRST:
            return stop_price, EXIT_STOP, True
        raise BacktestExecutionError(f"Unsupported conflict_policy: {conflict_policy!r}")
    if hit_stop:
        return stop_price, EXIT_STOP, False
    if hit_target:
        return target_price, EXIT_TARGET, False
    return None, None, False


def simulate_session_trades(
    *,
    session_date: date,
    bars_1m: Sequence[MarketBar],
    signals: Sequence[SignalEvent],
    risk_state: DailyRiskState,
    cost_model: PointCostModel,
    conflict_policy: str = CONFLICT_STOP_FIRST,
    allow_same_bar_exit_on_entry: bool = True,
    trade_counter_start: int = 1,
) -> tuple[tuple[TradeRecord, ...], tuple[SignalRejection, ...]]:
    """Simulate a single trading session using 5m signals and 1m execution bars."""
    ordered_signals = sorted(signals, key=lambda s: s.signal_complete_time)
    trades: list[TradeRecord] = []
    rejections: list[SignalRejection] = []

    sig_idx = 0
    open_pos: dict | None = None
    trade_seq = trade_counter_start

    for bar_1m in bars_1m:
        ts_ist = bar_1m.timestamp.astimezone(IST)
        clock = ts_ist.time()

        # 1. Reject any signals that became actionable before or at this bar if they cannot enter
        while sig_idx < len(ordered_signals) and ordered_signals[sig_idx].signal_complete_time <= ts_ist:
            sig = ordered_signals[sig_idx]
            sig_idx += 1

            if open_pos is not None:
                rejections.append(
                    SignalRejection(
                        signal_id=sig.signal_id,
                        session_date=session_date,
                        signal_time=sig.signal_time,
                        reason="position_already_open",
                    )
                )
                continue

            allowed, reason = risk_state.can_enter(clock)
            if not allowed:
                rejections.append(
                    SignalRejection(
                        signal_id=sig.signal_id,
                        session_date=session_date,
                        signal_time=sig.signal_time,
                        reason=reason or "risk_rejected",
                    )
                )
                continue

            # Reject if entry bar already gaps past stop_price
            if (sig.direction == LONG and bar_1m.open <= sig.stop_price) or (
                sig.direction == SHORT and bar_1m.open >= sig.stop_price
            ):
                rejections.append(
                    SignalRejection(
                        signal_id=sig.signal_id,
                        session_date=session_date,
                        signal_time=sig.signal_time,
                        reason="entry_open_beyond_stop",
                    )
                )
                continue

            fill_entry = _apply_slippage_entry(bar_1m.open, sig.direction, cost_model.slippage_per_side)
            open_pos = {
                "signal": sig,
                "entry_time": ts_ist,
                "entry_price": fill_entry,
                "raw_entry_open": bar_1m.open,
                "just_entered": True,
            }

        # 2. Manage open position (stop, target, or EOD liquidation at eod_cutoff)
        if open_pos is None:
            continue

        sig = open_pos["signal"]
        exit_raw_price = None
        exit_reason = None
        same_bar_conflict = False

        if clock >= risk_state.eod_cutoff:
            exit_raw_price = bar_1m.open
            exit_reason = EXIT_EOD
        elif not open_pos["just_entered"] or allow_same_bar_exit_on_entry:
            exit_raw_price, exit_reason, same_bar_conflict = _resolve_exit_on_bar(
                bar_1m=bar_1m,
                direction=sig.direction,
                stop_price=sig.stop_price,
                target_price=sig.target_price,
                conflict_policy=conflict_policy,
            )

        open_pos["just_entered"] = False

        if exit_raw_price is not None and exit_reason is not None:
            fill_exit = _apply_slippage_exit(exit_raw_price, sig.direction, cost_model.slippage_per_side)
            if sig.direction == LONG:
                gross = exit_raw_price - open_pos["raw_entry_open"]
                net_before_comm = fill_exit - open_pos["entry_price"]
            else:
                gross = open_pos["raw_entry_open"] - exit_raw_price
                net_before_comm = open_pos["entry_price"] - fill_exit

            slippage_total = cost_model.round_trip_slippage_points
            net = net_before_comm - cost_model.round_trip_cost_points
            r_mult = net / sig.initial_risk_points

            trade = TradeRecord(
                trade_id=f"trd_{session_date.strftime('%Y%m%d')}_{trade_seq:04d}",
                hypothesis_id=sig.hypothesis_id,
                session_date=session_date,
                direction=sig.direction,
                signal_time=sig.signal_time,
                signal_complete_time=sig.signal_complete_time,
                entry_time=open_pos["entry_time"],
                entry_price=open_pos["entry_price"],
                exit_time=ts_ist,
                exit_price=fill_exit,
                stop_price=sig.stop_price,
                target_price=sig.target_price,
                initial_risk_points=sig.initial_risk_points,
                exit_reason=exit_reason,
                gross_points=gross,
                entry_cost_points=cost_model.cost_per_side,
                exit_cost_points=cost_model.cost_per_side,
                slippage_points=slippage_total,
                net_points=net,
                r_multiple=r_mult,
                same_bar_conflict=same_bar_conflict,
                rupee_costs=cost_model.to_trade_costs(Decimal("1")),
            )
            trades.append(trade)
            risk_state.record_trade(trade)
            trade_seq += 1
            open_pos = None

    # Reject any remaining unconsumed signals after session end
    while sig_idx < len(ordered_signals):
        sig = ordered_signals[sig_idx]
        sig_idx += 1
        rejections.append(
            SignalRejection(
                signal_id=sig.signal_id,
                session_date=session_date,
                signal_time=sig.signal_time,
                reason="no_eligible_entry_bar_before_eod",
            )
        )

    if open_pos is not None:
        raise BacktestExecutionError(f"Open position remained unliquidated at end of {session_date}")

    return tuple(trades), tuple(rejections)
