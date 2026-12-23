# L8.1A: NSE Calendar Verification & Historical Backfill Plan

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)
**Status:** Planning & Verification Only (no backfill executed, no calendar modified, no DB writes)

---

## 1. Official Calendar Sources and Verified Records

### Verified Official NSE Records (2024–2026, from `nseindia.com` circulars)
- **2024 Equity Holidays:** Jan 26, Mar 8, Mar 25, Mar 29, Apr 11, Apr 17, May 1, May 20 (Parliamentary Elections), Jun 17, Jul 17, Aug 15, Oct 2, Nov 1 (Diwali Muhurat Trading), Nov 15, Dec 25.
- **2024 Special Saturday Sessions:** Jan 20 (DR switchover), Mar 2 (DR switchover), May 18 (DR switchover).
- **2025 Equity Holidays:** Feb 26, Mar 14, Mar 31, Apr 10, Apr 14, Apr 18, May 1, Aug 15, Aug 27, Oct 2, Oct 21 (Diwali Muhurat Trading), Oct 22, Nov 5, Dec 25.
- **2025 Special Weekend Session:** Feb 1 (Saturday — Union Budget, normal timings 09:15–15:30 IST).
- **2026 Equity Holidays:** Jan 15 (Maharashtra Municipal Elections), Jan 26, Mar 3, Mar 26, Mar 31, Apr 3, Apr 14, May 1, May 28, Jun 26, Sep 14, Oct 2, Oct 20, Nov 8 (Sunday — Diwali Muhurat Trading), Nov 10, Nov 24, Dec 25.
- **2026 Special Weekend Session:** Feb 1 (Sunday — Union Budget).

### Unverified Range Requiring Official Circular Verification
- **2020–2023 (`2020-01-01` to `2023-12-31`):** Official NSE holiday and Muhurat circulars (including Feb 1, 2020 Budget Saturday session) were not returned in full by the web query. **Per L5/L8 policy, 2020–2023 dates must remain `UNVERIFIED` until official NSE circulars are explicitly ingested and verified.**
- **Muhurat Exact Timings:** Muhurat 1-hour evening/afternoon timings vary by year and must be populated directly from each year's NSE circular before marking those dates `VERIFIED`.

---

## 2. Existing Historical Coverage (`market_bars`, `symbol = 'NIFTY'`)

From the L8.1 read-only PostgreSQL audit:
- **`1m`:** `1,447` rows (`2026-12-03 09:15 IST` to `2026-12-08 14:36 IST`), `4` trading dates (`3` full `375`-bar sessions + `2026-12-08` partial `322`-bar session), `0` incomplete, `0` duplicates, `volume_status = UNAVAILABLE`.
- **`5m`:** `289` rows (`2026-12-03 09:15 IST` to `2026-12-08 14:30 IST`), `4` trading dates (`3` full `75`-bar sessions + `2026-12-08` partial `64`-bar session), `0` incomplete, `0` duplicates, `volume_status = UNAVAILABLE`.
- **Current L6 Readiness:** `UNVERIFIED` (calendar template is empty).

---

## 3. Provider Capabilities and Restrictions

### Verified Kite Connect API Limits (`kite.trade` documentation)
- **`minute` (`1m`):** Maximum **60 days** per `historical_data()` request.
- **`5minute` (`5m`):** Maximum **100 days** per `historical_data()` request.
- **Rate Limit:** **3 requests/second** (`429 Too Many Requests` if exceeded).

### Local Integration (`src/integrations/kite/historical.py`)
- `MAX_CHUNK_DAYS = 60` is configured for **both** `1m` and `5m` (`_HISTORICAL_SPECS`).
- `DEFAULT_MIN_REQUEST_INTERVAL = 0.35` seconds (~2.86 req/s, safely below 3 req/s).
- `DEFAULT_MAX_RETRIES = 2` with `DEFAULT_RETRY_BACKOFF_SECONDS = 1.0`.
- **Important Unknown to Verify at Execution Time:** Whether Kite Connect retains full `minute` (`1m`) index history back to `2020-01-01` for `NSE:NIFTY 50` (token `256265`) without truncation/empty early chunks.

---

## 4. Estimated Acquisition Workload (`2020-01-01` to `2026-12-08`)

- **Span:** ~2,534 calendar days (~1,750 expected trading sessions).
- **API Calls (using `MAX_CHUNK_DAYS = 60`):**
  - `1m`: `ceil(2534 / 60) = 43` requests.
  - `5m`: `ceil(2534 / 60) = 43` requests (or ~26 if 100-day chunks were used, though keeping 60-day chunks preserves frozen L4 code).
  - **Total API calls:** **~86 requests** (~30–40 seconds of paced request time, excluding DB upsert time).
- **Expected Candle Volume:**
  - `1m`: ~1,750 sessions × 375 bars ≈ **~656,250 rows**.
  - `5m`: ~1,750 sessions × 75 bars ≈ **~131,250 rows**.
  - **Total:** **~787,500 rows**.

---

## 5. Proposed Incremental, Restartable Backfill Procedure

1. **Pre-Backfill Gate:** Verify Kite session (`verify-only`), PostgreSQL connectivity, `NIFTY` instrument registration, and preserve the 4 existing December 2026 sessions as a baseline checkpoint.
2. **Chronological 60-Day Window Loop:** Iterate `[2020-01-01 .. latest_session]` in deterministic 60-day windows (`1m` and `5m` tracked independently).
3. **Checkpoint State File:** Maintain a local JSON checkpoint (e.g., `backfill_checkpoint.json` outside git) recording completed `(timeframe, chunk_start, chunk_end, row_count, status)` so interrupted runs resume from the next incomplete chunk without re-fetching completed chunks.
4. **Validation & Persistence:** Validate fetched bars via L5 `validate_bars()` and persist via `PostgresMarketDataRepository.save_bars_with_outcomes()` (`src/database/bars.py`) — **never** blind-overwriting `kite_historical` rows (`_UPSERT_BAR_RETURNING` preserves historical precedence and classifies `inserted`, `upgraded`, `skipped`).
5. **Post-Backfill Verification:** Run L6 `HistoricalCoverageAnalyzer` separately for `1m` and `5m` to produce gap, duplicate, and readiness reports.

---

## 6. Recovery and Integrity Safeguards

- **Idempotent Writes & Duplicate Prevention:** `market_bars` primary key `(symbol, timeframe, bar_time)` + `_UPSERT_BAR_RETURNING` prevents duplicate rows and preserves `kite_historical` precedence over `kite_websocket`.
- **Rate-Limit & Token Expiry Handling:** Respect `0.35s` minimum interval; on `KiteSessionExpiredError`, save checkpoint and halt cleanly without losing progress.
- **Existing Data Preservation:** `2026-12-03`–`2026-12-08` historical rows remain intact (`skipped` or upgraded only where `kite_websocket` -> `kite_historical`, e.g., the 1 `kite_websocket` `1m` bar).

---

## 7. Database Impact

- **Row Growth:** +~787,500 rows in `market_bars` (no schema migrations required).
- **Estimated Storage:** ~120–180 MB including PostgreSQL heap + primary-key B-tree index (`(symbol, timeframe, bar_time)`).
- **Write Load:** ~86 chunked batch upserts (~9,000–22,500 rows per `1m` chunk), keeping transaction sizes bounded.

---

## 8. Research Readiness Requirements

- **Session Counts & Sample Adequacy:** ~1,750 sessions (once verified) would far exceed L7.5's `N_sessions >= 30` threshold and enable robust chronological exploratory/confirmation splits (e.g., `2020–2023` exploratory vs `2024–2026` confirmation).
- **L6 Readiness Gate:** Even after backfill, `ResearchDataset`s will remain `UNVERIFIED` (and blocked by L7 `ExperimentExecutionEngine`) for any date range lacking `VERIFIED` entries in `config/nse_calendar.json`.
- **L7.4 Resource Limit Consideration:** `ExecutionResourceLimits.max_dataset_rows` defaults to `250,000`. A full 7-year `1m` dataset (~656,250 rows) will exceed this default unless evaluated in chronological sub-windows or with an explicitly raised `ExecutionResourceLimits` config. `5m` (~131,250 rows) fits within the default `250,000` limit.

---

## 9. Risks and Limitations

1. **Provider History Depth Risk:** Kite Connect may not serve `1m` data as far back as January 2020 (or may have missing early chunks); actual earliest available date must be observed during backfill.
2. **2020–2023 Calendar Gap:** Until official 2020–2023 NSE holiday/Muhurat circulars are verified and populated, 2020–2023 dates cannot be marked `VERIFIED`.
3. **Partial `2026-12-08` Session:** Must be explicitly reconciled or excluded from full-session metrics.
4. **No Volume Data:** `volume_status` will remain `UNAVAILABLE` for all NIFTY index bars; Domain 8 (VWAP) remains blocked.

---

## 10. Decisions Requiring Further Approval

1. **Calendar Update Authorization:** Approve populating `config/nse_calendar.json` with the verified **2024–2026** NSE records now, and specify how **2020–2023** official NSE holiday circulars will be provided/verified.
2. **Backfill Execution Authorization:** Approve running the incremental backfill script (within a new L8.1B/L8.1C execution stage) against Kite Connect historical API + PostgreSQL.
3. **Chunking & Scope:** Confirm whether to backfill `2024–2026` first (matching already-verified calendar years) or attempt `2020–2026` immediately while leaving 2020–2023 `UNVERIFIED` until their circulars are added.
