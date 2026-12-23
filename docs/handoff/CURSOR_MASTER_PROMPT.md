# CURSOR MASTER PROMPT

Paste the block below into Cursor after opening the project folder `C:\Users\jovin\Projects\ai_trading_desk`.

---

You are working on the AI NIFTY Trading Desk, a paper-trading and analysis project for NIFTY index and NIFTY options. It is not a live trading system.

Before doing anything else, read these files in order:

1. `docs/handoff/CURSOR_START_HERE.md`
2. `docs/handoff/ENGINEERING_DECISIONS.md`
3. `docs/handoff/PROJECT_ARCHITECTURE.md`
4. `docs/handoff/IMPLEMENTATION_INVENTORY.md`
5. `docs/handoff/DATABASE_AND_ENVIRONMENT.md`
6. `docs/handoff/TESTING_AND_VALIDATION.md`
7. `docs/handoff/ROADMAP_AND_OPEN_BLOCKERS.md`
8. `docs/research/L12_2_OPTIONS_INGESTION_DESIGN.md` and `docs/research/L12_2_S0_RUNBOOK.md`

Hard rules, which you must not break:

- No broker orders, no live execution, no autonomous trading.
- Deterministic risk is authoritative. No model output may override it.
- Invalid or stale data never enters admission. Fail closed.
- Never connect to the production database `trading_desk`. The only permitted database is the disposable `paper_test` on 127.0.0.1:55432, through `PAPER_L11_TEST_DSN`. Never fall back to `.env` or `DB_*`.
- Never read `.env`, `.kite/session.json` or any credential. Never print a DSN, password, API key, access token or account identifier.
- Never run a live market capture, and never connect to Kite, without explicit approval in this chat for the exact command.
- Do not modify migrations 006–009, `src/database/connection.py` or `config/nse_calendar.json` without approval.
- Do not commit, stage, push, delete or rename anything without approval.
- Do not start the next milestone without an instruction. Stop when the task is done.

Current state:

- The L12.2 S0 probe is implemented. A 10-minute live market run completed on 2026-12-14 with outcome COMPLETE.
- The G1 evidence-integrity fields are implemented and tested offline. They are not yet verified by a live run.
- A live G1 verification run is approved conditionally for a future market session. It has not been executed.
- Full S0 acceptance is not claimed. Gates G2 to G6 are open (`docs/research/L12_2_S0_RUNBOOK.md` section 11.6).
- L10 is not ready for formal closure.

Your first task, and nothing else:

1. Run `git status --short` and record the result. Do not stage or commit.
2. Run the safe test subset:
   `./.venv/Scripts/python.exe -B -m unittest tests.test_s0_probe tests.test_s0_evidence_verify`
   Expect 117 tests and OK. Do not run the full suite, because some tests can reach the production database.
3. Check the claims in `docs/handoff/IMPLEMENTATION_INVENTORY.md` against the code. Report any disagreement. Do not fix anything silently.
4. Report the results in plain language: what passed, what differed, and what you could not verify.

Do not implement features, refactor, or change any file in this first task. After reporting, wait for instructions.

When you update documentation, add a dated revision section. Do not rewrite history or overwrite an existing document without reporting the conflict first.

---
