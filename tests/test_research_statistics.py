"""Tests for Stage L7.5: Statistical Evaluation Engine."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zoneinfo import ZoneInfo

from src.research.lab import (
    BOOTSTRAP_METHOD_IID,
    BOOTSTRAP_METHOD_MOVING_BLOCK,
    CORRECTION_BENJAMINI_HOCHBERG,
    CORRECTION_BONFERRONI,
    CORRECTION_HOLM,
    EXECUTION_STATUS_COMPLETED,
    EXECUTION_STATUS_FAILED,
    ExperimentExecutionResult,
    JsonResearchWorkspaceStore,
    StatisticalEvaluationConfig,
    StatisticalEvaluationEngine,
    StatisticalValidationError,
    adjust_p_values,
    bootstrap_confidence_interval,
    compute_descriptive_summary,
    compute_effect_sizes,
    two_sample_permutation_test,
)

IST = ZoneInfo("Asia/Kolkata")


def _sample_execution(
    *,
    execution_id: str = "exec_001",
    status: str = EXECUTION_STATUS_COMPLETED,
    result_fingerprint: str = "fp_exec_001",
) -> ExperimentExecutionResult:
    return ExperimentExecutionResult(
        execution_id=execution_id,
        question_id="q_001",
        protocol_id="proto_001",
        protocol_version=1,
        protocol_fingerprint="fp_proto_001",
        dataset_id="ds_nifty_5m_001",
        dataset_fingerprint="fp_ds_001",
        dataset_timeframe="5m",
        executed_at=datetime(2026, 6, 2, 10, 0, tzinfo=IST),
        readiness_status="READY",
        input_sample_count=20,
        eligible_sample_count=20,
        evaluated_sample_count=20,
        excluded_sample_count=0,
        status=status,
        comparison_group_results={
            "event_bars": {"sample_count": 8, "metrics": {}},
            "non_event_bars": {"sample_count": 12, "metrics": {}},
        },
        result_fingerprint=result_fingerprint,
    )


class StatisticalEvaluationEngineTests(unittest.TestCase):
    def test_hand_calculated_descriptive_stats_and_quantiles(self) -> None:
        # Hand-calculated: [2, 4, 4, 4, 5, 5, 7, 9] -> n=8, mean=5, median=4.5,
        # sum((x-5)^2) = 9+1+1+1+0+0+4+16 = 32, sample var = 32/7, std = sqrt(32/7)
        summary = compute_descriptive_summary("hand_calc", [2, 4, 4, 4, 5, 5, 7, 9], missing_count=2)
        self.assertEqual(summary.count, 8)
        self.assertEqual(summary.missing_count, 2)
        self.assertEqual(summary.mean, Decimal("5"))
        self.assertEqual(summary.median, Decimal("4.5"))
        self.assertEqual(summary.minimum, Decimal("2"))
        self.assertEqual(summary.maximum, Decimal("9"))
        self.assertEqual(summary.q25, Decimal("4"))
        self.assertEqual(summary.q75, Decimal("5.5"))
        self.assertEqual(summary.iqr, Decimal("1.5"))
        self.assertEqual(summary.iqr_outlier_count, 1)  # 9 > 5.5 + 2.25 = 7.75
        expected_var = Decimal("32") / Decimal("7")
        self.assertAlmostEqual(float(summary.variance), float(expected_var), places=10)
        self.assertAlmostEqual(float(summary.std_dev), float(expected_var.sqrt()), places=10)

    def test_hand_calculated_effect_sizes_and_constant_samples(self) -> None:
        # Group A: [10, 12, 14] -> mean=12, var=4
        # Group B: [6, 8, 10] -> mean=8, var=4
        # Pooled var = 4, pooled SD = 2, mean_diff = 4, Cohen's d = 2.0, Cliff's delta = 8/9
        eff = compute_effect_sizes(
            "a_vs_b",
            "A",
            [Decimal("10"), Decimal("12"), Decimal("14")],
            "B",
            [Decimal("6"), Decimal("8"), Decimal("10")],
        )
        self.assertEqual(eff.mean_difference, Decimal("4"))
        self.assertEqual(eff.relative_difference_pct, Decimal("50"))
        self.assertEqual(eff.cohens_d, Decimal("2"))
        self.assertIsNotNone(eff.hedges_g)
        self.assertAlmostEqual(float(eff.cliffs_delta), 8.0 / 9.0, places=10)

        # Constant-value samples -> zero variance -> Cohen's d is None
        const_eff = compute_effect_sizes(
            "const",
            "A",
            [Decimal("5"), Decimal("5"), Decimal("5")],
            "B",
            [Decimal("5"), Decimal("5"), Decimal("5")],
        )
        self.assertEqual(const_eff.mean_difference, Decimal("0"))
        self.assertIsNone(const_eff.cohens_d)
        self.assertIn("zero_pooled_variance_standardized_effect_undefined", const_eff.notes)

    def test_seeded_bootstrap_and_block_bootstrap_reproducibility(self) -> None:
        vals = [Decimal(x) for x in (10, 12, 11, 15, 14, 18, 17, 20, 19, 22)]
        ci1 = bootstrap_confidence_interval(
            "series",
            vals,
            resamples=200,
            seed=123,
            method=BOOTSTRAP_METHOD_MOVING_BLOCK,
            block_size=3,
        )
        ci2 = bootstrap_confidence_interval(
            "series",
            vals,
            resamples=200,
            seed=123,
            method=BOOTSTRAP_METHOD_MOVING_BLOCK,
            block_size=3,
        )
        self.assertTrue(ci1.is_valid)
        self.assertEqual(ci1.lower_bound, ci2.lower_bound)
        self.assertEqual(ci1.upper_bound, ci2.upper_bound)
        self.assertLessEqual(ci1.lower_bound, ci1.point_estimate)
        self.assertLessEqual(ci1.point_estimate, ci1.upper_bound)

        # Small sample (<5) disables bootstrap cleanly
        small_ci = bootstrap_confidence_interval("small", [Decimal("1"), Decimal("2"), Decimal("3")])
        self.assertFalse(small_ci.is_valid)
        self.assertIsNone(small_ci.lower_bound)

    def test_permutation_test_reproducibility_and_hypotheses(self) -> None:
        ga = [Decimal(x) for x in (20, 22, 24, 21, 23, 25)]
        gb = [Decimal(x) for x in (10, 12, 11, 13, 9, 10)]
        t1 = two_sample_permutation_test(
            "perm_test",
            ga,
            gb,
            null_hypothesis="Mean(A) == Mean(B)",
            alternative_hypothesis="Mean(A) != Mean(B)",
            resamples=300,
            seed=99,
        )
        t2 = two_sample_permutation_test(
            "perm_test",
            ga,
            gb,
            null_hypothesis="Mean(A) == Mean(B)",
            alternative_hypothesis="Mean(A) != Mean(B)",
            resamples=300,
            seed=99,
        )
        self.assertEqual(t1.test_statistic, t2.test_statistic)
        self.assertEqual(t1.p_value, t2.p_value)
        self.assertLess(t1.p_value, Decimal("0.05"))
        self.assertTrue(t1.assumptions)
        self.assertTrue(t1.interpretation_restrictions)

    def test_hand_calculated_multiple_testing_corrections(self) -> None:
        pvals = [Decimal("0.01"), Decimal("0.04"), Decimal("0.03")]
        names = ["t1", "t2", "t3"]

        bonf = adjust_p_values(
            family_name="fam",
            family_rationale="test",
            test_names=names,
            p_values=pvals,
            method=CORRECTION_BONFERRONI,
        )
        self.assertEqual(bonf.adjusted_p_values, (Decimal("0.03"), Decimal("0.12"), Decimal("0.09")))
        self.assertEqual(bonf.rejected, (True, False, False))

        holm = adjust_p_values(
            family_name="fam",
            family_rationale="test",
            test_names=names,
            p_values=pvals,
            method=CORRECTION_HOLM,
        )
        # Sorted: 0.01*3=0.03, 0.03*2=0.06, 0.04*1=0.06 (monotone)
        self.assertEqual(holm.adjusted_p_values, (Decimal("0.03"), Decimal("0.06"), Decimal("0.06")))

        bh = adjust_p_values(
            family_name="fam",
            family_rationale="test",
            test_names=names,
            p_values=pvals,
            method=CORRECTION_BENJAMINI_HOCHBERG,
        )
        # Sorted: rank1 0.01*3/1=0.03, rank2 0.03*3/2=0.045->0.04, rank3 0.04*3/3=0.04
        self.assertEqual(bh.adjusted_p_values, (Decimal("0.03"), Decimal("0.04"), Decimal("0.04")))
        self.assertEqual(bh.rejected, (True, True, True))

    def test_dependence_overlapping_unequal_groups_and_deterministic_fingerprint(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            exec_res = _sample_execution()
            store.save_executions([exec_res])

            # Strongly autocorrelated series + unequal group sizes + overlapping windows
            group_a = [Decimal(x) for x in (10, 11, 12, 13, 14, 15, 16, 17, 18, 19)]
            group_b = [Decimal(x) for x in (1, 2, 3)]
            ordered = group_a + group_b
            sessions = ["2026-06-01"] * len(ordered)

            cfg = StatisticalEvaluationConfig(
                bootstrap_resamples=100,
                permutation_resamples=100,
                seed=7,
                bootstrap_method=BOOTSTRAP_METHOD_IID,
            )
            e1 = StatisticalEvaluationEngine(
                store, clock=lambda: datetime(2026, 6, 3, 9, 0, tzinfo=IST)
            )
            e2 = StatisticalEvaluationEngine(
                store, clock=lambda: datetime(2026, 6, 3, 15, 0, tzinfo=IST)
            )
            r1 = e1.evaluate_execution(
                exec_res.execution_id,
                group_observations={"event_bars": group_a, "non_event_bars": group_b},
                ordered_observations=ordered,
                session_labels=sessions,
                overlapping_windows=True,
                config=cfg,
                allow_unverified_caller_observations=True,
            )
            r2 = e2.evaluate_execution(
                exec_res.execution_id,
                group_observations={"event_bars": group_a, "non_event_bars": group_b},
                ordered_observations=ordered,
                session_labels=sessions,
                overlapping_windows=True,
                config=cfg,
                allow_unverified_caller_observations=True,
            )

            self.assertTrue(r1.dependence_diagnostics.autocorrelation_flagged)
            self.assertTrue(r1.dependence_diagnostics.overlapping_windows_detected)
            self.assertTrue(r1.dependence_diagnostics.session_clustering_detected)
            self.assertTrue(r1.sample_adequacy.unequal_groups_flagged)
            self.assertTrue(r1.sample_adequacy.small_sample_flagged)
            self.assertTrue(
                any("iid_bootstrap_used_despite_dependence_flags" in w for w in r1.warnings)
            )
            self.assertEqual(r1.statistical_fingerprint, r2.statistical_fingerprint)
            self.assertNotEqual(r1.evaluation_id, r2.evaluation_id)

    def test_invalid_inputs_and_persistence_recovery(self) -> None:
        with TemporaryDirectory() as tmp:
            store = JsonResearchWorkspaceStore(tmp)
            failed_exec = _sample_execution(execution_id="exec_fail", status=EXECUTION_STATUS_FAILED)
            ok_exec = _sample_execution(execution_id="exec_ok", status=EXECUTION_STATUS_COMPLETED)
            store.save_executions([failed_exec, ok_exec])
            engine = StatisticalEvaluationEngine(store)

            with self.assertRaises(StatisticalValidationError):
                engine.evaluate_execution(failed_exec.execution_id)
            with self.assertRaises(StatisticalValidationError):
                engine.evaluate_execution(
                    ok_exec.execution_id,
                    group_observations={"a": [float("nan"), 1.0]},
                )

            rep = engine.evaluate_execution(
                ok_exec.execution_id,
                group_observations={
                    "a": [10, 12, 14, 16, 18],
                    "b": [5, 7, 9, 11, 13],
                },
                config=StatisticalEvaluationConfig(
                    bootstrap_resamples=50, permutation_resamples=50, seed=11
                ),
                allow_unverified_caller_observations=True,
            )
            backup_dir = store.backup(label="l7_5")
            Path(tmp, "statistical_evaluations.json").write_text("{bad", encoding="utf-8")
            store.restore(backup_dir)

            reloaded = StatisticalEvaluationEngine(JsonResearchWorkspaceStore(tmp)).get_evaluation(
                rep.evaluation_id
            )
            self.assertEqual(reloaded.statistical_fingerprint, rep.statistical_fingerprint)


if __name__ == "__main__":
    unittest.main()
