"""Deterministic, reproducible experiment execution engine for Stage L7.4."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import statistics
from typing import Any, Mapping
from uuid import uuid4
from zoneinfo import ZoneInfo

from src.market_data.models import MarketBar
from src.research.analytics._common import verify_dataset_preconditions
from src.research.coverage.models import (
    READINESS_NOT_READY,
    READINESS_READY,
    READINESS_READY_WITH_LIMITATIONS,
    READINESS_UNVERIFIED,
)
from src.research.coverage.readiness import assess_dataset_readiness
from src.research.exceptions import ResearchError
from src.research.lab.evaluator import (
    ExecutionBudget,
    MISSING,
    enforce_expression_limits,
    evaluate_expression,
    resolve_time_window,
)
from src.research.lab.exceptions import (
    ExecutionEligibilityError,
    ExecutionNotFoundError,
    ExecutionResourceLimitError,
    ProtocolNotFoundError,
)
from src.research.lab.execution_models import (
    EXECUTION_ENGINE_VERSION,
    EXECUTION_STATUS_COMPLETED,
    EXCLUSION_EVENT_CONDITION_FALSE,
    EXCLUSION_INCOMPLETE_SESSION,
    EXCLUSION_INSUFFICIENT_LOOKAHEAD,
    EXCLUSION_INVALID_OBSERVATION,
    EXCLUSION_MISSING_REQUIRED_FIELD,
    EXCLUSION_PROTOCOL_CRITERION,
    ExclusionAuditRecord,
    ExecutionEligibilityReport,
    ExecutionObservationBundle,
    ExecutionResourceLimits,
    ExperimentExecutionResult,
    compute_execution_result_fingerprint,
    compute_observations_fingerprint,
)
from src.research.lab.expressions import EXPRESSION_SCHEMA_VERSION
from src.research.lab.models import QuestionHistoryEvent
from src.research.lab.protocol import (
    ExperimentProtocol,
    PROTOCOL_STATUS_VALID,
    compute_protocol_fingerprint,
    validate_protocol,
)
from src.research.models import ResearchDataset

IST = ZoneInfo("Asia/Kolkata")


def _now_ist() -> datetime:
    return datetime.now(IST)


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(IST) if value.tzinfo else value.replace(tzinfo=IST)
    parsed = datetime.fromisoformat(str(value))
    return parsed.astimezone(IST) if parsed.tzinfo else parsed.replace(tzinfo=IST)


def _summarize_numeric_values(values: list[Any], missing_count: int) -> dict[str, Any]:
    decs = [v for v in values if isinstance(v, (Decimal, int)) and not isinstance(v, bool)]
    if not decs:
        return {
            "count": 0,
            "missing_count": missing_count,
            "min": None,
            "max": None,
            "mean": None,
            "median": None,
            "std_dev": None,
        }
    dec_list = [Decimal(v) if isinstance(v, int) else v for v in decs]
    ordered = sorted(dec_list)
    n = len(ordered)
    mid = n // 2
    median = ordered[mid] if n % 2 == 1 else (ordered[mid - 1] + ordered[mid]) / Decimal("2")
    mean = sum(ordered, Decimal("0")) / Decimal(n)
    std_dev = (
        str(Decimal(str(statistics.stdev([float(x) for x in ordered]))))
        if n >= 2
        else None
    )
    return {
        "count": n,
        "missing_count": missing_count,
        "min": str(ordered[0]),
        "max": str(ordered[-1]),
        "mean": str(mean),
        "median": str(median),
        "std_dev": std_dev,
    }


def _is_valid_ohlc(bar: MarketBar) -> bool:
    return (
        bar.open > Decimal("0")
        and bar.high > Decimal("0")
        and bar.low > Decimal("0")
        and bar.close > Decimal("0")
        and bar.low <= bar.high
        and bar.low <= bar.open <= bar.high
        and bar.low <= bar.close <= bar.high
    )


class ExperimentExecutionEngine:
    """Executes frozen L7.3 ExperimentProtocols deterministically on L6 ResearchDatasets."""

    def __init__(
        self,
        store: Any,
        *,
        clock: Any = _now_ist,
        resource_limits: ExecutionResourceLimits | None = None,
    ) -> None:
        self._store = store
        self._clock = clock
        self._limits = resource_limits or ExecutionResourceLimits()

    def _load_protocol(
        self, protocol_id: str, *, version: int | None = None
    ) -> ExperimentProtocol:
        protocols = self._store.load_protocols()
        matches = [p for p in protocols if p.protocol_id == protocol_id]
        if not matches:
            raise ProtocolNotFoundError(f"Unknown protocol_id: {protocol_id!r}")
        if version is None:
            return max(matches, key=lambda p: p.version)
        for p in matches:
            if p.version == version:
                return p
        raise ProtocolNotFoundError(f"Unknown protocol {protocol_id!r} version {version}.")

    def check_eligibility(
        self,
        protocol_id: str,
        dataset: ResearchDataset,
        *,
        version: int | None = None,
    ) -> ExecutionEligibilityReport:
        """Validate protocol freeze/validity, dataset preconditions, readiness gate, and limits."""
        protocol = self._load_protocol(protocol_id, version=version)
        errors: list[str] = []
        warnings: list[str] = []
        readiness_status: str | None = None

        if not protocol.frozen:
            errors.append(
                f"Protocol {protocol.protocol_id!r} v{protocol.version} is not frozen."
            )
        if protocol.validation_status != PROTOCOL_STATUS_VALID:
            errors.append(
                f"Protocol {protocol.protocol_id!r} v{protocol.version} has validation_status={protocol.validation_status!r}; must be VALID."
            )
        expected_fp = compute_protocol_fingerprint(protocol)
        if protocol.protocol_fingerprint != expected_fp:
            errors.append("Protocol fingerprint does not match canonical specification.")

        try:
            verify_dataset_preconditions(dataset)
            readiness = assess_dataset_readiness(dataset, clock=self._clock)
            readiness_status = readiness.status
            if readiness.status in (READINESS_UNVERIFIED, READINESS_NOT_READY):
                errors.append(
                    f"Dataset readiness is {readiness.status}; execution is blocked ({', '.join(readiness.reasons)})."
                )
            elif readiness.status == READINESS_READY_WITH_LIMITATIONS:
                warnings.extend(
                    f"dataset_limitation:{reason}" for reason in readiness.reasons
                )
        except ResearchError as error:
            errors.append(f"Dataset verification failed: {error}")

        proto_check = validate_protocol(protocol, dataset=dataset, is_draft=False)
        if not proto_check.is_valid:
            errors.extend(proto_check.errors)
            if proto_check.missing_required_fields:
                errors.append(
                    f"Missing required protocol fields: {', '.join(proto_check.missing_required_fields)}"
                )
        warnings.extend(proto_check.warnings)

        if len(dataset.bars) > self._limits.max_dataset_rows:
            errors.append(
                f"Dataset row count {len(dataset.bars)} exceeds max_dataset_rows={self._limits.max_dataset_rows}."
            )

        try:
            for var in protocol.variable_definitions:
                enforce_expression_limits(var.expression, self._limits)
            for metric in protocol.operational_metric_definitions:
                enforce_expression_limits(metric.expression, self._limits)
            for event in protocol.event_definitions:
                enforce_expression_limits(event.condition, self._limits)
            for horizon in protocol.measurement_horizons:
                enforce_expression_limits(horizon.window, self._limits)
            for outcome in protocol.outcome_definitions:
                enforce_expression_limits(outcome.expression, self._limits)
        except ExecutionResourceLimitError as error:
            errors.append(str(error))

        return ExecutionEligibilityReport(
            is_eligible=len(errors) == 0,
            readiness_status=readiness_status,
            errors=tuple(errors),
            warnings=tuple(warnings),
            protocol_id=protocol.protocol_id,
            protocol_version=protocol.version,
            protocol_fingerprint=protocol.protocol_fingerprint,
            dataset_id=getattr(dataset, "dataset_id", None),
            dataset_fingerprint=getattr(dataset, "sha256_fingerprint", None),
        )

    def execute(
        self,
        protocol_id: str,
        dataset: ResearchDataset,
        *,
        version: int | None = None,
        persist: bool = True,
    ) -> ExperimentExecutionResult:
        """Execute a frozen ExperimentProtocol against a verified ResearchDataset."""
        eligibility = self.check_eligibility(protocol_id, dataset, version=version)
        if not eligibility.is_eligible:
            raise ExecutionEligibilityError("; ".join(eligibility.errors))

        protocol = self._load_protocol(protocol_id, version=version)
        budget = ExecutionBudget(limits=self._limits)
        executed_at = _parse_dt(self._clock())

        exclusion_counts: dict[str, int] = {}
        exclusion_samples: list[ExclusionAuditRecord] = []

        def record_exclusion(ts: datetime, reason: str, detail: str) -> None:
            exclusion_counts[reason] = exclusion_counts.get(reason, 0) + 1
            if len(exclusion_samples) < self._limits.max_exclusion_audit_samples:
                exclusion_samples.append(
                    ExclusionAuditRecord(bar_timestamp=ts, reason=reason, detail=detail)
                )

        # 1. Sample selection & observation quality filtering
        input_bars = tuple(dataset.bars)
        eligible_bars: list[MarketBar] = []
        exclude_incomplete = "incomplete_bars" in protocol.exclusion_criteria or True
        for bar in input_bars:
            budget.consume_work(1)
            if not _is_valid_ohlc(bar):
                record_exclusion(
                    bar.timestamp,
                    EXCLUSION_INVALID_OBSERVATION,
                    "Invalid OHLC bounds or non-positive price",
                )
                continue
            if exclude_incomplete and not bar.is_complete:
                record_exclusion(
                    bar.timestamp,
                    EXCLUSION_INCOMPLETE_SESSION,
                    "Incomplete candle excluded",
                )
                continue
            eligible_bars.append(bar)

        eligible_tuple = tuple(eligible_bars)
        declared_vars = {v.name: v.value_type for v in protocol.variable_definitions}

        # 2. Variable evaluation per eligible bar
        per_bar_vars: list[dict[str, Any]] = [{} for _ in eligible_tuple]
        variable_summaries: dict[str, Any] = {}
        for var in protocol.variable_definitions:
            values: list[Any] = []
            missing_count = 0
            for idx, bar in enumerate(eligible_tuple):
                budget.add_intermediate(1)
                val = evaluate_expression(
                    var.expression,
                    bar=bar,
                    bars=eligible_tuple,
                    bar_index=idx,
                    variables=per_bar_vars[idx],
                    budget=budget,
                    declared_variables=declared_vars,
                )
                per_bar_vars[idx][var.name] = val
                if val is MISSING:
                    missing_count += 1
                    record_exclusion(
                        bar.timestamp,
                        EXCLUSION_MISSING_REQUIRED_FIELD,
                        f"Variable {var.name!r} evaluated to MISSING",
                    )
                else:
                    values.append(val)
            variable_summaries[var.name] = _summarize_numeric_values(values, missing_count)

        # 3. Event evaluation
        event_results: dict[str, Any] = {}
        event_matched_indices: dict[str, list[int]] = {}
        for event in protocol.event_definitions:
            matched: list[int] = []
            missing_eval = 0
            for idx, bar in enumerate(eligible_tuple):
                res = evaluate_expression(
                    event.condition,
                    bar=bar,
                    bars=eligible_tuple,
                    bar_index=idx,
                    variables=per_bar_vars[idx],
                    series_variables=per_bar_vars,
                    budget=budget,
                    declared_variables=declared_vars,
                )
                if res is MISSING:
                    missing_eval += 1
                elif bool(res):
                    matched.append(idx)
                else:
                    record_exclusion(
                        bar.timestamp,
                        EXCLUSION_EVENT_CONDITION_FALSE,
                        f"Event {event.name!r} predicate false",
                    )
            event_matched_indices[event.name] = matched
            event_results[event.name] = {
                "matched_count": len(matched),
                "non_matched_count": len(eligible_tuple) - len(matched) - missing_eval,
                "missing_count": missing_eval,
            }

        # 4. Operational metrics across eligible bars
        metric_results: dict[str, Any] = {}
        for metric in protocol.operational_metric_definitions:
            res = evaluate_expression(
                metric.expression,
                bars=eligible_tuple,
                series_variables=per_bar_vars,
                budget=budget,
                declared_variables=declared_vars,
            )
            metric_results[metric.name] = {
                "value": None if res is MISSING else res,
                "unit": metric.unit,
            }

        # 5. Measurement horizons & Outcomes
        outcome_results: dict[str, Any] = {}
        evaluated_indices: set[int] = set()
        if protocol.measurement_horizons and protocol.outcome_definitions:
            anchor_indices = (
                sorted({idx for idxs in event_matched_indices.values() for idx in idxs})
                if protocol.event_definitions
                else list(range(len(eligible_tuple)))
            )
            for horizon in protocol.measurement_horizons:
                horizon_windows: list[tuple[int, tuple[MarketBar, ...], list[dict[str, Any]]]] = []
                for a_idx in anchor_indices:
                    win_bars, failure = resolve_time_window(
                        horizon.window, eligible_tuple, a_idx
                    )
                    if failure is not None:
                        record_exclusion(
                            eligible_tuple[a_idx].timestamp,
                            failure,
                            f"Horizon {horizon.name!r}: {failure}",
                        )
                        continue
                    win_set = {b.timestamp for b in win_bars}
                    win_vars = [
                        per_bar_vars[i]
                        for i, b in enumerate(eligible_tuple)
                        if b.timestamp in win_set
                    ]
                    horizon_windows.append((a_idx, win_bars, win_vars))
                    evaluated_indices.add(a_idx)

                for outcome in protocol.outcome_definitions:
                    out_vals: list[Any] = []
                    out_missing = 0
                    for _, win_bars, win_vars in horizon_windows:
                        val = evaluate_expression(
                            outcome.expression,
                            bars=win_bars,
                            series_variables=win_vars,
                            budget=budget,
                            declared_variables=declared_vars,
                        )
                        if val is MISSING:
                            out_missing += 1
                        else:
                            out_vals.append(val)
                    key = f"{horizon.name}::{outcome.name}"
                    outcome_results[key] = _summarize_numeric_values(out_vals, out_missing)
        else:
            evaluated_indices = set(range(len(eligible_tuple)))
            for outcome in protocol.outcome_definitions:
                res = evaluate_expression(
                    outcome.expression,
                    bars=eligible_tuple,
                    series_variables=per_bar_vars,
                    budget=budget,
                    declared_variables=declared_vars,
                )
                outcome_results[outcome.name] = {
                    "value": None if res is MISSING else res,
                    "comparison_basis": outcome.comparison_basis,
                }

        # 6. Comparison groups & observation provenance bundle
        comparison_group_results: dict[str, Any] = {}
        group_observations: dict[str, tuple[Decimal, ...]] = {}
        primary_var_name = (
            protocol.variable_definitions[0].name
            if protocol.variable_definitions
            else None
        )

        def _extract_numeric_series(indices: list[int]) -> tuple[Decimal, ...]:
            out: list[Decimal] = []
            for idx in indices:
                if primary_var_name is not None:
                    v = per_bar_vars[idx].get(primary_var_name, MISSING)
                else:
                    v = eligible_tuple[idx].close
                if isinstance(v, (Decimal, int)) and not isinstance(v, bool):
                    out.append(Decimal(v) if isinstance(v, int) else v)
            return tuple(out)

        if protocol.comparison_groups and protocol.event_definitions:
            all_matched = {
                idx for idxs in event_matched_indices.values() for idx in idxs
            }
            for group_name in protocol.comparison_groups:
                if "non" in group_name.lower():
                    grp_indices = [
                        i for i in range(len(eligible_tuple)) if i not in all_matched
                    ]
                else:
                    grp_indices = sorted(all_matched)
                grp_bars = tuple(eligible_tuple[i] for i in grp_indices)
                grp_vars = [per_bar_vars[i] for i in grp_indices]
                grp_metrics: dict[str, Any] = {}
                for metric in protocol.operational_metric_definitions:
                    mval = evaluate_expression(
                        metric.expression,
                        bars=grp_bars,
                        series_variables=grp_vars,
                        budget=budget,
                        declared_variables=declared_vars,
                    )
                    grp_metrics[metric.name] = None if mval is MISSING else mval
                comparison_group_results[group_name] = {
                    "sample_count": len(grp_bars),
                    "metrics": grp_metrics,
                }
                group_observations[group_name] = _extract_numeric_series(grp_indices)

        ordered_obs_list: list[Decimal] = []
        session_labels_list: list[str] = []
        obs_timestamps_list: list[datetime] = []
        for idx, bar in enumerate(eligible_tuple):
            val = (
                per_bar_vars[idx].get(primary_var_name, MISSING)
                if primary_var_name is not None
                else bar.close
            )
            if isinstance(val, (Decimal, int)) and not isinstance(val, bool):
                ordered_obs_list.append(Decimal(val) if isinstance(val, int) else val)
                ts_ist = bar.timestamp.astimezone(IST)
                session_labels_list.append(ts_ist.date().isoformat())
                obs_timestamps_list.append(ts_ist)

        ordered_obs = tuple(ordered_obs_list)
        session_labels = tuple(session_labels_list)
        obs_timestamps = tuple(obs_timestamps_list)
        obs_fp = compute_observations_fingerprint(
            protocol_fingerprint=protocol.protocol_fingerprint,
            dataset_fingerprint=dataset.sha256_fingerprint,
            group_observations=group_observations,
            ordered_observations=ordered_obs,
            session_labels=session_labels,
            observation_timestamps=obs_timestamps,
            missing_value_treatment=protocol.missing_data_handling,
        )
        observation_bundle = ExecutionObservationBundle(
            protocol_fingerprint=protocol.protocol_fingerprint,
            dataset_fingerprint=dataset.sha256_fingerprint,
            group_observations=group_observations,
            ordered_observations=ordered_obs,
            session_labels=session_labels,
            observation_timestamps=obs_timestamps,
            missing_value_treatment=protocol.missing_data_handling,
            observations_fingerprint=obs_fp,
        )

        evaluated_count = len(evaluated_indices) if eligible_tuple else 0
        excluded_count = len(input_bars) - len(eligible_tuple)

        draft_result = ExperimentExecutionResult(
            execution_id=f"exec_{uuid4().hex[:12]}",
            question_id=protocol.question_id,
            protocol_id=protocol.protocol_id,
            protocol_version=protocol.version,
            protocol_fingerprint=protocol.protocol_fingerprint,
            dataset_id=dataset.dataset_id,
            dataset_fingerprint=dataset.sha256_fingerprint,
            dataset_timeframe=dataset.timeframe,
            executed_at=executed_at,
            execution_engine_version=EXECUTION_ENGINE_VERSION,
            expression_schema_version=EXPRESSION_SCHEMA_VERSION,
            readiness_status=eligibility.readiness_status or READINESS_READY,
            input_sample_count=len(input_bars),
            eligible_sample_count=len(eligible_tuple),
            evaluated_sample_count=evaluated_count,
            excluded_sample_count=excluded_count,
            exclusion_counts=exclusion_counts,
            exclusion_samples=tuple(exclusion_samples),
            status=EXECUTION_STATUS_COMPLETED,
            warnings=eligibility.warnings,
            limitations=protocol.limitations_and_assumptions,
            variable_summaries=variable_summaries,
            metric_results=metric_results,
            event_results=event_results,
            outcome_results=outcome_results,
            comparison_group_results=comparison_group_results,
            observation_bundle=observation_bundle,
        )
        fp = compute_execution_result_fingerprint(draft_result)
        result = ExperimentExecutionResult(
            **{
                **draft_result.__dict__,
                "result_fingerprint": fp,
            }
        )

        if persist:
            with self._store.transaction():
                existing = self._store.load_executions()
                existing.append(result)
                self._store.save_executions(existing)
                self._store.append_history(
                    QuestionHistoryEvent(
                        event_id=f"evt_{uuid4().hex[:12]}",
                        question_id=protocol.question_id,
                        event_type="experiment_executed",
                        timestamp=executed_at,
                        summary=(
                            f"Executed protocol {protocol.protocol_id} v{protocol.version} "
                            f"on {dataset.dataset_id} ({result.evaluated_sample_count} evaluated)"
                        ),
                        changed_fields=("execution_id",),
                    )
                )
        return result

    def get_execution(self, execution_id: str) -> ExperimentExecutionResult:
        for item in self._store.load_executions():
            if item.execution_id == execution_id:
                return item
        raise ExecutionNotFoundError(f"Unknown execution_id: {execution_id!r}")

    def list_executions(
        self,
        *,
        protocol_id: str | None = None,
        question_id: str | None = None,
    ) -> list[ExperimentExecutionResult]:
        items = self._store.load_executions()
        if protocol_id is not None:
            items = [e for e in items if e.protocol_id == protocol_id]
        if question_id is not None:
            items = [e for e in items if e.question_id == question_id]
        return sorted(items, key=lambda e: (e.executed_at, e.execution_id))


__all__ = [
    "ExperimentExecutionEngine",
]
