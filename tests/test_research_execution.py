"""Tests for Stage L7.4: Deterministic Experiment Execution Engine."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zoneinfo import ZoneInfo

from src.market_data.calendar import VERIFICATION_UNVERIFIED, VERIFICATION_VERIFIED
from src.market_data.models import MarketBar, VOLUME_AVAILABLE, VOLUME_UNAVAILABLE
from src.market_data.session_integrity import (
    INTEGRITY_COMPLETE,
    INTEGRITY_PARTIAL_SESSION,
    INTEGRITY_UNEXPECTED_DATA,
    INTEGRITY_UNVERIFIED,
    SessionIntegrityReport,
)
from src.research.coverage import (
    READINESS_NOT_READY,
    READINESS_READY,
    READINESS_READY_WITH_LIMITATIONS,
    READINESS_UNVERIFIED,
)
from src.research.lab import (
    AggregateExpr,
    ArithmeticExpr,
    BooleanExpr,
    ComparisonExpr,
    ConditionalExpr,
    EXECUTION_STATUS_COMPLETED,
    EXCLUSION_EVENT_CONDITION_FALSE,
    EXCLUSION_INCOMPLETE_SESSION,
    EXCLUSION_INSUFFICIENT_LOOKAHEAD,
    EventConditionExpr,
    EventDefinition,
    ExecutionEligibilityError,
    ExecutionResourceLimitError,
    ExecutionResourceLimits,
    ExperimentExecutionEngine,
    ExperimentProtocolManager,
    ExpressionEvaluationError,
    FieldRef,
    JsonResearchWorkspaceStore,
    LiteralValue,
    MISSING,
    MeasurementHorizon,
    MissingValueExpr,
    OperationalMetricDefinition,
    OutcomeDefinition,
    ResearchQuestionWorkspace,
    TYPE_BOOLEAN,
    TYPE_NUMERIC,
    TimeWindowSpec,
    VariableDefinition,
    evaluate_expression,
)
from src.research.manifest import build_dataset_id, compute_dataset_fingerprint
from src.research.models import ResearchDataset, ResearchDatasetManifest

IST = ZoneInfo("Asia/Kolkata")


def _make_bars(
    count: int = 8,
    *,
    start: datetime | None = None,
    timeframe: str = "5m",
    incomplete_indices: set[int] | None = None,
    volume_status: str = VOLUME_UNAVAILABLE,
    volume: int = 0,
) -> tuple[MarketBar, ...]:
    t0 = start or datetime(2026, 6, 1, 9, 15, tzinfo=IST)
    step = timedelta(minutes=5 if timeframe == "5m" else 1)
    incomplete_indices = incomplete_indices or set()
    bars: list[MarketBar] = []
    for i in range(count):
        base = Decimal("22500") + Decimal(i * 10)
        spread = Decimal("30") if i in (1, 3) else Decimal("10")
        bars.append(
            MarketBar(
                symbol="NIFTY",
                exchange="NSE",
                timeframe=timeframe,
                timestamp=t0 + step * i,
                open=base,
                high=base + spread,
                low=base - Decimal("5"),
                close=base + Decimal("5"),
                volume=volume,
                volume_status=volume_status,
                source="kite_historical",
                is_complete=(i not in incomplete_indices),
            )
        )
    return tuple(bars)


def _make_dataset(
    bars: tuple[MarketBar, ...],
    *,
    timeframe: str = "5m",
    readiness_mode: str = READINESS_READY,
) -> ResearchDataset:
    start = bars[0].timestamp
    end = bars[-1].timestamp
    fp = compute_dataset_fingerprint(
        symbol="NIFTY",
        timeframe=timeframe,
        start=start,
        end=end,
        bars=bars,
    )
    ds_id = build_dataset_id("NIFTY", timeframe, fp)

    if readiness_mode == READINESS_READY:
        ver_dates = ("2026-06-01",)
        unver_dates = ()
        reports = (
            SessionIntegrityReport(
                symbol="NIFTY",
                trading_date=start.date(),
                timeframe=timeframe,
                session_type="REGULAR",
                verification_status=VERIFICATION_VERIFIED,
                expected_open=start,
                expected_close=end,
                expected_count=len(bars),
                present_count=len(bars),
                missing_count=0,
                incomplete_count=0,
                unexpected_count=0,
                duplicate_count=0,
                forming_count=0,
                missing_ranges=(),
                status=INTEGRITY_COMPLETE,
                as_of=end,
            ),
        )
        quality_valid = True
        quality_errors = 0
        quality_warnings = 0
    elif readiness_mode == READINESS_READY_WITH_LIMITATIONS:
        ver_dates = ("2026-06-01",)
        unver_dates = ()
        reports = (
            SessionIntegrityReport(
                symbol="NIFTY",
                trading_date=start.date(),
                timeframe=timeframe,
                session_type="REGULAR",
                verification_status=VERIFICATION_VERIFIED,
                expected_open=start,
                expected_close=end,
                expected_count=len(bars) + 5,
                present_count=len(bars),
                missing_count=5,
                incomplete_count=0,
                unexpected_count=0,
                duplicate_count=0,
                forming_count=0,
                missing_ranges=(),
                status=INTEGRITY_PARTIAL_SESSION,
                as_of=end,
            ),
        )
        quality_valid = True
        quality_errors = 0
        quality_warnings = 1
    elif readiness_mode == READINESS_UNVERIFIED:
        ver_dates = ()
        unver_dates = ("2026-06-01",)
        reports = (
            SessionIntegrityReport(
                symbol="NIFTY",
                trading_date=start.date(),
                timeframe=timeframe,
                session_type="UNKNOWN",
                verification_status=VERIFICATION_UNVERIFIED,
                expected_open=None,
                expected_close=None,
                expected_count=0,
                present_count=len(bars),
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
        quality_valid = True
        quality_errors = 0
        quality_warnings = 0
    else:  # READINESS_NOT_READY
        ver_dates = ("2026-06-01",)
        unver_dates = ()
        reports = (
            SessionIntegrityReport(
                symbol="NIFTY",
                trading_date=start.date(),
                timeframe=timeframe,
                session_type="REGULAR",
                verification_status=VERIFICATION_VERIFIED,
                expected_open=start,
                expected_close=end,
                expected_count=len(bars),
                present_count=len(bars),
                missing_count=0,
                incomplete_count=0,
                unexpected_count=1,
                duplicate_count=0,
                forming_count=0,
                missing_ranges=(),
                status=INTEGRITY_UNEXPECTED_DATA,
                as_of=end,
            ),
        )
        quality_valid = False
        quality_errors = 1
        quality_warnings = 0

    manifest = ResearchDatasetManifest(
        dataset_id=ds_id,
        symbol="NIFTY",
        timeframe=timeframe,
        requested_start=start,
        requested_end=end,
        actual_start=start,
        actual_end=end,
        generated_at=end,
        record_count=len(bars),
        source_provider="postgres",
        timezone="Asia/Kolkata",
        calendar_source="test",
        calendar_verified_dates=ver_dates,
        calendar_unverified_dates=unver_dates,
        session_integrity_status=reports[0].status,
        session_integrity_reports=reports,
        missing_intervals_count=0,
        missing_ranges=(),
        quality_is_valid=quality_valid,
        quality_error_count=quality_errors,
        quality_warning_count=quality_warnings,
        duplicate_count=0,
        fingerprint_algorithm="sha256",
        sha256_fingerprint=fp,
    )
    return ResearchDataset(
        dataset_id=ds_id,
        symbol="NIFTY",
        timeframe=timeframe,
        start=start,
        end=end,
        bars=bars,
        record_count=len(bars),
        sha256_fingerprint=fp,
        manifest=manifest,
    )


def _create_frozen_protocol(
    store: JsonResearchWorkspaceStore,
    dataset: ResearchDataset,
    *,
    freeze: bool = True,
    horizon_length: int = 2,
):
    ws = ResearchQuestionWorkspace(store)
    q = ws.create_question(title="Does a 5m bar range > 25 precede higher next-2-bar range?")
    pm = ExperimentProtocolManager(store)
    range_expr = ArithmeticExpr(
        op="sub",
        operands=(
            FieldRef(name="high", source="bar", value_type=TYPE_NUMERIC),
            FieldRef(name="low", source="bar", value_type=TYPE_NUMERIC),
        ),
    )
    return pm.create_protocol(
        question_id=q.question_id,
        objective="Measure forward 2-bar mean range after wide-range 5m bars.",
        dataset_requirements={"symbol": "NIFTY", "timeframe": dataset.timeframe},
        dataset_id=dataset.dataset_id,
        dataset_fingerprint=dataset.sha256_fingerprint,
        population_selection="Verified 5m NIFTY session bars.",
        timeframe=dataset.timeframe,
        variable_definitions=(
            VariableDefinition(
                name="bar_range",
                description="High minus low",
                expression=range_expr,
                value_type=TYPE_NUMERIC,
            ),
        ),
        operational_metric_definitions=(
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
        event_definitions=(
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
        measurement_horizons=(
            MeasurementHorizon(
                name="next_bars",
                window=TimeWindowSpec(unit="bars", length=horizon_length, offset=1),
                description="Forward bars after event",
            ),
        ),
        outcome_definitions=(
            OutcomeDefinition(
                name="forward_mean_range",
                description="Mean bar range in horizon window",
                expression=AggregateExpr(
                    op="mean",
                    target=FieldRef(name="bar_range", source="variable", value_type=TYPE_NUMERIC),
                ),
                comparison_basis="non_event_bars",
            ),
        ),
        comparison_groups=("event_bars", "non_event_bars"),
        exclusion_criteria=("incomplete_bars",),
        missing_data_handling="Drop incomplete bars and track exclusions.",
        statistical_requirements={"descriptive_only": True},
        is_draft=not freeze,
        freeze=freeze,
        dataset=dataset,
    )


class ResearchExecutionEngineTests(unittest.TestCase):
    def test_valid_protocol_execution_and_deterministic_results(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            bars = _make_bars(8)
            ds = _make_dataset(bars)
            proto = _create_frozen_protocol(store, ds, freeze=True)

            t1 = datetime(2026, 6, 2, 10, 0, tzinfo=IST)
            t2 = datetime(2026, 6, 2, 11, 30, tzinfo=IST)
            engine1 = ExperimentExecutionEngine(store, clock=lambda: t1)
            engine2 = ExperimentExecutionEngine(store, clock=lambda: t2)

            res1 = engine1.execute(proto.protocol_id, ds)
            res2 = engine2.execute(proto.protocol_id, ds)

            self.assertEqual(res1.status, EXECUTION_STATUS_COMPLETED)
            self.assertEqual(res1.input_sample_count, 8)
            self.assertEqual(res1.eligible_sample_count, 8)
            self.assertEqual(res1.excluded_sample_count, 0)
            self.assertEqual(res1.event_results["wide_bar"]["matched_count"], 2)
            self.assertEqual(res1.evaluated_sample_count, 2)
            self.assertEqual(res1.outcome_results["next_bars::forward_mean_range"]["count"], 2)
            self.assertEqual(res1.comparison_group_results["event_bars"]["sample_count"], 2)
            self.assertEqual(res1.comparison_group_results["non_event_bars"]["sample_count"], 6)
            # Identical deterministic fingerprint despite different execution timestamps
            self.assertEqual(res1.result_fingerprint, res2.result_fingerprint)
            self.assertNotEqual(res1.execution_id, res2.execution_id)

    def test_unfrozen_and_tampered_protocol_rejection(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            ds = _make_dataset(_make_bars(6))
            draft_proto = _create_frozen_protocol(store, ds, freeze=False)
            engine = ExperimentExecutionEngine(store)

            with self.assertRaises(ExecutionEligibilityError):
                engine.execute(draft_proto.protocol_id, ds)

            # Tamper protocol fingerprint
            frozen = ExperimentProtocolManager(store).freeze_protocol(
                draft_proto.protocol_id, dataset=ds
            )
            tampered = replace(frozen, protocol_fingerprint="tampered_fp")
            store.save_protocols([tampered])
            with self.assertRaises(ExecutionEligibilityError):
                engine.execute(tampered.protocol_id, ds)

    def test_dataset_fingerprint_mismatch_and_readiness_gates(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            bars = _make_bars(6)
            ds_ready = _make_dataset(bars, readiness_mode=READINESS_READY)
            proto = _create_frozen_protocol(store, ds_ready, freeze=True)
            engine = ExperimentExecutionEngine(store)

            # Dataset fingerprint mismatch
            tampered_ds = replace(ds_ready, sha256_fingerprint="wrong_fp")
            with self.assertRaises(ExecutionEligibilityError):
                engine.execute(proto.protocol_id, tampered_ds)

            # UNVERIFIED blocked
            ds_unver = _make_dataset(bars, readiness_mode=READINESS_UNVERIFIED)
            with self.assertRaises(ExecutionEligibilityError):
                engine.execute(proto.protocol_id, ds_unver)

            # NOT_READY blocked
            ds_bad = _make_dataset(bars, readiness_mode=READINESS_NOT_READY)
            with self.assertRaises(ExecutionEligibilityError):
                engine.execute(proto.protocol_id, ds_bad)

            # READY_WITH_LIMITATIONS allowed with warnings
            ds_lim = _make_dataset(bars, readiness_mode=READINESS_READY_WITH_LIMITATIONS)
            proto_lim = _create_frozen_protocol(store, ds_lim, freeze=True)
            res_lim = engine.execute(proto_lim.protocol_id, ds_lim)
            self.assertEqual(res_lim.readiness_status, READINESS_READY_WITH_LIMITATIONS)
            self.assertTrue(any("dataset_limitation:" in w for w in res_lim.warnings))

    def test_expression_evaluator_ops_missing_volume_and_safety(self) -> None:
        bars = _make_bars(4, volume_status=VOLUME_UNAVAILABLE, volume=0)
        # Volume unavailable must return MISSING (never 0)
        vol_val = evaluate_expression(
            FieldRef(name="volume", source="bar", value_type=TYPE_NUMERIC),
            bar=bars[0],
        )
        self.assertIs(vol_val, MISSING)

        # MissingValueExpr default & error policies
        defaulted = evaluate_expression(
            MissingValueExpr(
                target=FieldRef(name="volume", source="bar", value_type=TYPE_NUMERIC),
                policy="default",
                default_value=LiteralValue(value=-1, value_type=TYPE_NUMERIC),
            ),
            bar=bars[0],
        )
        self.assertEqual(defaulted, Decimal("-1"))

        with self.assertRaises(ExpressionEvaluationError):
            evaluate_expression(
                MissingValueExpr(
                    target=FieldRef(name="volume", source="bar", value_type=TYPE_NUMERIC),
                    policy="require_available",
                ),
                bar=bars[0],
            )

        # Conditional + Boolean + Aggregate with group_by
        cond_val = evaluate_expression(
            ConditionalExpr(
                condition=BooleanExpr(
                    op="and",
                    operands=(
                        ComparisonExpr(
                            op="gt",
                            left=FieldRef(name="close", source="bar", value_type=TYPE_NUMERIC),
                            right=FieldRef(name="open", source="bar", value_type=TYPE_NUMERIC),
                        ),
                        FieldRef(name="is_complete", source="bar", value_type=TYPE_BOOLEAN),
                    ),
                ),
                if_true=LiteralValue(value=1, value_type=TYPE_NUMERIC),
                if_false=LiteralValue(value=0, value_type=TYPE_NUMERIC),
            ),
            bar=bars[0],
        )
        self.assertEqual(cond_val, Decimal("1"))

        grouped = evaluate_expression(
            AggregateExpr(
                op="count",
                target=FieldRef(name="close", source="bar", value_type=TYPE_NUMERIC),
                group_by=("session_date",),
            ),
            bars=bars,
        )
        self.assertEqual(grouped, {"2026-06-01": 4})

        # Raw string and unsupported operator rejected
        with self.assertRaises(ExpressionEvaluationError):
            evaluate_expression("close - open", bar=bars[0])  # type: ignore[arg-type]
        with self.assertRaises(ExpressionEvaluationError):
            evaluate_expression(
                ArithmeticExpr(
                    op="bad_op",
                    operands=(
                        FieldRef(name="close", source="bar", value_type=TYPE_NUMERIC),
                        LiteralValue(value=1, value_type=TYPE_NUMERIC),
                    ),
                ),
                bar=bars[0],
            )

    def test_sample_exclusion_accounting_and_insufficient_lookahead(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            # Mark bar 2 incomplete, and put wide bar at index 7 (last bar) so horizon lacks lookahead
            t0 = datetime(2026, 6, 1, 9, 15, tzinfo=IST)
            bars = list(_make_bars(8, start=t0, incomplete_indices={2}))
            # Make last bar wide (>25) so it matches wide_bar but has insufficient lookahead
            bars[7] = replace(bars[7], high=bars[7].open + Decimal("40"))
            ds = _make_dataset(tuple(bars))
            proto = _create_frozen_protocol(store, ds, freeze=True, horizon_length=2)
            engine = ExperimentExecutionEngine(store)
            res = engine.execute(proto.protocol_id, ds)

            self.assertEqual(res.input_sample_count, 8)
            self.assertEqual(res.eligible_sample_count, 7)
            self.assertEqual(res.excluded_sample_count, 1)
            self.assertEqual(res.exclusion_counts[EXCLUSION_INCOMPLETE_SESSION], 1)
            self.assertEqual(res.exclusion_counts[EXCLUSION_INSUFFICIENT_LOOKAHEAD], 1)
            self.assertGreaterEqual(res.exclusion_counts[EXCLUSION_EVENT_CONDITION_FALSE], 1)

    def test_resource_limits_enforced(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            ds = _make_dataset(_make_bars(10))
            proto = _create_frozen_protocol(store, ds, freeze=True)

            # max_dataset_rows exceeded
            tight_rows = ExperimentExecutionEngine(
                store, resource_limits=ExecutionResourceLimits(max_dataset_rows=5)
            )
            with self.assertRaises(ExecutionEligibilityError):
                tight_rows.execute(proto.protocol_id, ds)

            # max_work_units exceeded
            tight_work = ExperimentExecutionEngine(
                store, resource_limits=ExecutionResourceLimits(max_work_units=3)
            )
            with self.assertRaises(ExecutionResourceLimitError):
                tight_work.execute(proto.protocol_id, ds)

    def test_execution_persistence_and_backup_restore(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            ds = _make_dataset(_make_bars(8))
            proto = _create_frozen_protocol(store, ds, freeze=True)
            engine = ExperimentExecutionEngine(store)
            res = engine.execute(proto.protocol_id, ds, persist=True)

            backup_dir = store.backup(label="l7_4")
            Path(tmp, "executions.json").write_text("{broken", encoding="utf-8")
            store.restore(backup_dir)

            reloaded = ExperimentExecutionEngine(JsonResearchWorkspaceStore(tmp)).get_execution(
                res.execution_id
            )
            self.assertEqual(reloaded.result_fingerprint, res.result_fingerprint)
            self.assertEqual(reloaded.evaluated_sample_count, res.evaluated_sample_count)


if __name__ == "__main__":
    unittest.main()
