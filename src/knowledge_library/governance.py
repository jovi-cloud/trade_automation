"""Controlled knowledge governance lifecycle & promotion safeguards."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
import uuid

from src.knowledge_library.extraction import ClaimExtractionService
from src.knowledge_library.models import (
    EPISTEMIC_VALIDATED_KNOWLEDGE,
    SOURCE_WITHDRAWN,
    STATE_APPROVED,
    STATE_EXTRACTED,
    STATE_PENDING_REVIEW,
    STATE_REJECTED,
    STATE_SUPERSEDED,
    KnowledgeClaim,
    KnowledgeGovernanceError,
    KnowledgeReview,
)
from src.knowledge_library.store import KnowledgeLibraryStore

_ALLOWED_HUMAN_REVIEWERS = frozenset({"HUMAN_OWNER", "OPERATOR"})


class KnowledgeGovernanceService:
    """Enforces review, anti-self-approval, promotion, and source withdrawal rules."""

    def __init__(self, store: KnowledgeLibraryStore) -> None:
        self._store = store
        self._extractor = ClaimExtractionService(store)

    def _record_review(
        self,
        *,
        claim_id: str,
        from_state: str,
        to_state: str,
        reviewer: str,
        reviewer_type: str,
        reason: str,
    ) -> KnowledgeReview:
        rid = f"rev-{uuid.uuid4().hex[:12]}"
        now_iso = datetime.now(timezone.utc).isoformat()
        with closing(self._store.connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO knowledge_reviews (
                    review_id, claim_id, from_state, to_state, reviewer, reviewer_type, reason, reviewed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (rid, claim_id, from_state, to_state, reviewer, reviewer_type, reason, now_iso),
            )
        return KnowledgeReview(
            review_id=rid,
            claim_id=claim_id,
            from_state=from_state,
            to_state=to_state,
            reviewer=reviewer,
            reviewer_type=reviewer_type,
            reason=reason,
            reviewed_at=now_iso,
        )

    def submit_for_review(self, claim_id: str, *, actor: str) -> KnowledgeClaim:
        if not actor or not str(actor).strip():
            raise KnowledgeGovernanceError("actor_required_for_submit_for_review")
        claim = self._extractor.get_claim(claim_id)
        if claim is None:
            raise KnowledgeGovernanceError(f"claim_not_found:{claim_id}")
        if claim.review_status != STATE_EXTRACTED:
            raise KnowledgeGovernanceError(
                f"invalid_transition:{claim.review_status}->{STATE_PENDING_REVIEW}"
            )
        with closing(self._store.connect()) as conn, conn:
            conn.execute(
                "UPDATE knowledge_claims SET review_status = ?, version = version + 1 WHERE claim_id = ?",
                (STATE_PENDING_REVIEW, claim_id),
            )
        self._record_review(
            claim_id=claim_id,
            from_state=claim.review_status,
            to_state=STATE_PENDING_REVIEW,
            reviewer=actor.strip(),
            reviewer_type="SUBMITTER",
            reason="submitted_for_review",
        )
        return self._extractor.get_claim(claim_id)  # type: ignore[return-value]

    def approve_claim(
        self,
        claim_id: str,
        *,
        reviewer: str,
        reviewer_type: str,
        reason: str = "verified_and_approved",
        promote_to_validated: bool = False,
    ) -> KnowledgeClaim:
        norm_type = reviewer_type.strip().upper()
        if norm_type not in _ALLOWED_HUMAN_REVIEWERS:
            raise KnowledgeGovernanceError(f"unauthorised_reviewer_type:{reviewer_type}")
        claim = self._extractor.get_claim(claim_id)
        if claim is None:
            raise KnowledgeGovernanceError(f"claim_not_found:{claim_id}")
        if claim.review_status != STATE_PENDING_REVIEW:
            raise KnowledgeGovernanceError(
                f"invalid_transition:{claim.review_status}->{STATE_APPROVED}"
            )
        if claim.submitted_by and claim.submitted_by.strip() == reviewer.strip():
            raise KnowledgeGovernanceError("anti_self_approval_refused")

        new_ep = EPISTEMIC_VALIDATED_KNOWLEDGE if promote_to_validated else claim.epistemic_category
        with closing(self._store.connect()) as conn, conn:
            conn.execute(
                """
                UPDATE knowledge_claims
                SET review_status = ?, epistemic_category = ?, version = version + 1
                WHERE claim_id = ?
                """,
                (STATE_APPROVED, new_ep, claim_id),
            )
        self._record_review(
            claim_id=claim_id,
            from_state=claim.review_status,
            to_state=STATE_APPROVED,
            reviewer=reviewer.strip(),
            reviewer_type=norm_type,
            reason=reason.strip(),
        )
        return self._extractor.get_claim(claim_id)  # type: ignore[return-value]

    def reject_claim(
        self,
        claim_id: str,
        *,
        reviewer: str,
        reviewer_type: str,
        reason: str,
    ) -> KnowledgeClaim:
        norm_type = reviewer_type.strip().upper()
        if norm_type not in _ALLOWED_HUMAN_REVIEWERS:
            raise KnowledgeGovernanceError(f"unauthorised_reviewer_type:{reviewer_type}")
        if not reason.strip():
            raise KnowledgeGovernanceError("rejection_reason_required")
        claim = self._extractor.get_claim(claim_id)
        if claim is None:
            raise KnowledgeGovernanceError(f"claim_not_found:{claim_id}")
        if claim.review_status not in {STATE_EXTRACTED, STATE_PENDING_REVIEW}:
            raise KnowledgeGovernanceError(
                f"invalid_transition:{claim.review_status}->{STATE_REJECTED}"
            )
        with closing(self._store.connect()) as conn, conn:
            conn.execute(
                "UPDATE knowledge_claims SET review_status = ?, version = version + 1 WHERE claim_id = ?",
                (STATE_REJECTED, claim_id),
            )
        self._record_review(
            claim_id=claim_id,
            from_state=claim.review_status,
            to_state=STATE_REJECTED,
            reviewer=reviewer.strip(),
            reviewer_type=norm_type,
            reason=reason.strip(),
        )
        return self._extractor.get_claim(claim_id)  # type: ignore[return-value]

    def withdraw_source(
        self,
        source_id: str,
        *,
        reviewer: str,
        reviewer_type: str,
        reason: str,
    ) -> int:
        norm_type = reviewer_type.strip().upper()
        if norm_type not in _ALLOWED_HUMAN_REVIEWERS:
            raise KnowledgeGovernanceError(f"unauthorised_reviewer_type:{reviewer_type}")
        if not reviewer.strip() or not reason.strip():
            raise KnowledgeGovernanceError("reviewer_and_reason_required_for_withdrawal")
        now_iso = datetime.now(timezone.utc).isoformat()
        superseded_count = 0
        with closing(self._store.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                "UPDATE knowledge_sources SET status = ? WHERE source_id = ?",
                (SOURCE_WITHDRAWN, source_id),
            )
            if cur.rowcount == 0:
                raise KnowledgeGovernanceError(f"source_not_found:{source_id}")
            rows = conn.execute(
                "SELECT claim_id, source_ids_json, review_status FROM knowledge_claims"
            ).fetchall()
            for r in rows:
                sids = json.loads(r["source_ids_json"])
                if source_id in sids and str(r["review_status"]) != STATE_SUPERSEDED:
                    cid = str(r["claim_id"])
                    prev = str(r["review_status"])
                    conn.execute(
                        "UPDATE knowledge_claims SET review_status = ?, version = version + 1 WHERE claim_id = ?",
                        (STATE_SUPERSEDED, cid),
                    )
                    conn.execute(
                        """
                        INSERT INTO knowledge_reviews (
                            review_id, claim_id, from_state, to_state, reviewer, reviewer_type, reason, reviewed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"rev-{uuid.uuid4().hex[:12]}",
                            cid,
                            prev,
                            STATE_SUPERSEDED,
                            reviewer.strip(),
                            norm_type,
                            f"source_withdrawn:{source_id}:{reason.strip()}",
                            now_iso,
                        ),
                    )
                    superseded_count += 1
        return superseded_count

    def list_reviews(self, claim_id: str) -> list[KnowledgeReview]:
        with closing(self._store.connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM knowledge_reviews WHERE claim_id = ? ORDER BY reviewed_at ASC",
                (claim_id,),
            ).fetchall()
        return [
            KnowledgeReview(
                review_id=str(r["review_id"]),
                claim_id=str(r["claim_id"]),
                from_state=str(r["from_state"]),
                to_state=str(r["to_state"]),
                reviewer=str(r["reviewer"]),
                reviewer_type=str(r["reviewer_type"]),
                reason=str(r["reason"]),
                reviewed_at=str(r["reviewed_at"]),
            )
            for r in rows
        ]
