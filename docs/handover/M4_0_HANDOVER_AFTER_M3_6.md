# M4.0 handover after M3.6 (historical research frozen)

## 1. Research freeze

Historical research ends with M3.6. The frozen outputs are:

| Milestone | Run | Notes |
|---|---|---|
| M3.4 | `D-24e29d610df0` | Volatility model frozen for live use |
| M3.5 | See `docs/research/M3_5_FINDINGS_AND_ANSWERS.md` | PDH/PDL behaviour, live evidence pack `qorvex_live_evidence_v1.json` |
| M3.6 | `D-7a9c6cfede9d` (results hash `01a6df4a…5059`) | Opening direction: **no validated edge**; pack `qorvex_opening_direction_evidence_v1.json` (NOT ACTIVATED, `recommended_policy: null`) |

No further historical tuning is authorised. The rules for any new claim are:
- It needs forward data (after 2026-01-21), tested once with frozen parameters.
- Claims about 1-minute or 3-minute behaviour also need genuine, registered 1-minute data. See
  `docs/research/M3_6_FINDINGS_AND_ANSWERS.md` section 19.

## 2. M4.0 scope (unchanged; awaiting explicit approval)

M4.0 covers in-app Zerodha Kite authentication and market-data connection management. The full plan remains
`docs/handover/M4_0_KITE_IN_APP_CONNECTION_PLAN.md` (architecture, official Kite Connect v3 login flow, token
storage and 06:00 IST expiry, collector connection management, redacted diagnostics, duplicate-process prevention,
security checklist, synthetic test plan, acceptance criteria and activation boundaries). M3.6 adds no new M4.0
requirements beyond the operational prerequisites below.

## 3. Operational prerequisites found by the read-only inspection (not fixed; need approval)

M3.6 left these untouched, as instructed. M4.0 should address them first, because they make the connection state
misleading:

1. **Stale-evidence defect.** After the Kite session expires, the supervisor stays in `RECOVERY_WAITING_FOR_AUTH`.
   An in-memory simulation showed that renewing the token alone does not restart the collector, because the recovery
   check keeps reading stale evidence. Today a supervisor restart is needed. M4.0 must make recovery react to a fresh
   verified session. This involves the supervisor and needs restart approval.
2. **UI collector status is wrong.** The UI shows "COL RUNNING" while the collector is stopped (exit 13 on 22-Dec
   12:00:06). The cause is `_summarize_supervisor` in `boundary.py` (about lines 579–616), which derives the status
   from stale supervisor fields. M4.0's connection panel must use the authoritative process and heartbeat state.
3. **Alert spam.** The supervisor emits a `SESSION_EXPIRED` alert about every 5.9 s while waiting for authentication
   (about 3 MB per day). It needs de-duplication or back-off, which is a change to monitoring behaviour and needs
   approval.
4. **Data gap.** PostgreSQL has no bars for 22-Dec (the last bar is 21-Dec 15:29). Backfill policy after
   re-authentication is an M4.0 decision. No production writes were made in M3.6.
5. **Test-isolation gap (found by the M3.6 regression).** `tests/test_recovery_runtime_integration.py`
   (`test_08_to_15_session_renewal…`) refreshes the Kite instrument cache through the real `.kite/` path. Once the
   cached instruments are a day old, the test tries to rewrite them. The isolation guard blocks the rename and
   delete, so the test fails. However, the guard does not block temp-file creation, which left 8 stray
   `.kite/.kite_instruments_*.tmp` files. Fixing this needs owner approval to point the test's instrument cache at
   a temporary directory, extend the guard to block file creation, and remove the stray files. M4.0's instrument and token handling should take its paths from configuration so tests can redirect them.

## 4. Safety state at handover

- Real execution is unavailable (`REAL_EXECUTION_AVAILABLE = False`), `order_mutation_enabled()` is False, and the
  historical evidence gate is DISABLED.
- The risk configuration hash is unchanged (`7e8211f7…a16`).
- No processes were stopped or started. Kite authentication was not touched, and session files and logs were not
  read or modified.

## 5. Activation boundaries for M4.0 (each needs explicit approval)

Each of the following needs its own explicit approval:
- broker authentication changes;
- supervisor, collector, engine or UI restarts;
- edits to the collector's import closure;
- monitoring and recovery behaviour changes;
- migrations and production database writes;
- PAPER session activation;
- real execution, which stays disabled.

**Next step:** wait for explicit approval before implementing M4.0.
