"""Models for L7.2 Research Question Refinement & Feasibility Assessment."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from src.market_data.session import IST, require_aware
from src.research.lab.exceptions import ResearchLabError
from src.research.lab.models import WORKSPACE_SCHEMA_VERSION


FEASIBILITY_FEASIBLE = "FEASIBLE"
FEASIBILITY_FEASIBLE_WITH_LIMITATIONS = "FEASIBLE_WITH_LIMITATIONS"
FEASIBILITY_NEEDS_REFINEMENT = "NEEDS_REFINEMENT"
FEASIBILITY_DATA_UNAVAILABLE = "DATA_UNAVAILABLE"
FEASIBILITY_INSUFFICIENT_SAMPLE = "INSUFFICIENT_SAMPLE"
FEASIBILITY_NOT_ASSESSABLE = "NOT_ASSESSABLE"

VALID_FEASIBILITY_STATUSES = frozenset(
    {
        FEASIBILITY_FEASIBLE,
        FEASIBILITY_FEASIBLE_WITH_LIMITATIONS,
        FEASIBILITY_NEEDS_REFINEMENT,
        FEASIBILITY_DATA_UNAVAILABLE,
        FEASIBILITY_INSUFFICIENT_SAMPLE,
        FEASIBILITY_NOT_ASSESSABLE,
    }
)

DATA_STATUS_AVAILABLE = "AVAILABLE"
DATA_STATUS_PARTIALLY_AVAILABLE = "PARTIALLY_AVAILABLE"
DATA_STATUS_UNAVAILABLE = "UNAVAILABLE"
DATA_STATUS_NOT_ESTABLISHED = "NOT_ESTABLISHED"

VALID_DATA_AVAILABILITY_STATUSES = frozenset(
    {
        DATA_STATUS_AVAILABLE,
        DATA_STATUS_PARTIALLY_AVAILABLE,
        DATA_STATUS_UNAVAILABLE,
        DATA_STATUS_NOT_ESTABLISHED,
    }
)


@dataclass(frozen=True)
class QuestionClarificationSpec:
    """Optional operational clarifications supplied by the user during refinement."""

    metric_definition: str | None = None
    timeframe: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    population_definition: str | None = None
    comparison_groups: tuple[str, ...] = ()
    incomplete_session_policy: str | None = None
    required_fields: tuple[str, ...] = ("ohlc",)
    min_sample_sessions: int = 2

    def __post_init__(self) -> None:
        if self.min_sample_sessions < 1:
            raise ResearchLabError("min_sample_sessions must be >= 1")
        object.__setattr__(
            self,
            "required_fields",
            tuple(str(f).strip().lower() for f in self.required_fields if str(f).strip()),
        )
        object.__setattr__(
            self,
            "comparison_groups",
            tuple(str(g).strip() for g in self.comparison_groups if str(g).strip()),
        )


@dataclass(frozen=True)
class RefinementAssessment:
    """Immutable refinement & feasibility assessment linked to a ResearchQuestion."""

    assessment_id: str
    question_id: str
    original_title: str
    ambiguities: tuple[str, ...]
    missing_definitions: tuple[str, ...]
    suggested_formulations: tuple[str, ...]
    clarification_prompts: tuple[str, ...]
    overlapping_question_ids: tuple[str, ...]
    feasibility_status: str
    data_availability_status: str
    data_limitations: tuple[str, ...]
    readiness_status: str | None
    dataset_id: str | None
    dataset_fingerprint: str | None
    verified_session_count: int | None
    assessed_at: datetime

    def __post_init__(self) -> None:
        if not self.assessment_id or not self.question_id:
            raise ResearchLabError("assessment_id and question_id are required")
        if self.feasibility_status not in VALID_FEASIBILITY_STATUSES:
            raise ResearchLabError(f"Invalid feasibility_status: {self.feasibility_status!r}")
        if self.data_availability_status not in VALID_DATA_AVAILABILITY_STATUSES:
            raise ResearchLabError(
                f"Invalid data_availability_status: {self.data_availability_status!r}"
            )
        ts = require_aware(self.assessed_at, "assessed_at").astimezone(IST)
        object.__setattr__(self, "assessed_at", ts)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": WORKSPACE_SCHEMA_VERSION,
            "assessment_id": self.assessment_id,
            "question_id": self.question_id,
            "original_title": self.original_title,
            "ambiguities": list(self.ambiguities),
            "missing_definitions": list(self.missing_definitions),
            "suggested_formulations": list(self.suggested_formulations),
            "clarification_prompts": list(self.clarification_prompts),
            "overlapping_question_ids": list(self.overlapping_question_ids),
            "feasibility_status": self.feasibility_status,
            "data_availability_status": self.data_availability_status,
            "data_limitations": list(self.data_limitations),
            "readiness_status": self.readiness_status,
            "dataset_id": self.dataset_id,
            "dataset_fingerprint": self.dataset_fingerprint,
            "verified_session_count": self.verified_session_count,
            "assessed_at": self.assessed_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> RefinementAssessment:
        if not isinstance(payload, dict):
            raise ResearchLabError("RefinementAssessment must be a JSON object")
        try:
            return cls(
                assessment_id=str(payload["assessment_id"]),
                question_id=str(payload["question_id"]),
                original_title=str(payload["original_title"]),
                ambiguities=tuple(payload.get("ambiguities") or ()),
                missing_definitions=tuple(payload.get("missing_definitions") or ()),
                suggested_formulations=tuple(payload.get("suggested_formulations") or ()),
                clarification_prompts=tuple(payload.get("clarification_prompts") or ()),
                overlapping_question_ids=tuple(payload.get("overlapping_question_ids") or ()),
                feasibility_status=str(payload["feasibility_status"]),
                data_availability_status=str(payload["data_availability_status"]),
                data_limitations=tuple(payload.get("data_limitations") or ()),
                readiness_status=payload.get("readiness_status"),
                dataset_id=payload.get("dataset_id"),
                dataset_fingerprint=payload.get("dataset_fingerprint"),
                verified_session_count=payload.get("verified_session_count"),
                assessed_at=datetime.fromisoformat(str(payload["assessed_at"])),
            )
        except (KeyError, ValueError, TypeError) as error:
            raise ResearchLabError(f"Invalid RefinementAssessment record: {error}") from error
