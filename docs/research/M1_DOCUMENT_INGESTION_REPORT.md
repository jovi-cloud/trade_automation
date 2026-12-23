# QORVEX M1 Document Ingestion Report

**Implementation:** `DocumentIngestionService.ingest_file()` (`src/knowledge_library/ingestion.py`).  
**Supported Formats:** Local `.txt`, `.md`, and `.pdf` (uses `pypdf` if installed, otherwise built-in pure-Python PDF stream/text parser).  
**Safety & Provenance:** Computes SHA-256 checksums, rejects duplicates (`DuplicateDocumentError`), preserves prior `document_version`s, detects encrypted (`/Encrypt`) and malformed/empty PDFs (`KnowledgeIngestionError`), and logs failures to `knowledge_ingestion_failures`.  
**Corpus Honesty:** No external NSE/RBI/research PDFs were present locally in `docs/` or `data/`; all automated tests used clearly labelled synthetic test fixtures (`SYNTHETIC_TEST_FIXTURE`).
