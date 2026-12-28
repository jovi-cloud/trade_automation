# QORVEX M4.0 — Broker Connection Foundation: Closure Report

Status: **CLOSED (mocked/fixture scope only)**. Live broker authentication remains disabled
(`LIVE_BROKER_AUTH_ENABLED = False`); real execution remains disabled. M4.1/M4.2 not started.

---

## 1. Initial Git status and HEAD

| Item | Value |
|---|---|
| HEAD at start of closure | `17e380210d425196554ff99841e2c382a010d5a8` (`release: freeze L7 research question discovery and experimentation platform`), branch `master` |
| Working tree at start | 813 entries in `git status --short --untracked-files=all`, 0 staged; all 13 M4.0 files untracked; `src/qorvex_ui/main_window.py` untracked (pre-existing user work) |
| Event during closure (performed by the **owner**, not the agent) | Commit `31d672f` "first commit" (2026-12-23 12:59:46 +0530, 990 files, including all M4.0 files); branch renamed `master` → `main`; pushed to `origin/main` (`github.com/jovi-cloud/trade_automation`) |
| Final state | HEAD `31d672f88e27f21b57c8c3362cdbfd997231abe8`; only untracked entry: `research/candidate_datasets/NIFTY 50_5minute.csv` (licensed CSV — untracked before and after, **not** committed) |

The agent ran read-only Git commands only (no stage/commit/push/stash/reset/clean/restore).
A pre-edit copy of `main_window.py` was kept at `%TEMP%\m40c_main_window.pre.py`, and its diff at
`%TEMP%\m40c_main_window.diff`.

## 2. Files changed and why

| File | Change | Reason |
|---|---|---|
| `src/broker_auth/controller.py` | Added `CollectorStatus`, `ConnectivityOverview`, `compose_overview()` | Presents broker session, market data and collector as three independent statuses; Qt-free, secret-free |
| `src/qorvex_ui/broker_connection_panel.py` | Rewritten | Presentation-only panel: three status rows, masked account, expiry countdown, recovery guidance, supervisor notice, safe `shutdown()`; `BrokerConnectionScreen` host |
| `src/qorvex_ui/main_window.py` | **+32 / −0** (purely additive) | Registers the panel as an extra page, feeds the feed and collector rows from the engine snapshot, shuts the panel down on close |
| `tests/test_m4_0_desktop_integration.py` | New, 9 tests | Registration, mocked end-to-end workflow, failures, state distinction, independence, secret scans |
| `docs/m4/M4_0_BROKER_AUTH_ARCHITECTURE.md` | Updated | Components table; §5 (three independent rows); new §5a "Desktop integration"; activation step 4 done, step 5 notes a UI restart |
| `docs/m4/M4_0_CLOSURE_REPORT.md` | New | This report |

Unchanged: `src/broker_auth/{__init__,gates,models,protocol,helper,fixtures}.py`,
`tests/test_m4_0_broker_auth.py`, `docs/m4/M4_1_TO_M4_6_PLANS.md`. No risk config, gate, engine,
supervisor or collector-closure module was touched.

## 3. Desktop integration details

- Follows the existing `HISTORICAL_LAB_SECTION` pattern: an extra section **outside**
  `NAV_SECTIONS`, so `NAV_SECTIONS` stays at 10. A "BROKER" nav label plus a
  "⇄ Broker Connection" `TopNavTab` sits after Historical Lab, and the panel's screen is registered
  in `_screens` and the stacked widget.
- New optional constructor argument `broker_auth_controller: AuthController | None`. The default is
  `AuthController(SubprocessHelperLauncher())`, which is gated by `LIVE_BROKER_AUTH_ENABLED=False`.
- **No auth at startup:** building the panel never launches the helper. Saved preferences fall back
  to Dashboard for unknown sections, so the broker page never auto-opens. A test patches
  `subprocess.Popen` and proves no process is spawned at startup or on navigation.
- `_update_broker_panel_context(snap)` runs in `_apply_cycle_bundle` after `_update_header_pills`.
  It maps the existing snapshot fields as follows, re-rendering only when a value changes:
  - `feed_overall_state` and `feed_status_display` go to the market-data row;
  - `collector_process_state` and `supervisor_state` go to the collector row.
- `closeEvent` calls `broker_panel.shutdown()`, which stops the pump timer and cancels an in-flight
  helper.
- No trading logic in the UI. The panel does not write to the engine or the database, and it never
  holds the API secret; that is loaded only inside the helper subprocess.
- The running desktop UI (PIDs 5820/22580) was **not** restarted. It will show the page only after
  an owner-approved UI restart.

## 4. Mocked workflow evidence

All tests use fixture mode: a fake KiteConnect plus a fake browser driving the real localhost
callback, with temp-only stores. No real credentials, browser login or 2FA were used.

| Scenario | Evidence (test in `test_m4_0_desktop_integration.py`) |
|---|---|
| Full flow through the main window | refresh → connect → status → verify → disconnect; account shown masked (`ZX**76`); expiry displayed as `…T06:00:00+05:30 (in Xh YYm)`; disconnect states the token is "not revoked" server-side |
| Declined confirmation | Nothing launched |
| Six failure scenarios | Each shows its exact recovery guidance; nothing stored |
| State distinction | Expired (`EXPIRED`), offline (`SESSION STORED`), verified (`CONNECTED`), broker-rejected (`EXPIRED`), corrupt store (`FAILED`) all render distinctly |
| Independence | Auth, market data and collector rows change independently under `SimpleNamespace` snapshots; market data is not derived from auth, and the collector is independent of both |
| Shutdown | Closing the window terminates an in-flight login helper |
| Live gate default | Default controller refuses live operations; buttons stay disabled while live is off |

## 5. Focused and full regression, with baseline comparison

Run via `scripts\run_isolated_tests.py` (DSN withheld, protected paths and PostgreSQL blocked),
`QT_QPA_PLATFORM=offscreen`.

| Suite | Tests | Failures | Errors | Skipped | Result |
|---|---|---|---|---|---|
| Focused M4.0 (`test_m4_0_broker_auth` 35 + `test_m4_0_desktop_integration` 9) | 44 | 0 | 0 | 0 | OK (89.5 s); the only stderr is the expected argparse "invalid choice: 'bogus'" line from a negative test |
| Desktop UI (20 modules) | 445 | 4 | 1 | 3 | All 5 are in the M3.7 baseline |
| Full regression (`%TEMP%\m40c_regression.log`) | 2846 | 30 | 45 | 123 | 1412.5 s |
| M3.7 baseline (`%TEMP%\m37_regression.log`) | 2802 | 29 | 45 | 123 | — |

**Baseline comparison:** the full run has 44 more tests, all M4.0, all passing. No baseline failure
disappeared or changed category. There is exactly **one** failure not in the baseline:

- `test_p5_1…test_03_emergency_stop_shared_across_processes_and_concurrent_activation` failed with
  `AssertionError: None != 0`: a spawned child did not exit within 10 s under full-suite load.
  - This module does not import any M4.0 code.
  - It passed 6/6 twice when run in isolation.
  - **Classification: environment-dependent timing, not caused by M4.0.**

Baseline UI failures, all pre-existing:
- `test_07_unified_decision_state_across_screens_and_historical_distinction`
- `test_required_historical_evidence_must_be_validated`
- `test_settled_inputs_and_gates_qualify`
- `test_11_page04_positions_orders_six_zones_filtering_and_selection`
- `test_04_ipc_and_ui_dashboard_and_market_intelligence_render`

**Disclosure:** the full regression from the previous M4.0 turn never finished. Its log stopped at
`test_m3_3_discovery` with no summary, and the process was gone. It was reported at the time as
"running". The numbers above come from a fresh, complete run.

Warnings: the focused run emitted only the expected argparse stderr line. Warnings were not tallied
separately for the UI or full runs; no warning caused a test failure.

## 6. Security and masking verification

- The tests scan for the fixture secrets, the API key and the full user id across:
  - every UI label, button text and tooltip;
  - all root-logger records;
  - snapshot reprs.

  None appear anywhere.
- The helper protocol applies a whitelist plus a secret scan to every JSON line; it is covered by
  `test_m4_0_broker_auth`.
- The API secret is loaded only in the helper subprocess. The UI and `AuthController` never receive
  it.
- **Read-only exposure scan of the owner's pushed commit `31d672f`** (prints names and counts only,
  never values):
  - `.env.example`: `KITE_API_KEY` and `KITE_API_SECRET` are placeholders or empty.
  - No `.env`, `.kite/` content or `session.json` is tracked.
  - Secret-like assignments (`KITE_API_SECRET|KITE_API_KEY|api_secret|access_token = <16+ chars>`)
    in tracked non-test files: **none**.
  - Licensed historical CSV: **not** committed (still untracked).
  - Tracked SQLite sidecars: 9 `*-wal` files, all **0 bytes**, and 9 `*-shm` files, all one
    identical 32 KB index blob. They contain no data rows, but they should not be tracked.
  - Tracked `data/historical_intelligence/live_evidence/*.json` (4 files, about 2.2 MB): these are
    derived market-evidence datasets. Searching them for `user_id`, `account`, `access_token`,
    `api_key`, `email` and `client_id` found no matches. The owner should confirm that publishing
    derived market data is acceptable under the data licence if the repository is public.

Known limitations, carried forward and not introduced by the closure:
- On Windows, the token-file ACL is not hardened beyond user-profile permissions.
- Kite offers no server-side revoke on disconnect; this is stated in the UI.
- Test isolation blocks writes to protected paths but allows reads.
- The UI import chain already loads `kite` modules for existing screens.

## 7. Safety gates and risk hash

Verified after the full regression with separate commands:

| Check | Value |
|---|---|
| Risk config SHA-256 | `7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16` (unchanged) |
| Execution gate | DISABLED |
| `REAL_EXECUTION_AVAILABLE` | `False` |
| `order_mutation_enabled()` | `False` |
| `LIVE_BROKER_AUTH_ENABLED` | `False` |
| Engine PIDs | 24140 / 29916 (started 21-12-2026 10:21:38), unchanged |
| Supervisor PIDs | 28120 / 30912 (started 21-12-2026 10:36:02), unchanged |
| Desktop UI PIDs | 5820 / 22580 (started 23-12-2026 00:38:36), unchanged |
| `.kite/.kite_instruments_*.tmp` count | 8 (untouched) |
| Orders placed/modified/cancelled | None |
| Production DB access/migrations | None |
| Real Kite auth/token verification | None |
| Collector import closure | Not modified |

## 8. Outstanding issues and external dependencies

1. **UI restart needed** (owner approval) before the running desktop shows the Broker Connection page.
2. **Live auth activation** needs separate owner approval. That means flipping
   `LIVE_BROKER_AUTH_ENABLED` and providing a real API key and secret in the helper environment.
   Kite redirect URL registration must match the localhost callback.
3. **Repository hygiene, owner action:**
   - untrack the empty SQLite `*-wal`/`*-shm` sidecars and add them to `.gitignore`;
   - confirm the licensing status of the tracked `live_evidence/*.json` if the repo is public.

   The agent made no Git changes.
4. **Timing flake** in the `test_p5_1` emergency-stop multiprocess test under full-suite load. Raising
   its child-exit timeout should be considered under a separate scope.
5. Pre-existing baseline failures: 29 failures and 45 errors, unchanged from M3.7.
6. Windows token-file ACL hardening and the lack of server-side revoke, as in §6.

## 9. Acceptance criteria

| Criterion | Result |
|---|---|
| Panel registered and visible in `QorvexMainWindow` | PASS |
| Existing pages still work (`NAV_SECTIONS` intact, UI suite = baseline) | PASS |
| No auth started at startup or on navigation | PASS |
| Mocked workflow passes (connect/verify/disconnect/failures/states) | PASS |
| Broker session, market data and collector independence | PASS |
| Masking and protocol secret checks | PASS |
| Results documented | PASS (this report) |
| No new unexplained failures | PASS (one new timing failure, classified as environment-dependent, not M4.0-related) |
| Gates and risk hash unchanged | PASS |
| User work preserved (no destructive Git, `main_window.py` edits additive only) | PASS |

## 10. Recommended next milestone

**M4.1 — Live session wiring readiness** (see `M4_1_TO_M4_6_PLANS.md`). It needs, first:
- explicit owner authorisation;
- a scope review of the collector import closure, because the supervisor restarts the collector from
  on-disk code.

Separately, the owner may approve a desktop UI restart to expose the panel, and later a controlled
activation of live broker authentication. Real execution stays out of scope until its own gated
milestone.

**M4.0 closure stops here. M4.1/M4.2 have not been started.**
