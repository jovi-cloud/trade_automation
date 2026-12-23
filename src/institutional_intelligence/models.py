"""Domain models and constants for QORVEX M2.6 Unified Institutional Intelligence.

Research only. Nothing here is a trading signal, price target or probability.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Mapping


ENGINE_VERSION = "m2.6.0"
RESEARCH_DISCLAIMER = "DESCRIPTIVE_RESEARCH_ONLY_NOT_A_TRADING_SIGNAL_OR_FORECAST"
SYNTHETIC_DISCLAIMER = "SYNTHETIC_TEST_FIXTURE_NOT_MARKET_EVIDENCE"
PROBABILITY_NOT_ESTIMATED = "NOT_ESTIMATED_NO_EMPIRICALLY_VALIDATED_PROBABILITY_MODEL"

# Research departments.
DEPT_PRICE = "PRICE_STRUCTURE_AND_REGIME"
DEPT_MACRO = "MACROECONOMIC"
DEPT_SECTOR = "SECTOR"
DEPT_VOLATILITY = "VOLATILITY"
DEPT_BREADTH = "BREADTH"
DEPT_DATASET = "DATASET_QUALITY"
ALL_DEPARTMENTS = (DEPT_PRICE, DEPT_MACRO, DEPT_SECTOR, DEPT_VOLATILITY, DEPT_BREADTH, DEPT_DATASET)
DIRECTIONAL_DEPARTMENTS = (DEPT_PRICE, DEPT_BREADTH, DEPT_SECTOR, DEPT_MACRO)

# Assessment modes. The two partitions are never combined.
MODE_GENUINE = "GENUINE"
MODE_SYNTHETIC = "SYNTHETIC_TEST_FIXTURE"
ALL_MODES = frozenset({MODE_GENUINE, MODE_SYNTHETIC})

# Evidence layers (what kind of statement an item is).
LAYER_OBSERVATION = "OBSERVATION"
LAYER_DERIVED = "DERIVED_MEASUREMENT"
LAYER_INTERPRETATION = "RESEARCH_INTERPRETATION"
LAYER_HYPOTHESIS = "HYPOTHESIS"
ALL_LAYERS = frozenset({LAYER_OBSERVATION, LAYER_DERIVED, LAYER_INTERPRETATION, LAYER_HYPOTHESIS})

# Evidence classes (the five categories that must stay distinct).
CLASS_GENUINE_OBSERVATION = "GENUINE_OBSERVATION"
CLASS_DERIVED_MEASUREMENT = "DERIVED_MEASUREMENT"
CLASS_RESEARCH_INTERPRETATION = "RESEARCH_INTERPRETATION"
CLASS_HYPOTHESIS = "HYPOTHESIS"
CLASS_SYNTHETIC_FIXTURE = "SYNTHETIC_FIXTURE"

# Provenance.
PROV_GENUINE_HISTORICAL = "GENUINE_HISTORICAL"
PROV_GENUINE_LIVE = "GENUINE_LIVE"
PROV_DERIVED = "DERIVED"
PROV_SYNTHETIC = "SYNTHETIC_TEST_FIXTURE"
ALL_PROVENANCES = frozenset({PROV_GENUINE_HISTORICAL, PROV_GENUINE_LIVE, PROV_DERIVED, PROV_SYNTHETIC})

# Department status.
STATUS_AVAILABLE = "AVAILABLE"
STATUS_PARTIAL = "PARTIAL"
STATUS_STALE = "STALE"
STATUS_UNAVAILABLE = "UNAVAILABLE"
STATUS_PERMISSION_BLOCKED = "PERMISSION_BLOCKED"
STATUS_SYNTHETIC_EXCLUDED = "SYNTHETIC_EXCLUDED"
USABLE_STATUSES = frozenset({STATUS_AVAILABLE, STATUS_PARTIAL})

# Directional stance of a department interpretation.
STANCE_POSITIVE = "POSITIVE"
STANCE_NEGATIVE = "NEGATIVE"
STANCE_NEUTRAL = "NEUTRAL"
STANCE_MIXED = "MIXED"
STANCE_NOT_DIRECTIONAL = "NOT_DIRECTIONAL"
STANCE_UNINTERPRETED = "UNINTERPRETED"
STANCE_UNKNOWN = "UNKNOWN"
DIRECTIONAL_STANCES = frozenset({STANCE_POSITIVE, STANCE_NEGATIVE, STANCE_NEUTRAL, STANCE_MIXED})

# Freshness.
FRESH = "FRESH"
STALE = "STALE"
FRESHNESS_UNKNOWN = "UNKNOWN"

# Agreement between departments.
AGREE = "AGREE"
PARTIAL_AGREEMENT = "PARTIAL_AGREEMENT"
CONFLICT = "CONFLICT"
AGREEMENT_UNAVAILABLE = "UNAVAILABLE"

# Overall descriptive stance.
OVERALL_ALIGNED_POSITIVE = "ALIGNED_POSITIVE"
OVERALL_ALIGNED_NEGATIVE = "ALIGNED_NEGATIVE"
OVERALL_ALIGNED_NEUTRAL = "ALIGNED_NEUTRAL"
OVERALL_MIXED = "MIXED"
OVERALL_INSUFFICIENT = "INSUFFICIENT_EVIDENCE"

# Scenario status.
SCENARIO_ACTIVE_WATCH = "PRECONDITIONS_MET_AWAITING_CONFIRMATION"
SCENARIO_NOT_MET = "PRECONDITIONS_NOT_MET"
SCENARIO_INVALIDATED = "INVALIDATED_BY_CURRENT_EVIDENCE"
SCENARIO_INSUFFICIENT = "INSUFFICIENT_EVIDENCE"

# Ordinal confidence labels. Ordinal on purpose: no false numeric precision.
CONF_HIGH = "HIGH"
CONF_MODERATE = "MODERATE"
CONF_LOW = "LOW"
CONF_VERY_LOW = "VERY_LOW"
CONF_UNAVAILABLE = "UNAVAILABLE"
CONF_SYNTHETIC = "NOT_APPLICABLE_SYNTHETIC_FIXTURES"
CONFIDENCE_ORDER = (CONF_UNAVAILABLE, CONF_VERY_LOW, CONF_LOW, CONF_MODERATE, CONF_HIGH)


class InstitutionalIntelligenceError(Exception):
    """Base error for M2.6."""


class EvidenceValidationError(InstitutionalIntelligenceError):
    """Raised when an evidence item violates provenance, layering or as-of rules."""


def parse_utc(ts: datetime | str) -> datetime:
    dt = ts if isinstance(ts, datetime) else datetime.fromisoformat(str(ts).strip().replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise InstitutionalIntelligenceError(f"timestamp has no timezone: {ts!r}")
    return dt.astimezone(timezone.utc)


def to_utc_iso(ts: datetime | str) -> str:
    return parse_utc(ts).isoformat(timespec="microseconds")


@dataclass(frozen=True)
class EvidenceItem:
    """One traceable statement. `supports` lists the evidence IDs it was derived from."""

    evidence_id: str
    department: str
    layer: str
    metric: str
    observation: str
    interpretation: str | None
    value: str | None
    source_id: str
    provenance: str
    observation_timestamp: str | None
    available_at: str | None
    retrieval_timestamp: str
    as_of: str
    quality_status: str
    permission_status: str
    freshness: str
    methodology: str
    source_revision: str | None
    limitations: tuple[str, ...] = ()
    supports: tuple[str, ...] = ()
    stance: str | None = None

    @property
    def evidence_class(self) -> str:
        if self.provenance == PROV_SYNTHETIC:
            return CLASS_SYNTHETIC_FIXTURE
        return {
            LAYER_OBSERVATION: CLASS_GENUINE_OBSERVATION,
            LAYER_DERIVED: CLASS_DERIVED_MEASUREMENT,
            LAYER_INTERPRETATION: CLASS_RESEARCH_INTERPRETATION,
            LAYER_HYPOTHESIS: CLASS_HYPOTHESIS,
        }[self.layer]

    @property
    def is_synthetic(self) -> bool:
        return self.provenance == PROV_SYNTHETIC


@dataclass(frozen=True)
class DepartmentAssessment:
    department: str
    status: str
    stance: str
    condition: str
    summary: str
    freshness: str
    permission_status: str
    data_mode: str
    evidence_ids: tuple[str, ...]
    key_metrics: Mapping[str, Any]
    limitations: tuple[str, ...] = ()
    unavailable_reason: str | None = None

    @property
    def usable(self) -> bool:
        return self.status in USABLE_STATUSES


@dataclass(frozen=True)
class DepartmentResult:
    assessment: DepartmentAssessment
    evidence: tuple[EvidenceItem, ...] = ()


@dataclass(frozen=True)
class AgreementPair:
    department_a: str
    department_b: str
    relationship: str
    stance_a: str
    stance_b: str
    description: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class Conflict:
    conflict_id: str
    departments: tuple[str, ...]
    description: str
    observations: Mapping[str, str]
    meaningful: bool
    significance: str
    data_quality: Mapping[str, str]
    freshness: Mapping[str, str]
    resolving_evidence: tuple[str, ...]
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class Condition:
    description: str
    department: str
    met: bool | None
    evidence_ids: tuple[str, ...] = ()
    note: str | None = None


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    description: str
    status: str
    departments: tuple[str, ...]
    preconditions: tuple[Condition, ...]
    confirmation_conditions: tuple[Condition, ...]
    invalidation_conditions: tuple[Condition, ...]
    supporting_evidence: tuple[str, ...]
    data_quality: Mapping[str, str]
    time_horizon: str
    probability: None = None
    probability_status: str = PROBABILITY_NOT_ESTIMATED
    price_target: None = None
    disclaimer: str = RESEARCH_DISCLAIMER


@dataclass(frozen=True)
class ConfidenceFactor:
    name: str
    scope: str
    effect: str
    detail: str


@dataclass(frozen=True)
class ConfidenceReport:
    data_confidence: str
    analytical_confidence: str
    scenario_confidence: Mapping[str, str]
    factors: tuple[ConfidenceFactor, ...]
    explanation: tuple[str, ...]
    note: str = "ORDINAL_EVIDENCE_QUALITY_LABELS_NOT_PROBABILITIES"


@dataclass(frozen=True)
class EvidenceQualityReport:
    genuine_observations: int
    derived_measurements: int
    interpretations: int
    hypotheses: int
    synthetic_items_used: int
    synthetic_items_excluded: int
    genuine_items_excluded: int
    available_departments: tuple[str, ...]
    stale_departments: tuple[str, ...]
    missing_departments: tuple[str, ...]
    permission_blocked_departments: tuple[str, ...]
    synthetic_excluded_departments: tuple[str, ...]
    completeness: str
    completeness_ratio: str


@dataclass(frozen=True)
class UnifiedAssessment:
    as_of: str
    mode: str
    generated_at: str
    engine_version: str
    overall_stance: str
    market_condition: Mapping[str, Any]
    departments: Mapping[str, DepartmentAssessment]
    evidence: tuple[EvidenceItem, ...]
    agreement: tuple[AgreementPair, ...]
    conflicts: tuple[Conflict, ...]
    scenarios: tuple[Scenario, ...]
    quality: EvidenceQualityReport
    confidence: ConfidenceReport
    disclaimers: tuple[str, ...] = field(default_factory=lambda: (RESEARCH_DISCLAIMER,))

    def evidence_by_id(self) -> dict[str, EvidenceItem]:
        return {e.evidence_id: e for e in self.evidence}
