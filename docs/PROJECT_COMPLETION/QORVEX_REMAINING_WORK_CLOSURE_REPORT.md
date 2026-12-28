# QORVEX — Remaining Work Closure Report

**Programme:** QORVEX Final Remaining Work Programme: consolidated engineering, broker integration, security and compliance closure
**Date:** 23–24 Dec 2026
**Branch / HEAD:** `main` / `31d672f` (unchanged; nothing staged, committed, stashed or reset)

> **Verdict in one line:** the remaining *software* work is complete and tested with synthetic data. It is
> **not activated**, and QORVEX is **not cleared for live or production-PAPER operation**. Each activation step
> below is a separate owner decision, and several need written confirmation from Zerodha first. Passing mocked
> tests does not make anything operational.

Safety flags at the close: `REAL_EXECUTION_AVAILABLE = False`, `order_mutation_enabled() = False`,
`LIVE_BROKER_AUTH_ENABLED = False`, and the new `broker_cancel_all_enabled() = False`.

---

## 1. Initial audit (Phase 0)

| Area | State found | Action in this programme |
|---|---|---|
| In-app Zerodha authentication (M4.0) | Complete: helper process, panel, masked status, gates | Reused; security gaps closed (section 4) |
| PAPER execution | Direct path `pipeline → OptionsPaperService` with its own accounting; the legacy `ExecutionGateway` route existed but was not authoritative | Unified through the OMS as an opt-in route (section 5) |
| OMS / safety gate / reconciliation | M4.2–M4.4 complete, simulated broker only | Reused as the PAPER venue |
| Static-IP preflight | Missing (C3 PENDING) | Implemented (section 6A) |
| Broker cancel-all | Missing (C10 PENDING) | Implemented behind a new disabled gate (section 6E) |
| Global log redaction / safe engine errors / helper environment | Missing (D11 findings) | Implemented (section 4) |
| Collector import closure | 98 modules | Verified **unmodified** at start and end |

Baselines: Git status `%TEMP%\rw_git_before.txt` (62 entries); regression failure list `%TEMP%\qc_full_failures.txt` (75 lines).

## 2. Reused functionality (not rebuilt)

- **Authentication:** `src/broker_auth/*` (helper, controller, protocol, fixtures, gates) and the kite `KiteAuthService`, `KiteCallbackServer`, `LocalTokenStore` and `redact_text`, all by import only.
- **OMS:** `OrderManagementSystem`, `OmsStore` (hash-chained events), `DeterministicMockBroker`, `ExecutionSafetyGate`, `PinnedRiskProfile`.
- **Reconciliation:** `ReconciliationStore`, `OmsReconciliationService`, `ReconciliationRunner` (M4.4).
- **Rate limiting:** `CentralOrderRateController` (`src/compliance/rate_control.py`). Verified to be already central, persistent, covering submit/modify/cancel, and failing closed. No rewrite.
- **Audit:** `ComplianceAuditStore`, `AuditRetentionPolicy` (default 1,825 days), `AuditBackupManager` (AES-GCM, verified backup sets).
- **Emergency stop:** `src/compliance/emergency_stop.py` (persistent, anchored, audited).
- **Compliance register:** `docs/m4/M4_6_REGULATORY_COMPLIANCE_REGISTER.md` (sources S1–S15) is reused for section 7.

## 3. Authentication UI (Phase 1)

The M4.0 panel already covered status, starting a login from the app, two-factor authentication on Zerodha's own
page, masked account and expiry, refresh/verify, separate auth and market-data states, and the collector-restart notice.
Changes in this programme:

- **Disconnect now revokes remotely.** `cmd_disconnect` loads the session, calls `invalidate_access_token`
  (Kite `DELETE /session/token`), then clears the local file. The message says whether revocation was confirmed, and
  states that it does not log the user out of Kite Web or the mobile app. The result carries `remote_revoked`.
- **Login reports file protection.** After saving, the helper restricts the session file's Windows ACL to the
  current user. The result carries `file_protection`; a failure is shown as a warning and the login is not reported as fully secure.
- **Desktop live use stays disabled** (`LIVE_BROKER_AUTH_ENABLED = False`). The kite **CLI** (`python -m src.integrations.kite login`)
  is an owner-run terminal tool and is *not* governed by that desktop flag. It now uses the same secure path (below).

No real login, verification or revocation was performed. Everything was exercised with `src/broker_auth/fixtures.py`.

## 4. Security fixes (Phases 1 and 3, D11 priority order)

| # | Finding | Fix | Evidence |
|---|---|---|---|
| 1 | OAuth `state` missing; callback accepted `/` | `src/broker_auth/callback.py`: per-login `state` nonce (≥16 characters) sent via Kite `redirect_params`; `StateBoundCallbackServer` serves only the exact callback path (anything else is 404), compares state in constant time, ignores forged requests without ending the wait, and fails as `state_mismatch` after 5 rejections | `test_rw_auth_security` (callback, wrong-state, root-path and forged-first scenarios never store a session) |
| 2 | CLI did not check the expected account | `src/integrations/kite/cli.py`: `secure_login` runs the helper flow in-process (state, profile verification, `KITE_EXPECTED_USER_ID` check, masked output, ACL). A changed account needs `--allow-account-change` | `test_rw_auth_security` CLI tests |
| 3 | Session file protected with POSIX chmod only | `src/broker_auth/file_protection.py`: `icacls` removes inheritance and grants only the current user SID; inspection reports PROTECTED / NOT_PROTECTED / MISSING / UNKNOWN; never reads contents | Synthetic temp files only |
| 4 | Credentials could reach logs | `src/operations/log_redaction.py`: a global log-record factory redacts the message, args and exception text using known secret values from the environment plus credential patterns (key=value, JSON, `Authorization`, URL `user:pass@`). Installed at start-up in `src/qorvex_ui/__main__.py` and `src/desk_ops/paper_engine_service.py` | Redaction tests |
| 5 | Engine HTTP errors echoed raw exception text | `live_paper_app_server._safe_refusal`: domain refusals return redacted text capped at 200 characters; unexpected exceptions return `"<Type> (details withheld; see engine log)"` | Engine-server suites in the regression |
| 6 | Helper inherited the full UI environment | `controller.helper_environment()`: allowlist of OS essentials plus `KITE_*` only (no `NIFTY_OPS_DSN`, no DB passwords) | Environment test |

**Inspected, not changed (owner decision or restart required):**
- **The existing `.kite/session.json`** was not opened or modified. The owner can run `python scripts\protect_broker_session.py` (report only) and then `--apply`.
- **`NIFTY_OPS_DSN` in the desktop process:** the UI reads PostgreSQL bars directly. Removing it means moving those reads behind the engine (a design change), so it is deferred.
- **Unauthenticated local endpoints:** the engine listens on `127.0.0.1:8765` only. A per-launch token (D1) needs coordinated UI and engine changes plus a restart, so it is outstanding.
- **`load_dotenv` in `src/database/connection.py` and the kite `auth`/`storage` modules** are inside the collector closure. They were left untouched; the helper-side wrappers mitigate them.
- **Test isolation:** confirmed. The isolated runner blocked 31 protected-path attempts during the regression (PostgreSQL, `data/paper_session.sqlite`, `.kite/`), and all were contained.
- **Estop independent of the UI:** now available (section 6E).

**Activation note:** fixes 4–6 run inside the UI and engine processes, which are still running the old code. **They take effect only after an owner-approved restart.** No restart was performed.

## 5. PAPER through the OMS (Phase 2)

- **`src/execution/oms/paper_venue.py` — `PaperVenueBroker`:** a persistent (SQLite) subclass of the simulated broker. It accepts LIMIT orders only, fills the full quantity at the limit price, and restores its book on restart.
- **`src/execution/oms/paper_route.py` — `OmsPaperRoute`:** one authoritative lifecycle:
  `decision → ExecutionSafetyGate → central rate limiter → OMS (hash-chained events) → PAPER venue → fill → ledger projection`.
  - Entries are LIMIT orders at the mid rounded up to the tick, with `decision_id` single-use and the stop price carried as metadata.
  - Exits go through the OMS via `OptionsPaperService.exit_executor`, with up to 20 idempotent attempts. If no fill arrives, the trade is held as `EXIT_PENDING` and is never closed at an assumed price.
  - Reconciliation must be fresh and CLEAN before any entry.
  - **No duplicate accounting.** Fills are the single source of truth. `projection_issues()` cross-checks the ledger against OMS orders, fills and positions, and any mismatch blocks new entries.
  - `daily_report()` adds the route, order counts, projection consistency and the reconciliation outcome.
- **Behaviour and history preserved:** `OptionsPaperService` without an executor behaves exactly as before. `pipeline.py` uses the OMS route only if one is injected. `DeskRuntime.execution_route` still defaults to `None`, so production remains on the direct path. No migration: new stores go in a new directory.
- **Activation (owner-gated, not done):** choose a new OMS directory, provision the attestation key and owner signature, confirm the position is flat at activation, wire `OmsPaperRoute` into `DeskRuntime`, then restart the engine.
- **Evidence:** `tests/test_rw_paper_oms_route.py`, 18 tests, OK. Covers fill-to-ledger, refusal paths (estop, stale data, mismatched reconciliation, duplicate decision), exit success and pending exits, restart restoration, projection mismatch blocking, and the daily report.

## 6. Compliance engineering (Phase 4)

**A. Static egress IP**
- `src/compliance/egress_ip.py` provides `EgressIpConfig` (public addresses only, optional secondary) and `EgressIpVerifier`.
  - Outcomes: VERIFIED_PRIMARY, VERIFIED_SECONDARY, MISMATCH, UNCONFIGURED or UNAVAILABLE.
  - Evidence is audited with the IP masked, and stale evidence is re-checked.
- `ExecutionSafetyGate(egress_verifier=…)` refuses risk-increasing orders unless the IP is verified; cancellations are still allowed.
- The OMS refuses any non-simulated broker that has no egress verifier.
- **No production IP lookup service is wired.** Without one the result is UNAVAILABLE, which fails closed. Choosing a lookup service and writing the whitelist file are owner actions.
- QORVEX never changes broker whitelist settings.

**B. Algo tagging**
- Each order gets a deterministic 20-character alphanumeric tag: prefix (2–4 uppercase letters or digits, default `QX`) plus a digest of the client order id.
- The tag is idempotent, unique in the store, and kept through modify, cancel and fill.
- Malformed prefixes and tags are rejected.
- The prefix can be set at the function level. The OMS order path uses `QX` because reconciliation identifies QORVEX orders by that prefix.
- **No exchange Algo ID is invented or sent.** The question for Zerodha is listed in section 7, item 7.

**C. Central rate limiter**
- The existing controller was verified, not rebuilt:
  - client-side limits of 5 orders per second, 400 per minute and 5,000 per day, with an NFO ceiling of 10 per second;
  - modifications and cancellations are counted;
  - counts persist across restarts;
  - it fails closed when its state is uncertain (for example, a damaged store);
  - every order path (entry, exit, modify, cancel and the PAPER route) passes through the OMS, so they all go through it.

**D. Audit retention and archival**
- `src/operations/evidence_archive.py`:
  - `archive_evidence()` makes an encrypted audit backup and a verified backup set of the OMS, reconciliation, decision, venue and rate stores.
  - It then restores into a temporary directory and re-verifies every hash chain, writing `archive_record.json`.
  - `verify_archive()` detects tampering.
  - `retention_report()` is **report-only and never deletes** (`REPORT_ONLY_NO_DELETION`).
- Retention stays at 1,825 days.
- Archives are separate from live stores.
- No off-host target is configured (owner action).

**E. Emergency controls**
- **Estop without the UI:**
  - `python -m src.compliance.estop_cli --db <estop db> [--audit-db <audit db>] status`
  - `python -m src.compliance.estop_cli --db <estop db> [--audit-db <audit db>] activate --actor <name> --reason <text>`
  - It can activate but deliberately cannot clear. Recovery stays the audited owner-approval path.
- **Cancel-all:**
  - `src/execution/oms/emergency.py` `cancel_all_open()` cancels every working order through the normal OMS path.
  - It reports cancelled, pending, uncertain and refused orders plus the open positions **that it does not flatten**.
  - It audits each run as `COMPLIANCE_DECISION control=EMERGENCY_CANCEL_ALL`.
  - Against any non-simulated broker it is DISABLED (makes no calls) unless the new `BROKER_CANCEL_ALL_ENABLED` flag **and** `order_mutation_enabled()` are both true. Both are False.
- **Operating limits:**
  - An order in UNCERTAIN state is reported, never assumed cancelled.
  - Positions must be exited separately.
  - If the broker is unreachable, cancellations remain pending or uncertain. The owner's fallback is Kite Web or the app, or the Zerodha dealing desk.

**F. Market-data permissions**
- Kite terms (S6 §2(a)) prohibit redistributing live market data. QORVEX stores ticks and bars locally for the owner's own analysis and replay, and does not redistribute them.
- Whether long-term storage and replay of Kite data is permitted is **unconfirmed** (section 7, item 8).
- The licensed historical CSV is now git-ignored (section 8). The licensing block on its use in tests is unchanged: tests never read `research/`.

**Evidence:** `tests/test_rw_compliance_engineering.py`, 19 tests, OK. It uses synthetic public IPs (`11.0.0.x`, not the owner's); documentation ranges are non-global and are rejected by design.

## 7. External approval register (Phase 5)

Sources (S-numbers) are defined in `docs/m4/M4_6_REGULATORY_COMPLIANCE_REGISTER.md` §2. This register is not a legal
opinion. **Silence or no reply is not permission.**

| # | Requirement | Official source | Implemented in QORVEX | Unverified | Owner action | Written confirmation needed? |
|---|---|---|---|---|---|---|
| 1 | Automation model: Kite terms §2(e) say the APIs are "not meant for placing fully automated trades"; forum staff say automation below 10 orders per second is fine | S6 §2(e); S14 (forum, non-contractual) | All execution gates disabled; human-in-the-loop assumed | Whether unattended order placement below 10 orders per second is permitted | Email kiteconnect@zerodha.com | **Yes (blocking)** |
| 2 | Tech-savvy retail eligibility | S1 §I(c); S5 §1; S4 §13.1.3 | Single-owner design; client-side risk controls | Whether the owner meets the definition (AI-assisted development) | Owner's own legal judgement | Owner judgement; consider legal advice |
| 3 | Undertakings (no grievance recourse, algo logic on own system, no third-party use) | S5 §§3–4; S6 §13; S11 | No third-party order path; credentials stay local | — | Read and accept S6 §13 personally, and only if it applies | Legal act by the owner |
| 4 | API key mapped to client (UCC) and one predefined key | S3 §A.4; S4 §8.2.4; S6 | One key, one owner, expected-account check | Key-to-client mapping on Zerodha's side | Confirm the mapping in the Kite developer console | Yes |
| 5 | Static IP mapped to API key; changes limited to once a week | S3 §A.1–2, §A.6; S10; S11 | Egress verifier, fail-closed gate (section 6A) | Owner has no static IP or IP lookup service yet | Provision a static IP, register it, write the whitelist config | Registration screen is the record |
| 6 | Secondary IP (optional) | S3 §A.2; S11 | Verifier supports a secondary IP | — | Decide whether to register one | No |
| 7 | Tagging: generic Algo ID below 10 orders per second is set by the broker; Kite `tag` is a client reference | S3 §B.3; S4 §8.2.4; S8; S14 | 20-character client tag; no Algo ID sent | Whether Zerodha requires anything from the client in the order payload | Ask Zerodha | Yes |
| 8 | Market-data storage and replay | S6 §2(a) (no redistribution) | Local storage only, no redistribution | Whether long-term storage and replay is permitted | Ask Zerodha | Yes |
| 9 | NFO restrictions (restricted order types or contracts for client algos; SL-M on options) | S3 §B.4; S14 (SL-M) | NFO-only allowlist; SL-M refused on options; LIMIT-only PAPER venue | Current restricted list; SL-M rule in writing; NFO enabled on the account | Verify the account segment; ask Zerodha | Yes |
| 10 | Broker emergency cancel / exchange kill switch | S3 §J.3; S4 §13.1.3 | Estop CLI; cancel-all behind a disabled gate | Zerodha's own emergency procedure and contact | Record the manual fallback (Kite Web or app, dealing desk number) | Recommended |
| 11 | Audit retention ≥5 years; inspection on 14 days' notice | S4 §10.3; S6 (record-keeping clause) | 1,825-day policy; hash chains; verified archive and restore | No off-host target; physical retention on owner infrastructure | Configure off-host backup; run `archive_evidence` periodically | No (owner practice) |

## 8. Housekeeping (Phase 6)

- **`.gitignore`:** added `*-wal`, `*-shm`, `*-journal` and `research/**/*.csv`. Nothing was untracked: the 16 sidecars already tracked are still tracked. The licensed `research/candidate_datasets/NIFTY 50_5minute.csv` still exists and can no longer be staged by accident.
- **Stray root file `rc.integrations.kite --timeout-seconds 600`** (tracked, 17,499 bytes, 339 lines): it is the `less` pager's help screen, probably captured by a mistyped command, with no credential-like content. **Not removed. Removing it (`git rm`) needs owner approval.**
- **Second stray root file** (`ersjovinProjectsai_trading_desk`, D5 in the previous report): **no longer present** in the working tree or Git status. Nothing to do.
- **`.kite/`:** not opened. `.kite_instruments_*.tmp` count is 8 at start and end (expected 8).
- **SQLite sidecars:** during the programme, the tracked `data/historical_intelligence/historical_lab.sqlite-wal` (0 bytes in Git) and `-shm` were removed by SQLite itself on a clean close. The main database was not written (last write 21 Dec). The likely cause is a running app reading the database; test output never touches it. No data was lost. Restoring the tracked copies is optional and for the owner to decide. I did not restore them.

## 9. Test evidence (Phase 7)

All tests use `scripts\run_isolated_tests.py` (DSN withheld, protected paths and PostgreSQL blocked) with `QT_QPA_PLATFORM=offscreen`.

**Focused suites (new):**

| Suite | Tests | Result |
|---|---|---|
| `tests.test_rw_paper_oms_route` | 18 | OK |
| `tests.test_rw_auth_security` | 21 | OK |
| `tests.test_rw_compliance_engineering` | 19 | OK |
| **Combined run** | **58** | **OK (20.8 s)** |

**Consolidated regression** (all `tests/test_*.py`, one run):
- Ran **3,091** tests in 753.8 s (796 s wall clock): failures 34, errors 46, skipped 123. The previous baseline run had 3,033 tests.
- Failure lines: **80**, against **75** in the baseline. All 75 baseline entries are still present and none were resolved.
- **5 new entries, classified:**
  - **4 implementation-related, fixed after the run:**
    - `test_m4_0_broker_auth.test_callback_timeout`;
    - `test_rw_auth_security.test_wrong_state_and_root_path_never_store_a_session` (2 sub-tests);
    - `test_rw_auth_security.test_short_state_rejected`.
    - Cause: other suites delete `src.integrations.kite.*` from `sys.modules`, so the new `callback.py`'s `KiteCallbackError` and the helper's lazily imported one became different class objects. The helper then classified timeouts as `STORE_ERROR`.
    - Fix: `helper._error_code` now classifies by class name across the inheritance chain, as `auth_probe` already does.
    - Re-verified by running a module-purging suite first: `test_kite_live_market_data`, `test_kite_options_smoke`, `test_m4_0_broker_auth`, `test_m4_0_desktop_integration`, `test_rw_auth_security`, 105 tests. The only error was the pre-existing `test_kite_options_smoke.test_no_paper_service_or_journal_or_orders`, which is in the baseline.
  - **1 environment-dependent (flaky):** `test_ui_performance_optimisation.test_http_endpoint_cache_hit_under_10ms` (22.9 ms against a 10 ms limit under full-suite load). It passes in isolation (8/8). Its sibling timing test is already in the baseline.
- The full suite was **not** re-run after the class-name fix. The targeted reproduction above covers it.
- **Pre-existing failures** remain as in the baseline. Examples: `test_desk_ops_command` (3), `test_desk_ops_replay` (1), and PostgreSQL-dependent tests that the isolation blocks (environment-dependent).

**Existing tests changed** (intended behaviour change: disconnect now revokes remotely):
- `tests/test_m4_0_broker_auth.py`
- `tests/test_m4_0_desktop_integration.py`

## 10. Outstanding defects and limitations

1. **Not yet active:** redaction, safe engine errors and the helper environment allowlist need a UI and engine restart (owner approval).
2. **Unauthenticated local endpoints:** the engine on `127.0.0.1:8765` has no per-launch token (D1).
3. **`NIFTY_OPS_DSN` is still in the desktop process** (design change deferred).
4. **`load_dotenv` and the kite auth/storage modules sit inside the collector closure.** They were not modified, because changing them needs a scope review and a collector restart.
5. **`python -m src.integrations.kite verify`** still prints the full user id (an existing test expects it). Login output is masked.
6. **No production egress-IP lookup service.** The verifier fails closed until the owner configures one.
7. **No production market-data, margin or P&L providers** for a real-broker safety gate (carried over from M4.3).
8. **The algo-tag prefix can't be configured per deployment** on the OMS path (fixed at `QX` for reconciliation).
9. **The ACL on the existing `.kite/session.json` is unverified** (owner runs `scripts\protect_broker_session.py`).
10. **No off-host archive target.** Retention enforcement is report-only by design.
11. **Cancel-all never flattens positions,** and real-broker use is gated off.
12. **The flaky timing tests** in `test_ui_performance_optimisation` remain.

## 11. Owner actions

**Approvals needed before any activation**, each a separate decision:
- restart the UI and engine (activates section 4 fixes 4–6);
- wire `OmsPaperRoute` into `DeskRuntime` with a new OMS directory, an attestation key and signature, and a flat position, then restart the engine;
- run `scripts\protect_broker_session.py --apply`;
- delete the tracked stray file `rc.integrations.kite --timeout-seconds 600`;
- optionally restore the two `historical_lab` sidecars from Git.

**Compliance actions** (section 7):
- write to Zerodha about items 1, 4, 7, 8 and 9;
- make the eligibility judgement and give the undertaking (items 2 and 3);
- provision and register the static IP, then create the egress config file (item 5);
- record the manual emergency fallback (item 10);
- configure the off-host backup and run `archive_evidence` periodically (item 11).

**Design decisions:**
- move the desktop's PostgreSQL reads behind the engine (removes the DSN from the UI process);
- add a per-launch engine token;
- decide whether to accept a collector-closure change to remove `load_dotenv`.

## 12. Safety state (verified at close)

| Check | Result |
|---|---|
| Risk-config hash | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| `REAL_EXECUTION_AVAILABLE` / `order_mutation_enabled()` | False / False |
| `LIVE_BROKER_AUTH_ENABLED` / `broker_cancel_all_enabled()` | False / False |
| Engine `paper_engine_service` | PIDs 29916 / 24140 (unchanged, not restarted) |
| Supervisor `supervisor_cli` | PIDs 28120 / 30912 (unchanged, not restarted) |
| Desktop `qorvex_ui` | PIDs 25224 / 29228 (unchanged, not restarted) |
| Collector import closure | 98 modules, none modified |
| `.kite/` | Not opened; tmp count 8 |
| Broker contact | None: no login, verification, revocation or order |
| Production DB / migrations | None |
| Git | HEAD `31d672f`, nothing staged; 62 → 89 status entries, all additive edits or new files; nothing of the owner's discarded (`config/operator/ui_preferences.json` untouched) |

**Files changed in this programme:**
- **New:**
  - `src/broker_auth/callback.py`, `src/broker_auth/file_protection.py`
  - `src/compliance/egress_ip.py`, `src/compliance/estop_cli.py`
  - `src/execution/oms/paper_venue.py`, `src/execution/oms/paper_route.py`, `src/execution/oms/emergency.py`
  - `src/operations/log_redaction.py`, `src/operations/evidence_archive.py`
  - `scripts/protect_broker_session.py`
  - three `tests/test_rw_*.py` suites
  - this report
- **Modified:**
  - `.gitignore`
  - `src/broker_auth/{helper,controller,protocol,fixtures}.py`
  - `src/integrations/kite/cli.py`
  - `src/options_paper/service.py`, `src/options_engine/pipeline.py`
  - `src/desk_ops/{runtime,paper_engine_service,live_paper_app_server}.py`
  - `src/qorvex_ui/__main__.py`
  - `src/execution/{gates,execution_safety}.py`
  - `src/execution/oms/{service,model,reconciliation}.py`
  - `tests/test_m4_0_broker_auth.py`, `tests/test_m4_0_desktop_integration.py`

## 13. Readiness verdict

| Capability | Engineering | Operational |
|---|---|---|
| In-app Zerodha authentication | Complete, hardened, tested with fixtures | **Disabled** (`LIVE_BROKER_AUTH_ENABLED = False`); never exercised against Zerodha |
| PAPER through the OMS | Complete, tested | **Not activated**; production still uses the direct PAPER path |
| Security hardening | Complete | **Inactive until restart** |
| Static IP / tagging / rate / retention / emergency | Complete, tested | Depend on owner provisioning and Zerodha's written answers |
| Real execution | Gated off by design | **Not permitted**; blocked on section 7 items 1–5 and 9 |

**The remaining engineering programme is closed.** QORVEX is **not ready for live trading** and **not activated for
production PAPER via the OMS**. The next steps are owner decisions and external confirmations (section 11), not more
engineering. Work stops here as instructed.
