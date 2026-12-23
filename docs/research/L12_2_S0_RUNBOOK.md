# L12.2 S0 Runbook — NIFTY Options Feasibility (data only)

Status: **preparation only. S0 has NOT been executed.** Design reference:
`docs/research/L12_2_OPTIONS_INGESTION_DESIGN.md` (revisions 2–4, sections 8–10). Check IDs S0-1 to S0-13 match that
document.

## 1. Scope and hard limits

- Data capture and validation only. Output goes **only** under `.kite/s0/` (git-ignored by the `.kite/` rule).
- No broker orders. No order API is called or imported.
- No database connection of any kind: no `trading_desk`, no `paper_test`, no `DB_*`, no persistence.
- No change to application code, trading logic, risk engine, schemas or configuration.
- Credentials, API secrets, access tokens and `.kite/session.json` are **never** read, printed, copied or pasted.
  The only permitted authentication output is the login success line and the `--verify-only` profile summary, which
  contains no token.
- Account identifiers from login output are not copied into any evidence file or report.

## 2. Prerequisites — what must exist before S0 can run

| ID | Prerequisite | Status |
|---|---|---|
| P1 | **A read-only S0 probe.** No existing command fetches the NFO master or subscribes to option tokens (verified: the only fetch is `kite.instruments("NSE")`). The probe must write only to `.kite/s0/`, import no database or order module, and implement checks S0-1 to S0-13 | **NOT PRESENT. Requires your approval before it is written.** Writing it is implementation, so it is held |
| P2 | A working login for the day. Kite access tokens expire daily, so log in again each trading day | Procedure in section 4 |
| P3 | Market session for live checks (section 5) | Today is Monday 2026-12-14; the NSE session runs 09:15–15:30 IST |
| P4 | `.kite/s0/` folder created by the probe (not by hand) | Part of P1 |
| P5 | Account permission for NFO instruments and full-mode depth | Unverified until S0-1 and S0-6 run (E1) |

Nothing else is required. Existing commands are used for login and token verification.

## 3. Session classes

| Class | Needs | Checks |
|---|---|---|
| **OFFLINE-MASTER** | Authenticated session, not a live market | S0-1, S0-2, S0-3, S0-4, S0-11 (limit values), S0-13 |
| **AUTH** | Authenticated session | S0-5 subscription acceptance (also needs live ticks to confirm), S0-11 connection count |
| **MARKET** | Live NSE session 09:15–15:30 IST, weekday, non-holiday | S0-5, S0-6, S0-7, S0-8, S0-9, S0-10, S0-12 |

## 4. Procedure

### 4.1 Authentication (you do this in your browser)

```powershell
./.venv/Scripts/python.exe -B -m src.integrations.kite
```

Expected: `Kite Connect authentication succeeded.` followed by a profile summary. Do not paste the browser URL or any
token into chat.

Verify the stored session without a browser:

```powershell
./.venv/Scripts/python.exe -B -m src.integrations.kite --verify-only
```

Expected: `Kite Connect session is valid.` Stop if it fails. Do not work around it.

### 4.2 S0 probe (implemented; market phase run once, 10 minutes, 2026-12-14; see section 11)

Offline (master only; needs the authenticated session from 4.1). It takes an operator-entered anchor, with the time
you read it. The anchor must be no more than 60 seconds old. An offline run is always DEGRADED and provisional, because
the ATM cannot be verified without a live index.

```powershell
./.venv/Scripts/python.exe -B -m src.integrations.kite.s0_probe --phase offline --anchor-price <NIFTY_PRICE> --anchor-time <YYYY-MM-DDTHH:MM:SS+05:30>
```

Market (live window; no anchor is entered. The live NIFTY 50 index tick is the ATM anchor; bounded to 15 minutes):

```powershell
./.venv/Scripts/python.exe -B -m src.integrations.kite.s0_probe --phase market --minutes 15
```

Each run writes a new folder `.kite/s0/run_<timestamp>_<phase>/` and never overwrites an existing run. The console prints
only the outcome and the evidence folder path. Exit code 0 means COMPLETE or DEGRADED, 1 means FAILED_CLOSED, 2 means an
error.

### 4.3 Anchor, host and offline rules (applied by the probe; design sections 11 and 12)

- **Market phase (live):** no manual anchor is accepted. The ATM anchor is the first valid, fresh NIFTY 50 index tick
  from KiteTicker (token 256265, resolved from the in-memory NSE master). The probe waits up to 20 seconds. A tick is valid
  only if it is a full-mode packet for token 256265, with a finite positive last price and an exchange timestamp no more
  than 15 seconds old. Rejected ticks are recorded in `s0_index_ticks.jsonl` and never anchor. If no valid tick arrives
  in time, the run stops with `INDEX_TICK_TIMEOUT` and no option is subscribed.
- **Offline phase (master only):** the operator-entered anchor (`--anchor-price`, `--anchor-time`) must be finite and
  positive, timezone-aware, no more than 60 seconds old, and at most 5 seconds in the future. Otherwise the run stops with
  `ANCHOR_INVALID`, `ANCHOR_TIME_INVALID`, `ANCHOR_STALE` or `ANCHOR_TIME_IN_FUTURE`. The selection is reported DEGRADED
  and PROVISIONAL (`outcome_reason` begins with `PROVISIONAL`), because the ATM cannot be checked against a live index.
- **Host:** the host UTC offset must be +05:30 before any subscription in the market phase, because packet times are read
  as IST. Otherwise the run stops with `HOST_TIMEZONE_NOT_IST`.

## 5. Check table

Each check lists the evidence file under `.kite/s0/`, the pass condition, the fail condition, and the stop condition.

| ID | Check | Class | Evidence (`.kite/s0/`) | Pass | Fail | Stop |
|---|---|---|---|---|---|---|
| S0-1 | NFO master access | OFFLINE-MASTER | `nfo_master.csv`, `s0_summary.json` | NFO fetch succeeds; NIFTY CE and PE listed for at least one expiry | Fetch denied or no NIFTY options | Denied access: stop and report E1 |
| S0-2 | Expiry resolution | OFFLINE-MASTER | `s0_summary.json` (expiry, date, reason) | Exactly one nearest valid, non-expired NIFTY expiry resolves | Zero, or conflicting, expiries | No valid expiry: fail closed, stop |
| S0-3 | Strike interval | OFFLINE-MASTER | `s0_summary.json` (interval, strike list) | Interval derived from consecutive listed strikes, reported | Irregular or unresolvable interval | Stop: interval not validated |
| S0-4 | CE and PE pairing in ATM ±10 window | OFFLINE-MASTER | `s0_summary.json` (pairing table) | Each strike has both CE and PE, or the missing side is recorded with its strike and reason (U1) | Missing ATM CE or PE | Missing ATM side: fail closed for the window (stop) |
| S0-5 | Subscription, index first then options | AUTH and MARKET | `s0_subscribe.json` (subscribe_calls in order, errors, close fields), `s0_index_ticks.jsonl` | Index token 256265 subscribed in full mode first and a valid index tick observed; then the resolved option tokens (42 for a complete window) each observed in a full-mode packet. Acceptance inferred from packets (the SDK gives no acknowledgement) | No valid index tick within 20 s (`INDEX_TICK_TIMEOUT`); any option token without a full-mode packet; any raised subscribe or set_mode error | Timeout or refused subscription: stop and report E3 |
| S0-6 | Full-mode packets carry five bid and five ask depth levels, top-of-book bid and ask, and open interest | MARKET | `s0_summary.json` (S0-6 detail: counts for each property, reported separately), `s0_packets.jsonl` | Every option contract has 5+ bid levels, 5+ ask levels, a top-of-book bid and ask, and an open-interest value, all in full-mode packets | Any property missing for any contract. Top-of-book alone never passes | Missing depth or OI: stop, revise section 2.5 before any implementation |
| S0-7 | Book quality, zero tolerance (design section 10) | MARKET | `s0_book_rejections.jsonl`, `s0_summary.json` | Each sampled quote checked against R1–R6; each failure recorded with instrument and reason; nothing repaired | Any failure not recorded, or a repaired book | Invalid ATM quote: stop (ATM rule). Invalid non-ATM quote: record only |
| S0-8 | Exchange timestamp and quote age | MARKET | `s0_packets.jsonl` (timestamp, age) | Every option packet has an exchange timestamp; age recorded per sample | Missing timestamp | Missing timestamp on ATM: stop |
| S0-9 | Stale behaviour at 15 seconds | MARKET | `s0_summary.json` (stale count, limit) | Quotes older than 15 s counted as stale; count recorded | Stale not counted | None |
| S0-10 | Coverage, reported separately (design section 10.2) | MARKET | `s0_summary.json` | Subscribed coverage (N of 42) and valid quote coverage (M of 42) both reported; neither claimed full unless complete | A single figure, or a full claim without evidence | ATM not valid: stop |
| S0-11 | Limits | OFFLINE-MASTER and AUTH | `s0_summary.json` (tokens, connections) | Tokens and connections recorded; neither exceeds the documented limits | Exceeds a limit | Exceeds: stop and report E3 |
| S0-12 | Clean shutdown | MARKET | `s0_subscribe.json` (close_requested, closed_event_seen, close_error, stopped_cleanly) | WebSocket closed with code 1000 and `on_close` observed before the timeout. A reactor stop alone does not count | Close timeout, close error, or no `on_close` | Unclean: record and report |
| S0-13 | Storage restriction | OFFLINE-MASTER | `s0_summary.json` (paths written) | Every file written is under `.kite/s0/`; no database connection opened | Any write outside `.kite/s0/` | Any such write: stop immediately |

### 5.1 Book-quality rules applied in S0-7

Each quote must pass every rule. Failures are recorded with the instrument, strike, side, reason and timestamp.

| Rule | Condition | Reason code if failed |
|---|---|---|
| R1 | Bid present | `BID_MISSING` |
| R2 | Ask present | `ASK_MISSING` |
| R3 | Bid > 0 | `BID_NON_POSITIVE` |
| R4 | Ask > 0 | `ASK_NON_POSITIVE` |
| R5 | Ask >= bid (not crossed) | `CROSSED_BOOK` |
| R6 | All of R1–R5 pass | (valid) |

Invalid quotes never enter admission. They are never repaired or averaged.

### 5.2 Coverage reporting (design section 10.2)

Two figures are reported and kept separate:
- **Subscribed coverage:** contracts subscribed and streaming, for example `40 of 42`.
- **Valid quote coverage:** contracts with a valid, non-stale quote, for example `37 of 42`.

Neither is reported as full unless every contract meets it. A non-ATM invalid quote marks coverage DEGRADED and does not
fail the feed. An invalid ATM CE or ATM PE fails closed for the whole window.

## 6. Checks that need a live market (cannot be performed outside market hours)

These checks need live option ticks and cannot be completed outside the NSE session (09:15–15:30 IST, weekdays, non-holiday):

- **S0-5** subscription acceptance with live ticks.
- **S0-6** full-mode depth and open interest. Outside the session, depth is not streaming, so this cannot pass.
- **S0-7** book quality on live quotes.
- **S0-8** timestamp age on live packets.
- **S0-9** stale behaviour, because staleness is measured against live quotes.
- **S0-10** valid quote coverage.
- **S0-12** clean shutdown during a live run.

These can be run **outside** market hours, with reduced meaning:
- **S0-1 to S0-4** use the master only. Expiry and pairing can be validated after hours, provided the master is current.
- **S0-11** limit values can be recorded from documentation and the subscription count, but the subscription itself
  needs ticks to confirm acceptance.
- **S0-13** is a file-path and connection check, independent of hours.

A run outside market hours cannot produce evidence for the live checks. Its evidence is labelled offline-only.

## 7. Output and evidence rules

- All files go under `.kite/s0/`. Nothing is written elsewhere.
- No file contains a token, an API secret, the contents of `session.json`, or account identifiers.
- Packets are stored as received with the instrument token and symbol. No values are edited.
- Evidence is kept under `.kite/s0/` for the report and deleted only by you.
- No file is committed. `.kite/` is git-ignored.

## 8. Safety stops (any one ends the run)

1. Any write outside `.kite/s0/`.
2. Any database connection, including `trading_desk`, `paper_test` or `DB_*` use.
3. Any order-placement call or import.
4. Any need to read, print or copy a token, secret or session file.
5. An invalid ATM quote (ATM rule, fail closed).
6. Subscription refused at the documented limit.
7. Denied NFO access (E1).
8. No valid live index tick within 20 seconds (`INDEX_TICK_TIMEOUT`): no option subscription is made, and the run stops.

## 9. Remaining prerequisites and blockers

| ID | Item | Blocks |
|---|---|---|
| P1 | Approval to write the read-only S0 probe | Everything in S0 |
| P2 | Daily login | All AUTH and MARKET checks |
| P3 | Live session for MARKET checks | S0-5 to S0-10, S0-12 |
| P5 / E1 | NFO and full-mode permission | S0-1, S0-6 |
| E3 | Subscribe batch size | S0-5 |
| E5 | Daily token lifetime | P2 timing |
| O4 | Contract multiplier | S7, not S0 |
| O5 | Rebalance threshold | S4, not S0 |
| O6 | Persistence target | S10, not S0 |

## 10. Ready-to-run conditions

S0 can start when P1 is approved and written, P2 is complete for the day, and either the market is open (MARKET checks)
or the run is labelled offline-only. Until P1 is approved, this runbook is a plan.

The 10-minute market phase has been run (section 11). That run does not amount to full S0 acceptance: see the outstanding gates in section 11.6.

## 11. Live market phase: 10-minute run results (2026-12-14)

### 11.1 Run

- Command: `--phase market --minutes 10`. The 10-minute duration was approved by the operator. The runbook default is 15
  minutes, so this is a **deviation**. The 15-minute default has not been run.
- Folder: `.kite/s0/run_20261214T150851+0530_market`. Outcome `COMPLETE`, exit code 0. Seven evidence files, all inside the run folder.
- Anchor: first valid live index tick, NIFTY 50 at 25,856.20, exchange time 15:08:52 IST, receipt 15:08:52.554, age
  0.6 s at validation. No manual anchor was used.
- Window: expiry 2026-12-15 (18 valid expiries listed), interval 50.0, ATM 25,850, strikes 25,350 to 26,350 (21 strikes),
  CE and PE for each: 42 of 42.
- Counts: 2,381 index ticks, 31,889 option packets, 34,270 packets in total. Book rejections 0. Index rejections 0.

### 11.2 Reconciliation (read-only, from the evidence files)

A read-only script recomputed the summary from the raw files. It reproduced every count (index ticks, packets, option
packets) exactly, and the 42 distinct option tokens all appear in the contract CSV with both CE and PE per strike.

- **Depth and book quality:** all 31,889 option packets have five bid and five ask levels. Top bid > 0, top ask > 0 and
  ask >= bid on every packet. No rejection is therefore expected, and none is recorded.
- **Open interest and timestamps:** OI is present and a non-negative integer on every option packet. Every option packet
  carries an exchange timestamp. Option exchange times span 601.0 s, from 15:08:50 to 15:18:51 IST.
- **Index ticks:** all 2,381 are full mode. The largest gap between consecutive index exchange times is 1.0 s.
  Receipt-minus-exchange age ranges from 0.23 s to 3.41 s across all ticks. This is an after-the-fact measurement, not a
  probe check (see 11.4, item 1).
- **Clean shutdown:** close code 1000 with the SDK's `on_close` observed. `stopped_cleanly` true. No request or close error.

### 11.3 Status of each check

Definitions. **PASS:** the probe's own rule passed and the evidence files reconcile with it. **RECORDED:** a count is
reported, with no pass or fail judgement. **NOT EXERCISED:** the path ran, or was meant to run, but the live data did not
trigger it. **NOT TESTED:** not verified live at all, and covered at most by fixtures. **GAP:** the evidence file cannot
reproduce the result.

| Check | Status | Basis in this run |
|---|---|---|
| S0-1 master | PASS | 1,980 contracts in the CSV. Rejection file is header-only. |
| S0-2 expiry | PASS | 2026-12-15 selected. The list of 18 valid expiries is in the summary only. |
| S0-3 interval | PASS | 50.0. Reconciled from the CSV strikes. |
| S0-4 window | PASS | Every strike has CE and PE. Reconciled from the CSV. |
| S0-5 subscription | PASS, acceptance inferred | Index plus 42 options observed in full-mode packets. The SDK gives no server acknowledgement. |
| S0-6 depth, OI | PASS | 42 of 42 contracts with five levels per side, top of book and OI, from the packets. |
| S0-7 book quality | RECORDED; rejection path NOT EXERCISED | 0 rejections. Live data never triggered a rejection, so the rejection path is covered only by fixtures. |
| S0-8 timestamps | PASS | Exchange timestamp on all 31,889 option packets. |
| S0-9 quote age (15 s) | RECORDED; GAP for this run | The probe reports 0 stale latest quotes. This run's packets carry no receipt time, so it cannot be reproduced from its file (see 11.4 item 2). New runs can be reproduced: section 12. |
| S0-10 coverage | PASS | Subscribed 42 of 42. Valid quote coverage 42 of 42. Reconciled from the packets. |
| S0-11 token limit | PASS at 43 tokens | Well under the documented 3,000 per connection. The batch ceiling itself is NOT TESTED (E3). |
| S0-12 shutdown | PASS | Close 1000 with `on_close` observed. |
| S0-13 evidence paths | PASS | All files inside the run folder under `.kite/s0`. |
| Index anchor validation | PASS for the first tick | The first tick is the only `VALID` anchor. Later ticks are not re-validated: NOT EXERCISED. |
| Index timeout, stale index tick, ATM-missing fail-closed | NOT EXERCISED live | Fixture tests only. |
| Two-sided ask >= bid rejection path | NOT EXERCISED live | Fixture tests only. |
| 15-minute default duration | NOT TESTED | The run was 10 minutes, as approved. |
| Server subscription acknowledgement | NOT TESTED | The SDK does not provide one. Acceptance is inferred. |
| Reconnect and backoff | NOT TESTED | No disconnect occurred. |
| Token lifetime (E5) | NOT TESTED | The session was valid throughout. |
| Behaviour at open and close boundaries | NOT TESTED | The run was mid-session. |

### 11.4 Inconsistencies, gaps and unverified assumptions

1. **Post-anchor index ticks are not validated.** The probe labels 2,380 later index ticks `ANCHORED_EARLIER` and does not
   check them. Their freshness is known only from the after-the-fact measurement in 11.2. This is by design, since the anchor is
   set once, but it means the index is not checked continuously.
2. **S0-9 cannot be reproduced from this run's evidence.** Its option packets do not record receipt time, so the probe's
   "0 stale" result has no file-level support. A proxy check gives latest exchange time per token 1.4 to 2.4 s behind the
   last index receipt, which is consistent with fresh quotes but is not the probe's own test.
3. **This run's `s0_subscribe.json` records token counts, not token lists** (1 index, 42 options). New runs record both (section 12). The identity of the 42 tokens in this run
   rests on the packets and the contract CSV.
4. **The close reason is recorded as `None`.** The probe requested `S0 probe complete`. The server does not echo it.
   Recorded only, no effect on the result.
5. **First option exchange times (15:08:50) precede the first index receipt (15:08:52.55).** This is consistent with a
   full-mode snapshot on subscribe, but the mechanism is not verified.
6. **Calendar state, recorded as separate facts.** The current working-tree `config/nse_calendar.json` includes
   2026-12-25 as a HOLIDAY. The committed HEAD version does not include that date. Calendar source provenance remains
   unresolved for entries whose official source URL is not established. 2027 calendar coverage remains unverified.
   The probe does not depend on the calendar for the 14-Dec run. The calendar file is not changed here.

### 11.5 Overall status

- The 10-minute market phase **completed** under the probe's own rules, with depth, OI, timestamps and clean shutdown
  consistent with the files.
- **Full S0 acceptance is not claimed.** Items 11.4.2 and 11.4.3 and the NOT EXERCISED and NOT TESTED rows are open.

### 11.6 Outstanding gates before full S0 acceptance

- **G1 (probe evidence): implemented in code and tests (section 12); not yet verified by a new live run, which needs approval.** Scope: record receipt time per option packet and the token list per subscription. This needed a code
  change, so it is a separate approved step. Then S0-9 can be reproduced from the file.
- **G2 (design decision):** decide whether post-anchor index ticks need validation, or whether a single anchor is enough.
- **G3 (negative paths):** exercise the index timeout, stale index tick, ATM-missing fail-closed and book-rejection
  paths live, or record them as accepted fixture-only coverage.
- **G4 (duration):** run the 15-minute default, or accept the 10-minute run in writing.
- **G5 (E3, E5):** batch ceiling above 43 tokens, and token lifetime.
- **G6 (calendar):** add December 2026 holidays to the project calendar, before any later S0 run relies on it.
- **Owner items still open:** O4, O5, O6, B7, U2 (see section 9).

Only one market-phase run exists. A second run must not be started without approval.

## 12. Evidence integrity fields (gate G1, implemented 2026-12-14; not yet verified by a live run)

### 12.1 Fields written by new runs

- **`s0_packets.jsonl`:** every record (index and option) keeps the SDK fields as delivered, including `exchange_timestamp`.
  It adds `received_at`, a timezone-aware IST receipt time from the probe's clock, and `exchange_timestamp_ist`, the
  exchange time normalised to IST. The SDK gives naive exchange times, which are read as IST.
- **`s0_subscribe.json`:** each `subscribe_calls` entry keeps `tokens` (the count, for older readers) and adds
  `token_list`, the sorted tokens subscribed in that call. The index call holds 256265, and the option call holds the
  resolved contract tokens. `nifty_option_contracts.csv` maps each token to its contract.
- **`s0_quote_assessment.json`** (new file, written only when a window was resolved): `assessment_time` (the run-end
  clock), `max_quote_age_seconds` (15), `method`, then per option token: `packet_line`, `received_at`,
  `exchange_timestamp_ist`, `exchange_age_seconds`, `receipt_age_seconds`, `book_verdict`, `freshness_verdict` and
  `verdict`. It also records `probe_verdicts_reproduced` and `mismatched_tokens`, which compare the reproduced
  decisions with the probe's own.

### 12.2 Reproducing the quote-age decision from the saved files

The rule is the one S0-9 uses. For each option token, take the **last** record in `s0_packets.jsonl` (file order is
arrival order). The decision is the book rule first, then freshness at `assessment_time`:

- exchange age above 15 s: `STALE_EXCHANGE_TIME`
- receipt age above 15 s: `STALE_RECEIPT_TIME`
- no timezone-aware receipt time: `RECEIPT_TIME_MISSING`, which fails closed. No receipt time is ever guessed.

The probe's `reproduce_quote_decisions` function applies this rule to the saved file. Any reader can also recompute it
from `exchange_timestamp_ist`, `received_at` and `assessment_time` with simple subtraction.

### 12.3 Backward compatibility

- Earlier runs, including the 10-minute run on 2026-12-14, predate these fields. Their packets have no receipt time, so
  reproduction returns `RECEIPT_TIME_MISSING` for all 42 option tokens. This was checked on that folder. Their S0-9
  remains a GAP, and their subscription records hold counts only.
- Existing count fields are kept, so older readers still work.

### 12.4 Test status

- Focused probe tests: 96 pass, including 9 new evidence-integrity tests. These cover receipt and exchange times on
  every option packet, exact token lists against the contract CSV, reproduction of the probe's decisions from saved
  files, a stale exchange time reproduced from the file, agreement with `assess_selection` on mixed quotes, the latest
  record per token, fail-closed legacy records, rejection of naive receipt times, and `QUOTE_NOT_RECEIVED`.
- Full pure suite: 1510 pass, 114 skipped (database-gated).
- No live Kite connection, market capture, database access, persistence, orders or commits were made for G1.
