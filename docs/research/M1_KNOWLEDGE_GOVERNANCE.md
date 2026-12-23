# QORVEX M1 Knowledge Governance

**Implementation:** `KnowledgeGovernanceService` (`src/knowledge_library/governance.py`) & `ClaimExtractionService` (`src/knowledge_library/extraction.py`).  
**Epistemic Categories:** `SOURCE_FACT`, `INTERPRETATION`, `HYPOTHESIS`, `EMPIRICAL_FINDING`, `VALIDATED_KNOWLEDGE`. Direct creation/auto-promotion to `VALIDATED_KNOWLEDGE` is refused.  
**Lifecycle States:** `INGESTED -> EXTRACTED -> PENDING_REVIEW -> APPROVED / REJECTED -> SUPERSEDED`.  
**Safeguards:** Anti-self-approval (`reviewer != submitted_by`), human-only approval/rejection/withdrawal (`HUMAN_OWNER` / `OPERATOR`), mandatory rejection reasons, and automatic superseding of dependent claims when a source is withdrawn.
