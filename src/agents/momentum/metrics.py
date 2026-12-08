"""Deterministic momentum metrics.

percentage_change = (latest_close - previous_session_close) / previous_session_close * 100
change_from_open = (latest_close - session_open) / session_open * 100
latest_candle_return = (latest_close - latest_open) / latest_open * 100
relative_strength = stock percentage_change - benchmark percentage_change
relative_volume = current interval volume / median of prior interval volumes
approximate_turnover = sum(close * volume) over completed candles in the interval

A missing input stays None. No benchmark level or volume median is invented.
"""

from decimal import Decimal

from src.agents.momentum.models import (
    DIRECTION_NEGATIVE,
    DIRECTION_NEUTRAL,
    DIRECTION_POSITIVE,
    DIRECTION_UNAVAILABLE,
    WARNING_BENCHMARK,
    WARNING_BENCHMARK_SESSION,
    WARNING_LATEST_PRICE,
    WARNING_RELATIVE_STRENGTH,
    WARNING_RELATIVE_VOLUME,
    WARNING_SESSION_OPEN,
    WARNING_VOLUME_HISTORY,
    freeze_warnings,
)


def percentage_change(current, base):
    """Percent change from base to current. None when either price is missing."""
    if current is None or base is None or base <= 0 or current <= 0:
        return None
    return (current - base) / base * Decimal("100")


def direction_of(change):
    if change is None:
        return DIRECTION_UNAVAILABLE
    if change > 0:
        return DIRECTION_POSITIVE
    if change < 0:
        return DIRECTION_NEGATIVE
    return DIRECTION_NEUTRAL


def median(values):
    """Median of a non-empty sequence. Even counts use the mean of the two middle values."""
    ordered = sorted(Decimal(value) for value in values)
    count = len(ordered)
    middle = count // 2
    if count % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / Decimal("2")


def relative_strength(stock_change, benchmark_change):
    if stock_change is None or benchmark_change is None:
        return None
    return stock_change - benchmark_change


def relative_volume(current_volume, historical_volumes, required_sessions):
    """Current interval volume divided by the median of enough prior sessions."""
    if current_volume is None or len(historical_volumes) < required_sessions:
        return None
    sample = historical_volumes[:required_sessions]
    if any(volume < 0 for volume in sample):
        return None
    midpoint = median(sample)
    if midpoint == 0:
        return None
    return Decimal(current_volume) / midpoint


def metrics_for_snapshot(snapshot, benchmark, required_sessions):
    """Combine a symbol snapshot with the benchmark snapshot."""
    warnings = set(snapshot.warnings)
    change = percentage_change(snapshot.latest_close, snapshot.previous_close)
    opened = percentage_change(snapshot.latest_close, snapshot.session_open)
    candle = percentage_change(snapshot.latest_close, snapshot.latest_open)
    if snapshot.latest_close is None:
        warnings.add(WARNING_LATEST_PRICE)
    if snapshot.session_open is None:
        warnings.add(WARNING_SESSION_OPEN)

    benchmark_change = None
    if benchmark is None or benchmark.latest_close is None or benchmark.previous_close is None:
        warnings.add(WARNING_BENCHMARK)
        warnings.add(WARNING_RELATIVE_STRENGTH)
    elif (
        snapshot.previous_session is not None
        and benchmark.previous_session is not None
        and snapshot.previous_session != benchmark.previous_session
    ):
        warnings.add(WARNING_BENCHMARK_SESSION)
        warnings.add(WARNING_RELATIVE_STRENGTH)
    else:
        benchmark_change = percentage_change(
            benchmark.latest_close,
            benchmark.previous_close,
        )
        if benchmark_change is None or change is None:
            warnings.add(WARNING_RELATIVE_STRENGTH)
    strength = relative_strength(change, benchmark_change)

    history_count = len(snapshot.historical_cumulative_volumes)
    if snapshot.cumulative_volume is None or history_count < required_sessions:
        warnings.add(WARNING_RELATIVE_VOLUME)
        if history_count < required_sessions:
            warnings.add(WARNING_VOLUME_HISTORY)
        volume_ratio = None
    else:
        volume_ratio = relative_volume(
            snapshot.cumulative_volume,
            snapshot.historical_cumulative_volumes,
            required_sessions,
        )
        if volume_ratio is None:
            warnings.add(WARNING_RELATIVE_VOLUME)

    return {
        "direction": direction_of(change),
        "percentage_change": change,
        "change_from_open": opened,
        "latest_candle_return": candle,
        "relative_strength": strength,
        "relative_volume": volume_ratio,
        "approximate_turnover": snapshot.approximate_turnover,
        "warnings": freeze_warnings(warnings),
        "benchmark_percentage_change": benchmark_change,
    }
