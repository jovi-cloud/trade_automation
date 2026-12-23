# L8.2B: Calendar Exception Correction & Phase 2 Readiness Report

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)

---

## 1. Calendar Correction Evidence (`2024-11-20`)
- **Date corrected:** `2024-11-20` (Wednesday)
- **Previous classification:** Implicit `REGULAR` (`75` expected bars)
- **Updated classification:** `HOLIDAY` (`VERIFIED`) in [config/nse_calendar.json](file:///c:/Users/jovin/Projects/ai_trading_desk/config/nse_calendar.json) (`53` total entries; all other `52` entries unchanged; `2024–2026` verified range preserved; `2020–2023` remain `UNVERIFIED`).
- **Official NSE Evidence:**
  - **Circular Ref:** `NSE/CMTR/64960` (Circular Ref. No: `154/2024`), published `2024-11-08`, partial modification to `NSE/CMTR/59722`.
  - **Reason:** Maharashtra Assembly General Elections trading holiday across Capital Market, F&O, and Emerge segments.
  - **Direct URL status:** `direct URL unresolved` (not constructed from circular number).

---

## 2. Validation & Updated `5m` L6 Readiness
- **L5/L6 Calendar, Session-Integrity & Readiness Tests** (`tests.test_nse_calendar`, `tests.test_session_integrity`, `tests.test_research_coverage_readiness`): **35/35 passed** (0.367s).
- **Updated `5m` L6 Readiness (`2024-01-01` to `2026-12-09`):**
  - `verified_trading_sessions = 730` (down from `731`)
  - `complete_sessions = 723` (`54,162` bars)
  - `missing_data_sessions = 7` (down from `8`; `2024-11-20` is now counted in `verified_non_trading_dates = 344`)
  - **Status:** **`READY_WITH_LIMITATIONS ('missing_data_sessions=7',)`** — remaining `7` are the `6` weekend special/Muhurat sessions and `2024-11-01` evening Muhurat filtered by frozen L4 `_is_regular_nse_open()`.

---

## 3. Phase 2 (`1m`) Preflight Findings & Execution Plan
- **Scope:** `NSE:NIFTY 50` (token `256265`), `1m` (`minute`), `2024-01-01` through `2026-12-09`.
- **Existing `1m` DB Coverage:** `1,447` rows (`2026-12-03 09:15 IST` to `2026-12-08 14:36 IST`; `1,446` `kite_historical` + `1` `kite_websocket`).
- **Kite `1m` Availability Probe:** Read-only probe of `2024-01-01`–`2024-01-05` returned **`1,875` `1m` bars** (`5 × 375`, `2024-01-01 09:15:00+05:30` to `2024-01-05 15:29:00+05:30`, `volume_status = UNAVAILABLE`).
- **Request Limits & Throttling:** `MAX_CHUNK_DAYS = 60`, `DEFAULT_MIN_REQUEST_INTERVAL = 0.35s` (`18` sequential 60-day chunks, ~18 API calls).
- **Expected Row Count:** `723` regular/afternoon-Muhurat sessions × `375` bars ≈ **`271,125` `1m` rows** (`~269,678` new inserts + `1,446` skipped + `1` `kite_websocket` -> `kite_historical` upgrade on `2026-12-03`–`2026-12-08`, plus any `2026-12-09` session bars).
- **Restartability & Precedence:** Chunk-level JSON checkpoint + `PostgresMarketDataRepository.save_bars_with_outcomes()` preserves primary-key uniqueness, `kite_historical` precedence, and `VOLUME_UNAVAILABLE`.
- **Dataset Partitioning Plan (`250,000`-Row Limit):**
  - Because `~271,125` `1m` rows exceeds L7.4's default `ExecutionResourceLimits.max_dataset_rows = 250,000`, L8 `1m` `ResearchDataset`s will be partitioned into **annual windows** (`2024`: ~90k rows, `2025`: ~93k rows, `2026`: ~88k rows) or **2-year exploratory (`2024–2025`, ~183k rows) vs 1-year confirmation (`2026`, ~88k rows)** splits, keeping every dataset safely under `250,000` rows.

---

## 4. Git Isolation Audit
- `git diff --stat 17e3802 -- src/ tests/` is empty: zero frozen L4–L7 source files or tests were modified.
- Existing `5m` candles (`54,162` rows) and `1m` candles (`1,447` rows) in PostgreSQL were not modified; no `1m` backfill was started; no Git commits were made.

**Recommendation:** Ready to begin Phase 2 (`2024–2026`, `1m` backfill) upon your explicit approval.
