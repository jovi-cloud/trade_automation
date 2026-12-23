# QORVEX M1 Retrieval and Citation Report

**Implementation:** `KnowledgeRetrievalService.search()` (`src/knowledge_library/retrieval.py`).  
**Capability:** Deterministic keyword & phrase relevance scoring (`[0.0, 1.0]`) across `knowledge_chunks` and `knowledge_claims`, with filters for `source_category`, `publication_date` range, `verification_status`, `epistemic_category`, and exclusion of `WITHDRAWN`/`SUPERSEDED` sources by default.  
**Provenance & Contradictions:** Every `RetrievalResult` carries `source_id`, `source_title`, `author_or_org`, `document_version`, `page_ref`, `section_ref`, `is_ai_generated`, and explicit `contradictions`.  
**Limitation:** Semantic vector retrieval is not implemented in M1 (no embedding/vector dependency installed); keyword retrieval is tested and production-safe, with vector indexing reserved as a future extension.
