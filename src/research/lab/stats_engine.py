"""Statistical Evaluation Engine for completed L7.4 experiment executions."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Mapping, Sequence
from uuid import uuid4
from zoneinfo import ZoneInfo

from src.research.lab.exceptions import (
    ExecutionNotFoundError,
    StatisticalEvaluationNotFoundError,
    StatisticalValidationError,
)
from src.research.lab.execution_models import (
    EXECUTION_STATUS_COMPLETED,
    ExperimentExecutionResult,
    compute_observations_fingerprint,
)
from src.research.lab.models import QuestionHistoryEvent
from src.research.lab.stats_math import (
    adjust_p_values,
    bootstrap_confidence_interval,
    compute_descriptive_summary,
    compute_effect_sizes,
    lag1_autocorrelation,
    to_decimal_sequence,
    two_sample_permutation_test,
)
from src.research.lab.stats_models import (
    BOOTSTRAP_METHOD_IID,
    BOOTSTRAP_METHOD_MOVING_BLOCK,
    BOOTSTRAP_METHOD_SESSION_BLOCK,
    DependenceDiagnostics,
    DescriptiveSummary,
    EffectSizeResult,
    HypothesisTestResult,
    MultipleTestingResult,
    STATISTICAL_ENGINE_VERSION,
    SampleAdequacyDiagnostics,
    StatisticalEvaluationConfig,
    StatisticalEvaluationReport,
    compute_statistical_report_fingerprint,
)

IST = ZoneInfo("Asia/Kolkata")


def _now_ist() -> datetime:
    return datetime.now(IST)


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(IST) if value.tzinfo else value.replace(tzinfo=IST)
    parsed = datetime.fromisoformat(str(value))
    return parsed.astimezone(IST) if parsed.tzinfo else parsed.replace(tzinfo=IST)


class StatisticalEvaluationEngine:
    """Evaluates completed L7.4 ExperimentExecutionResults with uncertainty & dependence checks."""

    def __init__(self, store: Any, *, clock: Any = _now_ist) -> None:
        self._store = store
        self._clock = clock

    def _load_execution(self, execution_id: str) -> ExperimentExecutionResult:
        for item in self._store.load_executions():
            if item.execution_id == execution_id:
                return item
        raise ExecutionNotFoundError(f"Unknown execution_id: {execution_id!r}")

    def evaluate_execution(
        self,
        execution_id: str,
        *,
        group_observations: Mapping[str, Sequence[Decimal | int | float | str]] | None = None,
        ordered_observations: Sequence[Decimal | int | float | str] | None = None,
        session_labels: Sequence[str] | None = None,
        overlapping_windows: bool = False,
        config: StatisticalEvaluationConfig | None = None,
        allow_unverified_caller_observations: bool = False,
        persist: bool = True,
    ) -> StatisticalEvaluationReport:
        """Evaluate a completed L7.4 execution with verified observation provenance."""
        execution = self._load_execution(execution_id)
        if execution.status != EXECUTION_STATUS_COMPLETED:
            raise StatisticalValidationError(
                f"Execution {execution_id!r} has status={execution.status!r}; only COMPLETED executions can be evaluated."
            )

        cfg = config or StatisticalEvaluationConfig()
        evaluated_at = _parse_dt(self._clock())

        # Provenance verification against execution.observation_bundle
        converted_groups: dict[str, tuple[Decimal, ...]] = {}
        ordered_seq: tuple[Decimal, ...] = ()
        eff_session_labels: tuple[str, ...] | None = (
            tuple(str(x) for x in session_labels) if session_labels is not None else None
        )

        if execution.observation_bundle is not None:
            bundle = execution.observation_bundle
            recomputed_obs_fp = compute_observations_fingerprint(
                protocol_fingerprint=bundle.protocol_fingerprint,
                dataset_fingerprint=bundle.dataset_fingerprint,
                group_observations=bundle.group_observations,
                ordered_observations=bundle.ordered_observations,
                session_labels=bundle.session_labels,
                observation_timestamps=bundle.observation_timestamps,
                missing_value_treatment=bundle.missing_value_treatment,
            )
            if recomputed_obs_fp != bundle.observations_fingerprint:
                raise StatisticalValidationError(
                    "Execution observation_bundle fingerprint mismatch (tampered or corrupted provenance)."
                )
            if (
                bundle.protocol_fingerprint != execution.protocol_fingerprint
                or bundle.dataset_fingerprint != execution.dataset_fingerprint
            ):
                raise StatisticalValidationError(
                    "Observation provenance mismatch: bundle protocol/dataset fingerprint does not match execution."
                )

            if group_observations is not None:
                supplied_groups = {
                    str(k): to_decimal_sequence(v)
                    for k, v in sorted(group_observations.items())
                }
                if supplied_groups != bundle.group_observations:
                    raise StatisticalValidationError(
                        "Observation provenance mismatch: supplied group_observations do not match execution records."
                    )
            converted_groups = dict(bundle.group_observations)

            if ordered_observations is not None:
                supplied_ord = to_decimal_sequence(ordered_observations)
                if supplied_ord != bundle.ordered_observations:
                    raise StatisticalValidationError(
                        "Observation provenance mismatch: supplied ordered_observations do not match execution records."
                    )
            ordered_seq = bundle.ordered_observations

            if session_labels is not None:
                if tuple(str(x) for x in session_labels) != bundle.session_labels:
                    raise StatisticalValidationError(
                        "Observation provenance mismatch: supplied session_labels do not match execution records."
                    )
            eff_session_labels = bundle.session_labels
        else:
            if (group_observations is not None or ordered_observations is not None) and not allow_unverified_caller_observations:
                raise StatisticalValidationError(
                    "Execution lacks an observation provenance bundle; unverified caller-supplied observations are rejected by default."
                )
            if group_observations:
                for gname, vals in sorted(group_observations.items()):
                    converted_groups[str(gname)] = to_decimal_sequence(vals)
            if ordered_observations is not None:
                ordered_seq = to_decimal_sequence(ordered_observations)
            elif converted_groups:
                merged: list[Decimal] = []
                for gname in sorted(converted_groups.keys()):
                    merged.extend(converted_groups[gname])
                ordered_seq = tuple(merged)

        # Group summaries (either from supplied observation arrays or execution summary metadata)
        group_summaries: list[DescriptiveSummary] = []
        if converted_groups:
            for gname, vals in converted_groups.items():
                group_summaries.append(compute_descriptive_summary(gname, vals))
        elif execution.comparison_group_results:
            for gname, gdata in sorted(execution.comparison_group_results.items()):
                group_summaries.append(
                    DescriptiveSummary(
                        name=gname,
                        count=int(gdata.get("sample_count", 0)),
                        missing_count=0,
                        mean=None,
                        median=None,
                        std_dev=None,
                        variance=None,
                        minimum=None,
                        maximum=None,
                        q25=None,
                        q75=None,
                        iqr=None,
                        p05=None,
                        p95=None,
                        iqr_outlier_count=0,
                    )
                )

        # Time-series dependence diagnostics (warning heuristics, not formal proof)
        lag1 = lag1_autocorrelation(ordered_seq) if len(ordered_seq) >= 3 else None
        autocorr_flagged = lag1 is not None and abs(lag1) >= Decimal("0.20")
        unique_sessions = len(set(eff_session_labels)) if eff_session_labels else 0
        obs_count = (
            len(ordered_seq)
            if ordered_seq
            else sum(g.count for g in group_summaries) or execution.evaluated_sample_count
        )
        session_clustered = (
            unique_sessions > 0 and obs_count > unique_sessions * 2
        )
        dep_flags: list[str] = []
        if autocorr_flagged:
            dep_flags.append(f"diagnostic_heuristic_lag1_autocorrelation={lag1}")
        if overlapping_windows:
            dep_flags.append("diagnostic_heuristic_overlapping_measurement_windows")
        if session_clustered:
            dep_flags.append(
                f"diagnostic_heuristic_session_clustering:obs={obs_count},sessions={unique_sessions}"
            )
        if not ordered_seq:
            dep_flags.append("raw_ordered_observations_not_supplied_for_autocorrelation")

        recommended_resampling = (
            BOOTSTRAP_METHOD_SESSION_BLOCK
            if (eff_session_labels is not None and (autocorr_flagged or overlapping_windows or session_clustered))
            else (
                BOOTSTRAP_METHOD_MOVING_BLOCK
                if (autocorr_flagged or overlapping_windows or session_clustered)
                else BOOTSTRAP_METHOD_IID
            )
        )
        dependence = DependenceDiagnostics(
            lag1_autocorrelation=lag1,
            autocorrelation_flagged=autocorr_flagged,
            overlapping_windows_detected=overlapping_windows,
            session_clustering_detected=session_clustered,
            recommended_resampling=recommended_resampling,
            flags=tuple(dep_flags),
        )

        # Sample adequacy diagnostics
        group_counts = [g.count for g in group_summaries if g.count > 0]
        small_sample = obs_count < 30 or any(c < 10 for c in group_counts)
        unequal_groups = False
        if len(group_counts) >= 2 and min(group_counts) > 0:
            unequal_groups = (max(group_counts) / min(group_counts)) > 2.0
        insufficient_var = any(
            g.variance is not None and g.variance == Decimal("0") for g in group_summaries
        )
        total_outliers = sum(g.iqr_outlier_count for g in group_summaries)
        resampling_adequate = obs_count >= 5

        adequacy_warnings: list[str] = []
        if small_sample:
            adequacy_warnings.append(f"small_sample_size:obs={obs_count}")
        if unequal_groups:
            adequacy_warnings.append("unequal_group_sizes_ratio_gt_2")
        if insufficient_var:
            adequacy_warnings.append("zero_variance_detected_in_at_least_one_group")
        if not resampling_adequate:
            adequacy_warnings.append("insufficient_observations_for_resampling")
        if total_outliers > 0:
            adequacy_warnings.append(f"iqr_outliers_retained_not_discarded={total_outliers}")
        if unique_sessions > 0 and unique_sessions < 30:
            adequacy_warnings.append(
                f"low_independent_session_count={unique_sessions}; session_count_alone_does_not_establish_power"
            )

        adequacy = SampleAdequacyDiagnostics(
            observation_count=obs_count,
            independent_session_count=unique_sessions,
            group_count=len(group_summaries),
            small_sample_flagged=small_sample,
            unequal_groups_flagged=unequal_groups,
            insufficient_variation_flagged=insufficient_var,
            resampling_adequate=resampling_adequate,
            outlier_count=total_outliers,
            warnings=tuple(adequacy_warnings),
        )

        # Confidence intervals, effect sizes, and hypothesis tests
        confidence_intervals = []
        for gname, vals in sorted(converted_groups.items()):
            confidence_intervals.append(
                bootstrap_confidence_interval(
                    target_name=gname,
                    values=vals,
                    statistic_name="mean",
                    confidence_level=cfg.confidence_level,
                    resamples=cfg.bootstrap_resamples,
                    seed=cfg.seed,
                    method=cfg.bootstrap_method,
                    block_size=cfg.block_size,
                )
            )

        effect_sizes: list[EffectSizeResult] = []
        hypothesis_tests: list[HypothesisTestResult] = []
        multiple_testing: MultipleTestingResult | None = None

        group_names = sorted(converted_groups.keys())
        if len(group_names) > 2:
            adequacy_warnings.append(
                f"pairwise_comparison_scope_restricted_to_first_two_sorted_groups:{group_names[0]}_vs_{group_names[1]}"
            )
        if len(group_names) >= 2:
            ga_name, gb_name = group_names[0], group_names[1]
            ga, gb = converted_groups[ga_name], converted_groups[gb_name]
            effect_sizes.append(
                compute_effect_sizes(
                    comparison_name=f"{ga_name}_vs_{gb_name}",
                    group_a_name=ga_name,
                    group_a=ga,
                    group_b_name=gb_name,
                    group_b=gb,
                )
            )
            perm = two_sample_permutation_test(
                test_name=f"permutation_mean_diff:{ga_name}_vs_{gb_name}",
                group_a=ga,
                group_b=gb,
                null_hypothesis=f"Mean({ga_name}) equals Mean({gb_name}) under exchangeability.",
                alternative_hypothesis=f"Mean({ga_name}) differs from Mean({gb_name}).",
                resamples=cfg.permutation_resamples,
                seed=cfg.seed,
            )
            hypothesis_tests.append(perm)
            if perm.p_value is not None:
                multiple_testing = adjust_p_values(
                    family_name=f"protocol:{execution.protocol_id}:v{execution.protocol_version}",
                    family_rationale="All hypothesis tests evaluated within this execution report.",
                    test_names=[perm.test_name],
                    p_values=[perm.p_value],
                    method=cfg.multiple_testing_method,
                    alpha=cfg.alpha,
                )

        warnings: list[str] = list(execution.warnings) + list(adequacy_warnings) + list(dep_flags)
        if cfg.bootstrap_method == BOOTSTRAP_METHOD_IID and (
            autocorr_flagged or overlapping_windows or session_clustered
        ):
            warnings.append(
                "iid_bootstrap_used_despite_dependence_flags; moving_block_bootstrap_recommended"
            )

        assumptions = (
            "Descriptive statistics use Decimal arithmetic with exact Decimal.sqrt() for standard deviation.",
            "Outliers are counted via 1.5*IQR fences and never silently discarded.",
            "Missing observations are excluded explicitly and never substituted with zero.",
            "Lag-1 autocorrelation, overlapping-window, and session-clustering flags are diagnostic warning heuristics, not formal proof of dependence or independence.",
        )
        limitations = tuple(execution.limitations) + (
            "Intraday observations may exhibit serial correlation and session clustering.",
        )
        interpretation_boundaries = (
            "Statistical summaries describe historical sample properties only.",
            "Results do not establish causality, future out-of-sample stability, or trading profitability.",
        )

        draft_report = StatisticalEvaluationReport(
            evaluation_id=f"stat_{uuid4().hex[:12]}",
            execution_id=execution.execution_id,
            protocol_id=execution.protocol_id,
            protocol_version=execution.protocol_version,
            dataset_id=execution.dataset_id,
            dataset_fingerprint=execution.dataset_fingerprint,
            execution_result_fingerprint=execution.result_fingerprint,
            statistical_engine_version=STATISTICAL_ENGINE_VERSION,
            evaluated_at=evaluated_at,
            config=cfg,
            group_summaries=tuple(group_summaries),
            effect_sizes=tuple(effect_sizes),
            confidence_intervals=tuple(confidence_intervals),
            hypothesis_tests=tuple(hypothesis_tests),
            multiple_testing=multiple_testing,
            sample_adequacy=adequacy,
            dependence_diagnostics=dependence,
            assumptions=assumptions,
            warnings=tuple(warnings),
            limitations=limitations,
            interpretation_boundaries=interpretation_boundaries,
        )
        fp = compute_statistical_report_fingerprint(draft_report)
        report = StatisticalEvaluationReport(
            **{
                **draft_report.__dict__,
                "statistical_fingerprint": fp,
            }
        )

        if persist:
            with self._store.transaction():
                existing = self._store.load_statistical_evaluations()
                existing.append(report)
                self._store.save_statistical_evaluations(existing)
                self._store.append_history(
                    QuestionHistoryEvent(
                        event_id=f"evt_{uuid4().hex[:12]}",
                        question_id=execution.question_id,
                        event_type="statistical_evaluation_completed",
                        timestamp=evaluated_at,
                        summary=(
                            f"Evaluated execution {execution.execution_id} "
                            f"(obs={obs_count}, method={cfg.bootstrap_method})"
                        ),
                        changed_fields=("evaluation_id",),
                    )
                )
        return report

    def evaluate_family(
        self,
        *,
        family_name: str,
        family_rationale: str,
        test_names: Sequence[str],
        p_values: Sequence[Decimal | float | str],
        method: str = "holm",
        alpha: Decimal = Decimal("0.05"),
    ) -> MultipleTestingResult:
        """Apply explicit multiple-testing correction to a user-specified family of tests."""
        return adjust_p_values(
            family_name=family_name,
            family_rationale=family_rationale,
            test_names=test_names,
            p_values=p_values,
            method=method,
            alpha=alpha,
        )

    def get_evaluation(self, evaluation_id: str) -> StatisticalEvaluationReport:
        for item in self._store.load_statistical_evaluations():
            if item.evaluation_id == evaluation_id:
                return item
        raise StatisticalEvaluationNotFoundError(
            f"Unknown statistical evaluation_id: {evaluation_id!r}"
        )

    def list_evaluations(
        self,
        *,
        execution_id: str | None = None,
        protocol_id: str | None = None,
    ) -> list[StatisticalEvaluationReport]:
        items = self._store.load_statistical_evaluations()
        if execution_id is not None:
            items = [e for e in items if e.execution_id == execution_id]
        if protocol_id is not None:
            items = [e for e in items if e.protocol_id == protocol_id]
        return sorted(items, key=lambda e: (e.evaluated_at, e.evaluation_id))


__all__ = [
    "StatisticalEvaluationEngine",
]
