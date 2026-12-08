"""Synthetic desk orchestration tests. No network, no database, and no .env access."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import unittest

from src.agents.candidate_evaluator.models import CLASSIFICATION_EXCLUDED, CLASSIFICATION_QUALIFIED
from src.agents.market_sentiment.models import (
    ASSESSMENT_NOTE,
    BENCHMARK_AVAILABLE,
    EVIDENCE_HIGH,
    REGIME_BULLISH,
    REGIME_INSUFFICIENT,
    BenchmarkAssessment,
    BreadthAssessment,
    MarketSentimentResult,
)
from src.agents.momentum import InstrumentRef
from src.agents.momentum.errors import ScannerError
from src.agents.momentum.models import RESULT_NOTE, WATCHLIST_CANDIDATES, ScanResult, WatchlistCandidate
from src.agents.market_sentiment.errors import SentimentError
from src.market_data import IST, SYNTHETIC_SOURCE, MarketBar
from src.market_data.session import session_bar_times
from src.orchestration import (
    OUTCOME_NONE,
    OUTCOME_QUALIFIED,
    OUTCOME_UNAVAILABLE,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PARTIAL,
    DatabaseAgentRunAudit,
    MemoryAgentRunAudit,
    TradeDeskOrchestrator,
)
from src.orchestration.models import (
    AUDIT_COMPLETED,
    AUDIT_FAILED,
    COMPONENT_EVALUATOR,
    COMPONENT_ORCHESTRATOR,
    COMPONENT_SCANNER,
    COMPONENT_SENTIMENT,
    EXECUTION_COMPLETED,
    EXECUTION_FAILED,
    EXECUTION_SKIPPED,
)

SCAN_DAY = date(2024, 1, 15)
AS_OF = datetime(2024, 1, 15, 10, 0, tzinfo=IST)
FRIDAY = date(2024, 1, 12)


def candle(symbol, day, hour, minute, close, volume=100):
    opened = Decimal(100)
    return MarketBar(
        symbol=symbol,
        exchange="NSE",
        timeframe="5m",
        timestamp=datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST),
        open=opened,
        high=max(opened, close),
        low=min(opened, close),
        close=close,
        volume=volume,
        source=SYNTHETIC_SOURCE,
        is_complete=True,
    )


def morning(symbol, day, last_close):
    bars = []
    for bar_time in session_bar_times(day):
        clock = (bar_time.hour, bar_time.minute)
        if clock > (9, 55):
            break
        close = last_close if clock == (9, 55) else Decimal(100)
        bars.append(candle(symbol, day, bar_time.hour, bar_time.minute, close))
    return bars


def history(symbol, sessions, last_close):
    bars = []
    day = SCAN_DAY - timedelta(days=1)
    found = 0
    while found < sessions:
        if day.weekday() < 5:
            bars.extend(morning(symbol, day, Decimal(100)))
            bars.append(candle(symbol, day, 15, 25, Decimal(100)))
            found += 1
        day -= timedelta(days=1)
    bars.extend(morning(symbol, SCAN_DAY, last_close))
    return bars


def fno(symbol):
    return InstrumentRef(symbol=symbol, is_fno=True, is_active=True)


def universe():
    return (fno("AAA"), fno("BBB"), fno("CCC"), fno("DDD"), fno("EEE"))


def desk_bars(sessions, closes):
    bars = []
    bars.extend(history("NIFTY", sessions, closes["NIFTY"]))
    for symbol, close in closes.items():
        if symbol == "NIFTY":
            continue
        bars.extend(history(symbol, sessions, close))
    return bars


QUALIFIED_CLOSES = {
    "NIFTY": Decimal(110),
    "AAA": Decimal(120),
    "BBB": Decimal(116),
    "CCC": Decimal(112),
    "DDD": Decimal(108),
    "EEE": Decimal(104),
}


def execution(report, component):
    return next(item for item in report.executions if item.component == component)


def sentiment_fixture(regime=REGIME_BULLISH):
    change = Decimal("1") if regime == REGIME_BULLISH else None
    return MarketSentimentResult(
        as_of=AS_OF,
        benchmark=BenchmarkAssessment(
            symbol="NIFTY",
            status=BENCHMARK_AVAILABLE,
            previous_close_change=change,
            change_from_open=change,
            latest_candle_return=change,
            direction="positive" if regime == REGIME_BULLISH else "unavailable",
            latest_completed_timestamp=datetime(2024, 1, 15, 9, 55, tzinfo=IST),
            previous_session=FRIDAY,
            warnings=(),
        ),
        breadth=BreadthAssessment(
            eligible_count=1,
            counted=1,
            excluded_count=0,
            excluded_symbols=(),
            advancing=1,
            declining=0,
            neutral=0,
            advancing_percent=Decimal("100"),
            declining_percent=Decimal("0"),
            neutral_percent=Decimal("0"),
            warnings=(),
        ),
        regime=regime,
        evidence_quality=EVIDENCE_HIGH,
        rule="fixture",
        warnings=(),
        rationale="Fixture sentiment. Not a calculated regime.",
        note=ASSESSMENT_NOTE,
    )


def scan_fixture():
    candidate = WatchlistCandidate(
        symbol="AAA",
        scan_timestamp=AS_OF,
        direction="positive",
        percentage_change=Decimal("3"),
        change_from_open=Decimal("3"),
        latest_candle_return=Decimal("1"),
        relative_strength=Decimal("1"),
        relative_volume=Decimal("1.2"),
        approximate_turnover=Decimal("5000000"),
        latest_completed_timestamp=datetime(2024, 1, 15, 9, 55, tzinfo=IST),
        warnings=(),
    )
    return ScanResult(
        label=WATCHLIST_CANDIDATES,
        note=RESULT_NOTE,
        scan_timestamp=AS_OF,
        timeframe="5m",
        benchmark_symbol="NIFTY",
        benchmark_percentage_change=Decimal("1"),
        benchmark_warnings=(),
        long_watchlist=(candidate,),
        short_watchlist=(),
        unranked=(),
        filtered_by_liquidity=(),
    )


class Raised:
    def __init__(self, error):
        self.error = error
        self.calls = 0

    def assess(self, *args, **kwargs):
        self.calls += 1
        raise self.error

    def scan(self, *args, **kwargs):
        self.calls += 1
        raise self.error

    def evaluate_scan(self, *args, **kwargs):
        self.calls += 1
        raise self.error


class Fixed:
    def __init__(self, value):
        self.value = value
        self.calls = []

    def assess(self, instruments, bars, as_of, benchmark_bars=()):
        self.calls.append((instruments, bars, as_of, benchmark_bars))
        return self.value

    def scan(self, instruments, bars, as_of, benchmark_bars=()):
        self.calls.append((instruments, bars, as_of, benchmark_bars))
        return self.value

    def evaluate_scan(self, scan, sentiment, as_of):
        self.calls.append((scan, sentiment, as_of))
        return self.value


class AuditFinishFails(MemoryAgentRunAudit):
    def finish(self, run_id, status, output_summary=None, error_text=None):
        raise RuntimeError("audit store unavailable")


class OrchestratorTests(unittest.TestCase):
    def test_successful_full_orchestration(self):
        audit = MemoryAgentRunAudit()
        closes = QUALIFIED_CLOSES
        report = TradeDeskOrchestrator(audit=audit).run(
            universe(),
            desk_bars(20, closes),
            datetime(2024, 1, 15, 4, 30, tzinfo=timezone.utc),
        )

        self.assertEqual(report.status, STATUS_COMPLETED)
        self.assertEqual(report.trading_date, SCAN_DAY)
        self.assertEqual(report.evaluated_at.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual(report.evaluated_at.hour, 10)
        self.assertEqual(report.sentiment.regime, REGIME_BULLISH)
        self.assertEqual(report.long_watchlist[0].symbol, "AAA")
        self.assertEqual(report.short_watchlist[0].symbol, "EEE")
        self.assertEqual(report.candidate_outcome, OUTCOME_QUALIFIED)
        self.assertEqual(
            tuple(item.symbol for item in report.qualified_for_review),
            ("AAA", "BBB", "CCC", "CCC", "BBB", "AAA"),
        )
        self.assertEqual(
            tuple(item.symbol for item in report.excluded),
            ("DDD", "EEE", "EEE", "DDD"),
        )
        self.assertIn("floor", report.excluded[0].reasons[0])
        self.assertEqual(report.watch, ())
        self.assertEqual(report.insufficient_data, ())
        self.assertTrue(all(item.status == EXECUTION_COMPLETED for item in report.executions))
        self.assertTrue(all(item.audit_status == AUDIT_COMPLETED for item in report.executions))
        sentiment_audit = next(item for item in audit.runs if item["agent_name"] == COMPONENT_SENTIMENT)
        self.assertEqual(sentiment_audit["output_summary"]["regime"], REGIME_BULLISH)
        self.assertIsNone(sentiment_audit["error_text"])
        self.assertIn("not an order", report.note)
        self.assertFalse(hasattr(report.long_watchlist[0], "entry_price"))

    def test_no_candidates_returned(self):
        report = TradeDeskOrchestrator(audit=MemoryAgentRunAudit()).run(
            (),
            history("NIFTY", 1, Decimal(110)),
            AS_OF,
        )

        self.assertEqual(report.status, STATUS_COMPLETED)
        self.assertEqual(report.long_watchlist, ())
        self.assertEqual(report.short_watchlist, ())
        self.assertEqual(report.evaluations, ())
        self.assertEqual(report.candidate_outcome, OUTCOME_NONE)
        self.assertEqual(report.qualified_for_review, ())

    def test_no_qualified_candidates(self):
        closes = {symbol: Decimal(120) for symbol in ("AAA", "BBB", "CCC", "DDD", "EEE")}
        closes["NIFTY"] = Decimal(101)
        report = TradeDeskOrchestrator(audit=MemoryAgentRunAudit()).run(
            universe(),
            desk_bars(1, closes),
            AS_OF,
        )

        self.assertEqual(report.status, STATUS_COMPLETED)
        self.assertEqual(report.sentiment.regime, REGIME_BULLISH)
        self.assertGreater(len(report.long_watchlist), 0)
        self.assertEqual(report.qualified_for_review, ())
        self.assertGreater(len(report.watch), 0)
        self.assertEqual(report.candidate_outcome, OUTCOME_NONE)

    def test_sentiment_failure_does_not_invent_a_regime(self):
        sentiment = Raised(SentimentError("benchmark unavailable for test"))
        scanner = Fixed(scan_fixture())
        report = TradeDeskOrchestrator(
            sentiment=sentiment,
            scanner=scanner,
            evaluator=Raised(AssertionError("evaluator must not run")),
            audit=MemoryAgentRunAudit(),
        ).run((), (), AS_OF)

        self.assertIsNone(report.sentiment)
        self.assertEqual(report.scan.long_watchlist[0].symbol, "AAA")
        self.assertIsNone(report.evaluations)
        self.assertEqual(report.candidate_outcome, OUTCOME_UNAVAILABLE)
        self.assertEqual(report.status, STATUS_PARTIAL)
        failed = execution(report, COMPONENT_SENTIMENT)
        self.assertEqual(failed.status, EXECUTION_FAILED)
        self.assertEqual(failed.error_type, "SentimentError")
        self.assertEqual(failed.error_text, "SentimentError: benchmark unavailable for test")
        self.assertNotIn("NEUTRAL", failed.error_text)
        self.assertEqual(execution(report, COMPONENT_EVALUATOR).status, EXECUTION_SKIPPED)

    def test_scanner_failure_creates_no_candidates(self):
        report = TradeDeskOrchestrator(
            sentiment=Fixed(sentiment_fixture()),
            scanner=Raised(ScannerError("scanner exploded")),
            evaluator=Raised(AssertionError("evaluator must not run")),
            audit=MemoryAgentRunAudit(),
        ).run((), (), AS_OF)

        self.assertEqual(report.sentiment.regime, REGIME_BULLISH)
        self.assertIsNone(report.scan)
        self.assertEqual(report.long_watchlist, ())
        self.assertEqual(report.short_watchlist, ())
        self.assertIsNone(report.evaluations)
        self.assertEqual(report.candidate_outcome, OUTCOME_UNAVAILABLE)
        self.assertEqual(report.status, STATUS_PARTIAL)
        failed = execution(report, COMPONENT_SCANNER)
        self.assertEqual(failed.error_text, "ScannerError: scanner exploded")

    def test_evaluator_failure_preserves_the_scan(self):
        scan = scan_fixture()
        report = TradeDeskOrchestrator(
            sentiment=Fixed(sentiment_fixture()),
            scanner=Fixed(scan),
            evaluator=Raised(RuntimeError("evaluator exploded")),
            audit=MemoryAgentRunAudit(),
        ).run((), (), AS_OF)

        self.assertIs(report.scan, scan)
        self.assertEqual(report.long_watchlist, scan.long_watchlist)
        self.assertIsNone(report.evaluations)
        self.assertEqual(report.qualified_for_review, ())
        self.assertEqual(report.candidate_outcome, OUTCOME_UNAVAILABLE)
        self.assertEqual(report.status, STATUS_PARTIAL)
        self.assertEqual(
            execution(report, COMPONENT_EVALUATOR).error_text,
            "RuntimeError: evaluator exploded",
        )

    def test_partial_report_names_the_incomplete_section(self):
        report = TradeDeskOrchestrator(
            sentiment=Raised(SentimentError("sentiment down")),
            scanner=Fixed(scan_fixture()),
            evaluator=Raised(AssertionError("evaluator must not run")),
            audit=MemoryAgentRunAudit(),
        ).run((), (), AS_OF)

        self.assertEqual(report.status, STATUS_PARTIAL)
        self.assertIsNone(report.sentiment)
        self.assertIsNotNone(report.scan)
        self.assertIsNone(report.evaluations)
        self.assertIn("market sentiment failed", execution(report, COMPONENT_EVALUATOR).skipped_reason)

    def test_audit_records_success_and_the_original_failure(self):
        audit = MemoryAgentRunAudit()
        TradeDeskOrchestrator(
            sentiment=Fixed(sentiment_fixture(REGIME_INSUFFICIENT)),
            scanner=Raised(ScannerError("scanner exploded")),
            evaluator=Fixed(None),
            audit=audit,
        ).run((), (), AS_OF)

        sentiment_run = next(item for item in audit.runs if item["agent_name"] == COMPONENT_SENTIMENT)
        scanner_run = next(item for item in audit.runs if item["agent_name"] == COMPONENT_SCANNER)
        self.assertEqual(sentiment_run["status"], "COMPLETED")
        self.assertEqual(sentiment_run["output_summary"]["regime"], REGIME_INSUFFICIENT)
        self.assertIsNone(sentiment_run["error_text"])
        self.assertEqual(scanner_run["status"], "FAILED")
        self.assertIsNone(scanner_run["output_summary"])
        self.assertEqual(scanner_run["error_text"], "ScannerError: scanner exploded")
        self.assertNotIn(
            COMPONENT_EVALUATOR,
            tuple(item["agent_name"] for item in audit.runs),
        )

    def test_audit_write_failure_keeps_the_component_result(self):
        sentiment = sentiment_fixture()
        report = TradeDeskOrchestrator(
            sentiment=Fixed(sentiment),
            scanner=Fixed(scan_fixture()),
            evaluator=Raised(RuntimeError("should not hide the scan")),
            audit=AuditFinishFails(),
        ).run((), (), AS_OF)

        self.assertIs(report.sentiment, sentiment)
        self.assertEqual(report.long_watchlist[0].symbol, "AAA")
        recorded = execution(report, COMPONENT_SENTIMENT)
        self.assertEqual(recorded.status, EXECUTION_COMPLETED)
        self.assertIsNone(recorded.error_text)
        self.assertEqual(recorded.audit_status, AUDIT_FAILED)
        self.assertEqual(recorded.audit_error_text, "RuntimeError: audit store unavailable")
        self.assertIsNotNone(recorded.run_id)

    def test_kolkata_date_is_used_when_utc_is_still_the_previous_day(self):
        as_of = datetime(2024, 1, 14, 19, 0, tzinfo=timezone.utc)
        report = TradeDeskOrchestrator(audit=MemoryAgentRunAudit()).run((), (), as_of)

        self.assertEqual(report.trading_date, SCAN_DAY)
        self.assertEqual(report.evaluated_at.hour, 0)
        self.assertEqual(report.evaluated_at.minute, 30)
        self.assertEqual(report.sentiment.regime, REGIME_INSUFFICIENT)
        self.assertEqual(execution(report, COMPONENT_SCANNER).status, EXECUTION_FAILED)
        self.assertIn("09:45", execution(report, COMPONENT_SCANNER).error_text)

    def test_repeated_run_is_identical(self):
        bars = desk_bars(1, {"NIFTY": Decimal(110), "AAA": Decimal(120)})
        instruments = (fno("AAA"),)

        first = TradeDeskOrchestrator(audit=MemoryAgentRunAudit()).run(instruments, bars, AS_OF)
        second = TradeDeskOrchestrator(audit=MemoryAgentRunAudit()).run(instruments, bars, AS_OF)

        self.assertEqual(first, second)

    def test_naive_request_does_not_call_components(self):
        sentiment = Raised(AssertionError("sentiment must not run"))
        scanner = Raised(AssertionError("scanner must not run"))
        evaluator = Raised(AssertionError("evaluator must not run"))
        report = TradeDeskOrchestrator(
            sentiment=sentiment,
            scanner=scanner,
            evaluator=evaluator,
            audit=MemoryAgentRunAudit(),
        ).run((), (), datetime(2024, 1, 15, 10, 0))

        self.assertEqual(sentiment.calls, 0)
        self.assertEqual(scanner.calls, 0)
        self.assertEqual(evaluator.calls, 0)
        self.assertEqual(report.status, STATUS_FAILED)
        self.assertIsNone(report.sentiment)
        self.assertIsNone(report.trading_date)
        self.assertIn("timezone-aware", report.request_error)
        self.assertEqual(execution(report, COMPONENT_SENTIMENT).status, EXECUTION_SKIPPED)
        self.assertEqual(execution(report, COMPONENT_ORCHESTRATOR).status, EXECUTION_FAILED)

    def test_database_audit_adapter_passes_the_original_exception(self):
        calls = []

        def start(agent_name, input_summary=None):
            calls.append(("start", agent_name))
            return len(calls)

        def finish(run_id, status, output_summary=None, error_text=None):
            calls.append(("finish", run_id, status, error_text, output_summary))

        report = TradeDeskOrchestrator(
            sentiment=Raised(SentimentError("benchmark unavailable for test")),
            scanner=Fixed(scan_fixture()),
            evaluator=Fixed(None),
            audit=DatabaseAgentRunAudit(start=start, finish=finish),
        ).run((), (), AS_OF)

        sentiment_finish = next(
            item for item in calls if item[0] == "finish" and item[3] is not None
        )
        self.assertEqual(sentiment_finish[2], "FAILED")
        self.assertEqual(sentiment_finish[3], "SentimentError: benchmark unavailable for test")
        self.assertIsNone(report.sentiment)
        self.assertIsNone(DatabaseAgentRunAudit()._start)

    def test_caller_bars_are_forwarded_unchanged(self):
        sentiment = Fixed(sentiment_fixture())
        scanner = Fixed(scan_fixture())
        evaluator_calls = []

        class RecordingEvaluator:
            def evaluate_scan(self, scan, market, as_of):
                evaluator_calls.append((scan, market, as_of))
                from src.agents.candidate_evaluator.models import EvaluationBatch

                return EvaluationBatch(evaluated_at=as_of, evaluations=())

        bars = (history("NIFTY", 1, Decimal(100))[0],)
        extra = (history("NIFTY", 1, Decimal(100))[1],)
        instruments = (fno("AAA"),)
        TradeDeskOrchestrator(
            sentiment=sentiment,
            scanner=scanner,
            evaluator=RecordingEvaluator(),
            audit=MemoryAgentRunAudit(),
        ).run(instruments, bars, AS_OF, extra)

        self.assertIs(sentiment.calls[0][0], instruments)
        self.assertIs(sentiment.calls[0][1], bars)
        self.assertEqual(sentiment.calls[0][2], AS_OF)
        self.assertIs(sentiment.calls[0][3], extra)
        self.assertIs(scanner.calls[0][1], bars)
        self.assertIs(evaluator_calls[0][0], scanner.value)
        self.assertIs(evaluator_calls[0][1], sentiment.value)


if __name__ == "__main__":
    unittest.main()
