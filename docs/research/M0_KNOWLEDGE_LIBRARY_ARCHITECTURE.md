# QORVEX M0: Research & Knowledge Library Architecture

**Design Constraint:** Strictly stores authorised, user-supplied, or official public documents. Never downloads copyrighted books or bypasses access/paywall restrictions.

## 1. Core Components & Schemas
1. **Source Registry (`knowledge_sources`):** `source_id`, `title`, `authors`, `publisher`, `publication_date`, `version`, `source_type` (`OFFICIAL_REGULATORY`, `PEER_REVIEWED_PAPER`, `TEXTBOOK_EXCERPT`, `INTERNAL_QUANT_NOTE`), `credibility_tier` (`TIER_1_OFFICIAL`, `TIER_2_PEER_REVIEWED`, `TIER_3_PRACTITIONER`, `TIER_4_HYPOTHESIS`), `sha256`, `ingestion_status`.
2. **Document Chunking & Provenance (`knowledge_chunks`):** Deterministic section/paragraph chunking with `chunk_id`, `source_id`, `page_or_section`, `text`, `embedding_vector` (local/controlled), and exact citation handle.
3. **Epistemic Separation (`knowledge_claims`):** Every extracted statement is tagged as:
   - `SOURCE_FACT` (direct, cited quote/formula from `TIER_1`–`TIER_3`)
   - `ANALYST_INTERPRETATION` (synthesised explanation linking multiple chunks)
   - `UNTESTED_HYPOTHESIS` (linked to `research_hypotheses` with `status = DRAFT | BACKTESTED | REJECTED | VALIDATED`)
4. **Contradiction Detection & Versioning:** Conflicting claims across sources/versions are flagged (`CONTRADICTION_LINK`) rather than silently averaged; all edits create immutable versioned revisions.
5. **Human Review & Approval:** Only `HUMAN_OWNER` / `OPERATOR` can promote a claim or hypothesis to `APPROVED_FOR_RESEARCH_CONTEXT` (reusing `StrategyGovernanceRegistry` anti-self-approval pattern).
