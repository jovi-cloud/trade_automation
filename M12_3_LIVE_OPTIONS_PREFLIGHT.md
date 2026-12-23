# M12.3 — Live NIFTY Options Smoke Test Pre-Flight

Status: **offline readiness review only**.  
No live WebSocket was opened. The operator-confirmed live CLI was not executed.  
Secrets, `.env`, and `.kite/session.json` contents were not read or printed.

Date of review: 2026-12-15 (IST). Target market session: **next NSE regular session** (planned operator run on 2026-12-16 if the market is open).

---

## Exact command for tomorrow

From the repository root, using the project venv:

```text
.\.venv\Scripts\python.exe -B -m src.desk_ops --kite-options-smoke --confirm-live-market-data --duration-seconds 30
```

Equivalent form:

```text
python -B -m src.desk_ops --kite-options-smoke --confirm-live-market-data --duration-seconds 30
```

(when `python` resolves to `.venv\Scripts\python.exe`).

**Mandatory:** `--confirm-live-market-data`.  
**Duration:** default 30s; allowed range **5–120** (`--duration-seconds N`).

**Prerequisites before running:**

1. NSE cash/F&O regular session is open (or you accept that a closed market may connect with zero option packets and fail validation).
2. Fresh daily Kite login already completed (`python -m src.integrations.kite` or project auth flow) so a valid access token exists.
3. Do **not** pass `--paper-journal`, `--continuous`, or any order-related flags with this command.

---

## Pre-flight checks and results

| # | Check | Result | Notes |
|---|---|---|---|
| 1 | CLI invocation and argument parsing | **PASS** | Early branch on `--kite-options-smoke` in `cli.py` `main()` before continuous/PAPER parsing. Requires confirm; validates duration; rejects leftover args. |
| 2 | Python environment and module entry point | **PASS** | `.venv\Scripts\python.exe` = Python **3.13.7**. `src.desk_ops` and `src.desk_ops.kite_options_smoke` importable. |
| 3 | Kite authentication readiness (no secret read) | **PARTIAL** | `.kite\session.json` **path exists** (`session_path_exists=true`). Token validity, expiry, and presence of API key/secret in the environment are **NOT VERIFIED** (would require reading secrets or a live API call). |
| 4 | NIFTY underlying identification | **PASS (code)** | `INDEX_TRADINGSYMBOL = "NIFTY 50"`, NSE INDICES via `resolve_index_instrument`. Live identity of today’s master row is **NOT VERIFIED**. |
| 5 | Nearest valid expiry selection | **PASS (code + mock)** | `resolve_expiry` + mocked M11/M12 tests. Live nearest expiry for the run day is **NOT VERIFIED**. |
| 6 | ATM ±10 CE/PE selection | **PASS (code + mock)** | `STRIKE_STEPS_EACH_SIDE = 10`; window expects CE+PE; fail-closed if ATM incomplete. Live ATM and counts are **NOT VERIFIED**. |
| 7 | Lot size, tick size, multiplier = 1 | **PASS (code)** | Lot/tick from NFO master; `APPROVED_NIFTY_OPTIONS_MULTIPLIER = Decimal("1")` enforced. Live lot sizes for selected contracts are **NOT VERIFIED**. |
| 8 | WebSocket subscribe + packet normalization | **PASS (code + mock)** | `attach_ticker_to_runner` → `restore_subscriptions` (MODE_FULL); ingest via `OptionsLiveFeed` / quote extractors. Live subscribe acceptance is **NOT VERIFIED**. |
| 9 | Freshness, duplicate, invalid handling | **PASS (code + mock)** | Stale / OOO-duplicate / book rules covered in M11 + smoke tests. Live packet quality is **NOT VERIFIED**. |
| 10 | Duration enforcement / timeout | **PASS (code + mock)** | Bounded 5–120s; runner ends with `duration_elapsed`. Wall-clock live timing is **NOT VERIFIED**. |
| 11 | Clean WebSocket shutdown | **PASS (code + mock)** | `disconnect` → `close_ticker` + `feed.mark_disconnected`; mock asserts `clean_shutdown=true`. Live close behaviour is **NOT VERIFIED**. |
| 12 | Live vs mock evidence reporting | **PASS (code + mock)** | `evidence_mode=live_websocket` only on live path; mock never sets `live_options_data_validated=true` without live evidence flags. |
| 13 | No PAPER / journal / DB / orders on smoke path | **PASS (code + mock)** | Smoke module does not import `OptionsPaperService`/journal; CLI smoke branch never opens a journal; report forces `orders_placed=0`, `paper_journal=not_used`; tests assert paper/journal/order APIs unused. Production PostgreSQL not touched by this path. |

---

## Blockers and missing prerequisites

| Item | Severity | Detail |
|---|---|---|
| Access token validity for tomorrow | **Operator action** | Session file exists today; Kite tokens typically require **daily re-login**. Confirm auth on the morning of the run without pasting tokens into chat/logs. |
| API credentials in process environment | **NOT VERIFIED** | `load_kite_config()` expects `KITE_API_KEY` / `KITE_API_SECRET` (or `.env`). Contents not inspected. |
| NSE market open | **Operator action** | Closed-market runs may connect but receive no option packets → `live_options_data_validated=false` (correct fail). |
| Account NFO / full-mode permissions | **NOT VERIFIED** | Requires live subscribe/packet observation (E1/E2 historically). |
| Live ATM / expiry / lot sizes for run day | **NOT VERIFIED** | Depend on that day’s NFO master and index LTP. |

No code blocker found that would prevent starting the smoke command once auth and market hours are ready.

---

## Expected successful live evidence

A successful run should print lines including (values illustrative):

```text
command=kite-options-smoke
market_data_only=true
paper_trades=disabled
paper_journal=not_used
orders_placed=0
evidence_mode=live_websocket
confirm_live_market_data=true
duration_seconds=30
selected_expiry=<YYYY-MM-DD>
selected_contracts=42
selected_ce=21
selected_pe=21
connection_attempted=true
connection_ok=true
packets_total=<N>          # N > 0
packets_option=<M>         # M > 0
packets_accepted=<A>       # A > 0
clean_shutdown=true
live_websocket_observed=true
genuine_option_packets_observed=true
live_options_data_validated=true
shutdown=complete
```

Process exit code **0** only when both `live_websocket_observed` and `genuine_option_packets_observed` are true (`cli.py`).

**Not success:**

- `evidence_mode=mocked` (unit tests only — never treat as live proof).
- Connection OK but `packets_option=0` → `live_options_data_validated=false`, exit **3** (REFUSED).
- Missing confirm → exit **2** (REJECTED); no WebSocket.

---

## Safe failure behavior

| Condition | Behavior |
|---|---|
| Missing `--confirm-live-market-data` | REJECTED; `live_websocket_attempted=false` |
| Duration &lt; 5 or &gt; 120 | REJECTED before connect |
| No / expired Kite session | REFUSED (`KiteSessionExpiredError` type name only); no secret text |
| Master / index quote / selection failure | REFUSED or empty selection fail-closed |
| Connection error | Counters + `connection_failed:*`; clean shutdown attempted |
| Ctrl+C | REFUSED `keyboard_interrupt`; shutdown lines printed |
| Unexpected exception | UNEXPECTED with **exception type name only** (no tokens) |

Smoke path cannot fall through into `--continuous` PAPER (`main` returns early on `--kite-options-smoke`).

---

## Exact test commands and results

Executed during this pre-flight (DB env cleared; no live connect):

```text
.\.venv\Scripts\python.exe -B -m unittest tests.test_kite_options_smoke tests.test_kite_live_market_data tests.test_kite_options_snapshot
```

**Result: Ran 45 tests in ~0.4s — OK (0 failed).**

Also verified offline:

```text
session_path_exists=True
session_path_inspected=false
env_inspected=false
```

---

## Operator checklist (morning of live run)

1. [ ] Confirm NSE session is open.
2. [ ] Complete Kite daily login; do not paste tokens into logs or chat.
3. [ ] From repo root, run the exact command above.
4. [ ] Require `evidence_mode=live_websocket` and `live_options_data_validated=true`.
5. [ ] If validation is false, keep the report; do not claim live options connectivity.
6. [ ] Do not start M13 from a failed or incomplete smoke.

---

## Stop condition

Pre-flight complete. Implementation unchanged in this task except for this document.  
**Do not begin Milestone 13 here.** Live smoke execution remains an operator action during market hours.
