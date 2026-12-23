# QORVEX M1.1 Independent Knowledge Library Architecture & Quality Audit

**Audit Mode:** Strictly Read-Only (no code, DB, configuration, or running processes modified).  
**Final Result:** **PASS WITH LIMITATIONS**

---

## 1. Persistence Architecture (`src/knowledge_library/store.py`)
- **Why SQLite WAL:** Matches `AuditTrailStore`, `StrategyGovernanceRegistry`, and `BrokerOrderLedger`, keeping M1 standalone without risking production PostgreSQL (`trading_desk` / `nifty_market_ops`) migrations.
- **Concurrency & Transactions:** SQLite WAL (`timeout=10.0`) supports concurrent readers and serialized single-host writes, **but**:
  1. `KnowledgeLibraryStore._init_db()` lacks a bounded retry loop for simultaneous multi-process cold-start `PRAGMA journal_mode=WAL`.
  2. `KnowledgeGovernanceService.withdraw_source()` (`src/knowledge_library/governance.py`) reads `knowledge_claims` and updates rows across separate connections rather than a single `BEGIN IMMEDIATE` transaction.
- **Backup & Recovery:** No dedicated backup/checksum manager exists for `knowledge_library.sqlite` yet (unlike `AuditBackupManager`).
- **Recommendation:** Retain SQLite WAL for single-host M1–M4; introduce a `KnowledgeRepository` protocol before M6/M8 if multi-host or PostgreSQL (`trading_desk`) persistence is required.

## 2. Test Coverage (`tests/test_m1_knowledge_library.py`)
- **Covered (3 tests):** Source registration & invalid category, single-page uncompressed PDF ingestion, duplicate checksum refusal, v1/v2 text versioning (`\f` pages), encrypted/malformed PDF refusal & failure logging, epistemic separation (`VALIDATED_KNOWLEDGE` auto-promotion blocked), contradiction surfacing, anti-self-approval, `SYSTEM` refusal, human approval, rejection reason, restart persistence, and source withdrawal.
- **Missing Coverage:**
  1. `FlateDecode`-compressed PDFs and multi-page PDFs.
  2. Retrieval filter matrix (`source_category`, `min_publication_date`, `max_publication_date`, `epistemic_category`, `include_withdrawn`, `include_superseded`, ranking order).
  3. Multi-source claims during `withdraw_source()`.
  4. Concurrent multi-process writes and `submitted_by=None` governance edge case.

## 3. Document Extraction Quality (`src/knowledge_library/ingestion.py`)
- `_extract_pdf_pages_fallback()` delegates to `pypdf` if installed (currently `MISSING` in `.venv`), then falls back to regex `stream ... endstream` + `zlib.decompress` + `(...)` literal extraction.
- **Limitations:** Cannot claim general real-world PDF compatibility. PDFs using `/ObjStm` XRef streams, ToUnicode/CMap encodings, `TJ` kerning arrays, or multiple content streams per page can fail extraction or misnumber `page_number` (`enumerate(pages, start=1)`).

## 4. Knowledge Governance (`src/knowledge_library/governance.py`)
- **Verified:** Direct `VALIDATED_KNOWLEDGE` creation is refused (`ClaimExtractionService.extract_claim`); `approve_claim()` requires `HUMAN_OWNER`/`OPERATOR` and `reviewer != submitted_by`; `knowledge_reviews` preserves transition history; `record_contradiction()` preserves both positions.
- **Minor Gap:** If `submitted_by` is omitted (`None`), anti-self-approval cannot detect whether the approver also authored the claim.

## 5. Retrieval Quality (`src/knowledge_library/retrieval.py`)
- Keyword + phrase scoring (`base * 0.75 + phrase_bonus`) is deterministic and transparent, with full source provenance and `is_ai_generated` separation.
- **Limitations:** No IDF weighting, stemming, or semantic vector similarity; future semantic retrieval requires an embedding model + vector index evaluated against precision@k / recall@k benchmarks.

## 6. Repository Preservation & Safety Gates
- `REAL_EXECUTION_AVAILABLE = False`
- `order_mutation_enabled() = False`
- `config/operator/desk_config.json` SHA-256 unchanged: `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16`.
- `git status --short -uno`: identical 15 modified tracked files; all existing uncommitted and untracked work preserved.

## 7. Recommended Minimum Corrections Before M2
1. Install `pypdf` (if PDF ingestion of real NSE/RBI circulars is used) and gate fallback page numbering on `/Type /Page` objects rather than stream count.
2. Wrap `withdraw_source()` in a single `BEGIN IMMEDIATE` transaction and require non-empty `submitted_by` on `extract_claim()` / `submit_for_review()`.
3. Add unit tests for `KnowledgeRetrievalService.search()` filters and multi-page compressed PDFs.
