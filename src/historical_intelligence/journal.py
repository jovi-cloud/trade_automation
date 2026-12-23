"""Append-only research journal. Edits create a new revision; nothing is overwritten.

A revision must name the revision it was based on; a stale edit raises
JournalConflictError instead of silently replacing a newer revision.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from typing import Any

from .models import HistoricalLabError
from .store import HistoricalLabStore

JOURNAL_FIELDS = ("title", "hypothesis", "research_question", "dataset_id", "dataset_version", "parameters",
                  "results", "interpretation", "limitations", "next_step", "experiment_id", "evidence_class")


class JournalConflictError(HistoricalLabError):
    pass


@dataclass(frozen=True)
class JournalEntry:
    entry_id: str
    revision: int
    title: str
    hypothesis: str
    research_question: str
    dataset_id: str
    dataset_version: int | None
    parameters: dict[str, Any]
    results: str
    interpretation: str
    limitations: str
    next_step: str
    experiment_id: str | None
    evidence_class: str
    created_at: str
    updated_at: str


class ResearchJournal:
    def __init__(self, store: HistoricalLabStore) -> None:
        self.store = store

    @staticmethod
    def _clean(fields: dict[str, Any]) -> dict[str, Any]:
        unknown = set(fields) - set(JOURNAL_FIELDS)
        if unknown:
            raise HistoricalLabError(f"unknown journal fields: {sorted(unknown)}")
        payload = {k: fields.get(k) for k in JOURNAL_FIELDS}
        if not str(payload.get("title") or "").strip():
            raise HistoricalLabError("journal title is required")
        payload["parameters"] = dict(payload.get("parameters") or {})
        for k in ("hypothesis", "research_question", "dataset_id", "results", "interpretation", "limitations",
                  "next_step"):
            payload[k] = str(payload.get(k) or "")
        payload["evidence_class"] = str(payload.get("evidence_class") or "INTERPRETATION")
        return payload

    def create(self, **fields: Any) -> JournalEntry:
        entry_id = f"J-{uuid.uuid4().hex[:12]}"
        self.store.append_journal_revision(entry_id, self._clean(fields))
        return self.get(entry_id)

    def revise(self, entry_id: str, *, based_on_revision: int, **fields: Any) -> JournalEntry:
        current = self.get(entry_id)
        if current.revision != based_on_revision:
            raise JournalConflictError(
                f"{entry_id} is at revision {current.revision}; edit was based on {based_on_revision}")
        merged = {k: v for k, v in asdict(current).items() if k in JOURNAL_FIELDS}
        merged.update(fields)
        revision = self.store.append_journal_revision(entry_id, self._clean(merged))
        if revision != based_on_revision + 1:
            raise JournalConflictError(f"{entry_id}: concurrent revision detected ({revision})")
        return self.get(entry_id)

    def history(self, entry_id: str) -> list[JournalEntry]:
        revs = self.store.journal_revisions(entry_id)
        if not revs:
            raise HistoricalLabError(f"journal entry {entry_id} not found")
        created = revs[0][2]
        return [JournalEntry(entry_id=entry_id, revision=r, created_at=created, updated_at=ts, **payload)
                for r, payload, ts in revs]

    def get(self, entry_id: str) -> JournalEntry:
        return self.history(entry_id)[-1]

    def entries(self) -> list[JournalEntry]:
        return [self.get(e) for e in self.store.journal_entry_ids()]
