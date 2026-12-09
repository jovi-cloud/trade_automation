"""Tests for Stage L7.2 Research Question Refinement & Feasibility Engine."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from zoneinfo import ZoneInfo

from src.market_data import (
    DEFAULT_CALENDAR_PATH,
    CalendarEntry,
    MarketBar,
    NseMarketCalendar,
    SESSION_TYPE_REGULAR,
    VERIFICATION_VERIFIED,
    VOLUME_UNAVAILABLE,
)
from src.research import ResearchDatasetBuilder
from src.research.coverage import HistoricalCoverageAnalyzer
from src.research.lab import (
    DATA_STATUS_AVAILABLE,
    DATA_STATUS_NOT_ESTABLISHED,
    DATA_STATUS_PARTIALLY_AVAILABLE,
    DATA_STATUS_UNAVAILABLE,
    FEASIBILITY_DATA_UNAVAILABLE,
    FEASIBILITY_FEASIBLE,
    FEASIBILITY_FEASIBLE_WITH_LIMITATIONS,
    FEASIBILITY_INSUFFICIENT_SAMPLE,
    FEASIBILITY_NEEDS_REFINEMENT,
    FEASIBILITY_NOT_ASSESSABLE,
    JsonResearchWorkspaceStore,
    QuestionClarificationSpec,
    QuestionRefinementEngine,
    ResearchQuestionWorkspace,
)


IST = ZoneInfo("Asia/Kolkata")


class _StubRepo:
    name = "stub_repo"

    def __init__(self, bars: tuple[MarketBar, ...] = ()) -> None:
        self._bars = bars

    def get_historical_bars(self, symbol, timeframe, start, end):
        return tuple(
            b
            for b in self._bars
            if b.symbol == symbol
            and b.timeframe == timeframe
            and start <= b.timestamp < end
        )


def _bar(ts: datetime, *, timeframe: str = "5m") -> MarketBar:
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=Decimal("24000"),
        high=Decimal("24020"),
        low=Decimal("23990"),
        close=Decimal("24010"),
        volume=0,
        source="kite_historical",
        is_complete=True,
        volume_status=VOLUME_UNAVAILABLE,
    )


def _calendar_two_days() -> NseMarketCalendar:
    return NseMarketCalendar(
        entries=(
            CalendarEntry(
                trading_date=date(2030, 1, 3),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(9, 30),
                source="test_cal",
                verification_status=VERIFICATION_VERIFIED,
            ),
            CalendarEntry(
                trading_date=date(2030, 1, 4),
                session_type=SESSION_TYPE_REGULAR,
                open_time=time(9, 15),
                close_time=time(9, 30),
                source="test_cal",
                verification_status=VERIFICATION_VERIFIED,
            ),
        ),
        verified_date_ranges=((date(2030, 1, 3), date(2030, 1, 4)),),
        default_source="test_cal",
    )


class TestQuestionRefinementAndFeasibility(unittest.TestCase):
    """Covers all L7.2 refinement and feasibility requirements."""

    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.store = JsonResearchWorkspaceStore(Path(self._tmpdir.name))
        self.now = datetime(2030, 1, 5, 10, 0, tzinfo=IST)
        self.ws = ResearchQuestionWorkspace(self.store, clock=lambda: self.now)
        self.cal = _calendar_two_days()
        self.bars_d3 = tuple(
            _bar(datetime(2030, 1, 3, 9, 15, tzinfo=IST) + timedelta(minutes=5 * i))
            for i in range(3)
        )
        self.bars_d4 = tuple(
            _bar(datetime(2030, 1, 4, 9, 15, tzinfo=IST) + timedelta(minutes=5 * i))
            for i in range(3)
        )
        self.full_ds = ResearchDatasetBuilder(
            _StubRepo(self.bars_d3 + self.bars_d4),
            self.cal,
            clock=lambda: self.now,
        ).build(
            symbol="NIFTY",
            timeframe="5m",
            start=datetime(2030, 1, 3, 9, 15, tzinfo=IST),
            end=datetime(2030, 1, 4, 9, 30, tzinfo=IST),
        )
        self.engine = QuestionRefinementEngine(clock=lambda: self.now)

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def test_01_ambiguous_rough_idea_needs_refinement_and_preserves_original(self) -> None:
        q = self.ws.create_question("Does Monday behave differently from Friday?")
        orig_title = q.title

        assessment = self.engine.assess(q, workspace_store=self.store)

        self.assertEqual(assessment.feasibility_status, FEASIBILITY_NEEDS_REFINEMENT)
        self.assertIn("operational_metric_definition", assessment.missing_definitions)
        self.assertIn("timeframe", assessment.missing_definitions)
        self.assertIn("population_or_session_scope", assessment.missing_definitions)
        self.assertGreater(len(assessment.ambiguities), 0)
        self.assertGreater(len(assessment.suggested_formulations), 0)
        # Original question must NEVER be overwritten
        self.assertEqual(self.ws.get_question(q.question_id).title, orig_title)

    def test_02_clear_refined_question_with_complete_dataset_is_feasible(self) -> None:
        q = self.ws.create_question(
            "Compare daily session close-to-open percentage return across verified NIFTY 5m sessions",
            description="Measure (close - open) / open for each complete verified session.",
        )
        spec = QuestionClarificationSpec(
            metric_definition="session_close_to_open_return_pct",
            timeframe="5m",
            start_date=date(2030, 1, 3),
            end_date=date(2030, 1, 4),
            population_definition="all verified NSE regular sessions",
            incomplete_session_policy="exclude",
            min_sample_sessions=2,
        )
        assessment = self.engine.assess(
            q,
            spec=spec,
            dataset=self.full_ds,
            workspace_store=self.store,
        )

        self.assertEqual(assessment.feasibility_status, FEASIBILITY_FEASIBLE)
        self.assertEqual(assessment.data_availability_status, DATA_STATUS_AVAILABLE)
        self.assertEqual(assessment.dataset_id, self.full_ds.dataset_id)
        self.assertEqual(assessment.dataset_fingerprint, self.full_ds.sha256_fingerprint)
        self.assertEqual(assessment.verified_session_count, 2)

    def test_03_nifty_volume_unavailability_marks_data_unavailable(self) -> None:
        q = self.ws.create_question(
            "Does NIFTY 5m trading volume spike in the final 30 minutes?",
            description="Compare 5m volume in 15:00-15:30 vs rest of session.",
        )
        spec = QuestionClarificationSpec(
            metric_definition="5m_volume_ratio",
            timeframe="5m",
            population_definition="all verified sessions",
            incomplete_session_policy="exclude",
            required_fields=("ohlc", "volume"),
        )
        assessment = self.engine.assess(q, spec=spec, dataset=self.full_ds)

        self.assertEqual(assessment.feasibility_status, FEASIBILITY_DATA_UNAVAILABLE)
        self.assertEqual(assessment.data_availability_status, DATA_STATUS_UNAVAILABLE)
        self.assertTrue(any("UNAVAILABLE" in lim for lim in assessment.data_limitations))

    def test_04_unverified_calendar_dates_not_assessable(self) -> None:
        empty_cal = NseMarketCalendar.from_json_file(DEFAULT_CALENDAR_PATH)
        unverified_ds = ResearchDatasetBuilder(
            _StubRepo(self.bars_d3),
            empty_cal,
            clock=lambda: self.now,
        ).build(
            symbol="NIFTY",
            timeframe="5m",
            start=datetime(2030, 1, 3, 9, 15, tzinfo=IST),
            end=datetime(2030, 1, 3, 9, 30, tzinfo=IST),
        )
        q = self.ws.create_question("Measure 5m range on 2030-01-03")
        spec = QuestionClarificationSpec(
            metric_definition="high_low_range",
            timeframe="5m",
            population_definition="verified sessions",
            incomplete_session_policy="exclude",
        )
        assessment = self.engine.assess(q, spec=spec, dataset=unverified_ds)

        self.assertEqual(assessment.feasibility_status, FEASIBILITY_NOT_ASSESSABLE)
        self.assertEqual(assessment.data_availability_status, DATA_STATUS_NOT_ESTABLISHED)

    def test_05_partial_dataset_coverage_is_feasible_with_limitations(self) -> None:
        # Day 3 complete, Day 4 has partial edge gap (only 09:25 present)
        partial_ds = ResearchDatasetBuilder(
            _StubRepo(self.bars_d3 + (self.bars_d4[-1],)),
            self.cal,
            clock=lambda: self.now,
        ).build(
            symbol="NIFTY",
            timeframe="5m",
            start=datetime(2030, 1, 3, 9, 15, tzinfo=IST),
            end=datetime(2030, 1, 4, 9, 30, tzinfo=IST),
        )
        q = self.ws.create_question("Measure 5m session range distribution")
        spec = QuestionClarificationSpec(
            metric_definition="session_range_pct",
            timeframe="5m",
            population_definition="verified sessions",
            incomplete_session_policy="exclude",
            min_sample_sessions=1,
        )
        assessment = self.engine.assess(q, spec=spec, dataset=partial_ds)

        self.assertEqual(assessment.feasibility_status, FEASIBILITY_FEASIBLE_WITH_LIMITATIONS)
        self.assertEqual(assessment.data_availability_status, DATA_STATUS_PARTIALLY_AVAILABLE)

    def test_06_insufficient_sample_detected(self) -> None:
        q = self.ws.create_question("Compare 5m session returns across 30 days")
        spec = QuestionClarificationSpec(
            metric_definition="session_return_pct",
            timeframe="5m",
            population_definition="verified sessions",
            incomplete_session_policy="exclude",
            min_sample_sessions=30,
        )
        assessment = self.engine.assess(q, spec=spec, dataset=self.full_ds)
        self.assertEqual(assessment.feasibility_status, FEASIBILITY_INSUFFICIENT_SAMPLE)

    def test_07_coverage_analyzer_integration_without_dataset(self) -> None:
        analyzer = HistoricalCoverageAnalyzer(
            _StubRepo(self.bars_d3 + self.bars_d4),
            self.cal,
            clock=lambda: self.now,
        )
        engine = QuestionRefinementEngine(coverage_analyzer=analyzer, clock=lambda: self.now)
        q = self.ws.create_question("Arbitrary topic: 5m close dispersion across sessions")
        spec = QuestionClarificationSpec(
            metric_definition="close_dispersion",
            timeframe="5m",
            start_date=date(2030, 1, 3),
            end_date=date(2030, 1, 4),
            population_definition="verified regular sessions",
            incomplete_session_policy="exclude",
            min_sample_sessions=2,
        )
        assessment = engine.assess(q, spec=spec)
        self.assertEqual(assessment.feasibility_status, FEASIBILITY_FEASIBLE)
        self.assertEqual(assessment.verified_session_count, 2)

    def test_08_overlapping_detection_and_persistence_across_restarts(self) -> None:
        q1 = self.ws.create_question("Does Monday behave differently from Friday in NIFTY?")
        q2 = self.ws.create_question("Does Friday behave differently from Monday in NIFTY?")

        assessment = self.engine.assess(
            q2,
            existing_questions=self.ws.list_questions(),
            workspace_store=self.store,
        )
        self.assertIn(q1.question_id, assessment.overlapping_question_ids)

        # Simulate restart
        restarted_store = JsonResearchWorkspaceStore(self.store.workspace_dir)
        restarted_ws = ResearchQuestionWorkspace(restarted_store)
        refs = restarted_ws.get_refinements(q2.question_id)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0], assessment)
        self.assertEqual(restarted_ws.get_history(q2.question_id)[-1].event_type, "REFINED")


if __name__ == "__main__":
    unittest.main()
