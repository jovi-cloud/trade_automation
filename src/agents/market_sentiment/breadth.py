"""Advance/decline breadth for eligible NSE F&O names.

A stock is advancing, declining, or neutral from the same previous-close
percentage change the momentum scanner uses. Names without that comparison
are excluded from the denominator.
"""

from decimal import Decimal

from src.agents.momentum.metrics import direction_of, percentage_change
from src.agents.momentum.models import (
    DIRECTION_NEGATIVE,
    DIRECTION_NEUTRAL,
    DIRECTION_POSITIVE,
    freeze_warnings,
)
from src.agents.momentum.prepare import build_snapshot
from src.agents.market_sentiment.models import BreadthAssessment


def _percent(count, total):
    if total == 0:
        return None
    return Decimal(count) / Decimal(total) * Decimal("100")


def assess_breadth(universe, visible, dropped, as_of, config, *, previous_closes=None):
    """Count directions. Invalid or incomplete names are excluded, not invented."""
    advancing = 0
    declining = 0
    neutral = 0
    excluded = []
    warnings = set()
    for instrument in universe:
        snapshot = build_snapshot(
            instrument.symbol,
            visible.get(instrument.symbol, {}),
            as_of,
            config,
            dropped.get(instrument.symbol, ()),
            previous_closes=previous_closes,
        )
        warnings.update(snapshot.warnings)
        change = percentage_change(snapshot.latest_close, snapshot.previous_close)
        direction = direction_of(change)
        if direction == DIRECTION_POSITIVE:
            advancing += 1
        elif direction == DIRECTION_NEGATIVE:
            declining += 1
        elif direction == DIRECTION_NEUTRAL:
            neutral += 1
        else:
            excluded.append(instrument.symbol)
    counted = advancing + declining + neutral
    return BreadthAssessment(
        eligible_count=len(universe),
        counted=counted,
        excluded_count=len(excluded),
        excluded_symbols=tuple(excluded),
        advancing=advancing,
        declining=declining,
        neutral=neutral,
        advancing_percent=_percent(advancing, counted),
        declining_percent=_percent(declining, counted),
        neutral_percent=_percent(neutral, counted),
        warnings=freeze_warnings(warnings),
    )
