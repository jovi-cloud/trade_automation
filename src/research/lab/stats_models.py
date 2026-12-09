"""Immutable models for Stage L7.5 Statistical Evaluation Engine."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Mapping
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

STATISTICAL_ENGINE_VERSION = "1.0.0"

BOOTSTRAP_METHOD_IID = "iid_percentile"
BOOTSTRAP_METHOD_MOVING_BLOCK = "moving_block_percentile"
BOOTSTRAP_METHOD_SESSION_BLOCK = "session_aware_block_percentile"
VALID_BOOTSTRAP_METHODS = frozenset({
    BOOTSTRAP_METHOD_IID,
    BOOTSTRAP_METHOD_MOVING_BLOCK,
    BOOTSTRAP_METHOD_SESSION_BLOCK,
})

CORRECTION_BONFERRONI = "bonferroni"
CORRECTION_HOLM = "holm"
CORRECTION_BENJAMINI_HOCHBERG = "benjamini_hochberg"
VALID_CORRECTION_METHODS = frozenset({
    CORRECTION_BONFERRONI,
    CORRECTION_HOLM,
    CORRECTION_BENJAMINI_HOCHBERG,
})


def _now_ist() -> datetime:
    return datetime.now(IST)


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(IST) if value.tzinfo else value.replace(tzinfo=IST)
    parsed = datetime.fromisoformat(str(value))
    return parsed.astimezone(IST) if parsed.tzinfo else parsed.replace(tzinfo=IST)


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


@dataclass(frozen=True)
class StatisticalEvaluationConfig:
    """Explicit, reproducible configuration for statistical evaluation."""

    confidence_level: Decimal = Decimal("0.95")
    bootstrap_resamples: int = 1000
    permutation_resamples: int = 1000
    seed: int = 42
    bootstrap_method: str = BOOTSTRAP_METHOD_MOVING_BLOCK
    block_size: int | None = None
    alpha: Decimal = Decimal("0.05")
    multiple_testing_method: str = CORRECTION_HOLM

    def to_dict(self) -> dict[str, Any]:
        return _json_safe({
            "confidence_level": self.confidence_level,
            "bootstrap_resamples": self.bootstrap_resamples,
            "permutation_resamples": self.permutation_resamples,
            "seed": self.seed,
            "bootstrap_method": self.bootstrap_method,
            "block_size": self.block_size,
            "alpha": self.alpha,
            "multiple_testing_method": self.multiple_testing_method,
        })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "StatisticalEvaluationConfig":
        return cls(
            confidence_level=Decimal(str(data.get("confidence_level", "0.95"))),
            bootstrap_resamples=int(data.get("bootstrap_resamples", 1000)),
            permutation_resamples=int(data.get("permutation_resamples", 1000)),
            seed=int(data.get("seed", 42)),
            bootstrap_method=str(data.get("bootstrap_method", BOOTSTRAP_METHOD_MOVING_BLOCK)),
            block_size=int(data["block_size"]) if data.get("block_size") is not None else None,
            alpha=Decimal(str(data.get("alpha", "0.05"))),
            multiple_testing_method=str(data.get("multiple_testing_method", CORRECTION_HOLM)),
        )


@dataclass(frozen=True)
class DescriptiveSummary:
    """Decimal-first descriptive statistics for a single numeric sample/group."""

    name: str
    count: int
    missing_count: int
    mean: Decimal | None
    median: Decimal | None
    std_dev: Decimal | None
    variance: Decimal | None
    minimum: Decimal | None
    maximum: Decimal | None
    q25: Decimal | None
    q75: Decimal | None
    iqr: Decimal | None
    p05: Decimal | None
    p95: Decimal | None
    iqr_outlier_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return _json_safe({
            "name": self.name,
            "count": self.count,
            "missing_count": self.missing_count,
            "mean": self.mean,
            "median": self.median,
            "std_dev": self.std_dev,
            "variance": self.variance,
            "minimum": self.minimum,
            "maximum": self.maximum,
            "q25": self.q25,
            "q75": self.q75,
            "iqr": self.iqr,
            "p05": self.p05,
            "p95": self.p95,
            "iqr_outlier_count": self.iqr_outlier_count,
        })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DescriptiveSummary":
        def _opt_dec(k: str) -> Decimal | None:
            v = data.get(k)
            return Decimal(str(v)) if v is not None else None

        return cls(
            name=str(data["name"]),
            count=int(data["count"]),
            missing_count=int(data.get("missing_count", 0)),
            mean=_opt_dec("mean"),
            median=_opt_dec("median"),
            std_dev=_opt_dec("std_dev"),
            variance=_opt_dec("variance"),
            minimum=_opt_dec("minimum"),
            maximum=_opt_dec("maximum"),
            q25=_opt_dec("q25"),
            q75=_opt_dec("q75"),
            iqr=_opt_dec("iqr"),
            p05=_opt_dec("p05"),
            p95=_opt_dec("p95"),
            iqr_outlier_count=int(data.get("iqr_outlier_count", 0)),
        )


@dataclass(frozen=True)
class EffectSizeResult:
    """Effect-size comparison between two groups."""

    comparison_name: str
    group_a_name: str
    group_b_name: str
    mean_difference: Decimal | None
    relative_difference_pct: Decimal | None
    cohens_d: Decimal | None
    hedges_g: Decimal | None
    cliffs_delta: Decimal | None
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return _json_safe({
            "comparison_name": self.comparison_name,
            "group_a_name": self.group_a_name,
            "group_b_name": self.group_b_name,
            "mean_difference": self.mean_difference,
            "relative_difference_pct": self.relative_difference_pct,
            "cohens_d": self.cohens_d,
            "hedges_g": self.hedges_g,
            "cliffs_delta": self.cliffs_delta,
            "notes": list(self.notes),
        })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "EffectSizeResult":
        def _opt_dec(k: str) -> Decimal | None:
            v = data.get(k)
            return Decimal(str(v)) if v is not None else None

        return cls(
            comparison_name=str(data["comparison_name"]),
            group_a_name=str(data["group_a_name"]),
            group_b_name=str(data["group_b_name"]),
            mean_difference=_opt_dec("mean_difference"),
            relative_difference_pct=_opt_dec("relative_difference_pct"),
            cohens_d=_opt_dec("cohens_d"),
            hedges_g=_opt_dec("hedges_g"),
            cliffs_delta=_opt_dec("cliffs_delta"),
            notes=tuple(str(x) for x in data.get("notes", ())),
        )


@dataclass(frozen=True)
class ConfidenceIntervalResult:
    """Deterministic confidence interval estimate."""

    target_name: str
    statistic_name: str
    method: str
    confidence_level: Decimal
    point_estimate: Decimal | None
    lower_bound: Decimal | None
    upper_bound: Decimal | None
    resamples: int
    seed: int
    block_size: int | None
    is_valid: bool
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return _json_safe({
            "target_name": self.target_name,
            "statistic_name": self.statistic_name,
            "method": self.method,
            "confidence_level": self.confidence_level,
            "point_estimate": self.point_estimate,
            "lower_bound": self.lower_bound,
            "upper_bound": self.upper_bound,
            "resamples": self.resamples,
            "seed": self.seed,
            "block_size": self.block_size,
            "is_valid": self.is_valid,
            "warnings": list(self.warnings),
        })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ConfidenceIntervalResult":
        def _opt_dec(k: str) -> Decimal | None:
            v = data.get(k)
            return Decimal(str(v)) if v is not None else None

        return cls(
            target_name=str(data["target_name"]),
            statistic_name=str(data["statistic_name"]),
            method=str(data["method"]),
            confidence_level=Decimal(str(data["confidence_level"])),
            point_estimate=_opt_dec("point_estimate"),
            lower_bound=_opt_dec("lower_bound"),
            upper_bound=_opt_dec("upper_bound"),
            resamples=int(data["resamples"]),
            seed=int(data["seed"]),
            block_size=int(data["block_size"]) if data.get("block_size") is not None else None,
            is_valid=bool(data["is_valid"]),
            warnings=tuple(str(x) for x in data.get("warnings", ())),
        )


@dataclass(frozen=True)
class HypothesisTestResult:
    """Transparent statistical hypothesis test result with explicit assumptions and boundaries."""

    test_name: str
    null_hypothesis: str
    alternative_hypothesis: str
    assumptions: tuple[str, ...]
    test_statistic: Decimal | None
    p_value: Decimal | None
    resamples: int
    seed: int
    sample_size_limitations: tuple[str, ...]
    interpretation_restrictions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return _json_safe({
            "test_name": self.test_name,
            "null_hypothesis": self.null_hypothesis,
            "alternative_hypothesis": self.alternative_hypothesis,
            "assumptions": list(self.assumptions),
            "test_statistic": self.test_statistic,
            "p_value": self.p_value,
            "resamples": self.resamples,
            "seed": self.seed,
            "sample_size_limitations": list(self.sample_size_limitations),
            "interpretation_restrictions": list(self.interpretation_restrictions),
        })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HypothesisTestResult":
        def _opt_dec(k: str) -> Decimal | None:
            v = data.get(k)
            return Decimal(str(v)) if v is not None else None

        return cls(
            test_name=str(data["test_name"]),
            null_hypothesis=str(data["null_hypothesis"]),
            alternative_hypothesis=str(data["alternative_hypothesis"]),
            assumptions=tuple(str(x) for x in data.get("assumptions", ())),
            test_statistic=_opt_dec("test_statistic"),
            p_value=_opt_dec("p_value"),
            resamples=int(data.get("resamples", 0)),
            seed=int(data.get("seed", 0)),
            sample_size_limitations=tuple(
                str(x) for x in data.get("sample_size_limitations", ())
            ),
            interpretation_restrictions=tuple(
                str(x) for x in data.get("interpretation_restrictions", ())
            ),
        )


@dataclass(frozen=True)
class MultipleTestingResult:
    """Explicit multiple-testing family correction summary."""

    family_name: str
    family_rationale: str
    method: str
    alpha: Decimal
    test_count: int
    test_names: tuple[str, ...]
    original_p_values: tuple[Decimal, ...]
    adjusted_p_values: tuple[Decimal, ...]
    rejected: tuple[bool, ...]

    def to_dict(self) -> dict[str, Any]:
        return _json_safe({
            "family_name": self.family_name,
            "family_rationale": self.family_rationale,
            "method": self.method,
            "alpha": self.alpha,
            "test_count": self.test_count,
            "test_names": list(self.test_names),
            "original_p_values": list(self.original_p_values),
            "adjusted_p_values": list(self.adjusted_p_values),
            "rejected": list(self.rejected),
        })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "MultipleTestingResult":
        return cls(
            family_name=str(data["family_name"]),
            family_rationale=str(data.get("family_rationale", "")),
            method=str(data["method"]),
            alpha=Decimal(str(data["alpha"])),
            test_count=int(data["test_count"]),
            test_names=tuple(str(x) for x in data.get("test_names", ())),
            original_p_values=tuple(Decimal(str(x)) for x in data.get("original_p_values", ())),
            adjusted_p_values=tuple(Decimal(str(x)) for x in data.get("adjusted_p_values", ())),
            rejected=tuple(bool(x) for x in data.get("rejected", ())),
        )


@dataclass(frozen=True)
class DependenceDiagnostics:
    """Time-series dependence and clustering diagnostics."""

    lag1_autocorrelation: Decimal | None
    autocorrelation_flagged: bool
    overlapping_windows_detected: bool
    session_clustering_detected: bool
    recommended_resampling: str
    flags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return _json_safe({
            "lag1_autocorrelation": self.lag1_autocorrelation,
            "autocorrelation_flagged": self.autocorrelation_flagged,
            "overlapping_windows_detected": self.overlapping_windows_detected,
            "session_clustering_detected": self.session_clustering_detected,
            "recommended_resampling": self.recommended_resampling,
            "flags": list(self.flags),
        })

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DependenceDiagnostics":
        lag1 = data.get("lag1_autocorrelation")
        return cls(
            lag1_autocorrelation=Decimal(str(lag1)) if lag1 is not None else None,
            autocorrelation_flagged=bool(data["autocorrelation_flagged"]),
            overlapping_windows_detected=bool(data["overlapping_windows_detected"]),
            session_clustering_detected=bool(data["session_clustering_detected"]),
            recommended_resampling=str(data["recommended_resampling"]),
            flags=tuple(str(x) for x in data.get("flags", ())),
        )


@dataclass(frozen=True)
class SampleAdequacyDiagnostics:
    """Sample adequacy diagnostics distinguishing observations from sessions."""

    observation_count: int
    independent_session_count: int
    group_count: int
    small_sample_flagged: bool
    unequal_groups_flagged: bool
    insufficient_variation_flagged: bool
    resampling_adequate: bool
    outlier_count: int
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "observation_count": self.observation_count,
            "independent_session_count": self.independent_session_count,
            "group_count": self.group_count,
            "small_sample_flagged": self.small_sample_flagged,
            "unequal_groups_flagged": self.unequal_groups_flagged,
            "insufficient_variation_flagged": self.insufficient_variation_flagged,
            "resampling_adequate": self.resampling_adequate,
            "outlier_count": self.outlier_count,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SampleAdequacyDiagnostics":
        return cls(
            observation_count=int(data["observation_count"]),
            independent_session_count=int(data["independent_session_count"]),
            group_count=int(data["group_count"]),
            small_sample_flagged=bool(data["small_sample_flagged"]),
            unequal_groups_flagged=bool(data["unequal_groups_flagged"]),
            insufficient_variation_flagged=bool(data["insufficient_variation_flagged"]),
            resampling_adequate=bool(data["resampling_adequate"]),
            outlier_count=int(data["outlier_count"]),
            warnings=tuple(str(x) for x in data.get("warnings", ())),
        )


@dataclass(frozen=True)
class StatisticalEvaluationReport:
    """Immutable, reproducible statistical evaluation linked to an L7.4 execution."""

    evaluation_id: str
    execution_id: str
    protocol_id: str
    protocol_version: int
    dataset_id: str
    dataset_fingerprint: str
    execution_result_fingerprint: str
    statistical_engine_version: str = STATISTICAL_ENGINE_VERSION
    evaluated_at: datetime = field(default_factory=_now_ist)
    config: StatisticalEvaluationConfig = field(default_factory=StatisticalEvaluationConfig)
    group_summaries: tuple[DescriptiveSummary, ...] = ()
    effect_sizes: tuple[EffectSizeResult, ...] = ()
    confidence_intervals: tuple[ConfidenceIntervalResult, ...] = ()
    hypothesis_tests: tuple[HypothesisTestResult, ...] = ()
    multiple_testing: MultipleTestingResult | None = None
    sample_adequacy: SampleAdequacyDiagnostics | None = None
    dependence_diagnostics: DependenceDiagnostics | None = None
    assumptions: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    interpretation_boundaries: tuple[str, ...] = ()
    statistical_fingerprint: str = ""

    def canonical_report_dict(self) -> dict[str, Any]:
        """Deterministic content dict (excludes evaluation_id, execution_id, evaluated_at)."""
        return _json_safe({
            "protocol_id": self.protocol_id,
            "protocol_version": self.protocol_version,
            "dataset_id": self.dataset_id,
            "dataset_fingerprint": self.dataset_fingerprint,
            "execution_result_fingerprint": self.execution_result_fingerprint,
            "statistical_engine_version": self.statistical_engine_version,
            "config": self.config.to_dict(),
            "group_summaries": [g.to_dict() for g in self.group_summaries],
            "effect_sizes": [e.to_dict() for e in self.effect_sizes],
            "confidence_intervals": [c.to_dict() for c in self.confidence_intervals],
            "hypothesis_tests": [h.to_dict() for h in self.hypothesis_tests],
            "multiple_testing": (
                self.multiple_testing.to_dict() if self.multiple_testing is not None else None
            ),
            "sample_adequacy": (
                self.sample_adequacy.to_dict() if self.sample_adequacy is not None else None
            ),
            "dependence_diagnostics": (
                self.dependence_diagnostics.to_dict()
                if self.dependence_diagnostics is not None
                else None
            ),
            "assumptions": list(self.assumptions),
            "warnings": list(self.warnings),
            "limitations": list(self.limitations),
            "interpretation_boundaries": list(self.interpretation_boundaries),
        })

    def to_dict(self) -> dict[str, Any]:
        payload = self.canonical_report_dict()
        payload.update({
            "evaluation_id": self.evaluation_id,
            "execution_id": self.execution_id,
            "evaluated_at": self.evaluated_at.isoformat(),
            "statistical_fingerprint": self.statistical_fingerprint,
        })
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "StatisticalEvaluationReport":
        mt_raw = data.get("multiple_testing")
        sa_raw = data.get("sample_adequacy")
        dd_raw = data.get("dependence_diagnostics")
        return cls(
            evaluation_id=str(data["evaluation_id"]),
            execution_id=str(data["execution_id"]),
            protocol_id=str(data["protocol_id"]),
            protocol_version=int(data["protocol_version"]),
            dataset_id=str(data["dataset_id"]),
            dataset_fingerprint=str(data["dataset_fingerprint"]),
            execution_result_fingerprint=str(data["execution_result_fingerprint"]),
            statistical_engine_version=str(
                data.get("statistical_engine_version", STATISTICAL_ENGINE_VERSION)
            ),
            evaluated_at=_parse_dt(data["evaluated_at"]),
            config=StatisticalEvaluationConfig.from_dict(data.get("config", {})),
            group_summaries=tuple(
                DescriptiveSummary.from_dict(x) for x in data.get("group_summaries", ())
            ),
            effect_sizes=tuple(
                EffectSizeResult.from_dict(x) for x in data.get("effect_sizes", ())
            ),
            confidence_intervals=tuple(
                ConfidenceIntervalResult.from_dict(x)
                for x in data.get("confidence_intervals", ())
            ),
            hypothesis_tests=tuple(
                HypothesisTestResult.from_dict(x) for x in data.get("hypothesis_tests", ())
            ),
            multiple_testing=MultipleTestingResult.from_dict(mt_raw) if mt_raw else None,
            sample_adequacy=SampleAdequacyDiagnostics.from_dict(sa_raw) if sa_raw else None,
            dependence_diagnostics=DependenceDiagnostics.from_dict(dd_raw) if dd_raw else None,
            assumptions=tuple(str(x) for x in data.get("assumptions", ())),
            warnings=tuple(str(x) for x in data.get("warnings", ())),
            limitations=tuple(str(x) for x in data.get("limitations", ())),
            interpretation_boundaries=tuple(
                str(x) for x in data.get("interpretation_boundaries", ())
            ),
            statistical_fingerprint=str(data.get("statistical_fingerprint", "")),
        )


def compute_statistical_report_fingerprint(report: StatisticalEvaluationReport) -> str:
    """Compute a deterministic SHA-256 fingerprint over canonical statistical output."""
    encoded = json.dumps(
        report.canonical_report_dict(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


__all__ = [
    "BOOTSTRAP_METHOD_IID",
    "BOOTSTRAP_METHOD_MOVING_BLOCK",
    "BOOTSTRAP_METHOD_SESSION_BLOCK",
    "CORRECTION_BENJAMINI_HOCHBERG",
    "CORRECTION_BONFERRONI",
    "CORRECTION_HOLM",
    "ConfidenceIntervalResult",
    "DependenceDiagnostics",
    "DescriptiveSummary",
    "EffectSizeResult",
    "HypothesisTestResult",
    "MultipleTestingResult",
    "STATISTICAL_ENGINE_VERSION",
    "SampleAdequacyDiagnostics",
    "StatisticalEvaluationConfig",
    "StatisticalEvaluationReport",
    "VALID_BOOTSTRAP_METHODS",
    "VALID_CORRECTION_METHODS",
    "compute_statistical_report_fingerprint",
]
