"""Separate strongest and weakest ordering.

No combined score is calculated. Percentage change is the sort. Relative
strength and relative volume break ties when they exist. A missing
tie-break sorts after a measured one. The symbol is the final tie-break
so the same inputs always produce the same order.

Strongest prefers a larger percentage change, then larger relative strength,
then larger relative volume. Weakest is the mirror: smaller percentage
change, then smaller relative strength, then smaller relative volume.
"""

from dataclasses import replace
from decimal import Decimal

from src.agents.momentum.models import WATCHLIST_STRONGEST, WATCHLIST_WEAKEST


def _missing_last(value, prefer_high):
    if value is None:
        return (True, Decimal("0"))
    signed = -value if prefer_high else value
    return (False, signed)


def strongest_key(candidate):
    return (
        -candidate.percentage_change,
        _missing_last(candidate.relative_strength, prefer_high=True),
        _missing_last(candidate.relative_volume, prefer_high=True),
        candidate.symbol,
    )


def weakest_key(candidate):
    return (
        candidate.percentage_change,
        _missing_last(candidate.relative_strength, prefer_high=False),
        _missing_last(candidate.relative_volume, prefer_high=False),
        candidate.symbol,
    )


def build_watchlists(candidates, top_n):
    """Return the top-N strongest and top-N weakest candidates.

    The two lists are independent views. ranking_position starts at 1
    inside each list. Names are not given an entry, stop, or target.
    """
    strongest = sorted(candidates, key=strongest_key)[:top_n]
    weakest = sorted(candidates, key=weakest_key)[:top_n]
    long_list = tuple(
        replace(candidate, ranking_position=position, watchlist=WATCHLIST_STRONGEST)
        for position, candidate in enumerate(strongest, start=1)
    )
    short_list = tuple(
        replace(candidate, ranking_position=position, watchlist=WATCHLIST_WEAKEST)
        for position, candidate in enumerate(weakest, start=1)
    )
    return long_list, short_list
