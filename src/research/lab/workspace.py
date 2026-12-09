"""High-level L7.1 Research Question Workspace service."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime
from typing import Callable, Iterable
import uuid

from src.market_data.session import IST, require_aware
from src.research.lab.exceptions import (
    DuplicateQuestionError,
    QuestionNotFoundError,
    ResearchLabError,
)
from src.research.lab.models import (
    PRIORITY_MEDIUM,
    QuestionHistoryEvent,
    ResearchQuestion,
    ResearchWorkspaceRepository,
    STATUS_ARCHIVED,
    STATUS_IDEA,
)


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


class ResearchQuestionWorkspace:
    """Manages rough research ideas, structured questions, relationships, and history."""

    def __init__(
        self,
        repository: ResearchWorkspaceRepository,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._repo = repository
        self._clock = clock if clock is not None else (lambda: datetime.now(IST))

    def _transaction(self):
        tx = getattr(self._repo, "transaction", None)
        return tx() if callable(tx) else nullcontext()

    def _now(self) -> datetime:
        return require_aware(self._clock(), "now").astimezone(IST)

    def _load_map(self) -> dict[str, ResearchQuestion]:
        return {q.question_id: q for q in self._repo.load_all()}

    def _require(self, by_id: dict[str, ResearchQuestion], question_id: str) -> ResearchQuestion:
        q = by_id.get(question_id)
        if q is None:
            raise QuestionNotFoundError(f"Unknown research question: {question_id!r}")
        return q

    def create_question(
        self,
        title: str,
        *,
        question_id: str | None = None,
        description: str = "",
        observations: Iterable[str] = (),
        notes: Iterable[str] = (),
        rationale: str = "",
        category: str = "",
        tags: Iterable[str] = (),
        priority: str = PRIORITY_MEDIUM,
        status: str = STATUS_IDEA,
        parent_question_id: str | None = None,
    ) -> ResearchQuestion:
        """Create and persist a rough idea or structured question immediately."""
        now = self._now()
        qid = question_id.strip() if question_id else _new_id("rq")
        with self._transaction():
            by_id = self._load_map()
            if qid in by_id:
                raise DuplicateQuestionError(f"Question ID already exists: {qid!r}")
            if parent_question_id is not None:
                self._require(by_id, parent_question_id)

            question = ResearchQuestion(
                question_id=qid,
                title=title,
                description=description,
                observations=tuple(observations),
                notes=tuple(notes),
                rationale=rationale,
                category=category,
                tags=tuple(tags),
                priority=priority,
                status=status,
                parent_question_id=parent_question_id,
                created_at=now,
                updated_at=now,
            )
            by_id[qid] = question

            events = [
                QuestionHistoryEvent(
                    event_id=_new_id("ev"),
                    question_id=qid,
                    event_type="CREATED",
                    timestamp=now,
                    summary=f"Created question: {question.title}",
                    changed_fields=("title", "status"),
                )
            ]

            if parent_question_id is not None:
                parent = by_id[parent_question_id]
                by_id[parent_question_id] = parent.with_updates(
                    follow_up_question_ids=parent.follow_up_question_ids + (qid,),
                    updated_at=now,
                )
                events.append(
                    QuestionHistoryEvent(
                        event_id=_new_id("ev"),
                        question_id=parent_question_id,
                        event_type="LINKED",
                        timestamp=now,
                        summary=f"Added follow-up question {qid}",
                        changed_fields=("follow_up_question_ids",),
                    )
                )

            self._repo.save_all(tuple(by_id.values()), events=tuple(events))
        return question

    def get_question(self, question_id: str) -> ResearchQuestion:
        return self._require(self._load_map(), question_id)

    def update_question(self, question_id: str, **updates) -> ResearchQuestion:
        """Update editable fields of a research question and record history."""
        forbidden = {"question_id", "created_at"}
        bad = forbidden & set(updates.keys())
        if bad:
            raise ResearchLabError(f"Cannot modify immutable fields: {sorted(bad)}")

        by_id = self._load_map()
        existing = self._require(by_id, question_id)
        now = self._now()
        updated = existing.with_updates(updated_at=now, **updates)
        by_id[question_id] = updated

        event = QuestionHistoryEvent(
            event_id=_new_id("ev"),
            question_id=question_id,
            event_type="UPDATED",
            timestamp=now,
            summary=f"Updated fields: {', '.join(sorted(updates.keys()))}",
            changed_fields=tuple(sorted(updates.keys())),
        )
        self._repo.save_all(tuple(by_id.values()), events=(event,))
        return updated

    def archive_question(self, question_id: str, *, reason: str = "") -> ResearchQuestion:
        """Archive a question without deleting its history."""
        by_id = self._load_map()
        existing = self._require(by_id, question_id)
        now = self._now()
        notes = existing.notes + ((f"Archived: {reason.strip()}",) if reason.strip() else ())
        archived = existing.with_updates(
            status=STATUS_ARCHIVED,
            archived_at=now,
            updated_at=now,
            notes=notes,
        )
        by_id[question_id] = archived
        event = QuestionHistoryEvent(
            event_id=_new_id("ev"),
            question_id=question_id,
            event_type="ARCHIVED",
            timestamp=now,
            summary=reason.strip() or "Question archived",
            changed_fields=("status", "archived_at"),
        )
        self._repo.save_all(tuple(by_id.values()), events=(event,))
        return archived

    def link_related(self, question_id_a: str, question_id_b: str) -> None:
        """Create a symmetric related-question link."""
        if question_id_a == question_id_b:
            raise ResearchLabError("Cannot link a question to itself")
        by_id = self._load_map()
        qa = self._require(by_id, question_id_a)
        qb = self._require(by_id, question_id_b)
        now = self._now()
        by_id[question_id_a] = qa.with_updates(
            related_question_ids=qa.related_question_ids + (question_id_b,),
            updated_at=now,
        )
        by_id[question_id_b] = qb.with_updates(
            related_question_ids=qb.related_question_ids + (question_id_a,),
            updated_at=now,
        )
        events = (
            QuestionHistoryEvent(
                event_id=_new_id("ev"),
                question_id=question_id_a,
                event_type="LINKED",
                timestamp=now,
                summary=f"Linked related question {question_id_b}",
                changed_fields=("related_question_ids",),
            ),
            QuestionHistoryEvent(
                event_id=_new_id("ev"),
                question_id=question_id_b,
                event_type="LINKED",
                timestamp=now,
                summary=f"Linked related question {question_id_a}",
                changed_fields=("related_question_ids",),
            ),
        )
        self._repo.save_all(tuple(by_id.values()), events=events)

    def mark_duplicate(
        self,
        question_id: str,
        duplicate_of_id: str,
        *,
        also_mark_similar: bool = True,
    ) -> ResearchQuestion:
        """Mark question_id as a duplicate of duplicate_of_id."""
        if question_id == duplicate_of_id:
            raise ResearchLabError("Question cannot be marked duplicate of itself")
        by_id = self._load_map()
        q = self._require(by_id, question_id)
        target = self._require(by_id, duplicate_of_id)
        now = self._now()

        similar_q = q.similar_question_ids + ((duplicate_of_id,) if also_mark_similar else ())
        updated = q.with_updates(
            duplicate_of_id=duplicate_of_id,
            similar_question_ids=similar_q,
            updated_at=now,
        )
        by_id[question_id] = updated
        if also_mark_similar:
            by_id[duplicate_of_id] = target.with_updates(
                similar_question_ids=target.similar_question_ids + (question_id,),
                updated_at=now,
            )
        event = QuestionHistoryEvent(
            event_id=_new_id("ev"),
            question_id=question_id,
            event_type="LINKED",
            timestamp=now,
            summary=f"Marked duplicate of {duplicate_of_id}",
            changed_fields=("duplicate_of_id", "similar_question_ids"),
        )
        self._repo.save_all(tuple(by_id.values()), events=(event,))
        return updated

    def add_follow_up(
        self,
        parent_question_id: str,
        title: str,
        **kwargs,
    ) -> ResearchQuestion:
        """Create a follow-up question linked to parent_question_id."""
        return self.create_question(
            title,
            parent_question_id=parent_question_id,
            **kwargs,
        )

    def list_questions(self, *, include_archived: bool = False) -> tuple[ResearchQuestion, ...]:
        questions = self._repo.load_all()
        if include_archived:
            return questions
        return tuple(q for q in questions if q.status != STATUS_ARCHIVED)

    def search(
        self,
        query: str = "",
        *,
        category: str | None = None,
        tags: Iterable[str] = (),
        priority: str | None = None,
        status: str | None = None,
        include_archived: bool = False,
    ) -> tuple[ResearchQuestion, ...]:
        """Filter and search questions across text, category, tags, priority, and status."""
        needle = query.strip().lower()
        req_tags = {t.strip().lower() for t in tags if str(t).strip()}
        req_cat = category.strip().lower() if category is not None else None
        req_prio = priority.strip().upper() if priority is not None else None
        req_stat = status.strip().upper() if status is not None else None

        results = []
        for q in self.list_questions(include_archived=include_archived):
            if req_cat is not None and q.category.lower() != req_cat:
                continue
            if req_prio is not None and q.priority != req_prio:
                continue
            if req_stat is not None and q.status != req_stat:
                continue
            if req_tags and not req_tags.issubset(set(q.tags)):
                continue
            if needle:
                haystack = "\n".join(
                    [q.title, q.description, q.rationale, q.category]
                    + list(q.observations)
                    + list(q.notes)
                    + list(q.tags)
                ).lower()
                if needle not in haystack:
                    continue
            results.append(q)
        return tuple(results)

    def get_history(self, question_id: str | None = None) -> tuple[QuestionHistoryEvent, ...]:
        return self._repo.load_history(question_id=question_id)

    def get_refinements(self, question_id: str | None = None):
        loader = getattr(self._repo, "load_refinements", None)
        if not callable(loader):
            return ()
        return loader(question_id=question_id)
