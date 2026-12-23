"""Epistemic claim extraction, citations, and contradiction tracking."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
from typing import Sequence
import uuid

from src.knowledge_library.models import (
    ALL_EPISTEMIC_CATEGORIES,
    EPISTEMIC_VALIDATED_KNOWLEDGE,
    STATE_EXTRACTED,
    KnowledgeClaim,
    KnowledgeContradiction,
    KnowledgeGovernanceError,
    KnowledgeLibraryError,
)
from src.knowledge_library.store import KnowledgeLibraryStore


class ClaimExtractionService:
    """Creates traceable KnowledgeClaim records with strict epistemic separation."""

    def __init__(self, store: KnowledgeLibraryStore) -> None:
        self._store = store

    def extract_claim(
        self,
        *,
        concept: str,
        explanation: str,
        epistemic_category: str,
        source_ids: Sequence[str],
        page_ref: str | None = None,
        section_ref: str | None = None,
        document_id: str | None = None,
        extraction_method: str = "manual_or_rule_extraction",
        limitations: str | None = None,
        submitted_by: str | None = None,
        is_ai_generated: bool = False,
    ) -> KnowledgeClaim:
        if not concept.strip() or not explanation.strip():
            raise KnowledgeLibraryError("concept and explanation are required")
        if epistemic_category not in ALL_EPISTEMIC_CATEGORIES:
            raise KnowledgeLibraryError(f"unsupported_epistemic_category:{epistemic_category}")
        if epistemic_category == EPISTEMIC_VALIDATED_KNOWLEDGE:
            raise KnowledgeGovernanceError(
                "cannot_auto_promote_to_VALIDATED_KNOWLEDGE:requires_human_review_and_approval"
            )
        if not source_ids:
            raise KnowledgeLibraryError("at least one supporting source_id is required")
        for sid in source_ids:
            if self._store.get_source(sid) is None:
                raise KnowledgeLibraryError(f"unknown_supporting_source_id:{sid}")

        if not submitted_by or not str(submitted_by).strip():
            raise KnowledgeGovernanceError("submitted_by_required")
        claim_id = f"clm-{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        src_tuple = tuple(dict.fromkeys(s.strip() for s in source_ids))

        with closing(self._store.connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO knowledge_claims (
                    claim_id, concept, explanation, epistemic_category, source_ids_json,
                    page_ref, section_ref, extraction_method, created_at, review_status,
                    version, limitations, submitted_by, is_ai_generated
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim_id,
                    concept.strip(),
                    explanation.strip(),
                    epistemic_category,
                    json.dumps(list(src_tuple)),
                    page_ref,
                    section_ref,
                    extraction_method.strip(),
                    now_iso,
                    STATE_EXTRACTED,
                    1,
                    limitations,
                    submitted_by.strip(),
                    1 if is_ai_generated else 0,
                ),
            )
            for sid in src_tuple:
                conn.execute(
                    """
                    INSERT INTO knowledge_citations (
                        citation_id, claim_id, source_id, document_id, page_ref, section_ref, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"cit-{uuid.uuid4().hex[:12]}",
                        claim_id,
                        sid,
                        document_id,
                        page_ref,
                        section_ref,
                        now_iso,
                    ),
                )

        return self.get_claim(claim_id)  # type: ignore[return-value]

    def get_claim(self, claim_id: str) -> KnowledgeClaim | None:
        with closing(self._store.connect()) as conn:
            r = conn.execute(
                "SELECT * FROM knowledge_claims WHERE claim_id = ?",
                (claim_id,),
            ).fetchone()
        if r is None:
            return None
        return KnowledgeClaim(
            claim_id=str(r["claim_id"]),
            concept=str(r["concept"]),
            explanation=str(r["explanation"]),
            epistemic_category=str(r["epistemic_category"]),
            source_ids=tuple(json.loads(r["source_ids_json"])),
            page_ref=r["page_ref"],
            section_ref=r["section_ref"],
            extraction_method=str(r["extraction_method"]),
            created_at=str(r["created_at"]),
            review_status=str(r["review_status"]),
            version=int(r["version"]),
            limitations=r["limitations"],
            submitted_by=r["submitted_by"],
            is_ai_generated=bool(int(r["is_ai_generated"])),
        )

    def record_contradiction(
        self, *, claim_a_id: str, claim_b_id: str, description: str
    ) -> KnowledgeContradiction:
        if claim_a_id == claim_b_id:
            raise KnowledgeLibraryError("cannot_record_self_contradiction")
        if self.get_claim(claim_a_id) is None or self.get_claim(claim_b_id) is None:
            raise KnowledgeLibraryError("contradiction_claim_not_found")
        cid = f"con-{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._store.connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO knowledge_contradictions (
                    contradiction_id, claim_a_id, claim_b_id, description, recorded_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (cid, claim_a_id, claim_b_id, description.strip(), now_iso),
            )
        return KnowledgeContradiction(
            contradiction_id=cid,
            claim_a_id=claim_a_id,
            claim_b_id=claim_b_id,
            description=description.strip(),
            recorded_at=now_iso,
        )
