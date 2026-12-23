# ROADMAP AND OPEN BLOCKERS

Built from the repository documents and code. Where the roadmap is incomplete or contradictory, the issue is named explicitly. Nothing here renames existing milestone identifiers.

Companion files: `CURSOR_START_HERE.md`, `IMPLEMENTATION_INVENTORY.md`, `ENGINEERING_DECISIONS.md`.

## 1. Completed and closed work (as documented)

| Milestone | Status | Basis | Verification |
|---|---|---|---|
| L4 to L7 freezes | Frozen, commits `bf89b0b`, `d679a4b`, `4502356`, `17e3802` | `docs/release/` freeze reports | Git history shows these commits. Work after L7 is untracked. |
| L8 (research programme) | Formally closed (L8.13) | `docs/research/L8_13_FINAL_PROGRAMME_SYNTHESIS_AND_CLOSURE.md` | Documented, not re-verified |
| L9 (strategy hypothesis and backtesting) | Formally closed (L9.5). No strategy approved for live execution. | `docs/research/L9_FINAL_PROGRAMME_CLOSURE.md` | Documented, not re-verified |
| L12.1 NIFTY index live feed readiness | Code review complete; 15-minute data-only smoke test completed by the user | `docs/research/L12_1_KITE_LIVE_FEED_ACTIVATION_READINESS.md` section 7 | Real-data |
| L12.2 S0 probe | Probe implemented; 10-minute live market run COMPLETE on 2026-12-14 | `docs/research/L12_2_S0_RUNBOOK.md` section 11 | Real-data |
| G1 evidence integrity | Fields and verifier implemented and tested offline | Runbook section 12, design section 14 | Fixture tests |

## 2. Not closed

### L10: NOT READY FOR FORMAL CLOSURE

From `docs/research/L10_FINAL_CLOSURE_ASSESSMENT.md`. The four closure blockers:

1. **Unresolved production connection attempts.** Two incidents in the L10.4.5 reports (sections 15.8 and 16.9) have no confirmed outcome.
2. **No database identity enforcement in operational CLIs.** The `paper_test` guard exists only in tests. Production CLI paths take their target from `.env`.
3. **Nothing from L10 is committed.** Accepted L10.2–L10.4.5 code is in untracked files. A closure freeze needs a commit or tag decision.
4. **Calendar sources.** The working tree has 53 VERIFIED entries and includes 2026-12-25 as a Christmas holiday. Committed HEAD does not include that date. Official source URLs remain unresolved where they are not established. 2027 coverage remains unverified. See `IMPLEMENTATION_INVENTORY.md` section 6.

**Owner decision needed:** commit or tag strategy for the untracked work. This is not a development task.

## 3. Immediate next milestone: L12.2 G1 live verification

| Field | Content |
|---|---|
| Milestone | L12.2 G1 live verification (10-minute run) |
| Objective | Verify that the G1 fields (receipt time per packet, exact token lists, quote assessment) are produced by a real live run, and that the verifier reproduces them from saved files. |
| Current status | Code, tests and documentation complete (fixture-verified). Live run **approved conditionally, not executed.** |
| Dependencies | Clock synchronised to within 1 second (`w32tm`). Open NSE session and trading day. Valid daily Kite login. Explicit chat approval for the exact command. |
| Deliverable | A new evidence folder `.kite/s0/run_<STAMP>_market` and a verifier report. |
| Acceptance criteria | See section 3.1. |
| Blockers | Market-day and session availability. Daily login. Approval. |
| Risks | Market hours; receipt times are batch-level (accepted); the S0-9 check covers only the latest quote per contract (A) and does not reach C. |
| Stop condition | Any preflight failure. Any non-COMPLETE or non-DEGRADED outcome that is not explained. Any credential or session exposure. Any database connection. |

### 3.1 Acceptance criteria for G1 live evidence

1. Outcome COMPLETE or DEGRADED. S0-12 PASS, close code 1000.
2. Every packet (index and option) has a timezone-aware `received_at` and an `exchange_timestamp_ist`.
3. `received_at` is non-decreasing in file order and not later than `assessment_time`. Equal timestamps within a batch are expected.
4. `exchange_timestamp_ist` equals the raw exchange time with the IST tag.
5. Option token list has 42 entries, equal to the observed option packets and to the CE and PE contracts within ATM ±10, for one expiry.
6. Probe verdicts reproduced from the files (`probe_verdicts_reproduced` true, no mismatches). Latest packet per token is the one used.
7. Quote ages recomputed by hand match the saved ages to within 1 ms.
8. Evidence files exactly as expected, inside the run folder.
9. Verifier sections A and B reported separately. B is labelled packet silence. C reported as NOT EVIDENCED.

These criteria verify G1 only. They do not establish full S0 acceptance.

### 3.2 Preflight (read-only unless marked)

1. NSE trading day confirmed on the official holidays page. Session open. Enough time before 15:30 IST. For 10 minutes, start by about 15:10 IST.
2. `w32tm /query /status` shows a sync time today. Read-only SNTP offset within ±1 s.
3. Git state recorded. Probe and verifier unchanged since acceptance. `.kite/s0` lists only the earlier runs.
4. Safe suite passes: `./.venv/Scripts/python.exe -B -m unittest tests.test_s0_probe tests.test_s0_evidence_verify`.
5. **Contacts Kite:** `./.venv/Scripts/python.exe -B -m src.integrations.kite --verify-only`. Requires approval. Do not share output.
6. Explicit chat approval for the exact capture command.

Capture (after approval): `./.venv/Scripts/python.exe -B -m src.integrations.kite.s0_probe --phase market --minutes 10`

Verify: `./.venv/Scripts/python.exe -B scripts/s0_evidence_verify.py .kite\s0\run_<STAMP>_market`

## 4. Remaining L12.2 S0 gates (from runbook section 11.6)

| Gate | Work | Notes |
|---|---|---|
| G2 | Decide whether post-anchor index ticks need validation | Design decision. Currently 2,380 later index ticks are labelled `ANCHORED_EARLIER` and not re-validated. |
| G3 | Negative paths live: index timeout, stale index tick, ATM-missing fail-closed, book rejection | Currently covered by fixtures only. Live tests need approval. |
| G4 | Run the 15-minute default, or accept the 10-minute run in writing | The 10-minute run was approved; the runbook default is 15. |
| G5 | E3 batch ceiling above 43 tokens; E5 token lifetime | Only 43 tokens tested live. |
| G6 | Calendar provenance | Working tree includes 2026-12-25 as Christmas. Committed HEAD does not. Source URLs remain unresolved where not established. 2027 coverage remains unverified. |

Probe change for C (continuous stale-state monitoring): **not required** for the current decision. Needs a separate approved change if C is ever required as a gate.

## 5. Options ingestion stages S1–S10

| Stage | Objective | Current status | Dependencies | Deliverable | Acceptance criteria | Blockers | Risks | Stop condition |
|---|---|---|---|---|---|---|---|---|
| S0 | Confirm E2 and E3; record a full-mode sample | Probe and live run done. Full acceptance not claimed. | G1, G2–G6 | Runbook sign-off | Design S0 criteria (design section 9.4) met | G1 live run; G2–G6 | Live-only behaviour unverified | Any unresolved gate |
| S1 | NFO master fetch, daily cache, validation | Partial (probe only) | S0 | Production module with cache | Fake-master tests pass; live refresh reports NIFTY CE and PE counts per expiry | E1 permissions (partly observed in the S0 run) | Master permissions | Permissions not granted |
| S2 | Contract identification and selection (pure) | Partial (probe logic) | O1 and O2 resolved | Production pure module | Excludes BANKNIFTY, FINNIFTY, stock underlyings. Step derived, not hardcoded. Deterministic. | None once S1 done | Divergence from probe logic | Owner parameters undecided |
| S3 | Tick model with depth and OI, default None | Missing | None | Extended `LiveTick` | Existing `test_kite_ticks_and_quality` passes unchanged | None | Breaking NIFTY tests | Any existing NIFTY test changes |
| S4 | Multi-token subscription manager; resubscribe on reconnect; limits fail closed | Missing | E3, U2, O5 | Subscription manager | Fake ticker: batches, resubscription, limit refusal | O5 (rebalance threshold); E3 | Limit or reconnect behaviour | Limit unknown |
| S5 | Option quote validation, duplicates, out-of-order, staleness | Missing in production | O3 (resolved as 15 s, configurable) | Validator with counters | Each rejection case has a reason and counter | None | Admission of bad data | Bound not configurable |
| S6 | Options candles 1m and 5m | Missing | S3, S5 | Candle builder for options | Replay of recorded packets gives expected candles | Memory bound unset | Memory | Memory bound unset |
| S7 | `KiteOptionsFeed` adapter to `OptionsChainSnapshot` | **Done (M12.2)** | O4 resolved | Working adapter over `OptionsLiveFeed` | Mocked desk/snapshot tests pass; `status()` UNKNOWN on incomplete/invalid | Live market-hours chain validation still open | Desk continuous with snapshot | Live quotes not yet proven in market hours |
| S8 | Per-token gap reconciliation for options | Missing | E4 | Reconciler for options | Gap after simulated disconnect detected; admission blocked until reconciled | **E4 historical data** | Missed gaps | E4 unverified |
| S9 | 15-minute live data-only options smoke test | Not started | S0–S8 gaps closed | Smoke-test report | Quote receipt per contract, depth present, no crossed books, stale count recorded, clean shutdown | E5 token lifetime; all earlier gates | Live-only | Any gap in S0–S8 |
| S10 | Option candle persistence | Not started | Separate approval | Persistence | Only to an approved non-production target | **O6 persistence target** | Production writes | O6 undecided. `trading_desk` excluded. |

Design sequence (`L12_2_OPTIONS_INGESTION_DESIGN.md` section 6): decide O1–O4 before S2 and S7; run S0; build S1–S7 offline; run S9; treat S8 and S10 separately.

## 6. Owner decisions and external items

| ID | Item | Needed before | Status |
|---|---|---|---|
| O1 | Strike window | S2 | **Resolved** (ATM ±10, CE and PE, 42 contracts) |
| O2 | Expiry policy | S2 | **Resolved** (nearest valid, non-expired, one expiry, fail closed) |
| O3 | Maximum quote age | S5 | **Resolved** as 15 s, configurable |
| O4 | Contract multiplier | S7 | **Resolved (M12.2):** NIFTY options multiplier = `Decimal("1")`; quantity = lots × lot_size; lot_size/tick_size from Kite NFO; never apply lot size again via multiplier |
| O5 | Rebalance threshold | S4 | **Open** |
| O6 | Live persistence target | S10 | **Open.** `trading_desk` excluded. |
| E1 | NFO and full-mode permissions | S1 | Partly observed in the 10-minute S0 run (packets received in full mode for all 42). Confirm for production. |
| E2 | Full-mode packet contents | S0 | Partly observed: five levels per side, OI, exchange timestamp present in the 10-minute run. |
| E3 | Subscribe batch size | S4 | Only 43 tokens tested live. Open. |
| E4 | Historical options data | S8 | **Unverified** |
| E5 | Daily token lifetime | S9 | Open. Daily login required. |
| B7 | Calendar 2027 UNKNOWN | Reconciliation for 2027 | **Open** |
| U2 | Subscribe batch size and reconnect backoff | S4 | Engineering parameters |

## 7. Operational limitations

- **Daily login:** Kite needs a manual browser login each day. Do not automate or script this.
- **Market hours:** live runs only inside the NSE regular session, with a synchronised clock.
- **Desk not live:** no runtime entry point with live feeds for autonomous trading (B6). `KiteOptionsFeed.snapshot` is enabled against an injected `OptionsLiveFeed` (S7/M12.2) but live market-hours validation remains open.
- **Test gating:** full suite not safe to run until database tests are gated (see section 8).
- **Git:** most accepted work is untracked (L10 blocker 3).

## 8. Issues found by the handover audit

These are not in the existing roadmap. They should be added as blockers, by the owner's decision.

1. **Database test gating.** Several tests use `get_connection()`, which reads `.env` and targets production `trading_desk`. Reachability on the machine is unknown. Fix: gate these tests on `paper_test` only, or remove the `.env` load from `connection.py` for test runs. **Not changed in this audit.**
2. **`.env` load on import.** `connection.py` calls `load_dotenv` at import time. This is the root of item 1.
3. **No dependency declaration.** No requirements, pyproject or lock file. Environment cannot be recreated from the repository.
4. **No top-level README.**
5. **Two unexplained files** in the repository root, dated 9 December, with unusual names (`ersjovinProjectsai_trading_desk>` and `rc.integrations.kite --timeout-seconds 600`). Review and decide.
6. **Calendar provenance.** The working tree includes the 2026-12-25 Christmas holiday. Committed HEAD does not. Source URLs remain unresolved where an official URL is not established, and 2027 coverage remains unverified. The 2026-12-14 statement that December 2026 was missing was incorrect for the working tree.
7. **Migration numbering.** No 001 file; two migration directories with overlapping numbers. Confirm the intended order.
8. **Stale duplicate test files** at the top level of the repository (`test_agent_runs.py`, `test_connection_module.py`, `test_db_connection.py`). Not inspected. Check whether they connect to a database before running anything.
9. **Calendar and commit state.** `config/nse_calendar.json` is modified and uncommitted.
10. **Duplicate definitions in the S0 probe.** `fetch_nfo_master`, `CaptureResult`, `index_tick_verdict` and `_live_anchor_record` are each defined twice in `src/integrations/kite/s0_probe.py`, from an earlier splice. The copies are identical, so behaviour is unchanged. Cleanup needs approval, and the probe is not to be modified without it.

## Revision 2026-12-15

The 2026-12-14 statements that December 2026 had no calendar entries, and that 25-Dec-2026 was missing from the file, were incorrect for the working tree. Blocker 4, gate G6, and audit item 6 now state the four separate facts in `IMPLEMENTATION_INVENTORY.md` section 6. `config/nse_calendar.json` was not edited for this correction.
