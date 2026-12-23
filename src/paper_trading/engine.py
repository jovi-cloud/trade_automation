"""Deterministic NIFTY index-point shadow trade simulator (L10.4).

Rules (all values in index points):
- Signals become actionable at signal_time. Entry is the first 1m bar whose
  open time is at or after signal_time, filled at that bar's open plus
  adverse slippage.
- Stop and target are placed at fixed point distances from the fill price.
- Exits are checked bar by bar on 1m bars, starting with the entry bar.
  - A gap through the stop or target fills at the bar open (GAP_STOP / GAP_TARGET).
  - If stop and target are both touched in one bar, the stop is assumed first.
- Every exit pays adverse slippage. Costs are charged once per round trip.
- Any open trade is closed at the first bar whose time is >= eod_cutoff
  (at that bar's open). If the data ends first, it is closed at the last close.
- The simulator holds at most one position per session and at most
  max_trades_per_day entries.

Nothing here places orders. Nothing here converts points into rupees.
"""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Sequence

from src.backtest.costs import PointCostModel
from src.market_data.models import MarketBar
from src.paper_trading.errors import InvalidPaperSignalError
from src.paper_trading.instrument import require_canonical
from src.paper_trading.models import (
    DEFAULT_EOD_CUTOFF,
    DIRECTION_LONG,
    EXIT_DATA_END,
    EXIT_EOD,
    EXIT_GAP_STOP,
    EXIT_GAP_TARGET,
    EXIT_STOP,
    EXIT_TARGET,
    IST,
    REJECT_AFTER_EOD_CUTOFF,
    REJECT_ENTRY_OPEN_BEYOND_STOP,
    REJECT_MAX_TRADES_PER_DAY,
    REJECT_NO_ENTRY_BAR,
    REJECT_POSITION_OPEN,
    REJECT_SESSION_MISMATCH,
    PaperRejection,
    PaperSignal,
    PaperTradeResult,
)


def _ist(timestamp: datetime) -> datetime:
    return timestamp.astimezone(IST)


def _require_complete_bars(bars: Sequence[MarketBar]) -> None:
    """Refuse forming candles and bars of any other instrument.

    A fill or exit on an incomplete bar would use unconfirmed prices. A bar for
    another instrument would produce P&L for the wrong series.
    """
    for bar in bars:
        require_canonical(bar.symbol, bar.exchange, context="bar")
        if not bar.is_complete:
            raise InvalidPaperSignalError(
                f"incomplete bar at {bar.timestamp.isoformat()} cannot be used for simulation"
            )


def _entry_fill(price: Decimal, direction: str, slippage: Decimal) -> Decimal:
    return price + slippage if direction == DIRECTION_LONG else price - slippage


def _exit_fill(price: Decimal, direction: str, slippage: Decimal) -> Decimal:
    return price - slippage if direction == DIRECTION_LONG else price + slippage


def _check_exit_on_bar(
    bar: MarketBar, direction: str, stop: Decimal, target: Decimal
) -> tuple[Decimal | None, str | None, bool]:
    """Return (raw_exit_price, reason, same_bar_conflict) or (None, None, False)."""
    if direction == DIRECTION_LONG:
        if bar.open <= stop:
            return bar.open, EXIT_GAP_STOP, False
        if bar.open >= target:
            return bar.open, EXIT_GAP_TARGET, False
        hit_stop = bar.low <= stop
        hit_target = bar.high >= target
    else:
        if bar.open >= stop:
            return bar.open, EXIT_GAP_STOP, False
        if bar.open <= target:
            return bar.open, EXIT_GAP_TARGET, False
        hit_stop = bar.high >= stop
        hit_target = bar.low <= target

    if hit_stop and hit_target:
        return stop, EXIT_STOP, True  # conservative: stop assumed first
    if hit_stop:
        return stop, EXIT_STOP, False
    if hit_target:
        return target, EXIT_TARGET, False
    return None, None, False


def simulate_paper_trade(
    signal: PaperSignal,
    bars_1m: Sequence[MarketBar],
    cost_model: PointCostModel,
    eod_cutoff: time = DEFAULT_EOD_CUTOFF,
) -> tuple[PaperTradeResult | None, str | None]:
    """Simulate one signal. Return (result, None) or (None, rejection_reason)."""
    _require_complete_bars(bars_1m)
    signal_ist = signal.signal_time.astimezone(IST)

    entry_index = None
    for index, bar in enumerate(bars_1m):
        if _ist(bar.timestamp) >= signal_ist:
            entry_index = index
            break
    if entry_index is None:
        return None, REJECT_NO_ENTRY_BAR

    entry_bar = bars_1m[entry_index]
    entry_ist = _ist(entry_bar.timestamp)
    if entry_ist.time() >= eod_cutoff:
        return None, REJECT_AFTER_EOD_CUTOFF

    direction = signal.direction
    slippage = cost_model.slippage_per_side
    entry_price = _entry_fill(entry_bar.open, direction, slippage)
    if direction == DIRECTION_LONG:
        stop = entry_price - signal.stop_distance_points
        target = entry_price + signal.target_distance_points
        if entry_bar.open <= stop:
            return None, REJECT_ENTRY_OPEN_BEYOND_STOP
    else:
        stop = entry_price + signal.stop_distance_points
        target = entry_price - signal.target_distance_points
        if entry_bar.open >= stop:
            return None, REJECT_ENTRY_OPEN_BEYOND_STOP

    raw_exit: Decimal
    exit_reason: str
    exit_time: datetime
    conflict = False
    exited = False
    for bar in bars_1m[entry_index:]:
        bar_ist = _ist(bar.timestamp)
        if bar_ist.time() >= eod_cutoff:
            raw_exit, exit_reason, exit_time = bar.open, EXIT_EOD, bar_ist
            exited = True
            break
        price, reason, same_bar = _check_exit_on_bar(bar, direction, stop, target)
        if price is not None:
            raw_exit, exit_reason, exit_time = price, reason, bar_ist
            conflict = same_bar
            exited = True
            break

    if not exited:
        last_bar = bars_1m[-1]
        raw_exit, exit_reason, exit_time = last_bar.close, EXIT_DATA_END, _ist(last_bar.timestamp)

    exit_price = _exit_fill(raw_exit, direction, slippage)
    if direction == DIRECTION_LONG:
        gross = exit_price - entry_price
    else:
        gross = entry_price - exit_price
    cost = cost_model.round_trip_cost_points
    net = gross - cost

    return (
        PaperTradeResult(
            signal_id=signal.signal_id,
            session_date=signal.session_date,
            direction=direction,
            signal_time=signal.signal_time,
            entry_time=entry_ist,
            entry_price=entry_price,
            stop_price=stop,
            target_price=target,
            exit_time=exit_time,
            exit_price=exit_price,
            exit_reason=exit_reason,
            gross_points=gross,
            cost_points=cost,
            net_points=net,
            same_bar_conflict=conflict,
        ),
        None,
    )


def simulate_paper_session(
    *,
    session_date: date,
    signals: Sequence[PaperSignal],
    bars_1m: Sequence[MarketBar],
    cost_model: PointCostModel,
    max_trades_per_day: int = 3,
    eod_cutoff: time = DEFAULT_EOD_CUTOFF,
) -> tuple[list[PaperTradeResult], list[PaperRejection]]:
    """Run signals for one session in time order with one-position and daily-count limits."""
    if max_trades_per_day < 1:
        raise InvalidPaperSignalError("max_trades_per_day must be >= 1")
    _require_complete_bars(bars_1m)
    for previous, current in zip(bars_1m, bars_1m[1:]):
        if _ist(current.timestamp) <= _ist(previous.timestamp):
            raise InvalidPaperSignalError("bars_1m must be strictly increasing in time")

    results: list[PaperTradeResult] = []
    rejections: list[PaperRejection] = []
    position_free_at: datetime | None = None

    def reject(signal: PaperSignal, reason: str) -> None:
        rejections.append(
            PaperRejection(
                signal_id=signal.signal_id,
                session_date=signal.session_date,
                signal_time=signal.signal_time,
                reason=reason,
            )
        )

    for signal in sorted(signals, key=lambda s: s.signal_time):
        if signal.session_date != session_date:
            reject(signal, REJECT_SESSION_MISMATCH)
            continue
        # <= : the prior exit happens inside the bar stamped position_free_at, so an entry
        # stamped at that same bar would use a price from before the exit was known.
        if position_free_at is not None and signal.signal_time <= position_free_at:
            reject(signal, REJECT_POSITION_OPEN)
            continue
        if len(results) >= max_trades_per_day:
            reject(signal, REJECT_MAX_TRADES_PER_DAY)
            continue
        result, reason = simulate_paper_trade(signal, bars_1m, cost_model, eod_cutoff)
        if result is None:
            reject(signal, reason or REJECT_NO_ENTRY_BAR)
            continue
        results.append(result)
        position_free_at = result.exit_time

    return results, rejections
