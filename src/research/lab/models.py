"""Domain models for L7.1 Research Question Workspace & History Store."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol, runtime_checkable

from src.market_data.session import IST, require_aware
from src.research.lab.exceptions import ResearchLabError


WORKSPACE_SCHEMA_VERSION = 1

STATUS_IDEA = "IDEA"
STATUS_REFINING = "REFINING"
STATUS_READY = "READY"
STATUS_PARKED = "PARKED"
STATUS_CONCLUDED = "CONCLUDED"
STATUS_ARCHIVED = "ARCHIVED"
VALID_QUESTION_STATUSES = frozenset(
    {
        STATUS_IDEA,
        STATUS_REFINING,
        STATUS_READY,
        STATUS_PARKED,
        STATUS_CONCLUDED,
        STATUS_ARCHIVED,
    }
)

PRIORITY_LOW = "LOW"
PRIORITY_MEDIUM = "MEDIUM"
PRIORITY_HIGH = "HIGH"
PRIORITY_CRITICAL = "CRITICAL"
VALID_PRIORITIES = frozenset(
    {
        PRIORITY_LOW,
        PRIORITY_MEDIUM,
        PRIORITY_HIGH,
        PRIORITY_CRITICAL,
    }
)


def _norm_str_tuple(values) -> tuple[str, ...]:
    if values is None:
        return ()
    cleaned = []
    seen = set()
    for item in values:
        text = str(item).strip()
        if text and text not in seen:
            cleaned.append(text)
            seen.add(text)
    return tuple(cleaned)


@dataclass(frozen=True)
class QuestionHistoryEvent:
    """Immutable audit event for a research question lifecycle action."""

    event_id: str
    question_id: str
    event_type: str
    timestamp: datetime
    summary: str
    changed_fields: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.event_id or not self.question_id or not self.event_type:
            raise ResearchLabError("event_id, question_id, and event_type are required")
        ts = require_aware(self.timestamp, "timestamp").astimezone(IST)
        object.__setattr__(self, "timestamp", ts)
        object.__setattr__(self, "changed_fields", tuple(self.changed_fields))

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": WORKSPACE_SCHEMA_VERSION,
            "event_id": self.event_id,
            "question_id": self.question_id,
            "event_type": self.event_type,
            "timestamp": self.timestamp.isoformat(),
            "summary": self.summary,
            "changed_fields": list(self.changed_fields),
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> QuestionHistoryEvent:
        if not isinstance(payload, dict):
            raise ResearchLabError("History event must be a JSON object")
        try:
            ts = datetime.fromisoformat(str(payload["timestamp"]))
            return cls(
                event_id=str(payload["event_id"]),
                question_id=str(payload["question_id"]),
                event_type=str(payload["event_type"]),
                timestamp=ts,
                summary=str(payload.get("summary", "")),
                changed_fields=tuple(payload.get("changed_fields") or ()),
            )
        except (KeyError, ValueError, TypeError) as error:
            raise ResearchLabError(f"Invalid history event record: {error}") from error


@dataclass(frozen=True)
class ResearchQuestion:
    """An evolving research idea or structured research question."""

    question_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    description: str = ""
    observations: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    rationale: str = ""
    category: str = ""
    tags: tuple[str, ...] = ()
    priority: str = PRIORITY_MEDIUM
    status: str = STATUS_IDEA
    related_question_ids: tuple[str, ...] = ()
    duplicate_of_id: str | None = None
    similar_question_ids: tuple[str, ...] = ()
    parent_question_id: str | None = None
    follow_up_question_ids: tuple[str, ...] = ()
    archived_at: datetime | None = None

    def __post_init__(self) -> None:
        qid = str(self.question_id or "").strip()
        title = str(self.title or "").strip()
        if not qid:
            raise ResearchLabError("question_id is required")
        if not title:
            raise ResearchLabError("title is required")
        priority = str(self.priority or "").strip().upper()
        if priority not in VALID_PRIORITIES:
            raise ResearchLabError(f"Invalid priority: {self.priority!r}")
        status = str(self.status or "").strip().upper()
        if status not in VALID_QUESTION_STATUSES:
            raise ResearchLabError(f"Invalid status: {self.status!r}")

        created_ist = require_aware(self.created_at, "created_at").astimezone(IST)
        updated_ist = require_aware(self.updated_at, "updated_at").astimezone(IST)
        archived_ist = (
            require_aware(self.archived_at, "archived_at").astimezone(IST)
            if self.archived_at is not None
            else None
        )

        object.__setattr__(self, "question_id", qid)
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "description", str(self.description or ""))
        object.__setattr__(self, "observations", _norm_str_tuple(self.observations))
        object.__setattr__(self, "notes", _norm_str_tuple(self.notes))
        object.__setattr__(self, "rationale", str(self.rationale or ""))
        object.__setattr__(self, "category", str(self.category or "").strip())
        object.__setattr__(
            self,
            "tags",
            tuple(dict.fromkeys(t.strip().lower() for t in (self.tags or ()) if str(t).strip())),
        )
        object.__setattr__(self, "priority", priority)
        object.__setattr__(self, "status", status)
        object.__setattr__(self, "related_question_ids", _norm_str_tuple(self.related_question_ids))
        object.__setattr__(
            self,
            "duplicate_of_id",
            str(self.duplicate_of_id).strip() if self.duplicate_of_id else None,
        )
        object.__setattr__(self, "similar_question_ids", _norm_str_tuple(self.similar_question_ids))
        object.__setattr__(
            self,
            "parent_question_id",
            str(self.parent_question_id).strip() if self.parent_question_id else None,
        )
        object.__setattr__(self, "follow_up_question_ids", _norm_str_tuple(self.follow_up_question_ids))
        object.__setattr__(self, "created_at", created_ist)
        object.__setattr__(self, "updated_at", updated_ist)
        object.__setattr__(self, "archived_at", archived_ist)

    def with_updates(self, **changes) -> ResearchQuestion:
        return replace(self, **changes)

    def to_dict(self) -> dict[str, object]:
        return {
            "question_id": self.question_id,
            "title": self.title,
            "description": self.description,
            "observations": list(self.observations),
            "notes": list(self.notes),
            "rationale": self.rationale,
            "category": self.category,
            "tags": list(self.tags),
            "priority": self.priority,
            "status": self.status,
            "related_question_ids": list(self.related_question_ids),
            "duplicate_of_id": self.duplicate_of_id,
            "similar_question_ids": list(self.similar_question_ids),
            "parent_question_id": self.parent_question_id,
            "follow_up_question_ids": list(self.follow_up_question_ids),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "archived_at": self.archived_at.isoformat() if self.archived_at else None,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> ResearchQuestion:
        if not isinstance(payload, dict):
            raise ResearchLabError("Question record must be a JSON object")
        try:
            created = datetime.fromisoformat(str(payload["created_at"]))
            updated = datetime.fromisoformat(str(payload["updated_at"]))
            archived_raw = payload.get("archived_at")
            archived = datetime.fromisoformat(str(archived_raw)) if archived_raw else None
            return cls(
                question_id=str(payload["question_id"]),
                title=str(payload["title"]),
                description=str(payload.get("description", "")),
                observations=tuple(payload.get("observations") or ()),
                notes=tuple(payload.get("notes") or ()),
                rationale=str(payload.get("rationale", "")),
                category=str(payload.get("category", "")),
                tags=tuple(payload.get("tags") or ()),
                priority=str(payload.get("priority", PRIORITY_MEDIUM)),
                status=str(payload.get("status", STATUS_IDEA)),
                related_question_ids=tuple(payload.get("related_question_ids") or ()),
                duplicate_of_id=payload.get("duplicate_of_id"),
                similar_question_ids=tuple(payload.get("similar_question_ids") or ()),
                parent_question_id=payload.get("parent_question_id"),
                follow_up_question_ids=tuple(payload.get("follow_up_question_ids") or ()),
                created_at=created,
                updated_at=updated,
                archived_at=archived,
            )
        except (KeyError, ValueError, TypeError) as error:
            raise ResearchLabError(f"Invalid question record: {error}") from error


@runtime_checkable
class ResearchWorkspaceRepository(Protocol):
    """Persistence contract for research questions and history events."""

    def load_all(self) -> tuple[ResearchQuestion, ...]:
        """Return all stored research questions."""

    def save_all(
        self,
        questions: tuple[ResearchQuestion, ...],
        *,
        events: tuple[QuestionHistoryEvent, ...] = (),
    ) -> None:
        """Atomically persist the full question collection and append history events."""

    def load_history(self, question_id: str | None = None) -> tuple[QuestionHistoryEvent, ...]:
        """Return stored history events, optionally filtered by question_id."""
