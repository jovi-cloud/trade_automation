"""Read scanner and sentiment outputs. Do not recompute their metrics."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from src.agents.candidate_evaluator.models import (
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
    WARNING_SENTIMENT_EVIDENCE_INSUFFICIENT,
    WARNING_SENTIMENT_EVIDENCE_LOW,
    DimensionResult,
)
from src.agents.market_sentiment.models import (
    EVIDENCE_INSUFFICIENT,
    EVIDENCE_LOW,
    REGIME_BEARISH,
    REGIME_BULLISH,
    REGIME_INSUFFICIENT,
    REGIME_NEUTRAL,
)
from src.agents.momentum.models import (
    DIRECTION_NEGATIVE,
    DIRECTION_NEUTRAL,
    DIRECTION_POSITIVE,
    DIRECTION_UNAVAILABLE,
    WARNING_VOLUME_HISTORY,
)
from src.market_data.session import require_aware
from src.market_data.errors import MarketDataError

_NUMERIC_FIELDS = (
    "percentage_change",
    "change_from_open",
    "latest_candle_return",
    "relative_strength",
    "relative_volume",
    "approximate_turnover",
)


@dataclass(frozen=True)
class Readings:
    """Scanner numbers as supplied. Missing stays None and is never filled with zero."""

    percentage_change: Decimal | None
    change_from_open: Decimal | None
    latest_candle_return: Decimal | None
    relative_strength: Decimal | None
    relative_volume: Decimal | None
    approximate_turnover: Decimal | None
    missing: tuple
    unusable: tuple


def read_measurements(candidate):
    missing = []
    unusable = []
    values = {}
    for name in _NUMERIC_FIELDS:
        raw = getattr(candidate, name)
        if raw is None:
            values[name] = None
            missing.append(name)
        elif isinstance(raw, Decimal) and raw.is_finite():
            values[name] = raw
        else:
            values[name] = None
            unusable.append(name)
    return Readings(
        percentage_change=values["percentage_change"],
        change_from_open=values["change_from_open"],
        latest_candle_return=values["latest_candle_return"],
        relative_strength=values["relative_strength"],
        relative_volume=values["relative_volume"],
        approximate_turnover=values["approximate_turnover"],
        missing=tuple(missing),
        unusable=tuple(unusable),
    )


def unavailable_measurements(readings, regime_status):
    names = [name for name in _NUMERIC_FIELDS if name in readings.missing or name in readings.unusable]
    if regime_status == STATUS_UNAVAILABLE:
        names.append("regime")
    return tuple(names)


def _minutes(delta):
    negative = delta < timedelta(0)
    span = -delta if negative else delta
    seconds = (span.days * 86400) + span.seconds
    minutes = (Decimal(seconds) + (Decimal(span.microseconds) / Decimal("1000000"))) / Decimal("60")
    if negative:
        return -minutes
    return minutes


def _aware(value):
    if not isinstance(value, datetime):
        return None
    try:
        return require_aware(value, "timestamp")
    except MarketDataError:
        return None


def _result(dimension, status, measured, threshold, reason):
    return DimensionResult(
        dimension=dimension,
        status=status,
        measured=measured,
        threshold=threshold,
        reason=reason,
    )


def data_quality(candidate, readings, sentiment, evaluated_at, config):
    issues = []
    if candidate.direction not in (
        DIRECTION_POSITIVE,
        DIRECTION_NEGATIVE,
        DIRECTION_NEUTRAL,
        DIRECTION_UNAVAILABLE,
    ):
        issues.append("candidate direction is not a scanner direction")
    if readings.unusable:
        issues.append(
            "unusable measurements are not treated as values: " + ", ".join(readings.unusable)
        )
    if "percentage_change" in readings.missing or candidate.direction == DIRECTION_UNAVAILABLE:
        issues.append("percentage change or direction is missing")
    elif candidate.direction == DIRECTION_POSITIVE and (
        readings.percentage_change is None or readings.percentage_change <= 0
    ):
        issues.append("direction does not match percentage_change")
    elif candidate.direction == DIRECTION_NEGATIVE and (
        readings.percentage_change is None or readings.percentage_change >= 0
    ):
        issues.append("direction does not match percentage_change")
    elif candidate.direction == DIRECTION_NEUTRAL and readings.percentage_change != 0:
        issues.append("direction does not match percentage_change")
    turnover = readings.approximate_turnover
    if turnover is not None and turnover < 0:
        issues.append("approximate turnover is negative")
    if readings.relative_volume is not None and readings.relative_volume < 0:
        issues.append("relative volume is negative")

    scan_time = _aware(candidate.scan_timestamp)
    if scan_time is None:
        issues.append("scan timestamp is missing or not timezone-aware")
    elif config.require_scan_timestamp_match and scan_time != evaluated_at:
        issues.append("scan timestamp does not match the evaluation time")

    sentiment_time = _aware(sentiment.as_of)
    if sentiment_time is None:
        issues.append("sentiment timestamp is missing or not timezone-aware")
    elif config.require_sentiment_timestamp_match and sentiment_time != evaluated_at:
        issues.append("sentiment timestamp does not match the evaluation time")

    age = None
    completed = _aware(candidate.latest_completed_timestamp)
    if completed is None:
        issues.append("latest completed candle is missing or not timezone-aware")
    else:
        close_time = completed + config.bar_duration
        age = _minutes(evaluated_at - close_time)
        if close_time > evaluated_at:
            issues.append("latest completed candle closes after the evaluation time")
        elif (
            config.max_completed_bar_age is not None
            and evaluated_at - close_time > config.max_completed_bar_age
        ):
            issues.append(
                "latest completed candle is older than max_completed_bar_age "
                f"({config.max_completed_bar_age})"
            )

    blocked = tuple(sorted(set(candidate.warnings) & set(config.blocking_warnings)))
    if blocked:
        issues.append("blocking data-quality warnings: " + ", ".join(blocked))

    if issues:
        return _result(
            DIMENSION_DATA_QUALITY,
            STATUS_FAIL,
            age,
            None,
            "; ".join(issues),
        )
    return _result(
        DIMENSION_DATA_QUALITY,
        STATUS_PASS,
        age,
        None,
        "required candidate data is present, consistent, and inside the freshness window",
    )


def regime_alignment(candidate, sentiment, config):
    direction = candidate.direction
    regime = sentiment.regime
    if direction not in (DIRECTION_POSITIVE, DIRECTION_NEGATIVE):
        return _result(
            DIMENSION_REGIME,
            STATUS_UNCONFIRMED,
            regime,
            None,
            "candidate direction is not positive or negative, so regime alignment is not applied",
        )
    if regime == REGIME_NEUTRAL:
        return _result(
            DIMENSION_REGIME,
            STATUS_UNCONFIRMED,
            regime,
            None,
            "regime is NEUTRAL. Neutrality does not exclude the candidate and does not confirm it",
        )
    if regime == REGIME_INSUFFICIENT:
        return _result(
            DIMENSION_REGIME,
            STATUS_UNAVAILABLE,
            regime,
            None,
            "market regime is INSUFFICIENT_DATA and is not treated as aligned",
        )
    aligned = (
        (direction == DIRECTION_POSITIVE and regime == REGIME_BULLISH)
        or (direction == DIRECTION_NEGATIVE and regime == REGIME_BEARISH)
    )
    if aligned:
        side = "long" if direction == DIRECTION_POSITIVE else "short"
        return _result(
            DIMENSION_REGIME,
            STATUS_PASS,
            regime,
            None,
            f"{side} candidate aligns with the {regime} regime",
        )
    if regime not in (REGIME_BULLISH, REGIME_BEARISH):
        return _result(
            DIMENSION_REGIME,
            STATUS_UNAVAILABLE,
            regime,
            None,
            "market regime is not a known bullish, bearish, neutral, or insufficient label",
        )
    if config.exclude_opposed_regime:
        return _result(
            DIMENSION_REGIME,
            STATUS_FAIL,
            regime,
            None,
            f"{direction} candidate opposes the {regime} regime",
        )
    return _result(
        DIMENSION_REGIME,
        STATUS_UNCONFIRMED,
        regime,
        None,
        f"{direction} candidate opposes the {regime} regime and exclusion is disabled",
    )


def momentum(readings, candidate, config):
    change = readings.percentage_change
    context = []
    if readings.change_from_open is None:
        context.append("change from open is unavailable")
    else:
        context.append(f"change from open is {readings.change_from_open}%")
    if readings.latest_candle_return is None:
        context.append("latest candle return is unavailable")
    else:
        context.append(f"latest candle return is {readings.latest_candle_return}%")
    suffix = "; ".join(context)

    if config.require_change_from_open and readings.change_from_open is None:
        return _result(
            DIMENSION_MOMENTUM,
            STATUS_UNAVAILABLE,
            change,
            config.min_abs_percentage_change,
            "change from open is required and unavailable. " + suffix,
        )
    if config.require_latest_candle_return and readings.latest_candle_return is None:
        return _result(
            DIMENSION_MOMENTUM,
            STATUS_UNAVAILABLE,
            change,
            config.min_abs_percentage_change,
            "latest candle return is required and unavailable. " + suffix,
        )
    if candidate.direction == DIRECTION_NEUTRAL:
        return _result(
            DIMENSION_MOMENTUM,
            STATUS_UNCONFIRMED,
            change,
            config.min_abs_percentage_change,
            "percentage change is 0, so there is no directional momentum. " + suffix,
        )
    if change is None or candidate.direction not in (DIRECTION_POSITIVE, DIRECTION_NEGATIVE):
        return _result(
            DIMENSION_MOMENTUM,
            STATUS_UNAVAILABLE,
            change,
            config.min_abs_percentage_change,
            "percentage change is unavailable and was not recalculated. " + suffix,
        )
    minimum = config.min_abs_percentage_change
    magnitude = change if change > 0 else -change
    if minimum is not None and magnitude < minimum:
        return _result(
            DIMENSION_MOMENTUM,
            STATUS_FAIL,
            change,
            minimum,
            f"percentage change {change}% is below the configured magnitude {minimum}%. " + suffix,
        )
    floor = "no percentage-change magnitude is configured"
    if minimum is not None:
        floor = f"percentage change meets the configured magnitude {minimum}%"
    return _result(
        DIMENSION_MOMENTUM,
        STATUS_PASS,
        change,
        minimum,
        f"percentage change is {change}%; {floor}. " + suffix,
    )


def relative_strength(readings, candidate, config):
    value = readings.relative_strength
    if value is None:
        return _result(
            DIMENSION_RELATIVE_STRENGTH,
            STATUS_UNAVAILABLE,
            None,
            config.min_relative_strength,
            "relative strength is unavailable and is not treated as zero",
        )
    if candidate.direction not in (DIRECTION_POSITIVE, DIRECTION_NEGATIVE):
        return _result(
            DIMENSION_RELATIVE_STRENGTH,
            STATUS_UNCONFIRMED,
            value,
            config.min_relative_strength,
            "relative strength is not judged without a positive or negative direction",
        )
    floor = config.min_relative_strength
    if floor is None:
        return _result(
            DIMENSION_RELATIVE_STRENGTH,
            STATUS_PASS,
            value,
            None,
            f"relative strength is {value}; no relative-strength floor is configured",
        )
    if candidate.direction == DIRECTION_POSITIVE and value >= floor:
        return _result(
            DIMENSION_RELATIVE_STRENGTH,
            STATUS_PASS,
            value,
            floor,
            f"relative strength {value} meets the {floor} long floor",
        )
    if candidate.direction == DIRECTION_NEGATIVE and value <= -floor:
        return _result(
            DIMENSION_RELATIVE_STRENGTH,
            STATUS_PASS,
            value,
            floor,
            f"relative strength {value} meets the {floor} short floor",
        )
    return _result(
        DIMENSION_RELATIVE_STRENGTH,
        STATUS_FAIL,
        value,
        floor,
        f"relative strength {value} does not meet the {floor} floor "
        f"for a {candidate.direction} candidate",
    )


def liquidity(readings, config):
    value = readings.approximate_turnover
    if value is None:
        return _result(
            DIMENSION_LIQUIDITY,
            STATUS_UNAVAILABLE,
            None,
            config.min_turnover,
            "approximate turnover is unavailable and is not treated as zero",
        )
    if value < 0:
        return _result(
            DIMENSION_LIQUIDITY,
            STATUS_UNAVAILABLE,
            None,
            config.min_turnover,
            "approximate turnover is negative and is not a usable measurement",
        )
    floor = config.min_turnover
    if floor is None:
        return _result(
            DIMENSION_LIQUIDITY,
            STATUS_PASS,
            value,
            None,
            f"approximate turnover is {value}; no turnover floor is configured",
        )
    if value < floor:
        return _result(
            DIMENSION_LIQUIDITY,
            STATUS_FAIL,
            value,
            floor,
            f"approximate turnover {value} is below the configured floor {floor}",
        )
    return _result(
        DIMENSION_LIQUIDITY,
        STATUS_PASS,
        value,
        floor,
        f"approximate turnover {value} meets the configured floor {floor}",
    )


def relative_volume(readings, candidate, config):
    value = readings.relative_volume
    if value is None:
        if WARNING_VOLUME_HISTORY in candidate.warnings:
            reason = (
                "relative volume is unavailable because the required prior "
                "sessions were not observed"
            )
        else:
            reason = "relative volume is unavailable and is not treated as zero"
        return _result(
            DIMENSION_RELATIVE_VOLUME,
            STATUS_UNAVAILABLE,
            None,
            config.min_relative_volume,
            reason,
        )
    if value < 0:
        return _result(
            DIMENSION_RELATIVE_VOLUME,
            STATUS_UNAVAILABLE,
            None,
            config.min_relative_volume,
            "relative volume is negative and is not a usable measurement",
        )
    floor = config.min_relative_volume
    if floor is None:
        return _result(
            DIMENSION_RELATIVE_VOLUME,
            STATUS_PASS,
            value,
            None,
            f"relative volume is {value}; no relative-volume floor is configured",
        )
    if value < floor:
        return _result(
            DIMENSION_RELATIVE_VOLUME,
            STATUS_FAIL,
            value,
            floor,
            f"relative volume {value} is below the configured floor {floor}",
        )
    return _result(
        DIMENSION_RELATIVE_VOLUME,
        STATUS_PASS,
        value,
        floor,
        f"relative volume {value} meets the configured floor {floor}",
    )


def evaluate_dimensions(candidate, readings, sentiment, evaluated_at, config):
    return (
        data_quality(candidate, readings, sentiment, evaluated_at, config),
        regime_alignment(candidate, sentiment, config),
        momentum(readings, candidate, config),
        relative_strength(readings, candidate, config),
        liquidity(readings, config),
        relative_volume(readings, candidate, config),
    )


def evidence_warnings(sentiment):
    if sentiment.evidence_quality == EVIDENCE_LOW:
        return (WARNING_SENTIMENT_EVIDENCE_LOW,)
    if sentiment.evidence_quality == EVIDENCE_INSUFFICIENT:
        return (WARNING_SENTIMENT_EVIDENCE_INSUFFICIENT,)
    return ()
