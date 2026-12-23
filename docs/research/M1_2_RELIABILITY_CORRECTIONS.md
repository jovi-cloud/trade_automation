# QORVEX M1.2 Knowledge Library Reliability & Quality Corrections

**Scope:** Minimal, targeted corrections resolving all M1.1 audit findings while preserving the standalone SQLite WAL architecture.

## 1. Atomic Source Withdrawal (`src/knowledge_library/governance.py`)
- `KnowledgeGovernanceService.withdraw_source()` now executes source status update (`SOURCE_WITHDRAWN`), claim superseding (`STATE_SUPERSEDED`), and `knowledge_reviews` insertion inside a **single `BEGIN IMMEDIATE` SQLite transaction**.
- Verified in `test_01_atomic_source_withdrawal_and_rollback_on_failure` (SQLite trigger failure injection rolls back both `knowledge_sources` and all `knowledge_claims` cleanly with zero partial withdrawal).

## 2. Submission Accountability (`extraction.py`, `governance.py`)
- `ClaimExtractionService.extract_claim()` requires non-empty `submitted_by` (`None`, `""`, `"   "` raise `KnowledgeGovernanceError`).
- `KnowledgeGovernanceService.submit_for_review()` requires non-empty `actor`.
- Verified in `test_02_submitted_by_and_actor_validation`.

## 3. PDF Extraction Reliability (`ingestion.py`, `requirements-knowledge.txt`)
- Installed and pinned `pypdf==5.9.0` in `.venv` and `requirements-knowledge.txt`.
- `pypdf.PdfReader(..., strict=False)` is now the primary PDF extractor, preserving exact page numbers (`page_number = 1..N`), handling `FlateDecode` compressed streams, rejecting encrypted (`/Encrypt`) and malformed PDFs, skipping empty pages in mixed PDFs without shifting page numbers, and failing closed when all pages have no extractable text.
- Pure-Python fallback remains only when `pypdf` is absent. General real-world PDF compatibility (e.g. scanned/OCR PDFs) is not claimed from synthetic tests.

## 4. Retrieval Filter Coverage (`tests/test_m1_2_reliability.py`)
- `test_04_retrieval_filter_matrix_and_multisource_claims` verifies `min_publication_date`, `max_publication_date`, `source_category`, `epistemic_category`, `verification_status`, `include_withdrawn`, multi-source claims, contradiction surfacing, and source provenance.

## 5. SQLite WAL Cold-Start Retry (`src/knowledge_library/store.py`)
- `KnowledgeLibraryStore._init_db()` performs bounded retries (`wal_max_retries=10`, `wal_retry_delay_seconds=0.05`) on transient `sqlite3.OperationalError` lock contention, with no silent journal-mode fallback and explicit `KnowledgeLibraryError` on exhaustion (`test_05_wal_init_transient_retry_and_exhaustion`).

## 6. SQLite WAL-Safe Backup & Recovery Assessment
- **Recommended Approach:** Reuse `sqlite3.Connection.backup()` online backup pattern from `AuditBackupManager` (`src/compliance/audit_trail.py`) paired with SHA-256 manifest verification and staged integrity/restore testing (`PRAGMA integrity_check` + table row counts). Never copy live `.sqlite-wal`/`.sqlite-shm` files with raw file-copy while writers are active.
