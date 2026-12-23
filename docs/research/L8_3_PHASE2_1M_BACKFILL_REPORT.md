# L8.3: Phase 2 NIFTY 50 One-Minute Historical Backfill Report

**Date:** 2026-12-09
**Project:** `C:\Users\jovin\Projects\ai_trading_desk`
**Frozen Baselines:** L4 (`bf89b0b`) | L5 (`d679a4b`) | L6 (`4502356`) | L7 (`17e3802`)
**Scope:** `NSE:NIFTY 50` (token `256265`), `1m` (`minute`), `2024-01-01` through `2026-12-09`

---

## 1. Preflight Findings
- **Kite Session & DB:** Session verified valid; `trading_desk` DB and `NIFTY` (`NSE`, `is_active = True`) verified.
- **Existing `1m` DB Coverage:** `1,447` rows (`2026-12-03 09:15 IST` to `2026-12-08 14:36 IST`; `1,446` `kite_historical` + `1` `kite_websocket`).
- **Kite `1m` Probe (`2024-01-01`–`2024-01-05`):** Returned `1,875` `1m` bars (`2024-01-01 09:15:00+05:30` to `2024-01-05 15:29:00+05:30`, `volume_status = UNAVAILABLE`).
- **Provider Config:** `MAX_CHUNK_DAYS = 60`, `DEFAULT_MIN_REQUEST_INTERVAL = 0.35s`.

---

## 2. Execution Statistics (`18` 60-Day Chunks)
- **API calls / retries / failures:** `18` historical API calls, `0` retries, `0` failures.
- **Total candles downloaded:** `270,804`
- **New rows inserted:** `269,357`
- **Rows upgraded (`kite_websocket` -> `kite_historical`):** `1`
- **Rows skipped (already present `kite_historical`):** `1,446`
- **Database insertion errors:** `0`

---

## 3. Post-Ingestion Database Coverage & Quality (`1m`)
- **Total `1m` rows:** `270,804` (`2024-01-01 09:15:00 IST` to `2026-12-09 15:29:00 IST`, `723` trading dates).
- **Duplicate primary keys:** `0`
- **Incomplete rows (`is_complete = false`):** `0`
- **Source distribution:** `270,804` `kite_historical` (`0` `kite_websocket`).
- **Volume status:** `270,804` `UNAVAILABLE` (preserved; no fabricated volume).
- **`5m` dataset isolation:** Untouched (`54,162` rows, `2024-01-01`–`2026-12-09`).

---

## 4. Annual Research Dataset Partitioning & L6 Readiness (`<= 250,000` Limit)

Because the combined 3-year `1m` dataset (`270,804` rows) exceeds L7.4's default `ExecutionResourceLimits.max_dataset_rows = 250,000`, `1m` research datasets are partitioned by calendar year (without raising the global limit or creating overlapping leakage splits):

| Dataset Label | L6 `dataset_id` | Date Range | Rows (`<= 250k`) | Verified Trading / Complete / Missing | L6 Readiness |
|---|---|---|---:|---|---|
| `NIFTY_1M_2024` | `nifty-1m-9d0027775766df28` | `2024-01-01`–`2024-12-31` | `91,869` (OK) | `249` / `244` / `5` | `READY_WITH_LIMITATIONS ('missing_data_sessions=5',)` |
| `NIFTY_1M_2025` | `nifty-1m-75a409d85d0e45e6` | `2025-01-01`–`2025-12-31` | `92,685` (OK) | `249` / `248` / `1` | `READY_WITH_LIMITATIONS ('missing_data_sessions=1',)` |
| `NIFTY_1M_2026` | `nifty-1m-112e77b381f6c5e2` | `2026-01-01`–`2026-12-09` | `86,250` (OK) | `232` / `230` / `2` | `READY_WITH_LIMITATIONS ('missing_data_sessions=2',)` |
| *Combined `1m`* | *(coverage only)* | `2024-01-01`–`2026-12-09` | `270,804` (>250k) | `730` / `722` / `8` | `READY_WITH_LIMITATIONS ('missing_data_sessions=8',)` |

*(Future cross-year research splits, e.g. `2024–2025` exploratory vs `2026` confirmation, can be constructed as non-overlapping chronological splits via `2024` + `2025` <= `184,554` rows vs `2026` `86,250` rows, both within `250,000`.)*

---

## 5. Missing-Session & Gap Breakdown (`1m`)
- **Weekend / Evening-Muhurat L4 filter (`7` dates, `0` bars):** `2024-01-20` (Sat), `2024-03-02` (Sat), `2024-05-18` (Sat), `2024-11-01` (Fri Muhurat `18:00–19:00`), `2025-02-01` (Sat), `2026-02-01` (Sun), `2026-11-08` (Sun).
- **Genuine 1-minute intra-session gap (`1` date):** `2024-04-23` (Tue) has `369/375` `1m` bars (`6` `1m` bars absent; `5m` on `2024-04-23` had `75/75`).

---

## 6. Unresolved Limitations & Git Isolation Audit
- `VOLUME_UNAVAILABLE` remains in effect for all `270,804` `1m` bars; Domain 8 (VWAP) remains blocked.
- `2020–2023` remains `UNVERIFIED` and uncollected.
- `git diff --stat 17e3802 -- src/ tests/` is empty: zero frozen L4–L7 source files or tests were modified. No research experiments were run and no Git commits were made.
