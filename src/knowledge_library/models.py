"""Data models and constants for QORVEX M1 Research & Knowledge Library."""

from __future__ import annotations

from dataclasses import dataclass

# Source categories (Section 3)
CAT_TEXTBOOK = "FINANCIAL_TEXTBOOK"
CAT_ACADEMIC_PAPER = "ACADEMIC_RESEARCH_PAPER"
CAT_NSE_DOC = "NSE_DOCUMENTATION"
CAT_SEBI_PUB = "SEBI_PUBLICATION"
CAT_RBI_PUB = "RBI_PUBLICATION"
CAT_OTHER_APPROVED = "OTHER_APPROVED"

ALL_SOURCE_CATEGORIES = frozenset(
    {
        CAT_TEXTBOOK,
        CAT_ACADEMIC_PAPER,
        CAT_NSE_DOC,
        CAT_SEBI_PUB,
        CAT_RBI_PUB,
        CAT_OTHER_APPROVED,
    }
)

# Source lifecycle & verification
SOURCE_ACTIVE = "ACTIVE"
SOURCE_SUPERSEDED = "SUPERSEDED"
SOURCE_WITHDRAWN = "WITHDRAWN"
ALL_SOURCE_STATUSES = frozenset({SOURCE_ACTIVE, SOURCE_SUPERSEDED, SOURCE_WITHDRAWN})

VERIFICATION_UNVERIFIED = "UNVERIFIED"
VERIFICATION_PENDING = "PENDING_VERIFICATION"
VERIFICATION_VERIFIED = "VERIFIED"
ALL_VERIFICATION_STATUSES = frozenset(
    {VERIFICATION_UNVERIFIED, VERIFICATION_PENDING, VERIFICATION_VERIFIED}
)

# Epistemic categories (Section 5)
EPISTEMIC_SOURCE_FACT = "SOURCE_FACT"
EPISTEMIC_INTERPRETATION = "INTERPRETATION"
EPISTEMIC_HYPOTHESIS = "HYPOTHESIS"
EPISTEMIC_EMPIRICAL_FINDING = "EMPIRICAL_FINDING"
EPISTEMIC_VALIDATED_KNOWLEDGE = "VALIDATED_KNOWLEDGE"
ALL_EPISTEMIC_CATEGORIES = frozenset(
    {
        EPISTEMIC_SOURCE_FACT,
        EPISTEMIC_INTERPRETATION,
        EPISTEMIC_HYPOTHESIS,
        EPISTEMIC_EMPIRICAL_FINDING,
        EPISTEMIC_VALIDATED_KNOWLEDGE,
    }
)

# Knowledge governance lifecycle states (Section 8)
STATE_INGESTED = "INGESTED"
STATE_EXTRACTED = "EXTRACTED"
STATE_PENDING_REVIEW = "PENDING_REVIEW"
STATE_APPROVED = "APPROVED"
STATE_REJECTED = "REJECTED"
STATE_SUPERSEDED = "SUPERSEDED"
ALL_LIFECYCLE_STATES = frozenset(
    {
        STATE_INGESTED,
        STATE_EXTRACTED,
        STATE_PENDING_REVIEW,
        STATE_APPROVED,
        STATE_REJECTED,
        STATE_SUPERSEDED,
    }
)


class KnowledgeLibraryError(RuntimeError):
    """Base error for Knowledge Library operations."""


class KnowledgeIngestionError(KnowledgeLibraryError):
    """Raised when document ingestion or text extraction fails."""


class DuplicateDocumentError(KnowledgeLibraryError):
    """Raised when an identical document checksum is already ingested for a source."""


class KnowledgeGovernanceError(KnowledgeLibraryError):
    """Raised on invalid lifecycle transition or unauthorised knowledge promotion."""


@dataclass(frozen=True)
class KnowledgeSource:
    source_id: str
    title: str
    author_or_org: str
    publication_date: str
    document_type: str
    publisher: str
    source_location: str
    source_category: str
    licensing_status: str
    retrieval_date: str
    document_version: str
    verification_status: str
    content_checksum: str | None
    status: str
    created_at: str


@dataclass(frozen=True)
class KnowledgeDocument:
    document_id: str
    source_id: str
    document_version: str
    file_name: str
    document_type: str
    checksum_sha256: str
    page_count: int
    lifecycle_state: str
    ingested_at: str


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_id: str
    document_id: str
    source_id: str
    document_version: str
    chunk_index: int
    page_number: int | None
    section_ref: str | None
    text: str


@dataclass(frozen=True)
class KnowledgeClaim:
    claim_id: str
    concept: str
    explanation: str
    epistemic_category: str
    source_ids: tuple[str, ...]
    page_ref: str | None
    section_ref: str | None
    extraction_method: str
    created_at: str
    review_status: str
    version: int
    limitations: str | None
    submitted_by: str | None = None
    is_ai_generated: bool = False


@dataclass(frozen=True)
class KnowledgeReview:
    review_id: str
    claim_id: str
    from_state: str
    to_state: str
    reviewer: str
    reviewer_type: str
    reason: str
    reviewed_at: str


@dataclass(frozen=True)
class KnowledgeContradiction:
    contradiction_id: str
    claim_a_id: str
    claim_b_id: str
    description: str
    recorded_at: str


@dataclass(frozen=True)
class RetrievalResult:
    result_type: str  # "CHUNK" | "CLAIM"
    record_id: str
    source_id: str
    source_title: str
    author_or_org: str
    publication_date: str
    document_version: str
    verification_status: str
    epistemic_category: str
    page_ref: str | None
    section_ref: str | None
    excerpt: str
    relevance_score: float
    is_ai_generated: bool
    contradictions: tuple[str, ...] = ()
