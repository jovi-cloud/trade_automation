"""Synthetic tests for trade-candidate review. No network and no database writes."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from src.agents.candidate_evaluator import (
    CLASSIFICATION_EXCLUDED,
    CLASSIFICATION_INSUFFICIENT,
    CLASSIFICATION_QUALIFIED,
    CLASSIFICATION_WATCH,
    EVALUATION_NOTE,
    EvaluatorConfig,
    EvaluatorError,
    TradeCandidateEvaluator,
)
from src.agents.candidate_evaluator.models import (
    DIMENSION_DATA_QUALITY,
    DIMENSION_LIQUIDITY,
    DIMENSION_REGIME,
    DIMENSION_RELATIVE_STRENGTH,
    DIMENSION_RELATIVE_VOLUME,
    STATUS_FAIL,
    STATUS_PASS,
    STATUS_UNAVAILABLE,
    STATUS_UNCONFIRMED,
)
from src.agents.market_sentiment.models import (
    BENCHMARK_AVAILABLE,
    EVIDENCE_HIGH,
    REGIME_BEARISH,
    REGIME_BULLISH,
    REGIME_NEUTRAL,
    BenchmarkAssessment,
    BreadthAssessment,
    MarketSentimentResult,
)
from src.agents.momentum.models import (
    RESULT_NOTE,
    WARNING_FORMING,
    WARNING_INCOMPLETE,
    WARNING_INVALID,
    WARNING_RELATIVE_STRENGTH,
    WARNING_VOLUME_HISTORY,
    WATCHLIST_CANDIDATES,
    ScanResult,
    WatchlistCandidate,
)
from src.market_data import IST

AS_OF = datetime(2024, 1, 15, 10, 0, tzinfo=IST)
LATEST = datetime(2024, 1, 15, 9, 55, tzinfo=IST)


def candidate(direction="positive", **overrides):
    positive = direction == "positive"
    change = Decimal("3") if positive else Decimal("-3")
    strength = Decimal("1.5") if positive else Decimal("-1.5")
    values = {
        "symbol": "AAA",
        "scan_timestamp": AS_OF,
        "direction": direction,
        "percentage_change": change,
        "change_from_open": change,
        "latest_candle_return": Decimal("0.4") if positive else Decimal("-0.4"),
        "relative_strength": strength,
        "relative_volume": Decimal("1.2"),
        "approximate_turnover": Decimal("5000000"),
        "latest_completed_timestamp": LATEST,
        "warnings": (),
    }
    values.update(overrides)
    return WatchlistCandidate(**values)


def sentiment(regime):
    if regime == REGIME_BULLISH:
        change = Decimal("1")
        direction = "positive"
    elif regime == REGIME_BEARISH:
        change = Decimal("-1")
        direction = "negative"
    else:
        change = Decimal("0")
        direction = "neutral"
    return MarketSentimentResult(
        as_of=AS_OF,
        benchmark=BenchmarkAssessment(
            symbol="NIFTY",
            status=BENCHMARK_AVAILABLE,
            previous_close_change=change,
            change_from_open=change,
            latest_candle_return=change,
            direction=direction,
            latest_completed_timestamp=LATEST,
            previous_session=datetime(2024, 1, 12).date(),
            warnings=(),
        ),
        breadth=BreadthAssessment(
            eligible_count=10,
            counted=10,
            excluded_count=0,
            excluded_symbols=(),
            advancing=8,
            declining=1,
            neutral=1,
            advancing_percent=Decimal("80"),
            declining_percent=Decimal("10"),
            neutral_percent=Decimal("10"),
            warnings=(),
        ),
        regime=regime,
        evidence_quality=EVIDENCE_HIGH,
        rule="test-fixture",
        warnings=(),
        rationale="Synthetic regime fixture. Not a market reading.",
    )


def dimension(result, name):
    return next(item for item in result.dimensions if item.dimension == name)


class EvaluatorTests(unittest.TestCase):
    def test_strong_long_in_a_bullish_regime_is_qualified(self):
        review = candidate()
        as_of = datetime(2024, 1, 15, 4, 30, tzinfo=timezone.utc)

        result = TradeCandidateEvaluator().evaluate(review, sentiment(REGIME_BULLISH), as_of)

        self.assertEqual(result.symbol, "AAA")
        self.assertEqual(result.direction, "positive")
        self.assertEqual(result.evaluated_at.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual(result.evaluated_at.hour, 10)
        self.assertEqual(result.classification, CLASSIFICATION_QUALIFIED)
        self.assertEqual(dimension(result, DIMENSION_REGIME).status, STATUS_PASS)
        self.assertEqual(dimension(result, DIMENSION_RELATIVE_STRENGTH).measured, Decimal("1.5"))
        self.assertEqual(result.unavailable, ())
        self.assertIn("BULLISH", " ".join(result.reasons))
        self.assertIn("not an order", result.note)
        self.assertEqual(result.note, EVALUATION_NOTE)
        self.assertEqual(review.classification, "WATCHLIST_CANDIDATE")

    def test_strong_short_in_a_bearish_regime_is_qualified(self):
        result = TradeCandidateEvaluator().evaluate(
            candidate("negative", symbol="BBB"),
            sentiment(REGIME_BEARISH),
            AS_OF,
        )

        self.assertEqual(result.symbol, "BBB")
        self.assertEqual(result.direction, "negative")
        self.assertEqual(result.classification, CLASSIFICATION_QUALIFIED)
        self.assertEqual(dimension(result, DIMENSION_REGIME).measured, REGIME_BEARISH)
        self.assertIn("short", " ".join(result.reasons))

    def test_candidate_against_the_regime_is_excluded(self):
        result = TradeCandidateEvaluator().evaluate(
            candidate(),
            sentiment(REGIME_BEARISH),
            AS_OF,
        )

        self.assertEqual(result.classification, CLASSIFICATION_EXCLUDED)
        self.assertEqual(dimension(result, DIMENSION_REGIME).status, STATUS_FAIL)
        self.assertIn("opposes", result.reasons[0])

    def test_neutral_regime_does_not_exclude(self):
        result = TradeCandidateEvaluator().evaluate(
            candidate(),
            sentiment(REGIME_NEUTRAL),
            AS_OF,
        )

        self.assertEqual(result.classification, CLASSIFICATION_WATCH)
        self.assertNotEqual(result.classification, CLASSIFICATION_EXCLUDED)
        self.assertEqual(dimension(result, DIMENSION_REGIME).status, STATUS_UNCONFIRMED)
        self.assertIn("NEUTRAL", " ".join(result.reasons))

    def test_missing_relative_strength_stays_unavailable(self):
        review = candidate(
            relative_strength=None,
            warnings=(WARNING_RELATIVE_STRENGTH,),
        )

        result = TradeCandidateEvaluator().evaluate(review, sentiment(REGIME_BULLISH), AS_OF)

        measured = dimension(result, DIMENSION_RELATIVE_STRENGTH)
        self.assertIsNone(measured.measured)
        self.assertNotEqual(measured.measured, Decimal("0"))
        self.assertEqual(measured.status, STATUS_UNAVAILABLE)
        self.assertIn("relative_strength", result.unavailable)
        self.assertEqual(result.classification, CLASSIFICATION_INSUFFICIENT)
        self.assertIsNone(review.relative_strength)

    def test_missing_relative_volume_names_the_history_gap(self):
        result = TradeCandidateEvaluator().evaluate(
            candidate(relative_volume=None, warnings=(WARNING_VOLUME_HISTORY,)),
            sentiment(REGIME_BULLISH),
            AS_OF,
        )

        measured = dimension(result, DIMENSION_RELATIVE_VOLUME)
        self.assertIsNone(measured.measured)
        self.assertEqual(measured.status, STATUS_UNAVAILABLE)
        self.assertIn("prior sessions", measured.reason)
        self.assertIn("relative_volume", result.unavailable)
        self.assertEqual(result.classification, CLASSIFICATION_WATCH)

    def test_low_liquidity_is_excluded_only_against_a_configured_floor(self):
        config = EvaluatorConfig(min_turnover=Decimal("10000000"))

        result = TradeCandidateEvaluator(config).evaluate(
            candidate(approximate_turnover=Decimal("1000")),
            sentiment(REGIME_BULLISH),
            AS_OF,
        )

        measured = dimension(result, DIMENSION_LIQUIDITY)
        self.assertEqual(measured.status, STATUS_FAIL)
        self.assertEqual(measured.measured, Decimal("1000"))
        self.assertEqual(measured.threshold, Decimal("10000000"))
        self.assertEqual(result.classification, CLASSIFICATION_EXCLUDED)
        self.assertEqual(result.config.min_turnover, Decimal("10000000"))

    def test_missing_turnover_is_not_treated_as_zero(self):
        result = TradeCandidateEvaluator().evaluate(
            candidate(approximate_turnover=None),
            sentiment(REGIME_BULLISH),
            AS_OF,
        )

        measured = dimension(result, DIMENSION_LIQUIDITY)
        self.assertIsNone(measured.measured)
        self.assertEqual(measured.status, STATUS_UNAVAILABLE)
        self.assertIn("approximate_turnover", result.unavailable)
        self.assertEqual(result.classification, CLASSIFICATION_INSUFFICIENT)
        self.assertNotIn("below", measured.reason)

    def test_invalid_incomplete_and_stale_data_are_insufficient(self):
        agent = TradeCandidateEvaluator()
        bullish = sentiment(REGIME_BULLISH)

        invalid = agent.evaluate(
            candidate(warnings=(WARNING_INVALID,)),
            bullish,
            AS_OF,
        )
        incomplete = agent.evaluate(
            candidate(warnings=(WARNING_INCOMPLETE, WARNING_FORMING)),
            bullish,
            AS_OF,
        )
        stale = agent.evaluate(
            candidate(
                latest_completed_timestamp=datetime(2024, 1, 15, 9, 15, tzinfo=IST),
            ),
            bullish,
            AS_OF,
        )
        future = agent.evaluate(
            candidate(
                latest_completed_timestamp=datetime(2024, 1, 15, 10, 0, tzinfo=IST),
            ),
            bullish,
            AS_OF,
        )

        self.assertEqual(invalid.classification, CLASSIFICATION_INSUFFICIENT)
        self.assertEqual(dimension(invalid, DIMENSION_DATA_QUALITY).status, STATUS_FAIL)
        self.assertIn(WARNING_INVALID, dimension(invalid, DIMENSION_DATA_QUALITY).reason)
        self.assertEqual(incomplete.classification, CLASSIFICATION_INSUFFICIENT)
        self.assertIn(WARNING_INCOMPLETE, dimension(incomplete, DIMENSION_DATA_QUALITY).reason)
        self.assertEqual(stale.classification, CLASSIFICATION_INSUFFICIENT)
        self.assertIn("max_completed_bar_age", dimension(stale, DIMENSION_DATA_QUALITY).reason)
        self.assertEqual(future.classification, CLASSIFICATION_INSUFFICIENT)
        self.assertIn("after the evaluation time", dimension(future, DIMENSION_DATA_QUALITY).reason)

    def test_repeated_evaluation_is_identical(self):
        agent = TradeCandidateEvaluator()
        review = candidate()
        market = sentiment(REGIME_BULLISH)

        self.assertEqual(
            agent.evaluate(review, market, AS_OF),
            agent.evaluate(review, market, AS_OF),
        )

    def test_classification_precedence(self):
        agent = TradeCandidateEvaluator()
        floored = TradeCandidateEvaluator(EvaluatorConfig(min_turnover=Decimal("10000000")))
        bullish = sentiment(REGIME_BULLISH)
        bearish = sentiment(REGIME_BEARISH)

        invalid_and_opposed = agent.evaluate(
            candidate(warnings=(WARNING_INVALID,), approximate_turnover=Decimal("1")),
            bearish,
            AS_OF,
        )
        opposed_and_missing_volume = agent.evaluate(
            candidate(relative_volume=None, warnings=(WARNING_VOLUME_HISTORY,)),
            bearish,
            AS_OF,
        )
        neutral_and_missing_volume = agent.evaluate(
            candidate(relative_volume=None, warnings=(WARNING_VOLUME_HISTORY,)),
            sentiment(REGIME_NEUTRAL),
            AS_OF,
        )
        missing_strength_and_low_turnover = floored.evaluate(
            candidate(relative_strength=None, approximate_turnover=Decimal("1")),
            bullish,
            AS_OF,
        )

        self.assertEqual(invalid_and_opposed.classification, CLASSIFICATION_INSUFFICIENT)
        self.assertEqual(dimension(invalid_and_opposed, DIMENSION_REGIME).status, STATUS_FAIL)
        self.assertEqual(opposed_and_missing_volume.classification, CLASSIFICATION_EXCLUDED)
        self.assertEqual(
            dimension(opposed_and_missing_volume, DIMENSION_RELATIVE_VOLUME).status,
            STATUS_UNAVAILABLE,
        )
        self.assertEqual(neutral_and_missing_volume.classification, CLASSIFICATION_WATCH)
        self.assertEqual(missing_strength_and_low_turnover.classification, CLASSIFICATION_INSUFFICIENT)
        self.assertEqual(
            dimension(missing_strength_and_low_turnover, DIMENSION_LIQUIDITY).status,
            STATUS_FAIL,
        )

    def test_configuration_overrides(self):
        long_candidate = candidate()
        bullish = sentiment(REGIME_BULLISH)
        bearish = sentiment(REGIME_BEARISH)

        aligned_without_exclusion = TradeCandidateEvaluator(
            EvaluatorConfig(exclude_opposed_regime=False)
        ).evaluate(long_candidate, bearish, AS_OF)
        stricter_strength = TradeCandidateEvaluator(
            EvaluatorConfig(min_relative_strength=Decimal("5"))
        ).evaluate(long_candidate, bullish, AS_OF)
        required_volume = TradeCandidateEvaluator(
            EvaluatorConfig(require_relative_volume=True)
        ).evaluate(
            candidate(relative_volume=None, warnings=(WARNING_VOLUME_HISTORY,)),
            bullish,
            AS_OF,
        )
        warnings_visible_but_not_blocking = TradeCandidateEvaluator(
            EvaluatorConfig(blocking_warnings=())
        ).evaluate(candidate(warnings=(WARNING_INVALID,)), bullish, AS_OF)

        self.assertEqual(aligned_without_exclusion.classification, CLASSIFICATION_WATCH)
        self.assertEqual(dimension(aligned_without_exclusion, DIMENSION_REGIME).status, STATUS_UNCONFIRMED)
        self.assertEqual(stricter_strength.classification, CLASSIFICATION_EXCLUDED)
        self.assertEqual(
            dimension(stricter_strength, DIMENSION_RELATIVE_STRENGTH).measured,
            Decimal("1.5"),
        )
        self.assertEqual(required_volume.classification, CLASSIFICATION_INSUFFICIENT)
        self.assertEqual(warnings_visible_but_not_blocking.classification, CLASSIFICATION_QUALIFIED)
        self.assertIn(WARNING_INVALID, warnings_visible_but_not_blocking.warnings)
        with self.assertRaises(EvaluatorError):
            EvaluatorConfig(min_turnover=1000.0)
        with self.assertRaises(EvaluatorError):
            EvaluatorConfig(min_relative_strength=Decimal("-1"))

    def test_naive_as_of_is_rejected(self):
        with self.assertRaises(EvaluatorError):
            TradeCandidateEvaluator().evaluate(
                candidate(),
                sentiment(REGIME_BULLISH),
                datetime(2024, 1, 15, 10, 0),
            )

    def test_scan_lists_keep_their_order_and_scanner_metrics(self):
        long_candidate = candidate(symbol="UP")
        short_candidate = candidate("negative", symbol="DOWN")
        scan = ScanResult(
            label=WATCHLIST_CANDIDATES,
            note=RESULT_NOTE,
            scan_timestamp=AS_OF,
            timeframe="5m",
            benchmark_symbol="NIFTY",
            benchmark_percentage_change=Decimal("1"),
            benchmark_warnings=(),
            long_watchlist=(long_candidate,),
            short_watchlist=(short_candidate,),
            unranked=(),
            filtered_by_liquidity=(),
        )

        batch = TradeCandidateEvaluator().evaluate_scan(scan, sentiment(REGIME_BULLISH), AS_OF)

        self.assertEqual(tuple(item.symbol for item in batch.evaluations), ("UP", "DOWN"))
        self.assertEqual(batch.evaluations[0].classification, CLASSIFICATION_QUALIFIED)
        self.assertEqual(batch.evaluations[1].classification, CLASSIFICATION_EXCLUDED)
        self.assertEqual(batch.evaluations[0].dimensions[2].measured, long_candidate.percentage_change)
        self.assertEqual(long_candidate.relative_strength, Decimal("1.5"))
        self.assertEqual(short_candidate.percentage_change, Decimal("-3"))
