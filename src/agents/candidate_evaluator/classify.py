"""Classification precedence.

INSUFFICIENT_DATA wins over EXCLUDED. EXCLUDED wins over WATCH.
WATCH wins over QUALIFIED_FOR_REVIEW. A missing measurement is never a pass.
"""

from src.agents.candidate_evaluator.config import REGIME_GAP_INSUFFICIENT
from src.agents.candidate_evaluator.models import (
    CLASSIFICATION_EXCLUDED,
    CLASSIFICATION_INSUFFICIENT,
    CLASSIFICATION_QUALIFIED,
    CLASSIFICATION_WATCH,
    DIMENSION_DATA_QUALITY,
    DIMENSION_LIQUIDITY,
    DIMENSION_MOMENTUM,
    DIMENSION_REGIME,
    DIMENSION_RELATIVE_STRENGTH,
    DIMENSION_RELATIVE_VOLUME,
    STATUS_FAIL,
    STATUS_PASS,
    STATUS_UNAVAILABLE,
    STATUS_UNCONFIRMED,
    WARNING_OPTIONAL_MEASUREMENT,
)


def _bucket(dimension, config):
    status = dimension.status
    if dimension.dimension == DIMENSION_DATA_QUALITY:
        if status == STATUS_PASS:
            return "qualified"
        return "insufficient"
    if status == STATUS_FAIL:
        return "excluded"
    if status == STATUS_UNCONFIRMED:
        return "watch"
    if status == STATUS_UNAVAILABLE:
        if dimension.dimension == DIMENSION_REGIME:
            if config.insufficient_regime == REGIME_GAP_INSUFFICIENT:
                return "insufficient"
            return "watch"
        if dimension.dimension == DIMENSION_RELATIVE_STRENGTH and config.require_relative_strength:
            return "insufficient"
        if dimension.dimension == DIMENSION_LIQUIDITY and config.require_turnover:
            return "insufficient"
        if dimension.dimension == DIMENSION_RELATIVE_VOLUME and config.require_relative_volume:
            return "insufficient"
        if dimension.dimension == DIMENSION_MOMENTUM:
            return "insufficient"
        return "watch"
    if status == STATUS_PASS:
        return "qualified"
    return "insufficient"


def classify(dimensions, config):
    """Return the winning classification and the reasons that support it."""
    grouped = {"insufficient": [], "excluded": [], "watch": [], "qualified": []}
    for dimension in dimensions:
        grouped[_bucket(dimension, config)].append(dimension.reason)
    if grouped["insufficient"]:
        return CLASSIFICATION_INSUFFICIENT, tuple(grouped["insufficient"])
    if grouped["excluded"]:
        return CLASSIFICATION_EXCLUDED, tuple(grouped["excluded"])
    if grouped["watch"]:
        return CLASSIFICATION_WATCH, tuple(grouped["watch"])
    return CLASSIFICATION_QUALIFIED, tuple(grouped["qualified"])


def optional_context_warning(readings, config):
    missing_context = []
    if readings.change_from_open is None and not config.require_change_from_open:
        missing_context.append("change_from_open")
    if readings.latest_candle_return is None and not config.require_latest_candle_return:
        missing_context.append("latest_candle_return")
    if not missing_context:
        return ()
    return (WARNING_OPTIONAL_MEASUREMENT,)
