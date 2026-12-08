"""Explainable regime and evidence-quality labels.

Bullish requires a positive previous-close NIFTY change and advancing
breadth at or above the configured threshold. Bearish is the mirror.
A positive latest candle, by itself, never selects BULLISH.
"""

from decimal import Decimal

from src.agents.momentum.models import (
    DIRECTION_NEGATIVE,
    DIRECTION_NEUTRAL,
    DIRECTION_POSITIVE,
    WARNING_FORMING,
    WARNING_INCOMPLETE,
    WARNING_INVALID,
    WARNING_PARTIAL_SESSION,
)
from src.agents.market_sentiment.models import (
    EVIDENCE_HIGH,
    EVIDENCE_INSUFFICIENT,
    EVIDENCE_LOW,
    EVIDENCE_MODERATE,
    REGIME_BEARISH,
    REGIME_BULLISH,
    REGIME_INSUFFICIENT,
    REGIME_NEUTRAL,
    RULE_BEARISH,
    RULE_BENCHMARK_UNCHANGED,
    RULE_BULLISH,
    RULE_INSUFFICIENT_BENCHMARK,
    RULE_INSUFFICIENT_BREADTH,
    RULE_NEGATIVE_WITHOUT_BREADTH,
    RULE_POSITIVE_WITHOUT_BREADTH,
    WARNING_EXCLUDED,
    BENCHMARK_AVAILABLE,
)

_SERIOUS_WARNINGS = {
    WARNING_FORMING,
    WARNING_INCOMPLETE,
    WARNING_INVALID,
    WARNING_PARTIAL_SESSION,
}


def classify_regime(benchmark, breadth, config):
    """Return the regime and the stable rule id that selected it."""
    if benchmark.status != BENCHMARK_AVAILABLE:
        return REGIME_INSUFFICIENT, RULE_INSUFFICIENT_BENCHMARK
    if breadth.counted < config.minimum_breadth_sample:
        return REGIME_INSUFFICIENT, RULE_INSUFFICIENT_BREADTH
    if (
        benchmark.direction == DIRECTION_POSITIVE
        and breadth.advancing_percent >= config.bullish_advancing_percent
    ):
        return REGIME_BULLISH, RULE_BULLISH
    if (
        benchmark.direction == DIRECTION_NEGATIVE
        and breadth.declining_percent >= config.bearish_declining_percent
    ):
        return REGIME_BEARISH, RULE_BEARISH
    if benchmark.direction == DIRECTION_NEUTRAL:
        return REGIME_NEUTRAL, RULE_BENCHMARK_UNCHANGED
    if benchmark.direction == DIRECTION_POSITIVE:
        return REGIME_NEUTRAL, RULE_POSITIVE_WITHOUT_BREADTH
    if benchmark.direction == DIRECTION_NEGATIVE:
        return REGIME_NEUTRAL, RULE_NEGATIVE_WITHOUT_BREADTH
    return REGIME_NEUTRAL, RULE_POSITIVE_WITHOUT_BREADTH


def classify_evidence(benchmark, breadth, regime, config):
    """HIGH, MODERATE, LOW, or INSUFFICIENT from sample size and data gaps.

    This is not a probability. HIGH requires a complete benchmark quote,
    a large counted sample, few exclusions, and no rejected candles on NIFTY.
    """
    if regime == REGIME_INSUFFICIENT:
        return EVIDENCE_INSUFFICIENT
    complete = (
        benchmark.previous_close_change is not None
        and benchmark.change_from_open is not None
        and benchmark.latest_candle_return is not None
    )
    serious = bool(set(benchmark.warnings) & _SERIOUS_WARNINGS)
    if breadth.eligible_count == 0:
        excluded_share = Decimal("1")
    else:
        excluded_share = Decimal(breadth.excluded_count) / Decimal(breadth.eligible_count)
    if (
        complete
        and not serious
        and breadth.counted >= config.high_evidence_sample
        and excluded_share <= config.max_excluded_share_for_high
    ):
        return EVIDENCE_HIGH
    if complete and not serious and breadth.counted >= config.minimum_breadth_sample:
        return EVIDENCE_MODERATE
    return EVIDENCE_LOW


def result_warnings(benchmark, breadth):
    warnings = set(benchmark.warnings)
    warnings.update(breadth.warnings)
    if breadth.excluded_count:
        warnings.add(WARNING_EXCLUDED)
    return tuple(sorted(warnings))


def explain(benchmark, breadth, regime, rule, config):
    """State the rule and the figures that selected it."""
    if rule == RULE_INSUFFICIENT_BENCHMARK:
        detail = "NIFTY previous-close change is unavailable."
    elif rule == RULE_INSUFFICIENT_BREADTH:
        detail = (
            f"{breadth.counted} F&O stocks have a valid previous-close comparison; "
            f"{config.minimum_breadth_sample} are required."
        )
    elif rule == RULE_BULLISH:
        detail = (
            f"NIFTY previous-close change is {benchmark.previous_close_change}% "
            f"and advancing breadth is {breadth.advancing_percent}%, "
            f"which meets the {config.bullish_advancing_percent}% rule."
        )
    elif rule == RULE_BEARISH:
        detail = (
            f"NIFTY previous-close change is {benchmark.previous_close_change}% "
            f"and declining breadth is {breadth.declining_percent}%, "
            f"which meets the {config.bearish_declining_percent}% rule."
        )
    elif rule == RULE_BENCHMARK_UNCHANGED:
        detail = (
            "NIFTY previous-close change is 0%. "
            "A single candle return is not used as the regime."
        )
    elif rule == RULE_POSITIVE_WITHOUT_BREADTH:
        detail = (
            f"NIFTY previous-close change is {benchmark.previous_close_change}% "
            f"but advancing breadth is {breadth.advancing_percent}%, "
            f"below the {config.bullish_advancing_percent}% rule."
        )
    else:
        detail = (
            f"NIFTY previous-close change is {benchmark.previous_close_change}% "
            f"but declining breadth is {breadth.declining_percent}%, "
            f"below the {config.bearish_declining_percent}% rule."
        )
    return (
        f"{regime}: {detail} "
        f"Counted {breadth.counted} of {breadth.eligible_count} eligible stocks; "
        f"excluded {breadth.excluded_count}."
    )
