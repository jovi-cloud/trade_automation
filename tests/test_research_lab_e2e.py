"""End-to-End Acceptance & Security Audit Tests for Stage L7.6."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zoneinfo import ZoneInfo

from src.market_data.calendar import VERIFICATION_UNVERIFIED, VERIFICATION_VERIFIED
from src.market_data.models import MarketBar, VOLUME_UNAVAILABLE
from src.market_data.session_integrity import (
    INTEGRITY_COMPLETE,
    INTEGRITY_UNVERIFIED,
    SessionIntegrityReport,
)
from src.research.lab import (
    AggregateExpr,
    ArithmeticExpr,
    BOOTSTRAP_METHOD_SESSION_BLOCK,
    CORRECTION_HOLM,
    ComparisonExpr,
    DATA_STATUS_UNAVAILABLE,
    EventConditionExpr,
    EventDefinition,
    ExecutionEligibilityError,
    FEASIBILITY_DATA_UNAVAILABLE,
    FieldRef,
    LiteralValue,
    MeasurementHorizon,
    OperationalMetricDefinition,
    OutcomeDefinition,
    ProtocolValidationError,
    QuestionClarificationSpec,
    ResearchLabService,
    StatisticalEvaluationConfig,
    StatisticalValidationError,
    TYPE_NUMERIC,
    TimeWindowSpec,
    VariableDefinition,
    WorkspaceCorruptionError,
    WorkspaceLockError,
    bootstrap_confidence_interval,
)
from src.research.manifest import build_dataset_id, compute_dataset_fingerprint
from src.research.models import ResearchDataset, ResearchDatasetManifest

IST = ZoneInfo("Asia/Kolkata")


def _make_multi_session_dataset(
    *,
    verified: bool = True,
    bars_per_day: int = 6,
) -> ResearchDataset:
    days = [datetime(2026, 6, 1, 9, 15, tzinfo=IST), datetime(2026, 6, 2, 9, 15, tzinfo=IST)]
    bars: list[MarketBar] = []
    for d_idx, t0 in enumerate(days):
        for i in range(bars_per_day):
            base = Decimal("22500") + Decimal(d_idx * 50 + i * 10)
            spread = Decimal("30") if i in (1, 3) else Decimal("12")
            bars.append(
                MarketBar(
                    symbol="NIFTY",
                    exchange="NSE",
                    timeframe="5m",
                    timestamp=t0 + timedelta(minutes=5 * i),
                    open=base,
                    high=base + spread,
                    low=base - Decimal("5"),
                    close=base + Decimal("6"),
                    volume=0,
                    volume_status=VOLUME_UNAVAILABLE,
                    source="kite_historical",
                    is_complete=True,
                )
            )
    bars_t = tuple(bars)
    start, end = bars_t[0].timestamp, bars_t[-1].timestamp
    fp = compute_dataset_fingerprint(
        symbol="NIFTY", timeframe="5m", start=start, end=end, bars=bars_t
    )
    ds_id = build_dataset_id("NIFTY", "5m", fp)

    if verified:
        reports = tuple(
            SessionIntegrityReport(
                symbol="NIFTY",
                trading_date=d.date(),
                timeframe="5m",
                session_type="REGULAR",
                verification_status=VERIFICATION_VERIFIED,
                expected_open=d,
                expected_close=d + timedelta(minutes=5 * (bars_per_day - 1)),
                expected_count=bars_per_day,
                present_count=bars_per_day,
                missing_count=0,
                incomplete_count=0,
                unexpected_count=0,
                duplicate_count=0,
                forming_count=0,
                missing_ranges=(),
                status=INTEGRITY_COMPLETE,
                as_of=end,
            )
            for d in days
        )
        ver_dates = ("2026-06-01", "2026-06-02")
        unver_dates = ()
        integrity_status = INTEGRITY_COMPLETE
    else:
        reports = (
            SessionIntegrityReport(
                symbol="NIFTY",
                trading_date=days[0].date(),
                timeframe="5m",
                session_type="UNKNOWN",
                verification_status=VERIFICATION_UNVERIFIED,
                expected_open=None,
                expected_close=None,
                expected_count=0,
                present_count=len(bars_t),
                missing_count=0,
                incomplete_count=0,
                unexpected_count=0,
                duplicate_count=0,
                forming_count=0,
                missing_ranges=(),
                status=INTEGRITY_UNVERIFIED,
                as_of=end,
            ),
        )
        ver_dates = ()
        unver_dates = ("2026-06-01", "2026-06-02")
        integrity_status = INTEGRITY_UNVERIFIED

    manifest = ResearchDatasetManifest(
        dataset_id=ds_id,
        symbol="NIFTY",
        timeframe="5m",
        requested_start=start,
        requested_end=end,
        actual_start=start,
        actual_end=end,
        generated_at=end,
        record_count=len(bars_t),
        source_provider="postgres",
        timezone="Asia/Kolkata",
        calendar_source="test",
        calendar_verified_dates=ver_dates,
        calendar_unverified_dates=unver_dates,
        session_integrity_status=integrity_status,
        session_integrity_reports=reports,
        missing_intervals_count=0,
        missing_ranges=(),
        quality_is_valid=True,
        quality_error_count=0,
        quality_warning_count=0,
        duplicate_count=0,
        fingerprint_algorithm="sha256",
        sha256_fingerprint=fp,
    )
    return ResearchDataset(
        dataset_id=ds_id,
        symbol="NIFTY",
        timeframe="5m",
        start=start,
        end=end,
        bars=bars_t,
        record_count=len(bars_t),
        sha256_fingerprint=fp,
        manifest=manifest,
    )


def _protocol_kwargs(question_id: str, dataset: ResearchDataset) -> dict:
    range_expr = ArithmeticExpr(
        op="sub",
        operands=(
            FieldRef(name="high", source="bar", value_type=TYPE_NUMERIC),
            FieldRef(name="low", source="bar", value_type=TYPE_NUMERIC),
        ),
    )
    return {
        "question_id": question_id,
        "objective": "Describe 5m NIFTY bar range behavior after wide-range bars.",
        "dataset_requirements": {"symbol": "NIFTY", "timeframe": "5m"},
        "dataset_id": dataset.dataset_id,
        "dataset_fingerprint": dataset.sha256_fingerprint,
        "population_selection": "Verified 5m NIFTY session bars.",
        "timeframe": "5m",
        "variable_definitions": (
            VariableDefinition(
                name="bar_range",
                description="High minus low",
                expression=range_expr,
                value_type=TYPE_NUMERIC,
            ),
        ),
        "operational_metric_definitions": (
            OperationalMetricDefinition(
                name="mean_bar_range",
                description="Mean bar range",
                expression=AggregateExpr(
                    op="mean",
                    target=FieldRef(name="bar_range", source="variable", value_type=TYPE_NUMERIC),
                ),
                unit="points",
            ),
        ),
        "event_definitions": (
            EventDefinition(
                name="wide_bar",
                description="Bar range > 25 points",
                condition=EventConditionExpr(
                    name="wide_bar_gt_25",
                    predicate=ComparisonExpr(
                        op="gt",
                        left=FieldRef(name="bar_range", source="variable", value_type=TYPE_NUMERIC),
                        right=LiteralValue(value=25, value_type=TYPE_NUMERIC),
                    ),
                ),
            ),
        ),
        "measurement_horizons": (
            MeasurementHorizon(
                name="next_bar",
                window=TimeWindowSpec(unit="bars", length=1, offset=1),
                description="Next 5m bar",
            ),
        ),
        "outcome_definitions": (
            OutcomeDefinition(
                name="forward_mean_range",
                description="Forward mean bar range",
                expression=AggregateExpr(
                    op="mean",
                    target=FieldRef(name="bar_range", source="variable", value_type=TYPE_NUMERIC),
                ),
                comparison_basis="non_event_bars",
            ),
        ),
        "comparison_groups": ("event_bars", "non_event_bars"),
        "missing_data_handling": "Drop incomplete bars explicitly.",
        "statistical_requirements": {"descriptive_only": True},
        "freeze": True,
        "dataset": dataset,
    }


class ResearchLabEndToEndAcceptanceTests(unittest.TestCase):
    def test_scenario_a_simple_descriptive_lifecycle_and_dossier(self) -> None:
        with TemporaryDirectory() as tmp:
            lab = ResearchLabService(tmp)
            ds = _make_multi_session_dataset(verified=True)

            # 1. Rough idea
            q = lab.create_idea(title="Does 5m NIFTY range cluster after wide bars?", tags=("volatility",))
            # 2. Refine & assess feasibility
            ref = lab.refine_question(
                q.question_id,
                clarification=QuestionClarificationSpec(
                    metric_definition="high - low > 25",
                    timeframe="5m",
                    population_definition="verified regular sessions",
                    comparison_groups=("event_bars", "non_event_bars"),
                    incomplete_session_policy="exclude",
                ),
                dataset=ds,
            )
            self.assertEqual(ref.feasibility_status, "FEASIBLE")
            # 3. Protocol & freeze
            proto = lab.create_protocol(**_protocol_kwargs(q.question_id, ds))
            self.assertTrue(proto.frozen)
            # 4. Execute
            exe = lab.execute_protocol(proto.protocol_id, ds)
            self.assertIsNotNone(exe.observation_bundle)
            # 5. Evaluate statistically (auto-uses verified observation_bundle)
            stat = lab.evaluate_execution(
                exe.execution_id,
                config=StatisticalEvaluationConfig(
                    bootstrap_resamples=100,
                    permutation_resamples=100,
                    seed=42,
                    bootstrap_method=BOOTSTRAP_METHOD_SESSION_BLOCK,
                ),
            )
            self.assertEqual(len(stat.group_summaries), 2)
            # 6. Follow-up & complete dossier
            fq = lab.create_follow_up_question(
                q.question_id,
                title="Does 1m resolution show the same clustering?",
            )
            dossier = lab.get_research_dossier(q.question_id)
            self.assertEqual(dossier.question.question_id, q.question_id)
            self.assertEqual(len(dossier.executions), 1)
            self.assertEqual(len(dossier.statistical_evaluations), 1)
            self.assertEqual(dossier.follow_up_questions[0].question_id, fq.question_id)
            self.assertEqual(dossier.researcher_interpretation["automated_verdict"], "none_by_design")

    def test_scenario_b_missing_volume_recognized_and_blocked(self) -> None:
        with TemporaryDirectory() as tmp:
            lab = ResearchLabService(tmp)
            ds = _make_multi_session_dataset(verified=True)
            q = lab.create_idea(title="Does high NIFTY volume predict breakout?")
            ref = lab.refine_question(
                q.question_id,
                clarification=QuestionClarificationSpec(
                    metric_definition="volume > mean",
                    timeframe="5m",
                    population_definition="regular sessions",
                    required_fields=("ohlc", "volume"),
                ),
                dataset=ds,
            )
            self.assertEqual(ref.data_availability_status, DATA_STATUS_UNAVAILABLE)
            self.assertEqual(ref.feasibility_status, FEASIBILITY_DATA_UNAVAILABLE)

            kwargs = _protocol_kwargs(q.question_id, ds)
            kwargs["operational_metric_definitions"] = (
                OperationalMetricDefinition(
                    name="mean_vol",
                    description="Mean volume",
                    expression=AggregateExpr(
                        op="mean",
                        target=FieldRef(name="volume", source="bar", value_type=TYPE_NUMERIC),
                    ),
                ),
            )
            with self.assertRaises(ProtocolValidationError):
                lab.create_protocol(**kwargs)

    def test_scenario_c_unverified_dataset_blocked_and_traceable(self) -> None:
        with TemporaryDirectory() as tmp:
            lab = ResearchLabService(tmp)
            ds_ver = _make_multi_session_dataset(verified=True)
            ds_unver = _make_multi_session_dataset(verified=False)
            q = lab.create_idea(title="Unverified dataset gate check")
            kwargs = _protocol_kwargs(q.question_id, ds_ver)
            kwargs["dataset_id"] = None
            kwargs["dataset_fingerprint"] = None
            proto = lab.create_protocol(**kwargs)

            with self.assertRaises(ExecutionEligibilityError):
                lab.execute_protocol(proto.protocol_id, ds_unver)
            history = lab.workspace.get_history(q.question_id)
            self.assertTrue(any(e.event_type == "experiment_execution_blocked" for e in history))

    def test_scenario_d_protocol_revision_preserves_original(self) -> None:
        with TemporaryDirectory() as tmp:
            lab = ResearchLabService(tmp)
            ds = _make_multi_session_dataset(verified=True)
            q = lab.create_idea(title="Protocol revision check")
            v1 = lab.create_protocol(**_protocol_kwargs(q.question_id, ds))
            exe1 = lab.execute_protocol(v1.protocol_id, ds)
            v2 = lab.revise_protocol(
                v1.protocol_id,
                allow_new_version=True,
                objective="Revised objective in v2",
                change_summary="Clarified objective",
            )
            self.assertEqual(v2.version, 2)
            self.assertEqual(v2.parent_version, 1)
            reloaded_v1 = lab.protocols.get_protocol(v1.protocol_id, version=1)
            self.assertTrue(reloaded_v1.frozen)
            self.assertEqual(
                lab.executor.get_execution(exe1.execution_id).protocol_fingerprint,
                reloaded_v1.protocol_fingerprint,
            )

    def test_scenario_e_reproducibility_identical_fingerprints(self) -> None:
        with TemporaryDirectory() as tmp:
            t1 = datetime(2026, 6, 3, 9, 0, tzinfo=IST)
            t2 = datetime(2026, 6, 3, 14, 0, tzinfo=IST)
            ds = _make_multi_session_dataset(verified=True)

            lab1 = ResearchLabService(tmp, clock=lambda: t1)
            q = lab1.create_idea(title="Reproducibility check")
            proto = lab1.create_protocol(**_protocol_kwargs(q.question_id, ds))
            exe1 = lab1.execute_protocol(proto.protocol_id, ds)
            stat1 = lab1.evaluate_execution(
                exe1.execution_id,
                config=StatisticalEvaluationConfig(bootstrap_resamples=100, permutation_resamples=100, seed=7),
            )

            lab2 = ResearchLabService(tmp, clock=lambda: t2)
            exe2 = lab2.execute_protocol(proto.protocol_id, ds)
            stat2 = lab2.evaluate_execution(
                exe2.execution_id,
                config=StatisticalEvaluationConfig(bootstrap_resamples=100, permutation_resamples=100, seed=7),
            )
            self.assertEqual(exe1.result_fingerprint, exe2.result_fingerprint)
            self.assertEqual(stat1.statistical_fingerprint, stat2.statistical_fingerprint)
            self.assertNotEqual(exe1.execution_id, exe2.execution_id)
            self.assertNotEqual(stat1.evaluation_id, stat2.evaluation_id)

    def test_scenario_f_statistical_provenance_rejects_mismatched_observations(self) -> None:
        with TemporaryDirectory() as tmp:
            lab = ResearchLabService(tmp)
            ds = _make_multi_session_dataset(verified=True)
            q = lab.create_idea(title="Provenance check")
            proto = lab.create_protocol(**_protocol_kwargs(q.question_id, ds))
            exe = lab.execute_protocol(proto.protocol_id, ds)

            with self.assertRaises(StatisticalValidationError):
                lab.evaluate_execution(
                    exe.execution_id,
                    group_observations={"event_bars": [Decimal("999")], "non_event_bars": [Decimal("1")]},
                )

    def test_scenario_g_session_aware_resampling_and_scenario_h_multiple_comparisons(self) -> None:
        # Scenario G: Session-aware block bootstrap never crosses session boundaries
        vals = [Decimal(x) for x in (10, 11, 12, 13, 100, 101, 102, 103)]
        sessions = ["2026-06-01"] * 4 + ["2026-06-02"] * 4
        ci1 = bootstrap_confidence_interval(
            "multi_session",
            vals,
            resamples=150,
            seed=42,
            method=BOOTSTRAP_METHOD_SESSION_BLOCK,
            block_size=2,
            session_labels=sessions,
        )
        ci2 = bootstrap_confidence_interval(
            "multi_session",
            vals,
            resamples=150,
            seed=42,
            method=BOOTSTRAP_METHOD_SESSION_BLOCK,
            block_size=2,
            session_labels=sessions,
        )
        self.assertTrue(ci1.is_valid)
        self.assertEqual(ci1.lower_bound, ci2.lower_bound)
        self.assertEqual(ci1.upper_bound, ci2.upper_bound)

        # Insufficient within-session observations -> explicitly invalid rather than silent IID fallback
        single_per_session = bootstrap_confidence_interval(
            "too_short_sessions",
            vals,
            method=BOOTSTRAP_METHOD_SESSION_BLOCK,
            session_labels=[f"d{i}" for i in range(len(vals))],
        )
        self.assertFalse(single_per_session.is_valid)

        # Scenario H: Multiple comparisons family
        with TemporaryDirectory() as tmp:
            lab = ResearchLabService(tmp)
            mt = lab.evaluate_test_family(
                family_name="nifty_5m_window_family",
                family_rationale="Three related range hypotheses on same dataset.",
                test_names=["h1", "h2", "h3"],
                p_values=[Decimal("0.01"), Decimal("0.03"), Decimal("0.20")],
                method=CORRECTION_HOLM,
            )
            self.assertEqual(mt.test_count, 3)
            self.assertEqual(mt.adjusted_p_values, (Decimal("0.03"), Decimal("0.06"), Decimal("0.20")))
            self.assertEqual(mt.rejected, (True, False, False))

    def test_security_path_traversal_and_stale_lock_safety(self) -> None:
        with TemporaryDirectory() as tmp:
            lab = ResearchLabService(tmp)
            lab.create_idea(title="Security check")

            # Path traversal in backup label rejected
            with self.assertRaises(WorkspaceCorruptionError):
                lab.backup_workspace(label="../evil")

            # Dead PID lock is safely reclaimed
            lock_path = Path(tmp) / ".workspace.lock"
            lock_path.write_text("999999\n", encoding="ascii")
            q2 = lab.create_idea(title="After dead lock reclaim")
            self.assertIsNotNone(q2.question_id)

            # Live PID lock (current process) is NOT reclaimed and times out cleanly
            lock_path.write_text(f"{os.getpid()}\n", encoding="ascii")
            try:
                fast_store = type(lab.store)(tmp, lock_timeout_seconds=0.05)
                with self.assertRaises(WorkspaceLockError):
                    fast_store.load_all()
            finally:
                lock_path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
