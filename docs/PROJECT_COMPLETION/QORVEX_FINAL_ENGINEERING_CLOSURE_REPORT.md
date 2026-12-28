# QORVEX — Final Engineering Closure Report

**Status of this document:** INTERIM. Phases A–D are complete. Phases E (post-restart verification) and
F (PAPER OMS validation and activation) are **pending the owner's manual restart** and will be added to this file.
**Branch / HEAD:** `main` / `31d672f` (nothing staged, committed, stashed or reset)

Classification labels used: **Implemented and verified**, **Implemented but not activated**,
**Pending owner approval**, **Externally dependent**, **Deferred**.

## 1. Executive summary

- **Post-fix regression:** clean against the baseline. 74 failure lines against 75 in the baseline, with **zero new failures**. The four failures attributed to the previous programme are resolved. *Implemented and verified.*
- **Timing test** `test_http_endpoint_cache_hit_under_10ms`: classified as **environment-dependent (flaky)**, not a regression. *Verified.*
- **Session-file protection:** applied and verified. The file is restricted to the owner account, with contents untouched. *Implemented and verified.*
- **Housekeeping:** the historical database is intact and restoring its side files is unnecessary. The stray file is harmless; deletion is *pending owner approval*.
- **Manual restart:** *pending the owner*. Phases E and F follow it.
- **Safety:** all four execution/broker switches are False; the risk hash, collector closure and processes are unchanged.

## 2. Regression comparison

All runs used `scripts\run_isolated_tests.py` (DSN withheld, protected paths blocked) with `QT_QPA_PLATFORM=offscreen`, over every `tests/test_*.py` module in the same alphabetical order as the previous run.

| Run | Tests | Failures | Errors | Skipped | Failure lines | Runtime |
|---|---|---|---|---|---|---|
| Baseline (`qc_full_failures.txt`) | — | — | — | — | 75 | — |
| Previous programme (`rw_full_failures.txt`) | 3,091 | 34 | 46 | 123 | 80 | 753.8 s |
| **This closure (`fc_full_failures.txt`)** | **3,091** | **29** | **45** | **123** | **74** | 1,090.6 s (1,138 s wall clock) |

- **New compared with the baseline:** none.
- **Resolved compared with the previous run:**
  - `test_m4_0_broker_auth.test_callback_timeout`;
  - `test_rw_auth_security.test_wrong_state_and_root_path_never_store_a_session` (2 sub-tests);
  - `test_rw_auth_security.test_short_state_rejected`.
  - These are the four attributed failures, fixed by class-name error classification. Both timing tests also passed in this run.
- **Resolved compared with the baseline:** `test_large_file_tail_read_incomplete_leading_chunk_and_truncation_rotation`, a timing test that passed this time. That is not a fix, just run-to-run variance.
- **Remaining 74 lines:** all pre-existing. For example `test_desk_ops_command` (3) and `test_desk_ops_replay` (1). PostgreSQL-dependent tests fail because the isolation runner withholds the DSN (environment-dependent). The runner blocked 31 protected-path attempts, the same number as the previous run, and all were contained.
- **Interrupted attempt:** the first attempt at this run stopped at `test_m3_5_*` when its host shell was torn down by a workspace-path change. It produced no result and was fully re-run.

## 3. Timing-test findings

`tests/test_ui_performance_optimisation.py::EngineCacheTests::test_http_endpoint_cache_hit_under_10ms`

- **What it measures:** wall-clock time of a full localhost HTTP round trip, including TCP connect, thread-per-request server dispatch and urllib. It asserts under 10 ms on a cache hit.
- **Cache correctness:** `bars_calls == 2`, `dec_calls == 1` and `intel_calls == 1` are asserted **before** the timing check. In every observed failure, the assertion that failed was the timing one, so the cache was serving hits correctly.
- **Repetition evidence** (single test, isolated runner):
  - while the full regression was loading the machine: 14/15 passed (one failure at 15.8 ms);
  - on an idle machine: 13/15 passed (12.9 ms and 20.6 ms);
  - in the post-fix full run: passed;
  - in the previous full run: failed at 22.9 ms.
- **Code path:** the cached path wasn't modified in either programme. `_safe_refusal` only affects error responses.
- **Classification:** environment-dependent (flaky); Windows scheduling and socket jitter around a strict absolute limit. **The assertion was not weakened, extended or skipped.**
- **Recommendation (deferred):** if the owner wants a stable signal, measure in-process cache latency or take the median of N requests. That is a test-design change, so it is not made here.

## 4. Session-file protection evidence

**Script reviewed:** `scripts\protect_broker_session.py` → `src/broker_auth/file_protection.py`. It calls only `whoami /user` and `icacls`, and never opens, reads, prints, moves or rewrites the file.

- **Effect of `--apply`:**
  - removes inheritance;
  - grants Full Control to the current user's SID only;
  - removes every other entry.
  - Rollback: `icacls .kite\session.json /reset`.
- **Run with `--path .kite\session.json`.** The token-store path is fixed in code, not environment-configurable, so this also avoids loading API credentials just to resolve the path.
- **Safety preconditions checked:**
  - All QORVEX processes run as `LAPTOP-F9539BIB\jovin`, the same account as the new sole entry: engine 29916/24140, supervisor 28120/30912, UI 25224/29228.
  - The token store's save path (`tempfile.mkstemp` → `os.replace`, inside the collector closure and not modified) still works: the owner keeps Full Control, which includes delete and replace.

| | Before | After `--apply` |
|---|---|---|
| Status | NOT_PROTECTED (3 entries, 3 inherited, 2 other principals) | **PROTECTED** (owner-only ACL, inheritance removed) |
| Entries | `NT AUTHORITY\SYSTEM` Full (inherited); `BUILTIN\Administrators` Full (inherited); `LAPTOP-F9539BIB\jovin` Full (inherited) | `LAPTOP-F9539BIB\jovin` FullControl (explicit) |
| Inheritance protected | False | True; owner `LAPTOP-F9539BIB\jovin` |
| Size / last write | 220 bytes / 2026-12-21 10:34:02 | 220 bytes / 2026-12-21 10:34:02 (**unchanged**) |

- **Contents:** never read, hashed or printed. Size and last-write time are the evidence that nothing changed.
- **Limitation:** a save through the legacy store path, outside the desktop helper and `secure_login`, would replace the file with a new one carrying inherited permissions. Both the helper and `secure_login` re-apply protection after saving.

**Classification:** Implemented and verified.

## 5. Database housekeeping findings

**`data/historical_intelligence/historical_lab.sqlite`**
- The main file is **not tracked** by Git (`*.sqlite` is ignored).
- Header valid; WAL journal mode.
- `PRAGMA integrity_check` = **ok**: 7 tables, 7,480 pages, last written 2026-12-21. Opened with `immutable=1`, so no side files were created.
- Its `-wal` and `-shm` files were committed only in `31d672f` ("first commit"). The committed WAL was **0 bytes** (no unapplied transactions), and the SHM is a rebuildable index.
- **Finding:** restoration is **not necessary**. SQLite removed the empty side files on a clean close, and no data was lost.
- The two `D` entries remain in Git status. Making Git match, by restoring or untracking them, is an owner choice; I did neither.
- **Classification:** pending owner approval (cosmetic Git state only).

**Stray root file `rc.integrations.kite --timeout-seconds 600`**
- Exists, is tracked, and is unchanged from HEAD.
- 17,499 bytes, 339 lines: the `less` pager's "SUMMARY OF LESS COMMANDS" help screen.
- No credential-like key/value pairs, no long token strings, and no mention of Kite or Zerodha.
- **Deleted with owner approval** (24 Dec). It now shows as ` D` (unstaged) in Git. No other file was removed.

**Owner decision on the `historical_lab` side files:** leave as is. No restore and no untracking.

**Git hygiene**
- `.gitignore` rules `*-wal`, `*-shm`, `*-journal` and `research/**/*.csv` were verified with `git check-ignore --no-index`. The licensed `NIFTY 50_5minute.csv` is ignored and still present.
- All existing modifications and untracked files were preserved. **Implemented and verified.**

## 6. Git status before and after

| Point | Entries | Staged | Difference |
|---|---|---|---|
| Start of this task (`fc_git_before.txt`) | 90 | 0 | Previous programme's 89 entries plus its closure report |
| Pre-restart (`fc_git_prerestart.txt`) | 90 | 0 | **None** |

After the owner-approved deletion, Git shows one more entry, ` D "rc.integrations.kite --timeout-seconds 600"`, and this report appears as one new untracked file. The ACL change isn't visible to Git.

## 7. Manual restart verification

**Pending.** The restart is needed because these fixes run inside the UI and engine processes, which are still running the code loaded on 21 Dec (engine and supervisor) and 23 Dec 23:49 (UI):
- global log redaction (`install_log_redaction()` at start-up in both processes);
- safe engine error responses (`live_paper_app_server._safe_refusal`);
- the login-helper environment allowlist (`controller.helper_environment`, used when the UI launches the helper).

**Pre-restart health:**
- **Engine** 29916/24140: `/api/health` reports `OK`, `app_state=IDLE`, `real_execution_available=false`, `order_mutation_enabled=false`.
- **Supervisor** 28120/30912: running.
- **UI** 25224/29228: running.
- **Collector:** not running. It last exited on 2026-12-22 at 12:00 with exit code 13 (`reconnect_exhausted`, `shutdown_unclean`, `session_expired: true`). The monitor repeats CRITICAL "Kite session expired or invalid; manual renewal required". **Market data needs the owner's manual Zerodha login.** This is unrelated to the restart, and I will not perform it.
- **Databases:**
  - `paper_session.sqlite`: `quick_check=ok`, 8 tables.
  - `compliance_audit.sqlite`: `quick_check=ok`, WAL mode, 3 tables (both opened read-only).
  - `historical_lab.sqlite`: integrity `ok`.

The supervisor and collector are **not** part of the requested restart. Only the QORVEX app (UI plus engine) is.

**Why closing the window alone is not enough:**
- By design, closing the QORVEX window never stops the independent PAPER engine. Both `LocalDeskEngineBoundary.notify_ui_closing` and `RemoteDeskEngineBoundary.notify_ui_closing` only disconnect listeners.
- `scripts\launch_nifty_desktop.ps1` reuses any healthy engine it finds.
- So a window close and reopen would activate only the UI-side fixes. The engine's log redaction and safe error responses would stay inactive.

**Owner's manual restart procedure:**
1. In PowerShell from the project root, run `scripts\stop_nifty_paper_engine.ps1`. It posts to the engine's own graceful `/api/shutdown`.
   - Pre-check: engine `IDLE`, no open position, `admits_allowed=False`, `orders_placed=0`, broker execution disabled. Stopping is safe.
2. Close the QORVEX window normally.
3. Run `scripts\launch_nifty_desktop.ps1`. It starts a fresh engine on 127.0.0.1:8765, then the UI.
4. Leave the supervisor (28120/30912) running and do not touch the collector.

## 8. Security verification

Post-restart checks pending (Phase E).

## 9. PAPER OMS architecture and lifecycle evidence

Pending (Phase F). The production PAPER route has not been changed.

## 10. End-to-end test results

Pending (Phase F).

## 11. Reconciliation and audit evidence

Pending (Phase F).

## 12. Safety switch and risk-hash verification (pre-restart)

| Check | Result |
|---|---|
| `REAL_EXECUTION_AVAILABLE` | False |
| `order_mutation_enabled()` | False |
| `LIVE_BROKER_AUTH_ENABLED` | False |
| `broker_cancel_all_enabled()` | False |
| Risk-config hash | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| Collector import closure | 98 modules, none modified |
| `.kite/` | Only the session file ACL changed (approved Phase B); no contents accessed; tmp count 8 |
| Processes | Unchanged; none restarted or terminated by the agent |

## 13. Remaining blockers and owner decisions

| Item | Classification |
|---|---|
| Manually restart the QORVEX app | Pending owner action |
| Delete the stray file `rc.integrations.kite --timeout-seconds 600` | Done with owner approval (unstaged deletion) |
| `historical_lab` side files | Owner decided: leave as is |
| Manual Zerodha login to restore the collector's market data | Externally dependent (owner action) |
| Activate the PAPER OMS route in production | Pending owner approval (after Phase F) |
| Per-launch engine token; moving PostgreSQL reads (and the DSN) out of the UI process | Deferred |
| Timing-test redesign | Deferred |
| Zerodha written confirmations, static IP, eligibility (closure report §7) | Externally dependent |
