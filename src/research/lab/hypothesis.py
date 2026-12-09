"""Optional, versioned Hypothesis management for L7.3."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Mapping
from uuid import uuid4
from zoneinfo import ZoneInfo

from src.research.lab.exceptions import (
    HypothesisNotFoundError,
    ProtocolValidationError,
    QuestionNotFoundError,
)
from src.research.lab.models import QuestionHistoryEvent

IST = ZoneInfo("Asia/Kolkata")

HYPOTHESIS_DIRECTION_DIRECTIONAL = "directional"
HYPOTHESIS_DIRECTION_NON_DIRECTIONAL = "non_directional"
VALID_HYPOTHESIS_DIRECTIONS = frozenset({
    HYPOTHESIS_DIRECTION_DIRECTIONAL,
    HYPOTHESIS_DIRECTION_NON_DIRECTIONAL,
})

HYPOTHESIS_STATUS_DRAFT = "draft"
HYPOTHESIS_STATUS_ACTIVE = "active"
HYPOTHESIS_STATUS_TESTED = "tested"
HYPOTHESIS_STATUS_ARCHIVED = "archived"
VALID_HYPOTHESIS_STATUSES = frozenset({
    HYPOTHESIS_STATUS_DRAFT,
    HYPOTHESIS_STATUS_ACTIVE,
    HYPOTHESIS_STATUS_TESTED,
    HYPOTHESIS_STATUS_ARCHIVED,
})


def _now_ist() -> datetime:
    return datetime.now(IST)


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(IST) if value.tzinfo else value.replace(tzinfo=IST)
    parsed = datetime.fromisoformat(str(value))
    return parsed.astimezone(IST) if parsed.tzinfo else parsed.replace(tzinfo=IST)


@dataclass(frozen=True)
class HypothesisRevision:
    """Single revision record in a hypothesis's history."""

    version: int
    updated_at: datetime
    changed_fields: tuple[str, ...]
    summary: str
    status: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "updated_at": self.updated_at.isoformat(),
            "changed_fields": list(self.changed_fields),
            "summary": self.summary,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "HypothesisRevision":
        return cls(
            version=int(data["version"]),
            updated_at=_parse_dt(data["updated_at"]),
            changed_fields=tuple(str(item) for item in data.get("changed_fields", ())),
            summary=str(data.get("summary", "")),
            status=str(data.get("status", HYPOTHESIS_STATUS_DRAFT)),
        )


@dataclass(frozen=True)
class Hypothesis:
    """Optional, versioned research hypothesis linked to a ResearchQuestion."""

    hypothesis_id: str
    question_id: str
    null_hypothesis: str
    alternative_hypothesis: str
    direction: str = HYPOTHESIS_DIRECTION_NON_DIRECTIONAL
    rationale: str = ""
    expected_relationship: str = ""
    status: str = HYPOTHESIS_STATUS_DRAFT
    version: int = 1
    created_at: datetime = field(default_factory=_now_ist)
    updated_at: datetime = field(default_factory=_now_ist)
    user_approved: bool = True
    revision_history: tuple[HypothesisRevision, ...] = ()

    def __post_init__(self) -> None:
        if not self.hypothesis_id.strip():
            raise ProtocolValidationError("hypothesis_id must not be empty.")
        if not self.question_id.strip():
            raise ProtocolValidationError("question_id must not be empty.")
        if not self.null_hypothesis.strip():
            raise ProtocolValidationError("null_hypothesis must not be empty.")
        if not self.alternative_hypothesis.strip():
            raise ProtocolValidationError("alternative_hypothesis must not be empty.")
        if self.direction not in VALID_HYPOTHESIS_DIRECTIONS:
            raise ProtocolValidationError(f"Unsupported hypothesis direction: {self.direction!r}")
        if self.status not in VALID_HYPOTHESIS_STATUSES:
            raise ProtocolValidationError(f"Unsupported hypothesis status: {self.status!r}")
        if not self.user_approved:
            raise ProtocolValidationError(
                "Formal hypotheses require explicit user_approved=True; suggested hypotheses cannot be auto-saved."
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "question_id": self.question_id,
            "null_hypothesis": self.null_hypothesis,
            "alternative_hypothesis": self.alternative_hypothesis,
            "direction": self.direction,
            "rationale": self.rationale,
            "expected_relationship": self.expected_relationship,
            "status": self.status,
            "version": self.version,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "user_approved": self.user_approved,
            "revision_history": [item.to_dict() for item in self.revision_history],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Hypothesis":
        return cls(
            hypothesis_id=str(data["hypothesis_id"]),
            question_id=str(data["question_id"]),
            null_hypothesis=str(data["null_hypothesis"]),
            alternative_hypothesis=str(data["alternative_hypothesis"]),
            direction=str(data.get("direction", HYPOTHESIS_DIRECTION_NON_DIRECTIONAL)),
            rationale=str(data.get("rationale", "")),
            expected_relationship=str(data.get("expected_relationship", "")),
            status=str(data.get("status", HYPOTHESIS_STATUS_DRAFT)),
            version=int(data.get("version", 1)),
            created_at=_parse_dt(data["created_at"]),
            updated_at=_parse_dt(data["updated_at"]),
            user_approved=bool(data.get("user_approved", True)),
            revision_history=tuple(
                HypothesisRevision.from_dict(item)
                for item in data.get("revision_history", ())
            ),
        )


class HypothesisManager:
    """Service for managing optional, user-approved hypotheses in a workspace store."""

    def __init__(self, store: Any, *, clock: Any = _now_ist) -> None:
        self._store = store
        self._clock = clock

    def create_hypothesis(
        self,
        *,
        question_id: str,
        null_hypothesis: str,
        alternative_hypothesis: str,
        direction: str = HYPOTHESIS_DIRECTION_NON_DIRECTIONAL,
        rationale: str = "",
        expected_relationship: str = "",
        status: str = HYPOTHESIS_STATUS_DRAFT,
        user_approved: bool = True,
        hypothesis_id: str | None = None,
    ) -> Hypothesis:
        if not user_approved:
            raise ProtocolValidationError(
                "Explicit user approval is required before saving a formal hypothesis."
            )
        now = _parse_dt(self._clock())
        hid = hypothesis_id or f"hyp_{uuid4().hex[:12]}"
        with self._store.transaction():
            questions = {q.question_id: q for q in self._store.load_all()}
            if question_id not in questions:
                raise QuestionNotFoundError(f"Unknown question_id: {question_id!r}")
            existing = {h.hypothesis_id: h for h in self._store.load_hypotheses()}
            if hid in existing:
                raise ProtocolValidationError(f"Duplicate hypothesis_id: {hid!r}")
            initial_rev = HypothesisRevision(
                version=1,
                updated_at=now,
                changed_fields=("created",),
                summary="Initial hypothesis created",
                status=status,
            )
            hypothesis = Hypothesis(
                hypothesis_id=hid,
                question_id=question_id,
                null_hypothesis=null_hypothesis,
                alternative_hypothesis=alternative_hypothesis,
                direction=direction,
                rationale=rationale,
                expected_relationship=expected_relationship,
                status=status,
                version=1,
                created_at=now,
                updated_at=now,
                user_approved=True,
                revision_history=(initial_rev,),
            )
            existing[hid] = hypothesis
            self._store.save_hypotheses(list(existing.values()))
            self._store.append_history(
                QuestionHistoryEvent(
                    event_id=f"evt_{uuid4().hex[:12]}",
                    question_id=question_id,
                    event_type="hypothesis_created",
                    timestamp=now,
                    summary=f"Created {direction} hypothesis {hid} v1",
                    changed_fields=("hypothesis_id",),
                )
            )
            return hypothesis

    def update_hypothesis(
        self,
        hypothesis_id: str,
        *,
        null_hypothesis: str | None = None,
        alternative_hypothesis: str | None = None,
        direction: str | None = None,
        rationale: str | None = None,
        expected_relationship: str | None = None,
        status: str | None = None,
        change_summary: str = "Updated hypothesis",
    ) -> Hypothesis:
        now = _parse_dt(self._clock())
        with self._store.transaction():
            existing = {h.hypothesis_id: h for h in self._store.load_hypotheses()}
            current = existing.get(hypothesis_id)
            if current is None:
                raise HypothesisNotFoundError(f"Unknown hypothesis_id: {hypothesis_id!r}")
            changed: list[str] = []
            updates: dict[str, Any] = {}
            for field_name, candidate in (
                ("null_hypothesis", null_hypothesis),
                ("alternative_hypothesis", alternative_hypothesis),
                ("direction", direction),
                ("rationale", rationale),
                ("expected_relationship", expected_relationship),
                ("status", status),
            ):
                if candidate is not None and candidate != getattr(current, field_name):
                    updates[field_name] = candidate
                    changed.append(field_name)

            new_version = current.version + 1
            revision = HypothesisRevision(
                version=new_version,
                updated_at=now,
                changed_fields=tuple(changed) if changed else ("no_op",),
                summary=change_summary,
                status=updates.get("status", current.status),
            )
            updated = replace(
                current,
                **updates,
                version=new_version,
                updated_at=now,
                revision_history=current.revision_history + (revision,),
            )
            existing[hypothesis_id] = updated
            self._store.save_hypotheses(list(existing.values()))
            self._store.append_history(
                QuestionHistoryEvent(
                    event_id=f"evt_{uuid4().hex[:12]}",
                    question_id=updated.question_id,
                    event_type="hypothesis_updated",
                    timestamp=now,
                    summary=f"Updated hypothesis {hypothesis_id} to v{new_version}: {change_summary}",
                    changed_fields=tuple(changed),
                )
            )
            return updated

    def get_hypothesis(self, hypothesis_id: str) -> Hypothesis:
        for item in self._store.load_hypotheses():
            if item.hypothesis_id == hypothesis_id:
                return item
        raise HypothesisNotFoundError(f"Unknown hypothesis_id: {hypothesis_id!r}")

    def list_hypotheses(
        self,
        *,
        question_id: str | None = None,
        status: str | None = None,
    ) -> list[Hypothesis]:
        items = self._store.load_hypotheses()
        if question_id is not None:
            items = [h for h in items if h.question_id == question_id]
        if status is not None:
            items = [h for h in items if h.status == status]
        return sorted(items, key=lambda h: (h.created_at, h.hypothesis_id))


__all__ = [
    "HYPOTHESIS_DIRECTION_DIRECTIONAL",
    "HYPOTHESIS_DIRECTION_NON_DIRECTIONAL",
    "HYPOTHESIS_STATUS_ACTIVE",
    "HYPOTHESIS_STATUS_ARCHIVED",
    "HYPOTHESIS_STATUS_DRAFT",
    "HYPOTHESIS_STATUS_TESTED",
    "Hypothesis",
    "HypothesisManager",
    "HypothesisRevision",
    "VALID_HYPOTHESIS_DIRECTIONS",
    "VALID_HYPOTHESIS_STATUSES",
]
