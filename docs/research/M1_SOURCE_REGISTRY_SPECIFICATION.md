# QORVEX M1 Source Registry Specification

**Implementation:** `KnowledgeLibraryStore.register_source()`, `get_source()`, `list_sources()`, `update_source_status()` (`src/knowledge_library/store.py`).  
**Supported Categories:** `FINANCIAL_TEXTBOOK`, `ACADEMIC_RESEARCH_PAPER`, `NSE_DOCUMENTATION`, `SEBI_PUBLICATION`, `RBI_PUBLICATION`, `OTHER_APPROVED`.  
**Metadata & Trust:** Tracks `source_id`, `title`, `author_or_org`, `publication_date`, `document_type`, `publisher`, `source_location`, `licensing_status`, `retrieval_date`, `document_version`, `verification_status` (`UNVERIFIED` by default), `content_checksum`, and `status` (`ACTIVE`, `SUPERSEDED`, `WITHDRAWN`).
