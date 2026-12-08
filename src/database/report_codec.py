"""Strict encoding of a DeskReport.

Decimal values are exact strings inside a decimal object. Floats are
rejected. Timestamps are ISO-8601 with an offset. None stays null.
The encoded document is the report as supplied. Nothing is recalculated.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import json

from src.agents.candidate_evaluator.config import EvaluatorConfig
from src.agents.candidate_evaluator.models import CandidateEvaluation, DimensionResult
from src.agents.market_sentiment.models import (
    BenchmarkAssessment,
    BreadthAssessment,
    MarketSentimentResult,
)
from src.agents.momentum.models import ScanResult, WatchlistCandidate
from src.orchestration.models import ComponentExecution, DeskReport


class DeskReportEncodingError(ValueError):
    """The report cannot be stored without changing or dropping a value."""


def canonical_json(document):
    """Stable text used to compare two encoded reports."""
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def encode_report(report):
    if not isinstance(report, DeskReport):
        raise DeskReportEncodingError("report must be a DeskReport")
    return {
            "evaluated_at": _optional(report.evaluated_at, _datetime, "evaluated_at"),
            "trading_date": _optional(report.trading_date, _date, "trading_date"),
            "sentiment": _optional(report.sentiment, _sentiment, "sentiment"),
            "scan": _optional(report.scan, _scan, "scan"),
            "long_watchlist": _candidates(report.long_watchlist, "long_watchlist"),
            "short_watchlist": _candidates(report.short_watchlist, "short_watchlist"),
            "unranked": _candidates(report.unranked, "unranked"),
            "filtered_by_liquidity": _candidates(
                report.filtered_by_liquidity,
                "filtered_by_liquidity",
            ),
            "evaluations": _optional_evaluations(report.evaluations),
            "qualified_for_review": _evaluations(
                report.qualified_for_review,
                "qualified_for_review",
            ),
            "watch": _evaluations(report.watch, "watch"),
            "excluded": _evaluations(report.excluded, "excluded"),
            "insufficient_data": _evaluations(report.insufficient_data, "insufficient_data"),
            "candidate_outcome": _text(report.candidate_outcome, "candidate_outcome"),
            "data_quality_warnings": _texts(
                report.data_quality_warnings,
                "data_quality_warnings",
            ),
            "executions": _executions(report.executions),
            "status": _text(report.status, "status"),
            "request_error": _optional(report.request_error, _text, "request_error"),
            "note": _text(report.note, "note"),
    }


def decode_report(document):
    payload = _mapping(document, "report")
    _exact_keys(payload, _REPORT_KEYS, "report")
    return DeskReport(
        evaluated_at=_optional(payload["evaluated_at"], _datetime_in, "evaluated_at"),
        trading_date=_optional(payload["trading_date"], _date_in, "trading_date"),
        sentiment=_optional(payload["sentiment"], _sentiment_in, "sentiment"),
        scan=_optional(payload["scan"], _scan_in, "scan"),
        long_watchlist=_candidates_in(payload["long_watchlist"], "long_watchlist"),
        short_watchlist=_candidates_in(payload["short_watchlist"], "short_watchlist"),
        unranked=_candidates_in(payload["unranked"], "unranked"),
        filtered_by_liquidity=_candidates_in(
            payload["filtered_by_liquidity"],
            "filtered_by_liquidity",
        ),
        evaluations=_optional_evaluations_in(payload["evaluations"]),
        qualified_for_review=_evaluations_in(
            payload["qualified_for_review"],
            "qualified_for_review",
        ),
        watch=_evaluations_in(payload["watch"], "watch"),
        excluded=_evaluations_in(payload["excluded"], "excluded"),
        insufficient_data=_evaluations_in(payload["insufficient_data"], "insufficient_data"),
        candidate_outcome=_text_in(payload["candidate_outcome"], "candidate_outcome"),
        data_quality_warnings=_texts_in(
            payload["data_quality_warnings"],
            "data_quality_warnings",
        ),
        executions=_executions_in(payload["executions"]),
        status=_text_in(payload["status"], "status"),
        request_error=_optional(payload["request_error"], _text_in, "request_error"),
        note=_text_in(payload["note"], "note"),
    )


_REPORT_KEYS = {
    "evaluated_at",
    "trading_date",
    "sentiment",
    "scan",
    "long_watchlist",
    "short_watchlist",
    "unranked",
    "filtered_by_liquidity",
    "evaluations",
    "qualified_for_review",
    "watch",
    "excluded",
    "insufficient_data",
    "candidate_outcome",
    "data_quality_warnings",
    "executions",
    "status",
    "request_error",
    "note",
}


def _optional(value, encoder, path):
    if value is None:
        return None
    return encoder(value, path)


def _reject_float(value, path):
    if isinstance(value, float):
        raise DeskReportEncodingError(f"{path} is a float and cannot be stored")


def _decimal(value, path):
    _reject_float(value, path)
    if isinstance(value, bool) or not isinstance(value, Decimal):
        raise DeskReportEncodingError(f"{path} must be a Decimal")
    if not value.is_finite():
        raise DeskReportEncodingError(f"{path} must be a finite Decimal")
    return {"decimal": format(value, "f")}


def _decimal_in(value, path):
    if not isinstance(value, dict) or set(value) != {"decimal"} or not isinstance(value["decimal"], str):
        raise DeskReportEncodingError(f"{path} is not an exact decimal string")
    try:
        number = Decimal(value["decimal"])
    except InvalidOperation as error:
        raise DeskReportEncodingError(f"{path} is not an exact decimal string") from error
    if not number.is_finite():
        raise DeskReportEncodingError(f"{path} must be a finite Decimal")
    return number


def _datetime(value, path):
    _reject_float(value, path)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise DeskReportEncodingError(f"{path} must be an ISO-8601 timestamp with an offset")
    return value.isoformat()


def _datetime_in(value, path):
    if not isinstance(value, str):
        raise DeskReportEncodingError(f"{path} must be an ISO-8601 timestamp with an offset")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise DeskReportEncodingError(
            f"{path} must be an ISO-8601 timestamp with an offset"
        ) from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DeskReportEncodingError(f"{path} must be an ISO-8601 timestamp with an offset")
    return parsed


def _date(value, path):
    _reject_float(value, path)
    if not isinstance(value, date) or isinstance(value, datetime):
        raise DeskReportEncodingError(f"{path} must be a date")
    return value.isoformat()


def _date_in(value, path):
    if not isinstance(value, str):
        raise DeskReportEncodingError(f"{path} must be a date")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise DeskReportEncodingError(f"{path} must be a date") from error


def _timedelta(value, path):
    _reject_float(value, path)
    if not isinstance(value, timedelta):
        raise DeskReportEncodingError(f"{path} must be a timedelta")
    return {
        "timedelta": {
            "days": value.days,
            "seconds": value.seconds,
            "microseconds": value.microseconds,
        }
    }


def _timedelta_in(value, path):
    if not isinstance(value, dict) or set(value) != {"timedelta"}:
        raise DeskReportEncodingError(f"{path} must be a timedelta")
    parts = value["timedelta"]
    if not isinstance(parts, dict) or set(parts) != {"days", "seconds", "microseconds"}:
        raise DeskReportEncodingError(f"{path} must be a timedelta")
    for name in ("days", "seconds", "microseconds"):
        if isinstance(parts[name], bool) or not isinstance(parts[name], int):
            raise DeskReportEncodingError(f"{path} must be a timedelta")
    return timedelta(
        days=parts["days"],
        seconds=parts["seconds"],
        microseconds=parts["microseconds"],
    )


def _text(value, path):
    _reject_float(value, path)
    if not isinstance(value, str):
        raise DeskReportEncodingError(f"{path} must be text")
    return value


def _text_in(value, path):
    if not isinstance(value, str):
        raise DeskReportEncodingError(f"{path} must be text")
    return value


def _bool(value, path):
    _reject_float(value, path)
    if not isinstance(value, bool):
        raise DeskReportEncodingError(f"{path} must be a bool")
    return value


def _bool_in(value, path):
    if not isinstance(value, bool):
        raise DeskReportEncodingError(f"{path} must be a bool")
    return value


def _whole(value, path):
    _reject_float(value, path)
    if isinstance(value, bool) or not isinstance(value, int):
        raise DeskReportEncodingError(f"{path} must be an int")
    return value


def _whole_in(value, path):
    if isinstance(value, bool) or not isinstance(value, int):
        raise DeskReportEncodingError(f"{path} must be an int")
    return value


def _texts(values, path):
    if not isinstance(values, tuple):
        raise DeskReportEncodingError(f"{path} must be a tuple")
    return [_text(item, f"{path}[{index}]") for index, item in enumerate(values)]


def _texts_in(values, path):
    if not isinstance(values, list):
        raise DeskReportEncodingError(f"{path} must be a list")
    return tuple(_text_in(item, f"{path}[{index}]") for index, item in enumerate(values))


def _mapping(value, path):
    if not isinstance(value, dict):
        raise DeskReportEncodingError(f"{path} must be an object")
    return value


def _exact_keys(payload, expected, path):
    found = set(payload)
    if found != expected:
        missing = sorted(expected - found)
        extra = sorted(found - expected)
        raise DeskReportEncodingError(
            f"{path} keys do not match the report. missing={missing} extra={extra}"
        )


def _measured(value, path):
    if value is None:
        return None
    if isinstance(value, str):
        return _text(value, path)
    return _decimal(value, path)


def _measured_in(value, path):
    if value is None or isinstance(value, str):
        return value
    return _decimal_in(value, path)


def _sentiment(value, path):
    if not isinstance(value, MarketSentimentResult):
        raise DeskReportEncodingError(f"{path} must be a MarketSentimentResult")
    return {
        "as_of": _datetime(value.as_of, f"{path}.as_of"),
        "benchmark": _benchmark(value.benchmark, f"{path}.benchmark"),
        "breadth": _breadth(value.breadth, f"{path}.breadth"),
        "regime": _text(value.regime, f"{path}.regime"),
        "evidence_quality": _text(value.evidence_quality, f"{path}.evidence_quality"),
        "rule": _text(value.rule, f"{path}.rule"),
        "warnings": _texts(value.warnings, f"{path}.warnings"),
        "rationale": _text(value.rationale, f"{path}.rationale"),
        "note": _text(value.note, f"{path}.note"),
    }


def _sentiment_in(value, path):
    payload = _mapping(value, path)
    _exact_keys(
        payload,
        {
            "as_of",
            "benchmark",
            "breadth",
            "regime",
            "evidence_quality",
            "rule",
            "warnings",
            "rationale",
            "note",
        },
        path,
    )
    return MarketSentimentResult(
        as_of=_datetime_in(payload["as_of"], f"{path}.as_of"),
        benchmark=_benchmark_in(payload["benchmark"], f"{path}.benchmark"),
        breadth=_breadth_in(payload["breadth"], f"{path}.breadth"),
        regime=_text_in(payload["regime"], f"{path}.regime"),
        evidence_quality=_text_in(payload["evidence_quality"], f"{path}.evidence_quality"),
        rule=_text_in(payload["rule"], f"{path}.rule"),
        warnings=_texts_in(payload["warnings"], f"{path}.warnings"),
        rationale=_text_in(payload["rationale"], f"{path}.rationale"),
        note=_text_in(payload["note"], f"{path}.note"),
    )


def _benchmark(value, path):
    if not isinstance(value, BenchmarkAssessment):
        raise DeskReportEncodingError(f"{path} must be a BenchmarkAssessment")
    return {
        "symbol": _text(value.symbol, f"{path}.symbol"),
        "status": _text(value.status, f"{path}.status"),
        "previous_close_change": _optional(
            value.previous_close_change,
            _decimal,
            f"{path}.previous_close_change",
        ),
        "change_from_open": _optional(value.change_from_open, _decimal, f"{path}.change_from_open"),
        "latest_candle_return": _optional(
            value.latest_candle_return,
            _decimal,
            f"{path}.latest_candle_return",
        ),
        "direction": _text(value.direction, f"{path}.direction"),
        "latest_completed_timestamp": _optional(
            value.latest_completed_timestamp,
            _datetime,
            f"{path}.latest_completed_timestamp",
        ),
        "previous_session": _optional(value.previous_session, _date, f"{path}.previous_session"),
        "warnings": _texts(value.warnings, f"{path}.warnings"),
    }


def _benchmark_in(value, path):
    payload = _mapping(value, path)
    _exact_keys(
        payload,
        {
            "symbol",
            "status",
            "previous_close_change",
            "change_from_open",
            "latest_candle_return",
            "direction",
            "latest_completed_timestamp",
            "previous_session",
            "warnings",
        },
        path,
    )
    return BenchmarkAssessment(
        symbol=_text_in(payload["symbol"], f"{path}.symbol"),
        status=_text_in(payload["status"], f"{path}.status"),
        previous_close_change=_optional(
            payload["previous_close_change"],
            _decimal_in,
            f"{path}.previous_close_change",
        ),
        change_from_open=_optional(payload["change_from_open"], _decimal_in, f"{path}.change_from_open"),
        latest_candle_return=_optional(
            payload["latest_candle_return"],
            _decimal_in,
            f"{path}.latest_candle_return",
        ),
        direction=_text_in(payload["direction"], f"{path}.direction"),
        latest_completed_timestamp=_optional(
            payload["latest_completed_timestamp"],
            _datetime_in,
            f"{path}.latest_completed_timestamp",
        ),
        previous_session=_optional(payload["previous_session"], _date_in, f"{path}.previous_session"),
        warnings=_texts_in(payload["warnings"], f"{path}.warnings"),
    )


def _breadth(value, path):
    if not isinstance(value, BreadthAssessment):
        raise DeskReportEncodingError(f"{path} must be a BreadthAssessment")
    return {
        "eligible_count": _whole(value.eligible_count, f"{path}.eligible_count"),
        "counted": _whole(value.counted, f"{path}.counted"),
        "excluded_count": _whole(value.excluded_count, f"{path}.excluded_count"),
        "excluded_symbols": _texts(value.excluded_symbols, f"{path}.excluded_symbols"),
        "advancing": _whole(value.advancing, f"{path}.advancing"),
        "declining": _whole(value.declining, f"{path}.declining"),
        "neutral": _whole(value.neutral, f"{path}.neutral"),
        "advancing_percent": _optional(value.advancing_percent, _decimal, f"{path}.advancing_percent"),
        "declining_percent": _optional(value.declining_percent, _decimal, f"{path}.declining_percent"),
        "neutral_percent": _optional(value.neutral_percent, _decimal, f"{path}.neutral_percent"),
        "warnings": _texts(value.warnings, f"{path}.warnings"),
    }


def _breadth_in(value, path):
    payload = _mapping(value, path)
    _exact_keys(
        payload,
        {
            "eligible_count",
            "counted",
            "excluded_count",
            "excluded_symbols",
            "advancing",
            "declining",
            "neutral",
            "advancing_percent",
            "declining_percent",
            "neutral_percent",
            "warnings",
        },
        path,
    )
    return BreadthAssessment(
        eligible_count=_whole_in(payload["eligible_count"], f"{path}.eligible_count"),
        counted=_whole_in(payload["counted"], f"{path}.counted"),
        excluded_count=_whole_in(payload["excluded_count"], f"{path}.excluded_count"),
        excluded_symbols=_texts_in(payload["excluded_symbols"], f"{path}.excluded_symbols"),
        advancing=_whole_in(payload["advancing"], f"{path}.advancing"),
        declining=_whole_in(payload["declining"], f"{path}.declining"),
        neutral=_whole_in(payload["neutral"], f"{path}.neutral"),
        advancing_percent=_optional(payload["advancing_percent"], _decimal_in, f"{path}.advancing_percent"),
        declining_percent=_optional(payload["declining_percent"], _decimal_in, f"{path}.declining_percent"),
        neutral_percent=_optional(payload["neutral_percent"], _decimal_in, f"{path}.neutral_percent"),
        warnings=_texts_in(payload["warnings"], f"{path}.warnings"),
    )


def _candidate(value, path):
    if not isinstance(value, WatchlistCandidate):
        raise DeskReportEncodingError(f"{path} must be a WatchlistCandidate")
    return {
        "symbol": _text(value.symbol, f"{path}.symbol"),
        "scan_timestamp": _datetime(value.scan_timestamp, f"{path}.scan_timestamp"),
        "direction": _text(value.direction, f"{path}.direction"),
        "percentage_change": _optional(value.percentage_change, _decimal, f"{path}.percentage_change"),
        "change_from_open": _optional(value.change_from_open, _decimal, f"{path}.change_from_open"),
        "latest_candle_return": _optional(
            value.latest_candle_return,
            _decimal,
            f"{path}.latest_candle_return",
        ),
        "relative_strength": _optional(value.relative_strength, _decimal, f"{path}.relative_strength"),
        "relative_volume": _optional(value.relative_volume, _decimal, f"{path}.relative_volume"),
        "approximate_turnover": _optional(
            value.approximate_turnover,
            _decimal,
            f"{path}.approximate_turnover",
        ),
        "latest_completed_timestamp": _optional(
            value.latest_completed_timestamp,
            _datetime,
            f"{path}.latest_completed_timestamp",
        ),
        "warnings": _texts(value.warnings, f"{path}.warnings"),
        "ranking_position": _optional(value.ranking_position, _whole, f"{path}.ranking_position"),
        "watchlist": _text(value.watchlist, f"{path}.watchlist"),
        "classification": _text(value.classification, f"{path}.classification"),
    }


def _candidate_in(value, path):
    payload = _mapping(value, path)
    _exact_keys(payload, _CANDIDATE_KEYS, path)
    return WatchlistCandidate(
        symbol=_text_in(payload["symbol"], f"{path}.symbol"),
        scan_timestamp=_datetime_in(payload["scan_timestamp"], f"{path}.scan_timestamp"),
        direction=_text_in(payload["direction"], f"{path}.direction"),
        percentage_change=_optional(payload["percentage_change"], _decimal_in, f"{path}.percentage_change"),
        change_from_open=_optional(payload["change_from_open"], _decimal_in, f"{path}.change_from_open"),
        latest_candle_return=_optional(
            payload["latest_candle_return"],
            _decimal_in,
            f"{path}.latest_candle_return",
        ),
        relative_strength=_optional(payload["relative_strength"], _decimal_in, f"{path}.relative_strength"),
        relative_volume=_optional(payload["relative_volume"], _decimal_in, f"{path}.relative_volume"),
        approximate_turnover=_optional(
            payload["approximate_turnover"],
            _decimal_in,
            f"{path}.approximate_turnover",
        ),
        latest_completed_timestamp=_optional(
            payload["latest_completed_timestamp"],
            _datetime_in,
            f"{path}.latest_completed_timestamp",
        ),
        warnings=_texts_in(payload["warnings"], f"{path}.warnings"),
        ranking_position=_optional(payload["ranking_position"], _whole_in, f"{path}.ranking_position"),
        watchlist=_text_in(payload["watchlist"], f"{path}.watchlist"),
        classification=_text_in(payload["classification"], f"{path}.classification"),
    )


_CANDIDATE_KEYS = {
    "symbol",
    "scan_timestamp",
    "direction",
    "percentage_change",
    "change_from_open",
    "latest_candle_return",
    "relative_strength",
    "relative_volume",
    "approximate_turnover",
    "latest_completed_timestamp",
    "warnings",
    "ranking_position",
    "watchlist",
    "classification",
}


def _candidates(values, path):
    if not isinstance(values, tuple):
        raise DeskReportEncodingError(f"{path} must be a tuple")
    return [_candidate(item, f"{path}[{index}]") for index, item in enumerate(values)]


def _candidates_in(values, path):
    if not isinstance(values, list):
        raise DeskReportEncodingError(f"{path} must be a list")
    return tuple(_candidate_in(item, f"{path}[{index}]") for index, item in enumerate(values))


def _scan(value, path):
    if not isinstance(value, ScanResult):
        raise DeskReportEncodingError(f"{path} must be a ScanResult")
    return {
        "label": _text(value.label, f"{path}.label"),
        "note": _text(value.note, f"{path}.note"),
        "scan_timestamp": _datetime(value.scan_timestamp, f"{path}.scan_timestamp"),
        "timeframe": _text(value.timeframe, f"{path}.timeframe"),
        "benchmark_symbol": _text(value.benchmark_symbol, f"{path}.benchmark_symbol"),
        "benchmark_percentage_change": _optional(
            value.benchmark_percentage_change,
            _decimal,
            f"{path}.benchmark_percentage_change",
        ),
        "benchmark_warnings": _texts(value.benchmark_warnings, f"{path}.benchmark_warnings"),
        "long_watchlist": _candidates(value.long_watchlist, f"{path}.long_watchlist"),
        "short_watchlist": _candidates(value.short_watchlist, f"{path}.short_watchlist"),
        "unranked": _candidates(value.unranked, f"{path}.unranked"),
        "filtered_by_liquidity": _candidates(
            value.filtered_by_liquidity,
            f"{path}.filtered_by_liquidity",
        ),
    }


def _scan_in(value, path):
    payload = _mapping(value, path)
    _exact_keys(
        payload,
        {
            "label",
            "note",
            "scan_timestamp",
            "timeframe",
            "benchmark_symbol",
            "benchmark_percentage_change",
            "benchmark_warnings",
            "long_watchlist",
            "short_watchlist",
            "unranked",
            "filtered_by_liquidity",
        },
        path,
    )
    return ScanResult(
        label=_text_in(payload["label"], f"{path}.label"),
        note=_text_in(payload["note"], f"{path}.note"),
        scan_timestamp=_datetime_in(payload["scan_timestamp"], f"{path}.scan_timestamp"),
        timeframe=_text_in(payload["timeframe"], f"{path}.timeframe"),
        benchmark_symbol=_text_in(payload["benchmark_symbol"], f"{path}.benchmark_symbol"),
        benchmark_percentage_change=_optional(
            payload["benchmark_percentage_change"],
            _decimal_in,
            f"{path}.benchmark_percentage_change",
        ),
        benchmark_warnings=_texts_in(payload["benchmark_warnings"], f"{path}.benchmark_warnings"),
        long_watchlist=_candidates_in(payload["long_watchlist"], f"{path}.long_watchlist"),
        short_watchlist=_candidates_in(payload["short_watchlist"], f"{path}.short_watchlist"),
        unranked=_candidates_in(payload["unranked"], f"{path}.unranked"),
        filtered_by_liquidity=_candidates_in(
            payload["filtered_by_liquidity"],
            f"{path}.filtered_by_liquidity",
        ),
    )


def _dimension(value, path):
    if not isinstance(value, DimensionResult):
        raise DeskReportEncodingError(f"{path} must be a DimensionResult")
    return {
        "dimension": _text(value.dimension, f"{path}.dimension"),
        "status": _text(value.status, f"{path}.status"),
        "measured": _measured(value.measured, f"{path}.measured"),
        "threshold": _optional(value.threshold, _decimal, f"{path}.threshold"),
        "reason": _text(value.reason, f"{path}.reason"),
    }


def _dimension_in(value, path):
    payload = _mapping(value, path)
    _exact_keys(payload, {"dimension", "status", "measured", "threshold", "reason"}, path)
    return DimensionResult(
        dimension=_text_in(payload["dimension"], f"{path}.dimension"),
        status=_text_in(payload["status"], f"{path}.status"),
        measured=_measured_in(payload["measured"], f"{path}.measured"),
        threshold=_optional(payload["threshold"], _decimal_in, f"{path}.threshold"),
        reason=_text_in(payload["reason"], f"{path}.reason"),
    )


def _config(value, path):
    if not isinstance(value, EvaluatorConfig):
        raise DeskReportEncodingError(f"{path} must be an EvaluatorConfig")
    return {
        "exclude_opposed_regime": _bool(value.exclude_opposed_regime, f"{path}.exclude_opposed_regime"),
        "insufficient_regime": _text(value.insufficient_regime, f"{path}.insufficient_regime"),
        "min_relative_strength": _optional(
            value.min_relative_strength,
            _decimal,
            f"{path}.min_relative_strength",
        ),
        "require_relative_strength": _bool(
            value.require_relative_strength,
            f"{path}.require_relative_strength",
        ),
        "min_abs_percentage_change": _optional(
            value.min_abs_percentage_change,
            _decimal,
            f"{path}.min_abs_percentage_change",
        ),
        "require_change_from_open": _bool(
            value.require_change_from_open,
            f"{path}.require_change_from_open",
        ),
        "require_latest_candle_return": _bool(
            value.require_latest_candle_return,
            f"{path}.require_latest_candle_return",
        ),
        "min_turnover": _optional(value.min_turnover, _decimal, f"{path}.min_turnover"),
        "require_turnover": _bool(value.require_turnover, f"{path}.require_turnover"),
        "min_relative_volume": _optional(
            value.min_relative_volume,
            _decimal,
            f"{path}.min_relative_volume",
        ),
        "require_relative_volume": _bool(
            value.require_relative_volume,
            f"{path}.require_relative_volume",
        ),
        "max_completed_bar_age": _optional(
            value.max_completed_bar_age,
            _timedelta,
            f"{path}.max_completed_bar_age",
        ),
        "bar_duration": _timedelta(value.bar_duration, f"{path}.bar_duration"),
        "require_scan_timestamp_match": _bool(
            value.require_scan_timestamp_match,
            f"{path}.require_scan_timestamp_match",
        ),
        "require_sentiment_timestamp_match": _bool(
            value.require_sentiment_timestamp_match,
            f"{path}.require_sentiment_timestamp_match",
        ),
        "blocking_warnings": _texts(value.blocking_warnings, f"{path}.blocking_warnings"),
    }


def _config_in(value, path):
    payload = _mapping(value, path)
    _exact_keys(
        payload,
        {
            "exclude_opposed_regime",
            "insufficient_regime",
            "min_relative_strength",
            "require_relative_strength",
            "min_abs_percentage_change",
            "require_change_from_open",
            "require_latest_candle_return",
            "min_turnover",
            "require_turnover",
            "min_relative_volume",
            "require_relative_volume",
            "max_completed_bar_age",
            "bar_duration",
            "require_scan_timestamp_match",
            "require_sentiment_timestamp_match",
            "blocking_warnings",
        },
        path,
    )
    return EvaluatorConfig(
        exclude_opposed_regime=_bool_in(payload["exclude_opposed_regime"], f"{path}.exclude_opposed_regime"),
        insufficient_regime=_text_in(payload["insufficient_regime"], f"{path}.insufficient_regime"),
        min_relative_strength=_optional(
            payload["min_relative_strength"],
            _decimal_in,
            f"{path}.min_relative_strength",
        ),
        require_relative_strength=_bool_in(
            payload["require_relative_strength"],
            f"{path}.require_relative_strength",
        ),
        min_abs_percentage_change=_optional(
            payload["min_abs_percentage_change"],
            _decimal_in,
            f"{path}.min_abs_percentage_change",
        ),
        require_change_from_open=_bool_in(
            payload["require_change_from_open"],
            f"{path}.require_change_from_open",
        ),
        require_latest_candle_return=_bool_in(
            payload["require_latest_candle_return"],
            f"{path}.require_latest_candle_return",
        ),
        min_turnover=_optional(payload["min_turnover"], _decimal_in, f"{path}.min_turnover"),
        require_turnover=_bool_in(payload["require_turnover"], f"{path}.require_turnover"),
        min_relative_volume=_optional(
            payload["min_relative_volume"],
            _decimal_in,
            f"{path}.min_relative_volume",
        ),
        require_relative_volume=_bool_in(
            payload["require_relative_volume"],
            f"{path}.require_relative_volume",
        ),
        max_completed_bar_age=_optional(
            payload["max_completed_bar_age"],
            _timedelta_in,
            f"{path}.max_completed_bar_age",
        ),
        bar_duration=_timedelta_in(payload["bar_duration"], f"{path}.bar_duration"),
        require_scan_timestamp_match=_bool_in(
            payload["require_scan_timestamp_match"],
            f"{path}.require_scan_timestamp_match",
        ),
        require_sentiment_timestamp_match=_bool_in(
            payload["require_sentiment_timestamp_match"],
            f"{path}.require_sentiment_timestamp_match",
        ),
        blocking_warnings=_texts_in(payload["blocking_warnings"], f"{path}.blocking_warnings"),
    )


def _evaluation(value, path):
    if not isinstance(value, CandidateEvaluation):
        raise DeskReportEncodingError(f"{path} must be a CandidateEvaluation")
    if not isinstance(value.dimensions, tuple):
        raise DeskReportEncodingError(f"{path}.dimensions must be a tuple")
    return {
        "symbol": _text(value.symbol, f"{path}.symbol"),
        "evaluated_at": _datetime(value.evaluated_at, f"{path}.evaluated_at"),
        "direction": _text(value.direction, f"{path}.direction"),
        "classification": _text(value.classification, f"{path}.classification"),
        "dimensions": [
            _dimension(item, f"{path}.dimensions[{index}]")
            for index, item in enumerate(value.dimensions)
        ],
        "reasons": _texts(value.reasons, f"{path}.reasons"),
        "warnings": _texts(value.warnings, f"{path}.warnings"),
        "unavailable": _texts(value.unavailable, f"{path}.unavailable"),
        "config": _config(value.config, f"{path}.config"),
        "note": _text(value.note, f"{path}.note"),
    }


def _evaluation_in(value, path):
    payload = _mapping(value, path)
    _exact_keys(
        payload,
        {
            "symbol",
            "evaluated_at",
            "direction",
            "classification",
            "dimensions",
            "reasons",
            "warnings",
            "unavailable",
            "config",
            "note",
        },
        path,
    )
    dimensions = payload["dimensions"]
    if not isinstance(dimensions, list):
        raise DeskReportEncodingError(f"{path}.dimensions must be a list")
    return CandidateEvaluation(
        symbol=_text_in(payload["symbol"], f"{path}.symbol"),
        evaluated_at=_datetime_in(payload["evaluated_at"], f"{path}.evaluated_at"),
        direction=_text_in(payload["direction"], f"{path}.direction"),
        classification=_text_in(payload["classification"], f"{path}.classification"),
        dimensions=tuple(
            _dimension_in(item, f"{path}.dimensions[{index}]")
            for index, item in enumerate(dimensions)
        ),
        reasons=_texts_in(payload["reasons"], f"{path}.reasons"),
        warnings=_texts_in(payload["warnings"], f"{path}.warnings"),
        unavailable=_texts_in(payload["unavailable"], f"{path}.unavailable"),
        config=_config_in(payload["config"], f"{path}.config"),
        note=_text_in(payload["note"], f"{path}.note"),
    )


def _evaluations(values, path):
    if not isinstance(values, tuple):
        raise DeskReportEncodingError(f"{path} must be a tuple")
    return [_evaluation(item, f"{path}[{index}]") for index, item in enumerate(values)]


def _evaluations_in(values, path):
    if not isinstance(values, list):
        raise DeskReportEncodingError(f"{path} must be a list")
    return tuple(_evaluation_in(item, f"{path}[{index}]") for index, item in enumerate(values))


def _optional_evaluations(values):
    if values is None:
        return None
    return _evaluations(values, "evaluations")


def _optional_evaluations_in(values):
    if values is None:
        return None
    return _evaluations_in(values, "evaluations")


def _execution(value, path):
    if not isinstance(value, ComponentExecution):
        raise DeskReportEncodingError(f"{path} must be a ComponentExecution")
    return {
        "component": _text(value.component, f"{path}.component"),
        "status": _text(value.status, f"{path}.status"),
        "error_type": _optional(value.error_type, _text, f"{path}.error_type"),
        "error_text": _optional(value.error_text, _text, f"{path}.error_text"),
        "skipped_reason": _optional(value.skipped_reason, _text, f"{path}.skipped_reason"),
        "audit_status": _text(value.audit_status, f"{path}.audit_status"),
        "audit_error_text": _optional(value.audit_error_text, _text, f"{path}.audit_error_text"),
        "run_id": _optional(value.run_id, _whole, f"{path}.run_id"),
    }


def _execution_in(value, path):
    payload = _mapping(value, path)
    _exact_keys(
        payload,
        {
            "component",
            "status",
            "error_type",
            "error_text",
            "skipped_reason",
            "audit_status",
            "audit_error_text",
            "run_id",
        },
        path,
    )
    return ComponentExecution(
        component=_text_in(payload["component"], f"{path}.component"),
        status=_text_in(payload["status"], f"{path}.status"),
        error_type=_optional(payload["error_type"], _text_in, f"{path}.error_type"),
        error_text=_optional(payload["error_text"], _text_in, f"{path}.error_text"),
        skipped_reason=_optional(payload["skipped_reason"], _text_in, f"{path}.skipped_reason"),
        audit_status=_text_in(payload["audit_status"], f"{path}.audit_status"),
        audit_error_text=_optional(payload["audit_error_text"], _text_in, f"{path}.audit_error_text"),
        run_id=_optional(payload["run_id"], _whole_in, f"{path}.run_id"),
    )


def _executions(values):
    if not isinstance(values, tuple):
        raise DeskReportEncodingError("executions must be a tuple")
    return [_execution(item, f"executions[{index}]") for index, item in enumerate(values)]


def _executions_in(values):
    if not isinstance(values, list):
        raise DeskReportEncodingError("executions must be a list")
    return tuple(_execution_in(item, f"executions[{index}]") for index, item in enumerate(values))
