# TESTING AND VALIDATION

How to test this repository safely, and what has actually been verified.

Companion files: `CURSOR_START_HERE.md` (section 9), `DATABASE_AND_ENVIRONMENT.md` (sections 5 and 6).

## 1. Evidence classes

Every result in the handover is tagged with one of these:

- **Verified this audit:** run by the handover audit, with the command and count shown.
- **Real-data:** a live market run by the user. Evidence folders named.
- **Historical:** recorded in a report. Not re-run here.
- **Fixture:** tests on synthetic data.
- **UNVERIFIED:** not established from code, tests or documents.

## 2. Environment

- **Interpreter:** `.venv` (Python 3.13.7). Run with `./.venv/Scripts/python.exe -B`.
- **Known packages (venv):** `kiteconnect` 5.2.2, `psycopg` 3.3.9, `python-dotenv` 1.2.4.
- **Missing:** no `requirements*.txt`, `pyproject.toml`, `setup.cfg` or `pytest.ini`. No top-level README. Dependency completeness is **UNVERIFIED**. A lock file is an open item (see `ROADMAP_AND_OPEN_BLOCKERS.md`).
- **Test runner:** `unittest`. No pytest configuration.

## 3. Safe test commands

**Verified this audit (117 pass).** No database module imported. Database variables cleared for the child process:

```powershell
./.venv/Scripts/python.exe -B -m unittest tests.test_s0_probe tests.test_s0_evidence_verify
```

Expected: `Ran 117 tests` and `OK`.

Focused, single module:

```powershell
./.venv/Scripts/python.exe -B -m unittest tests.test_s0_probe
./.venv/Scripts/python.exe -B -m unittest tests.test_s0_evidence_verify
```

## 4. The full pure suite (not run in this audit)

```powershell
./.venv/Scripts/python.exe -B -m unittest discover -s tests -p "test_*.py"
```

**Not run in this audit.** The reason: about 93 test modules exist, and some call `get_connection()`, which reads `.env` and targets production `trading_desk` (see `DATABASE_AND_ENVIRONMENT.md` section 5). Running the whole suite could connect to production if PostgreSQL is reachable.

- **Historical result (earlier in the session, unverified here):** 1,531 passed, 114 skipped, the skipped tests being database-gated.
- **L10 historical:** 810 tests at its last recorded run.
- Do not use either figure as a current claim.

Before running the full suite, first make the database tests gated and safe (an open item, see the roadmap document). Until then, use the focused commands.

## 5. Interpreting skipped tests

- Skips are expected for database-gated modules when the DSN is unset or PostgreSQL is unreachable.
- A skip is **not** a pass. Count and report skips separately.
- Some modules skip on connection error rather than on a missing DSN (for example `test_desk_jobs_repository.py`). A skip there does not prove the database is unreachable. It only means the connection failed at that moment.
- If the suite reports unexpected skips, check the skip reason before treating the run as clean.

## 6. Fixture and offline strategy

- The S0 probe is tested with a `FakeTicker` that reproduces the SDK's callback surface, with no network.
- An end-to-end fixture runs the probe's real capture code against a scripted feed, writing to a temporary folder that is then deleted. This is in `tests/test_s0_evidence_verify.py`.
- Evidence verifier tests use in-memory records. The one test against a real folder is skipped if that folder is absent.
- Static tests assert that the probe does not import database, order or cache-writing modules.

## 7. Avoiding accidental production connections

1. Use only the focused commands in section 3 unless the database gating is fixed.
2. Never call `get_connection()` from a new test. Use the guarded `paper_db.get_paper_connection` path with an explicit environment mapping, which refuses any target except `paper_test`.
3. Do not set or read `DB_*` for testing.
4. Do not run `persistence.py`, `reconciler.py`, or any CLI without first checking its default target.
5. Clear inherited variables when in doubt: `PAPER_L11_TEST_DSN`, `PAPER_RUNNER_TEST_DSN`, `DB_*`.

## 8. Live market validation

- **Do not run live market captures** without explicit chat approval for the exact command.
- The S0 probe market phase is `python -B -m src.integrations.kite.s0_probe --phase market --minutes <n>`. It needs a valid daily login, an open NSE session, and host time synchronised to within one second.
- The evidence verifier is read-only: `./.venv/Scripts/python.exe -B scripts/s0_evidence_verify.py .kite\s0\run_<STAMP>_market`.
- Kite connectivity check: `./.venv/Scripts/python.exe -B -m src.integrations.kite --verify-only`. **This contacts Kite.** Do not run it without approval. Its output includes an account identifier, so do not share it.

## 9. CLI help and validation

Safe, offline, no network:

```powershell
./.venv/Scripts/python.exe -B -m src.integrations.kite.s0_probe --help
./.venv/Scripts/python.exe -B scripts/s0_evidence_verify.py
```

The second prints a usage line. Do not run the probe with `--phase offline` or `--phase market` for a check. Those are capture commands and need approval.

## 10. Results recorded in this handover

| Date | What | Result | Evidence class |
|---|---|---|---|
| 2026-12-14 (this audit) | Safe S0 suites | 117 OK | Verified this audit |
| 2026-12-14 | S0 market run, 10 minutes | COMPLETE. 2,381 index ticks, 31,889 option packets, 42 of 42 contracts | Real-data |
| 2026-12-14 | Offline S0 Phase 1 | DEGRADED (provisional) | Real-data (master only) |
| 2026-12-14 | Full pure suite | 1,531 OK, 114 skipped | Historical, not re-run |
| 2026-12-14 | Verifier fixture tests | 21 OK | Verified this audit (also earlier session) |
| (historical) | L12.1 15-minute NIFTY index smoke | Completed by user | Real-data, per L12.1 report section 7 |
| (historical) | E2E-02 PostgreSQL on `paper_test` | Integration 21/21, rehearsal 11/11 | Historical |
| (historical) | Offline operational rehearsal | 29/29 | Historical |
