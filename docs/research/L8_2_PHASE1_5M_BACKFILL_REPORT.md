# L8.2: Phase 1 NIFTY 50 Five-Minute Historical Backfill Report

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)
**Scope:** `NSE:NIFTY 50` (token `256265`), `5m`, `2024-01-01` through `2026-12-09`

---

## 1. Preflight Results
- **Database Target:** `trading_desk`; `NIFTY` (`NSE`, `is_active = True`) verified in `instruments`.
- **Existing `5m` Coverage (`2024-01-01`–`2026-12-09`):** `289` rows (`2026-12-03 09:15 IST` to `2026-12-08 14:30 IST`).
- **Kite Session & Probe:** Session verified valid; probe of `2024-01-01`–`2024-01-05` returned `375` `5m` bars (`2024-01-01 09:15:00+05:30` to `2024-01-05 15:25:00+05:30`, `volume_status = UNAVAILABLE`).
- **Provider Config:** `KiteMarketDataProvider` (`MAX_CHUNK_DAYS = 60`, `DEFAULT_MIN_REQUEST_INTERVAL = 0.35s`) + `PostgresMarketDataRepository.save_bars_with_outcomes()`.

---

## 2. Execution Summary
- **Chunks processed:** `18` sequential 60-day windows (`2024-01-01` to `2026-12-09`).
- **API calls / retries / failures:** `18` historical API calls, `0` retries, `0` failures.
- **Total candles downloaded:** `54,162`
- **Total new rows inserted:** `53,873`
- **Total rows upgraded:** `0`
- **Total rows skipped (already present):** `289` (existing `2026-12-03`–`2026-12-08` `kite_historical` rows preserved).
- **Database insertion errors:** `0`

---

## 3. Post-Ingestion Database Coverage & Quality (`5m`)
- **Total `5m` rows:** `54,162` (within L7.4's `250,000`-row default limit).
- **Earliest timestamp:** `2024-01-01 09:15:00 IST`
- **Latest timestamp:** `2026-12-09 15:25:00 IST`
- **Trading sessions covered:** `723` distinct dates (all `723` have `COMPLETE` bar counts; `0` partial sessions).
- **Duplicate primary keys:** `0`
- **Incomplete rows (`is_complete = false`):** `0`
- **Source distribution:** `54,162` `kite_historical` (`0` `kite_websocket`).
- **Volume availability:** `54,162` `UNAVAILABLE` (preserved; no fabricated volumes).
- **`1m` dataset isolation:** Untouched (`1,447` rows: `1,446` `kite_historical`, `1` `kite_websocket`, `2026-12-03`–`2026-12-08`).

---

## 4. L6 Coverage & Readiness Status (`2024-01-01` to `2026-12-09`, `5m`)
- **L6 `HistoricalCoverageAnalyzer` summary:**
  - `verified_trading_sessions = 731`
  - `complete_sessions = 723`
  - `partial_sessions = 0`
  - `missing_data_sessions = 8`
  - `incomplete_data_sessions = 0`
  - `unexpected_data_sessions = 0`
  - `unverified_dates = 0`
  - `verified_non_trading_dates = 343`
- **L6 Readiness Classification:** **`READY_WITH_LIMITATIONS ('missing_data_sessions=8',)`**

### Remaining 8 Missing-Data Dates
1. `2024-11-20` (Wed) — `0/75` bars (Maharashtra Assembly Election holiday — candidate for calendar verification in a future calendar update).
2. `2024-11-01` (Fri) — `0/12` bars (Diwali Muhurat `18:00–19:00 IST` falls outside `historical.py`'s `09:15–15:25` regular-hours filter).
3. `2024-01-20` (Sat), `2024-03-02` (Sat), `2024-05-18` (Sat), `2025-02-01` (Sat), `2026-02-01` (Sun), `2026-11-08` (Sun) — weekend special/Muhurat sessions with `0` bars stored.

---

## 5. Unresolved Limitations
- `5m` dataset is `READY_WITH_LIMITATIONS` (`723` complete regular/afternoon-Muhurat sessions + `8` `MISSING_DATA` dates noted above).
- `VOLUME_UNAVAILABLE` remains in effect for all `54,162` bars; Domain 8 (VWAP) remains blocked.
- Phase 2 (`2024–2026`, `1m`) and Phases 3–4 (`2020–2023`) have not been started.

---

## 6. Git Isolation Audit
- `git diff --stat 17e3802 -- src/ tests/` is empty: zero frozen L4–L7 source files or tests were modified.
- No Git commits or pushes were performed.
