"""Benchmark metrics using the scanner's previous-close convention."""

from src.agents.momentum.metrics import direction_of, percentage_change
from src.agents.momentum.models import DIRECTION_UNAVAILABLE
from src.agents.market_sentiment.models import (
    BENCHMARK_AVAILABLE,
    BENCHMARK_UNAVAILABLE,
    BenchmarkAssessment,
)


def assess_benchmark(snapshot):
    """Previous-close change, open change, and latest completed candle return.

    Direction follows the previous-close change. A green last candle does
    not create a direction when that change is missing or zero.
    """
    previous_close_change = percentage_change(
        snapshot.latest_close,
        snapshot.previous_close,
    )
    change_from_open = percentage_change(snapshot.latest_close, snapshot.session_open)
    latest_candle_return = percentage_change(snapshot.latest_close, snapshot.latest_open)
    if previous_close_change is None:
        status = BENCHMARK_UNAVAILABLE
        direction = DIRECTION_UNAVAILABLE
    else:
        status = BENCHMARK_AVAILABLE
        direction = direction_of(previous_close_change)
    return BenchmarkAssessment(
        symbol=snapshot.symbol,
        status=status,
        previous_close_change=previous_close_change,
        change_from_open=change_from_open,
        latest_candle_return=latest_candle_return,
        direction=direction,
        latest_completed_timestamp=snapshot.latest_timestamp,
        previous_session=snapshot.previous_session,
        warnings=snapshot.warnings,
    )
