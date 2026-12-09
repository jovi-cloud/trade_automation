"""Tests for Stage L7.3: Hypothesis Management & Question-Agnostic Experiment Protocol."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zoneinfo import ZoneInfo

from src.market_data.models import MarketBar, VOLUME_UNAVAILABLE
from src.research.lab import (
    AggregateExpr,
    ArithmeticExpr,
    BooleanExpr,
    ComparisonExpr,
    ConditionalExpr,
    EventConditionExpr,
    EventDefinition,
    ExperimentProtocolManager,
    ExpressionValidationError,
    FieldRef,
    GroupingSpec,
    HYPOTHESIS_DIRECTION_DIRECTIONAL,
    HYPOTHESIS_DIRECTION_NON_DIRECTIONAL,
    HYPOTHESIS_STATUS_ACTIVE,
    HypothesisManager,
    ImmutableProtocolError,
    JsonResearchWorkspaceStore,
    LiteralValue,
    MeasurementHorizon,
    MissingValueExpr,
    OperationalMetricDefinition,
    OutcomeDefinition,
    PROTOCOL_STATUS_DRAFT,
    PROTOCOL_STATUS_INCOMPLETE,
    PROTOCOL_STATUS_INVALID,
    PROTOCOL_STATUS_VALID,
    ProtocolValidationError,
    ResearchQuestionWorkspace,
    TYPE_BOOLEAN,
    TYPE_NUMERIC,
    TimeWindowSpec,
    VariableDefinition,
    compute_expression_fingerprint,
    compute_protocol_fingerprint,
    expression_from_dict,
    validate_expression,
    validate_protocol,
)
from src.research.models import ResearchDataset, ResearchDatasetManifest

IST = ZoneInfo("Asia/Kolkata")


def _sample_dataset(
    *,
    dataset_id: str = "ds_nifty_5m_001",
    timeframe: str = "5m",
    fingerprint: str = "abc123fingerprint",
) -> ResearchDataset:
    ts = datetime(2026, 6, 1, 9, 15, tzinfo=IST)
    bar = MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=Decimal("22500.00"),
        high=Decimal("22520.00"),
        low=Decimal("22490.00"),
        close=Decimal("22510.00"),
        volume=0,
        volume_status=VOLUME_UNAVAILABLE,
        source="kite_historical",
        is_complete=True,
    )
    manifest = ResearchDatasetManifest(
        dataset_id=dataset_id,
        symbol="NIFTY",
        timeframe=timeframe,
        requested_start=ts,
        requested_end=ts,
        actual_start=ts,
        actual_end=ts,
        generated_at=ts,
        record_count=1,
        source_provider="postgres",
        timezone="Asia/Kolkata",
        calendar_source="test",
        calendar_verified_dates=("2026-06-01",),
        calendar_unverified_dates=(),
        session_integrity_status="COMPLETE",
        session_integrity_reports=(),
        missing_intervals_count=0,
        missing_ranges=(),
        quality_is_valid=True,
        quality_error_count=0,
        quality_warning_count=0,
        duplicate_count=0,
        fingerprint_algorithm="sha256",
        sha256_fingerprint=fingerprint,
    )
    return ResearchDataset(
        dataset_id=dataset_id,
        symbol="NIFTY",
        timeframe=timeframe,
        start=ts,
        end=ts,
        bars=(bar,),
        record_count=1,
        sha256_fingerprint=fingerprint,
        manifest=manifest,
    )


def _valid_protocol_kwargs(question_id: str, hypothesis_id: str | None = None) -> dict:
    range_expr = ArithmeticExpr(
        op="sub",
        operands=(
            FieldRef(name="high", source="bar", value_type=TYPE_NUMERIC),
            FieldRef(name="low", source="bar", value_type=TYPE_NUMERIC),
        ),
    )
    return {
        "question_id": question_id,
        "hypothesis_id": hypothesis_id,
        "objective": "Measure post-event 5m absolute range expansion vs baseline.",
        "dataset_requirements": {"symbol": "NIFTY", "timeframe": "5m"},
        "population_selection": "All verified NSE regular trading sessions in range.",
        "timeframe": "5m",
        "variable_definitions": (
            VariableDefinition(
                name="bar_range",
                description="High minus low for each 5m candle",
                expression=range_expr,
                value_type=TYPE_NUMERIC,
            ),
        ),
        "operational_metric_definitions": (
            OperationalMetricDefinition(
                name="mean_bar_range",
                description="Mean 5m candle range",
                expression=AggregateExpr(
                    op="mean",
                    target=FieldRef(name="bar_range", source="variable", value_type=TYPE_NUMERIC),
                ),
                unit="points",
            ),
        ),
        "event_definitions": (
            EventDefinition(
                name="large_range_bar",
                description="Bar range exceeds 25 points",
                condition=EventConditionExpr(
                    name="range_gt_25",
                    predicate=ComparisonExpr(
                        op="gt",
                        left=FieldRef(name="bar_range", source="variable", value_type=TYPE_NUMERIC),
                        right=LiteralValue(value=25, value_type=TYPE_NUMERIC),
                    ),
                    window=TimeWindowSpec(unit="bars", length=1),
                ),
            ),
        ),
        "measurement_horizons": (
            MeasurementHorizon(
                name="next_6_bars",
                window=TimeWindowSpec(unit="bars", length=6, offset=1),
                description="Next 30 minutes (6 x 5m bars)",
            ),
        ),
        "outcome_definitions": (
            OutcomeDefinition(
                name="forward_mean_range",
                description="Mean bar range over measurement horizon",
                expression=MissingValueExpr(
                    target=AggregateExpr(
                        op="mean",
                        target=FieldRef(name="bar_range", source="variable", value_type=TYPE_NUMERIC),
                    ),
                    policy="drop",
                ),
                comparison_basis="matched_non_event_bars",
            ),
        ),
        "comparison_groups": ("event_bars", "non_event_bars"),
        "missing_data_handling": "Drop incomplete bars and report excluded count.",
        "statistical_requirements": {"test": "mann_whitney_u", "alpha": 0.05},
    }


class ResearchProtocolAndHypothesisTests(unittest.TestCase):
    def test_question_without_hypothesis_remains_valid_and_protocol_works(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            ws = ResearchQuestionWorkspace(store)
            q = ws.create_question(title="How does 5m range vary by hour of day?")
            pm = ExperimentProtocolManager(store)
            proto = pm.create_protocol(**_valid_protocol_kwargs(q.question_id, hypothesis_id=None))
            self.assertIsNone(proto.hypothesis_id)
            self.assertEqual(proto.validation_status, PROTOCOL_STATUS_VALID)

    def test_hypothesis_creation_directional_non_directional_and_approval_required(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            ws = ResearchQuestionWorkspace(store)
            q = ws.create_question(title="Does morning range differ from midday range?")
            hm = HypothesisManager(store)

            h_dir = hm.create_hypothesis(
                question_id=q.question_id,
                null_hypothesis="Morning mean range equals midday mean range.",
                alternative_hypothesis="Morning mean range is greater than midday mean range.",
                direction=HYPOTHESIS_DIRECTION_DIRECTIONAL,
                rationale="Opening auction order flow.",
                expected_relationship="positive",
                user_approved=True,
            )
            h_non = hm.create_hypothesis(
                question_id=q.question_id,
                null_hypothesis="No difference in variance across sessions.",
                alternative_hypothesis="Variance differs across sessions.",
                direction=HYPOTHESIS_DIRECTION_NON_DIRECTIONAL,
                user_approved=True,
            )
            self.assertEqual(h_dir.direction, HYPOTHESIS_DIRECTION_DIRECTIONAL)
            self.assertEqual(h_non.direction, HYPOTHESIS_DIRECTION_NON_DIRECTIONAL)

            with self.assertRaises(ProtocolValidationError):
                hm.create_hypothesis(
                    question_id=q.question_id,
                    null_hypothesis="H0",
                    alternative_hypothesis="H1",
                    user_approved=False,
                )

    def test_hypothesis_versioning_and_revision_history(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            ws = ResearchQuestionWorkspace(store)
            q = ws.create_question(title="Overnight gap distribution")
            hm = HypothesisManager(store)
            h1 = hm.create_hypothesis(
                question_id=q.question_id,
                null_hypothesis="Mean gap is zero.",
                alternative_hypothesis="Mean gap is non-zero.",
            )
            h2 = hm.update_hypothesis(
                h1.hypothesis_id,
                status=HYPOTHESIS_STATUS_ACTIVE,
                rationale="Clarified overnight close-to-open definition.",
                change_summary="Activated after refinement",
            )
            self.assertEqual(h2.version, 2)
            self.assertEqual(len(h2.revision_history), 2)
            self.assertEqual(h2.revision_history[1].summary, "Activated after refinement")
            self.assertEqual(h2.status, HYPOTHESIS_STATUS_ACTIVE)

    def test_incomplete_protocol_draft_and_incomplete_status(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            ws = ResearchQuestionWorkspace(store)
            q = ws.create_question(title="Rough idea for session symmetry")
            pm = ExperimentProtocolManager(store)

            draft = pm.create_protocol(
                question_id=q.question_id,
                objective="Explore first-hour vs last-hour range.",
                is_draft=True,
            )
            self.assertEqual(draft.validation_status, PROTOCOL_STATUS_DRAFT)
            self.assertFalse(draft.frozen)

            incomplete = validate_protocol(draft, is_draft=False)
            self.assertEqual(incomplete.status, PROTOCOL_STATUS_INCOMPLETE)
            self.assertIn("timeframe", incomplete.missing_required_fields)
            self.assertIn("statistical_requirements", incomplete.missing_required_fields)

            with self.assertRaises(ProtocolValidationError):
                pm.freeze_protocol(draft.protocol_id)

    def test_complete_valid_protocol_creation_and_freezing(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            ws = ResearchQuestionWorkspace(store)
            q = ws.create_question(title="5m range expansion")
            hm = HypothesisManager(store)
            h = hm.create_hypothesis(
                question_id=q.question_id,
                null_hypothesis="No post-event range expansion.",
                alternative_hypothesis="Post-event range differs.",
            )
            pm = ExperimentProtocolManager(store)
            proto = pm.create_protocol(
                **_valid_protocol_kwargs(q.question_id, hypothesis_id=h.hypothesis_id),
                freeze=True,
            )
            self.assertTrue(proto.frozen)
            self.assertEqual(proto.validation_status, PROTOCOL_STATUS_VALID)
            self.assertEqual(len(proto.protocol_fingerprint), 64)

    def test_declarative_expression_types_and_unsupported_operators(self) -> None:
        # Valid rich expression with Conditional, Boolean, Grouping, Comparison
        cond_expr = ConditionalExpr(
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
        )
        res = validate_expression(cond_expr)
        self.assertTrue(res.is_valid, res.errors)
        self.assertEqual(res.inferred_type, TYPE_NUMERIC)

        grp = validate_expression(GroupingSpec(keys=("session_date",)))
        self.assertTrue(grp.is_valid)

        # Unsupported operator
        bad_op = ArithmeticExpr(
            op="pow_eval",
            operands=(
                FieldRef(name="close", source="bar", value_type=TYPE_NUMERIC),
                LiteralValue(value=2, value_type=TYPE_NUMERIC),
            ),
        )
        bad_res = validate_expression(bad_op)
        self.assertFalse(bad_res.is_valid)
        self.assertTrue(any("Unsupported arithmetic operator" in e for e in bad_res.errors))

        # Type mismatch in boolean expression
        bad_type = BooleanExpr(
            op="and",
            operands=(
                FieldRef(name="close", source="bar", value_type=TYPE_NUMERIC),
                FieldRef(name="open", source="bar", value_type=TYPE_NUMERIC),
            ),
        )
        self.assertFalse(validate_expression(bad_type).is_valid)

    def test_arbitrary_code_execution_rejected(self) -> None:
        raw_res = validate_expression("eval('__import__(\"os\").system(\"ls\")')")  # type: ignore[arg-type]
        self.assertFalse(raw_res.is_valid)
        with self.assertRaises(ExpressionValidationError):
            expression_from_dict({"node_type": "python_eval", "code": "1+1"})
        with self.assertRaises(ExpressionValidationError):
            expression_from_dict("close - open")  # type: ignore[arg-type]

    def test_deterministic_expression_and_protocol_fingerprints(self) -> None:
        expr_a = ArithmeticExpr(
            op="sub",
            operands=(
                FieldRef(name="high", source="bar", value_type=TYPE_NUMERIC),
                FieldRef(name="low", source="bar", value_type=TYPE_NUMERIC),
            ),
        )
        expr_b = expression_from_dict(
            {
                "node_type": "arithmetic",
                "expression_version": 1,
                "op": "sub",
                "operands": [
                    {"node_type": "field_ref", "name": "high", "source": "bar", "value_type": "NUMERIC"},
                    {"node_type": "field_ref", "name": "low", "source": "bar", "value_type": "NUMERIC"},
                ],
            }
        )
        self.assertEqual(
            compute_expression_fingerprint(expr_a),
            compute_expression_fingerprint(expr_b),
        )

        with TemporaryDirectory() as tmp1, TemporaryDirectory() as tmp2:
            store1, store2 = JsonResearchWorkspaceStore(tmp1), JsonResearchWorkspaceStore(tmp2)
            q1 = ResearchQuestionWorkspace(store1).create_question(title="Q1", question_id="q_det")
            q2 = ResearchQuestionWorkspace(store2).create_question(title="Q1", question_id="q_det")
            p1 = ExperimentProtocolManager(store1).create_protocol(
                **_valid_protocol_kwargs(q1.question_id), protocol_id="proto_det"
            )
            p2 = ExperimentProtocolManager(store2).create_protocol(
                **_valid_protocol_kwargs(q2.question_id), protocol_id="proto_det"
            )
            self.assertEqual(p1.protocol_fingerprint, p2.protocol_fingerprint)
            self.assertEqual(compute_protocol_fingerprint(p1), p1.protocol_fingerprint)

    def test_frozen_protocol_immutability_and_new_version_on_edit(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            ws = ResearchQuestionWorkspace(store)
            q = ws.create_question(title="Immutability check")
            pm = ExperimentProtocolManager(store)
            v1 = pm.create_protocol(**_valid_protocol_kwargs(q.question_id), freeze=True)

            with self.assertRaises(ImmutableProtocolError):
                pm.revise_protocol(v1.protocol_id, objective="Mutated in place")

            v2 = pm.revise_protocol(
                v1.protocol_id,
                allow_new_version=True,
                objective="Updated objective in v2",
                change_summary="Clarified objective in v2",
            )
            self.assertEqual(v2.version, 2)
            self.assertEqual(v2.parent_version, 1)
            self.assertFalse(v2.frozen)
            self.assertNotEqual(v1.protocol_fingerprint, v2.protocol_fingerprint)

            v1_reloaded = pm.get_protocol(v1.protocol_id, version=1)
            self.assertTrue(v1_reloaded.frozen)
            self.assertNotEqual(v1_reloaded.objective, v2.objective)

    def test_dataset_compatibility_and_nifty_volume_unavailable_detection(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            q = ResearchQuestionWorkspace(store).create_question(title="Dataset compatibility")
            pm = ExperimentProtocolManager(store)
            ds = _sample_dataset()

            kwargs = _valid_protocol_kwargs(q.question_id)
            kwargs["dataset_id"] = ds.dataset_id
            kwargs["dataset_fingerprint"] = ds.sha256_fingerprint
            proto = pm.create_protocol(**kwargs, dataset=ds)
            self.assertEqual(proto.validation_status, PROTOCOL_STATUS_VALID)

            # Mismatched dataset fingerprint
            bad_ds = _sample_dataset(fingerprint="different_fingerprint")
            mismatch = validate_protocol(proto, dataset=bad_ds)
            self.assertEqual(mismatch.status, PROTOCOL_STATUS_INVALID)

            # NIFTY volume unavailable rejection
            vol_kwargs = _valid_protocol_kwargs(q.question_id)
            vol_kwargs["operational_metric_definitions"] = (
                OperationalMetricDefinition(
                    name="mean_volume",
                    description="Mean bar volume",
                    expression=AggregateExpr(
                        op="mean",
                        target=FieldRef(name="volume", source="bar", value_type=TYPE_NUMERIC),
                    ),
                ),
            )
            vol_proto = pm.create_protocol(**vol_kwargs, dataset=ds)
            self.assertEqual(vol_proto.validation_status, PROTOCOL_STATUS_INVALID)
            vol_res = validate_protocol(vol_proto, dataset=ds)
            self.assertTrue(vol_res.unavailable_data_issues)

    def test_persistence_reload_and_backup_restore(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            q = ResearchQuestionWorkspace(store).create_question(title="Persistence test")
            hm = HypothesisManager(store)
            h = hm.create_hypothesis(
                question_id=q.question_id,
                null_hypothesis="H0",
                alternative_hypothesis="H1",
            )
            pm = ExperimentProtocolManager(store)
            p = pm.create_protocol(
                **_valid_protocol_kwargs(q.question_id, hypothesis_id=h.hypothesis_id),
                freeze=True,
            )
            backup_dir = store.backup(label="l7_3")

            # Corrupt live protocols file and restore
            Path(tmp, "protocols.json").write_text("{corrupt", encoding="utf-8")
            store.restore(backup_dir)

            store_reloaded = JsonResearchWorkspaceStore(tmp)
            h_reloaded = HypothesisManager(store_reloaded).get_hypothesis(h.hypothesis_id)
            p_reloaded = ExperimentProtocolManager(store_reloaded).get_protocol(p.protocol_id)
            self.assertEqual(h_reloaded.hypothesis_id, h.hypothesis_id)
            self.assertEqual(p_reloaded.protocol_fingerprint, p.protocol_fingerprint)
            self.assertTrue(p_reloaded.frozen)


if __name__ == "__main__":
    unittest.main()
