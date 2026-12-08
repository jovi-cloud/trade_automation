"""Desk report encoding. These tests do not use PostgreSQL."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import unittest

from src.agents.candidate_evaluator.config import EvaluatorConfig
from src.agents.candidate_evaluator.models import (
    CLASSIFICATION_EXCLUDED,
    CLASSIFICATION_QUALIFIED,
    DIMENSION_RELATIVE_STRENGTH,
    STATUS_FAIL,
    STATUS_PASS,
    CandidateEvaluation,
    DimensionResult,
)
from src.agents.market_sentiment.models import (
    BENCHMARK_AVAILABLE,
    EVIDENCE_HIGH,
    REGIME_BULLISH,
    BenchmarkAssessment,
    BreadthAssessment,
    MarketSentimentResult,
)
from src.agents.momentum.models import RESULT_NOTE, WATCHLIST_CANDIDATES, ScanResult, WatchlistCandidate
from src.database.report_codec import DeskReportEncodingError, canonical_json, decode_report, encode_report
from src.market_data import IST
from src.orchestration.models import (
    AUDIT_NOT_RECORDED,
    COMPONENT_SENTIMENT,
    EXECUTION_COMPLETED,
    OUTCOME_QUALIFIED,
    STATUS_COMPLETED,
    ComponentExecution,
    DeskReport,
)

AS_OF = datetime(2024, 1, 15, 10, 0, tzinfo=IST)
UTC_CANDLE = datetime(2024, 1, 15, 4, 25, tzinfo=timezone.utc)
PRECISE = Decimal("0.00000010")


def candidate():
    return WatchlistCandidate(
        symbol="AAA",
        scan_timestamp=AS_OF,
        direction="positive",
        percentage_change=Decimal("2.50"),
        change_from_open=Decimal("-1.25"),
        latest_candle_return=None,
        relative_strength=PRECISE,
        relative_volume=None,
        approximate_turnover=Decimal("1000.50"),
        latest_completed_timestamp=UTC_CANDLE,
        warnings=("partial_session",),
        ranking_position=1,
        watchlist="strongest",
        classification="WATCHLIST_CANDIDATE",
    )


def evaluation():
    return CandidateEvaluation(
        symbol="AAA",
        evaluated_at=AS_OF,
        direction="positive",
        classification=CLASSIFICATION_QUALIFIED,
        dimensions=(
            DimensionResult(
                dimension=DIMENSION_RELATIVE_STRENGTH,
                status=STATUS_PASS,
                measured=PRECISE,
                threshold=Decimal("0"),
                reason="relative strength meets the floor",
            ),
        ),
        reasons=("relative strength meets the floor",),
        warnings=(),
        unavailable=("relative_volume",),
        config=EvaluatorConfig(min_turnover=PRECISE),
        note="Candidate review classification only. This is not an entry signal, not an order, not a stop, and not a target.",
    )


def complete_report():
    listed = candidate()
    reviewed = evaluation()
    excluded = replace(
        reviewed,
        classification=CLASSIFICATION_EXCLUDED,
        dimensions=(
            DimensionResult(
                dimension=DIMENSION_RELATIVE_STRENGTH,
                status=STATUS_FAIL,
                measured="BULLISH",
                threshold=None,
                reason="stored text measurement",
            ),
        ),
        reasons=("stored text measurement",),
    )
    return DeskReport(
        evaluated_at=AS_OF,
        trading_date=date(2024, 1, 15),
        sentiment=MarketSentimentResult(
            as_of=AS_OF,
            benchmark=BenchmarkAssessment(
                symbol="NIFTY",
                status=BENCHMARK_AVAILABLE,
                previous_close_change=Decimal("10.00"),
                change_from_open=None,
                latest_candle_return=Decimal("-0.10"),
                direction="positive",
                latest_completed_timestamp=UTC_CANDLE,
                previous_session=date(2024, 1, 12),
                warnings=(),
            ),
            breadth=BreadthAssessment(
                eligible_count=5,
                counted=4,
                excluded_count=1,
                excluded_symbols=("BAD",),
                advancing=4,
                declining=0,
                neutral=0,
                advancing_percent=Decimal("100"),
                declining_percent=Decimal("0"),
                neutral_percent=Decimal("0.00000010"),
                warnings=("stocks_excluded_from_breadth",),
            ),
            regime=REGIME_BULLISH,
            evidence_quality=EVIDENCE_HIGH,
            rule="bullish_previous_close_and_advancing_breadth",
            warnings=("stocks_excluded_from_breadth",),
            rationale="Stored rationale.",
            note="Stored sentiment note.",
        ),
        scan=ScanResult(
            label=WATCHLIST_CANDIDATES,
            note=RESULT_NOTE,
            scan_timestamp=AS_OF,
            timeframe="5m",
            benchmark_symbol="NIFTY",
            benchmark_percentage_change=Decimal("10.00"),
            benchmark_warnings=(),
            long_watchlist=(listed,),
            short_watchlist=(),
            unranked=(),
            filtered_by_liquidity=(),
        ),
        long_watchlist=(listed,),
        short_watchlist=(),
        unranked=(),
        filtered_by_liquidity=(),
        evaluations=(reviewed, excluded),
        qualified_for_review=(reviewed,),
        watch=(),
        excluded=(excluded,),
        insufficient_data=(),
        candidate_outcome=OUTCOME_QUALIFIED,
        data_quality_warnings=("partial_session", "stocks_excluded_from_breadth"),
        executions=(
            ComponentExecution(
                component=COMPONENT_SENTIMENT,
                status=EXECUTION_COMPLETED,
                error_type=None,
                error_text=None,
                skipped_reason=None,
                audit_status=AUDIT_NOT_RECORDED,
                audit_error_text=None,
                run_id=None,
            ),
        ),
        status=STATUS_COMPLETED,
        request_error=None,
        note="Stored desk note.",
    )


class CodecTests(unittest.TestCase):
    def test_round_trip_preserves_the_report(self):
        report = complete_report()

        restored = decode_report(encode_report(report))

        self.assertEqual(restored, report)
        self.assertEqual(restored.qualified_for_review[0].dimensions[0].measured, PRECISE)
        self.assertEqual(restored.excluded[0].dimensions[0].measured, "BULLISH")
        self.assertIsNone(restored.long_watchlist[0].relative_volume)
        self.assertIsNone(restored.executions[0].run_id)

    def test_decimal_text_keeps_exact_digits(self):
        encoded = canonical_json(encode_report(complete_report()))

        self.assertIn('"decimal":"0.00000010"', encoded)
        self.assertNotIn("1e-7", encoded.lower())

    def test_float_is_rejected(self):
        report = complete_report()
        floated = replace(
            report,
            long_watchlist=(replace(report.long_watchlist[0], percentage_change=1.5),),
        )

        with self.assertRaises(DeskReportEncodingError):
            encode_report(floated)

    def test_timestamp_offset_is_preserved(self):
        restored = decode_report(encode_report(complete_report()))

        self.assertEqual(restored.evaluated_at.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual(restored.evaluated_at.isoformat(), "2024-01-15T10:00:00+05:30")
        candle = restored.long_watchlist[0].latest_completed_timestamp
        self.assertEqual(candle.utcoffset(), timedelta(0))
        self.assertEqual(candle.isoformat(), "2024-01-15T04:25:00+00:00")

    def test_naive_timestamp_is_rejected(self):
        report = replace(
            complete_report(),
            evaluated_at=datetime(2024, 1, 15, 10, 0),
        )

        with self.assertRaises(DeskReportEncodingError):
            encode_report(report)

    def test_null_trading_date_stays_null(self):
        report = replace(
            complete_report(),
            trading_date=None,
            evaluated_at=None,
            request_error="as_of must be timezone-aware",
            status="FAILED",
        )

        encoded = encode_report(report)

        self.assertIsNone(encoded["trading_date"])
        self.assertIsNone(encoded["evaluated_at"])
        self.assertEqual(decode_report(encoded), report)

    def test_lists_are_not_rebuilt_from_each_other(self):
        report = complete_report()
        altered = replace(report, qualified_for_review=(), evaluations=None)

        restored = decode_report(encode_report(altered))

        self.assertIsNone(restored.evaluations)
        self.assertEqual(restored.qualified_for_review, ())
        self.assertEqual(restored.long_watchlist, report.long_watchlist)


if __name__ == "__main__":
    unittest.main()
