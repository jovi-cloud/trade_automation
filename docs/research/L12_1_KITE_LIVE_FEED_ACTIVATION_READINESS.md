# L12.1 — Kite Live-Feed Activation Readiness

Status: **code-side review complete. A 15-minute NIFTY index data-only smoke test has completed (section 7). Full live trading-desk readiness is NOT claimed.** Options ingestion is not implemented.
Scope: inspection, classification, and a controlled data-only smoke procedure. No Kite login, no collector launch,
no broker orders, no production database writes, no migrations, no commits were made by this milestone.

## 1. Architecture and actual entry points

| Stage | Entry point / module | Notes |
|---|---|---|
| Authentication | `python -m src.integrations.kite` (`cli.py`) | Opens a browser for OAuth; local callback on `callback.py`. `--verify-only` checks the stored session without a browser. |
| Token storage | `.kite/session.json` (git-ignored by `.kite/`) | Not read in this milestone. |
| Configuration | `config.py` `load_kite_config()` | Reads `KITE_API_KEY`, `KITE_API_SECRET` from the environment, falling back to a `.env` file. Values not shown here. |
| Instrument master | `instruments.py` `KiteInstrumentService`, cache `.kite/instruments_nse.json` | Catalog resolves NIFTY-related symbols. Cache file is 321 bytes, too small to be a full master, so a live refresh is required before trusting it. |
| NIFTY 50 index subscription | `live_feed.py` lines ~240–270 | Subscribes **only** `nifty_token`, in `MODE_FULL`. |
| Ticks and candles | `ticks.py`, `candle_builder.py`, `live_quality.py` | Accepted/rejected tick counters, late-tick handling, 1m and 5m candle construction. |
| Collector supervision | `collector_cli.py` (`python -m src.integrations.kite.collector_cli`) | Bounded queue, status interval, stale threshold, reconnect callbacks, JSONL status log, graceful stop. |
| Persistence | `persistence.py`, `storage.py`; `--persist` | Opens its connection through `src/database/connection.py` `get_connection()`, which reads `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`. **The database that `--persist` writes to is whatever those variables point at.** |
| Gap detection and reconciliation | `reconciler.py` `NiftyHistoricalReconciler`; `--reconcile` | Calendar-aware (`config/nse_calendar.json`, verified through 2026-12-31). Historical fetch needs authentication. |
| Feed health and admission gating | `feed_health.py`, `live_feed.py` status; desk `src/desk_ops/health.py` | Desk reads the collector status JSONL and the reconciler `status()`. |
| Shutdown and restart | `live_feed.py` `stop()`, collector shutdown accounting | `shutdown_clean` and `alive_threads` in status. |

Environment variable **names** referenced by the Kite code: `KITE_API_KEY`, `KITE_API_SECRET`, `KITE_DAY_INTERVAL`,
`KITE_HISTORICAL_SOURCE`, `KITE_WEBSOCKET_SOURCE`, plus `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.
No value was read or printed.

Desk wiring: **no production code constructs `DeskRuntime`, and `src/desk_ops` has no entry point.** The desk is a
library tested through fixtures. Its underlying feed is `HistoricalUnderlyingFeed` over a `MarketDataProvider`, and
its options feed in production code is `KiteOptionsFeed`, which refuses every call.

Dependencies: Python 3.13 virtualenv `.venv`; PostgreSQL client (`psycopg`); the Kite Connect client via
`_default_ticker_factory` in `live_feed.py`. Repository test baseline below.

## 2. Verification performed in this milestone

- `python -m src.integrations.kite --help` and `python -m src.integrations.kite.collector_cli --help`: both import and
  print usage without network, token or database access.
- Pure baseline, 17 Kite, collector, feed-health, restart and reconciliation test modules: **275 tests, OK**.
- No live Kite call, no `--verify-only` run (that call contacts Kite with the stored token), no collector launch,
  no database connection were made by this milestone.

## 3. Component readiness matrix

| # | Component | Classification | Evidence / reason |
|---|---|---|---|
| 1 | Kite authentication and access-token loading | **OPERATIONALLY VERIFIED** | Browser login succeeded in this session (section 7). |
| 2 | Instrument and contract master loading | **IMPLEMENTED BUT NOT OPERATIONALLY VERIFIED** (full master) | NIFTY index resolved and streamed live (section 7). A full master refresh was not separately verified. |
| 3 | NIFTY 50 index subscription | **OPERATIONALLY VERIFIED** (NIFTY index only) | 3,299 accepted live ticks, latest price 25,855.45 (section 7). |
| 4 | NIFTY options instrument selection | **INCOMPLETE** | No code selects option contracts from the Kite master for the desk. |
| 5 | Options quote and market-depth ingestion | **INCOMPLETE** | Live feed subscribes only to the index token. `KiteOptionsFeed` refuses every call. Desk options data is synthetic. |
| 6 | Tick processing and candle construction | **OPERATIONALLY VERIFIED** (NIFTY index, in memory) | 15 completed 1m and 3 completed 5m candles from live ticks; not persisted (section 7). |
| 7 | PostgreSQL persistence of candles | **BLOCKED BY OWNER CONFIGURATION** | Tested with fake connections only. `--persist` writes to the database named by `DB_*`, which is not yet decided as a dedicated target. Writing to `trading_desk` is prohibited for this milestone. |
| 8 | Gap detection and reconciliation | **BLOCKED BY AUTHENTICATION** (live). **IMPLEMENTED AND TESTED** (offline) | `test_kite_reconciler`, `test_reconciliation_calendar_coverage`. Calendar 2027 is UNKNOWN, which correctly blocks reconciliation for that range. |
| 9 | Collector supervision and reconnect | **OPERATIONALLY VERIFIED** for a normal run and clean exit; reconnect **NOT exercised** (0 attempts) | `test_collector_exit_status`, `test_collector_shutdown_accounting`, `test_paper_collector_supervision`. Reconnect behaviour needs a live network event to confirm. |
| 10 | Feed-health monitoring and admission gating | **IMPLEMENTED AND TESTED** (desk gates) / **INCOMPLETE** (live wiring) | Gates work against fixtures. No production code feeds live health into a running desk. |
| 11 | Shutdown and restart recovery | **PARTIALLY VERIFIED**: clean shutdown verified (section 7); restart against live state NOT exercised | Clean-shutdown flags tested. Restart against live state not yet exercised. |
| 12 | Desk runner against live data | **INCOMPLETE** | No runtime entry point; `DeskRuntime` not constructed in production. |

## 4. Confirmed blockers

1. **Options live data does not exist in code (INCOMPLETE, component 4–5).** A real options feed needs contract
   selection, quote and depth subscription, and a chain snapshot builder that replaces `KiteOptionsFeed`. This is a
   feature, not a defect fix, and it is outside this milestone's "fix only real blockers" rule. Desk options admission
   cannot run on live data until it exists.
2. **The desk has no live entry point (INCOMPLETE, component 12).** A desk runner that builds `DeskRuntime` with live
   feeds does not exist. Building one is architecture work, so it is not done here.
3. **Persistence target undecided (OWNER CONFIGURATION, component 7).** `--persist` writes to the database named by
   `DB_*`. Writing live candles to `trading_desk` is prohibited, and no dedicated live-data database has been approved.
4. **Instrument cache appears too small to be a full master (component 2).** Its size suggests a sample, not the full NSE master. Confirming this needs a live refresh, which needs authentication.

No code defect was reproduced in this milestone, so no production code was changed. The fixes listed in section 4
are owner or feature decisions, not repairs.

## 5. Live-data smoke test — DATA-ONLY (for you to run)

No broker orders. No autonomous trading. No persistence in this first session. Run during market hours
(NSE 09:15–15:30 IST, which is open at the time of writing on Monday 2026-12-14).

### 5.1 Kite authentication (you do this; you enter credentials in the browser)

```powershell
./.venv/Scripts/python.exe -B -m src.integrations.kite
```

Complete the login in the browser that opens. The token is stored locally in `.kite/session.json` and is not
printed. Do not paste the token or the API secret into chat.

### 5.2 Token validation (no browser)

```powershell
./.venv/Scripts/python.exe -B -m src.integrations.kite --verify-only
```

Expected: `Kite Connect session is valid.` followed by a non-sensitive profile summary.

### 5.3 NIFTY index tick receipt, feed freshness, collector health, graceful shutdown

Writes status JSONL to a git-ignored folder. It runs for 15 minutes and stops itself. It does **not** use `--persist`
or `--reconcile`.

```powershell
./.venv/Scripts/python.exe -B -m src.integrations.kite.collector_cli --max-runtime-seconds 900 --status-interval-seconds 30 --stale-seconds 15 --status-log-path .kite/smoke_status.jsonl
```

Pass criteria (read the printed `[NIFTY-LIVE]` lines and the JSONL file):
- `connected` is true and `accepted_ticks` increases over the run.
- `latest_price` is present and plausible for NIFTY 50.
- `dropped_ticks`, `rejected_ticks` and `backpressure_active` stay at 0 or do not grow.
- Stopping at the timeout (or Ctrl+C) ends with `shutdown_clean` true.

### 5.4 Candle generation, persistence and reconciliation (NOT in this session)

These steps write to a database, or call Kite history, and need a separate approval. They are not part of the
first data-only session. Candle generation can only be confirmed through the persistence path or the tests until
the persistence target is decided.

### 5.5 Restart recovery

After 5.3 completes, run 5.3 again with the same status file. Expected: a new session starts and reports
`connected` again, and the earlier JSONL records stay intact.

## 6. Remaining operational risks

- **No options data:** the desk cannot be tested on live options, so options admission stays synthetic-only.
- **Persistence target:** undecided. Using `trading_desk` must not happen without explicit approval.
- **Token lifetime:** Kite access tokens are issued per day, so re-authentication is needed each trading day. Confirm
  the current rule in your Kite developer console, not from this report.
- **Calendar 2027 UNKNOWN:** reconciliation and admission for 2027 are blocked by design until the calendar is verified.
- **Candle persistence not exercised:** completed candle counts are now observed in memory (section 7), but nothing has been written to PostgreSQL.
- **Reconnect behaviour:** not yet exercised against a real network interruption.
- **Live readiness:** not claimed. It requires real tick, quote and reconciliation evidence from a live session.

## 7. Live smoke-test results (2026-12-14, NIFTY index, data-only)

Source: `.kite/smoke_status.jsonl` (30 lines; the last record is `final_status`). The run used the command in section
5.3: 900-second runtime, no `--persist`, no `--reconcile`. Login succeeded in your terminal first (section 5.1).
Account identifiers from the login output are deliberately not recorded here.

| Measure | Observed | Source field |
|---|---|---|
| Accepted ticks | 3,299 | `accepted_ticks` |
| Rejected ticks (duplicate) | 276 | `rejected_ticks`; `issue_counts.duplicate_tick` = 276 |
| Stale-feed events | 1 | `issue_counts.stale_feed` = 1 (cause not analysed here) |
| Late ticks | 0 | `late_ticks` |
| Dropped ticks | 0 | `dropped_ticks` |
| Reconnect attempts / disconnects | 0 / 0 | `reconnect_attempts`, `disconnect_count` |
| Completed 1-minute candles | 15 | `completed_1m` |
| Completed 5-minute candles | 3 | `completed_5m` |
| Forming candles skipped at shutdown | 2 (one 1m, one 5m) | `forming_candles_skipped_at_shutdown`, `forming_1m`, `forming_5m` |
| Latest 1m / 5m candle time | 13:06 / 13:00 IST | `latest_1m_timestamp`, `latest_5m_timestamp` |
| Latest NIFTY price | 25,855.45 | `latest_price` |
| Calendar | VERIFIED, REGULAR session | `calendar_verification_status`, `calendar_session_type` |
| Persistence | disabled | `persistence_enabled` = false |
| Reconciliation | disabled | `reconciliation_enabled` = false |
| Clean shutdown | true; no threads left alive | `shutdown_clean`, `alive_threads` |
| Exit code | 0 | `exit_code` |

Interpretation:
- `connected` is false in the final record. This is expected because the record is written after shutdown.
- The two forming candles were skipped at shutdown by design. They are not completed candles.
- The single stale-feed issue did not lead to a reconnect or a dropped tick. Its time and cause were not investigated.

### 7.1 What is verified, and what is not

**Verified: NIFTY 50 index ingestion** (authentication, subscription, tick acceptance, latest price, 1-minute and
5-minute candle completion in memory, calendar verification, clean shutdown, exit code 0), over one 15-minute session.

**Not verified or not implemented:**
- **Options ingestion: NOT IMPLEMENTED.** The live feed subscribes only to the NIFTY index token. No option quote or
  depth is subscribed, and `KiteOptionsFeed` refuses every call. The desk's options data remains synthetic.
- **PostgreSQL persistence of candles:** not run (persistence disabled); the target database is still undecided.
- **Reconciliation against Kite history:** not run (disabled).
- **Reconnect behaviour:** not exercised (0 attempts).
- **Restart against live state:** not exercised.
- **Desk runtime on live data:** not wired. No production entry point constructs `DeskRuntime`.
- **Calendar 2027:** still UNKNOWN and blocks reconciliation for that range.

**Full live trading-desk readiness is NOT claimed.** The desk cannot run on live data until options ingestion and the
live desk runner exist and are verified, and a persistence target is approved.

### 7.2 Files changed by this update

- `docs/research/L12_1_KITE_LIVE_FEED_ACTIVATION_READINESS.md` only (status line, readiness rows 1–3, 6, 9, 11, the
  risk bullet on candle persistence, and this section 7).
- No application code, database schema, configuration or credentials were changed. Nothing was committed or pushed.
- `.kite/smoke_status.jsonl` was produced by your run and was read, not modified (the folder is git-ignored).
