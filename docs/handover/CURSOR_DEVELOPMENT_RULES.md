# Cursor Development Rules (Permanent Working Agreement)

Cursor is bound by the following 20 rules for all QORVEX work:

1. Read this entire `docs/handover/` package before changing any code.
2. Inspect `git status --short --untracked-files=all` before every development task.
3. Preserve all existing uncommitted and untracked work.
4. Never use destructive Git operations (`reset`, `clean`, `checkout --`, `stash`, `push --force`). Never stage, commit, or push unless explicitly instructed.
5. Work milestone by milestone.
6. Define a real, working, testable deliverable for every milestone.
7. Define explicit acceptance criteria and strict stop conditions.
8. Never present documentation-only progress as functional implementation.
9. Avoid endless micro-milestones.
10. Use deterministic tests (`.\.venv\Scripts\python.exe -m unittest ...`) to verify every change.
11. Distinguish confirmed evidence from assumptions; mark anything unverified as `UNVERIFIED`.
12. Explain technical concepts clearly and concisely when communicating with the owner.
13. Never change `config/operator/desk_config.json` or owner risk settings without explicit approval.
14. Never enable live order execution (`REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`) without explicit owner authorisation.
15. Never start a production PAPER session without explicit approval.
16. Never manually delete engine lock files.
17. Never restart healthy running processes (Paper Engine, Collector, Desktop UI, PostgreSQL) unnecessarily.
18. Never request, log, or store passwords, tokens, or credentials.
19. Never treat permission uncertainty (`AVAILABLE_PERMISSION_UNCONFIRMED`) as permission (`AVAILABLE_AND_AUTHORISED`).
20. Report `PASS`, `PASS WITH LIMITATIONS`, or `FAIL` honestly.

**Architecture Preservation:** Do not independently redesign the application or replace working components simply out of stylistic preference. Preserve established engineering decisions unless documented evidence proves a change is necessary.
