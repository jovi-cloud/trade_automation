# L8.1B: Verified NSE Calendar & Backfill Readiness Report

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)
**Status:** Calendar Implemented & Validated; Backfill Readiness Verified (no backfill executed, no DB writes)

---

## 1. Calendar Records Added & Official Evidence

[config/nse_calendar.json](file:///c:/Users/jovin/Projects/ai_trading_desk/config/nse_calendar.json) is populated with **52 explicit `VERIFIED` entries** and `verified_date_ranges: [{"start": "2024-01-01", "end": "2026-12-31"}]` (verified on `2026-12-09` from `nseindia.com` circulars):

- **2024 (19 entries):**
  - Regular makeup session: `2024-01-20` (Sat, `09:15–15:30 IST`, `NSE/MSD/60340` published `2024-01-19`).
  - Exceptional holidays: `2024-01-22` (Ram Mandir Pran Pratishtha), `2024-05-20` (Parliamentary Elections).
  - Regular holidays (13): `2024-01-26`, `2024-03-08`, `2024-03-25`, `2024-03-29`, `2024-04-11`, `2024-04-17`, `2024-05-01`, `2024-06-17`, `2024-07-17`, `2024-08-15`, `2024-10-02`, `2024-11-15`, `2024-12-25`.
  - Special DR switchover sessions (2): `2024-03-02` and `2024-05-18` (`09:15–12:30 IST`; Session 1 `09:15–10:00`, Session 2 DR `11:30–12:30`, intraday break noted).
  - Muhurat session: `2024-11-01` (`18:00–19:00 IST`, Samvat 2081).
- **2025 (15 entries):**
  - Special Budget session: `2025-02-01` (Sat, `09:15–15:30 IST`).
  - Regular holidays (13): `2025-02-26`, `2025-03-14`, `2025-03-31`, `2025-04-10`, `2025-04-14`, `2025-04-18`, `2025-05-01`, `2025-08-15`, `2025-08-27`, `2025-10-02`, `2025-10-22`, `2025-11-05`, `2025-12-25`.
  - Muhurat session: `2025-10-21` (`13:45–14:45 IST`, Samvat 2082).
- **2026 (18 entries):**
  - Special Budget session: `2026-02-01` (Sun, `09:15–15:30 IST`).
  - Exceptional holiday: `2026-01-15` (Maharashtra Municipal Corporation Elections).
  - Regular holidays (15): `2026-01-26`, `2026-03-03`, `2026-03-26`, `2026-03-31`, `2026-04-03`, `2026-04-14`, `2026-05-01`, `2026-05-28`, `2026-06-26`, `2026-09-14`, `2026-10-02`, `2026-10-20`, `2026-11-10`, `2026-11-24`, `2026-12-25`.
  - Muhurat session: `2026-11-08` (Sun, `14:20–15:30 IST`, Samvat 2083).

---

## 2. Dates and Years Still UNVERIFIED

- **`2020-01-01` through `2023-12-31`:** Explicitly outside `verified_date_ranges` and remains `UNVERIFIED` (`session_type='UNKNOWN'`).
- **Missing circulars:** Official NSE annual holiday and Muhurat timing circulars for **2020, 2021, 2022, and 2023** (including `2020-02-01` Budget Saturday timings) were not returned in full by the web archive search and require manual supply or direct NSE archive retrieval before Phases 3 and 4.

---

## 3. Validation & Test Results

- **`NseMarketCalendar.from_json_file()` direct validation:** Loaded `config/nse_calendar.json` with 0 schema, duplicate, or timing errors; verified `2023-12-29` -> `UNVERIFIED`, `2024-01-20` -> `REGULAR/VERIFIED`, `2024-01-22` -> `HOLIDAY/VERIFIED`, `2024-11-01` -> `MUHURAT 18:00–19:00`, `2025-10-21` -> `MUHURAT 13:45–14:45`, `2026-11-08` -> `MUHURAT 14:20–15:30`, and `2026-12-03` -> `REGULAR/VERIFIED`.
- **L5/L6 Calendar, Session-Integrity & Readiness Tests** (`tests.test_nse_calendar`, `tests.test_session_integrity`, `tests.test_research_coverage_readiness`): **35/35 passed** (0.277s).
- **Read-Only PostgreSQL L6 Readiness Check (`2026-12-03` to `2026-12-08`):** Both `1m` (`1,447` rows) and `5m` (`289` rows) transitioned from `UNVERIFIED` to **`READY_WITH_LIMITATIONS ('partial_sessions=1',)`** (`complete_sessions=3, partial_sessions=1, unverified_dates=0`).

---

## 4. Exact Backfill Execution Plan (Phases 1 & 2: `2024-01-01` to `2026-12-08`)

- **Instrument:** `NSE:NIFTY 50` (token `256265`), `volume_status = 'UNAVAILABLE'`.
- **Provider Constraints (`kite.trade` & `src/integrations/kite/historical.py`):**
  - `MAX_CHUNK_DAYS = 60` for both `1m` (`minute`, Kite max 60 days) and `5m` (`5minute`, Kite max 100 days).
  - `DEFAULT_MIN_REQUEST_INTERVAL = 0.35s` (~2.86 req/s, safely below 3 req/s cap); `DEFAULT_MAX_RETRIES = 2`, `1.0s` backoff.
- **Phase 1 (`2024–2026`, `5m`):**
  - ~1,073 calendar days -> `18` chunks (60-day windows) -> ~735 trading sessions -> **~55,125 expected `5m` rows**.
- **Phase 2 (`2024–2026`, `1m`):**
  - ~1,073 calendar days -> `18` chunks (60-day windows) -> ~735 trading sessions -> **~275,625 expected `1m` rows**.
- **Existing Coverage & Precedence:**
  - `2026-12-03`–`2026-12-08` (`1,447` `1m`, `289` `5m`) are preserved via `PostgresMarketDataRepository.save_bars_with_outcomes()` (`_UPSERT_BAR_RETURNING` enforces `kite_historical` precedence and primary-key `(symbol, timeframe, bar_time)` deduplication).
- **Restart/Resume & Progress Tracking:**
  - Persist a chunk-level JSON checkpoint after each 60-day window (`completed`, `failed`, `row_count`); on `KiteSessionExpiredError` or network failure, halt cleanly and resume from the next pending chunk.
- **PostgreSQL Storage Impact:** ~330,750 total rows for Phases 1+2 (~55–80 MB heap + index).

---

## 5. Resource-Limit & Dataset-Partitioning Plan

- `ExecutionResourceLimits.max_dataset_rows` defaults to **`250,000`**.
- **Phase 1 (`5m`, ~55,125 rows):** Fits comfortably in a single `ResearchDataset` (`55,125 < 250,000`).
- **Phase 2 (`1m`, ~275,625 rows):** Slightly exceeds `250,000` across the full 3-year span. Partition `1m` research datasets by **annual or semi-annual windows** (e.g., `2024`, `2025`, `2026` — ~90,000 rows/year) or chronological exploratory/confirmation splits (`2024–2025` vs `2026`), keeping each run well below `250,000` rows without modifying L7 defaults.

---

## 6. Risks, Limitations, and Unresolved Questions

1. **Kite `1m` Retention Check:** Actual earliest `1m` date served by Kite Connect for token `256265` must be observed during Phase 2 execution.
2. **DR Saturday Switchover Break (`2024-03-02`, `2024-05-18`):** `CalendarEntry` stores one `[09:15, 12:30]` window; L6 session integrity will flag the `10:00–11:30` DR switchover gap as `PARTIAL_SESSION`/`MISSING_DATA` unless accounted for in notes/exclusions.
3. **Partial `2026-12-08` Session:** Reconcile `2026-12-08` (`14:36–15:29`) during Phase 1/2 if market has closed.

---

## 7. Git Isolation Audit

- Frozen L4 (`bf89b0b`), L5 (`d679a4b`), L6 (`4502356`), and L7 (`17e3802`) source files and tests remain **100% untouched**.
- Only `config/nse_calendar.json` (modified) and the L8 planning docs (`L8_0_...`, `L8_1_...`, `L8_1A_...`, `L8_1B_...`) exist as pending changes.

---

## 8. Readiness Recommendation

**READY FOR PHASE 1 (`2024–2026`, `5m` Backfill).**
`config/nse_calendar.json` is validated, L5/L6 tests pass (`35/35`), L6 readiness is active (`READY_WITH_LIMITATIONS` on the existing 4-day window), and the 60-day chunked, checkpointed backfill design preserves all L4–L7 guarantees. Awaiting your explicit authorization to run Phase 1.
