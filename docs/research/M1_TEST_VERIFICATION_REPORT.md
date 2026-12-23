# QORVEX M1 Test Verification Report

- **Focused M1 Suite:** `.\.venv\Scripts\python.exe -m unittest tests.test_m1_knowledge_library -v` -> **3/3 passed** (`Ran 3 tests in 0.785s — OK`).
  - Covers source registry validation, PDF & text ingestion, page provenance, duplicate detection, versioning, encrypted/malformed PDF refusal, epistemic separation, keyword retrieval & filters, contradiction surfacing, governance anti-self-approval, human-only promotion, source withdrawal, and restart recovery.
- All tests used isolated temporary SQLite databases and clearly marked synthetic fixtures.
