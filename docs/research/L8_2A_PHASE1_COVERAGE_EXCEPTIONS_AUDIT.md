# L8.2A: Phase 1 Coverage Exceptions Audit (Read-Only)

**Date:** 2026-12-09
**Scope:** Investigation of the `8` `missing_data_sessions` reported by L6 `HistoricalCoverageAnalyzer` (`2024-01-01` to `2026-12-09`, `5m`).
**Status:** Read-Only Audit (no calendar edits, no L4–L7 code changes, no DB writes, no API calls).

---

## 1. Executive Summary

- **Genuine missing-data sessions on regular weekday trading days:** **`0`** (all `723` regular + afternoon-Muhurat weekday sessions are `100%` complete).
- **Calendar classification / missing-holiday exception:** **`1`** (`2024-11-20` — verified NSE Maharashtra Assembly Election holiday not yet listed in `config/nse_calendar.json`).
- **L4 ingestion regular-hours/weekday filter exceptions:** **`7`** (`2024-11-01` evening Muhurat + `6` weekend special/Muhurat sessions). Frozen L4 `src/integrations/kite/historical.py` (`_is_regular_nse_open`) rejects `weekday() >= 5` and timestamps outside `09:15–15:25 IST` (`5m`) / `09:15–15:29 IST` (`1m`).
- **L6 readiness calculation:** L6 `HistoricalCoverageAnalyzer` and `MarketSessionIntegrityChecker` are calculating sessions **correctly** against `config/nse_calendar.json` (except `2024-11-20`, which needs a `HOLIDAY` entry, and DR Saturdays `2024-03-02` / `2024-05-18`, where a single `[09:15, 12:30]` window expects `39` bars rather than `21` across the two DR sub-sessions).

---

## 2. All Eight Exception Dates

| Date | Day | Calendar Type / Status | Official NSE Schedule | Expected (`5m`) | Observed (`5m`) | Root Cause Classification |
|---|---|---|---|---:|---:|---|
| `2024-11-20` | Wed | `REGULAR` / `VERIFIED` | **Trading Holiday** (Maharashtra Assembly General Elections; partial mod to `NSE/CMTR/59722`) | `75` | `0` | **Missing Holiday in Calendar** (should be `HOLIDAY`, `0` expected) |
| `2024-11-01` | Fri | `MUHURAT` / `VERIFIED` | Diwali Muhurat (`18:00–19:00 IST`, `NSE/CMTR/64628`) | `12` | `0` | **L4 Window Filter** (`_is_regular_nse_open` drops `> 15:25 IST`) |
| `2024-01-20` | Sat | `REGULAR` / `VERIFIED` | Sat makeup regular session (`09:15–15:30 IST`, `NSE/CMTR/60338` & `NSE/MSD/60340`) | `75` | `0` | **L4 Weekday Filter** (`_is_regular_nse_open` drops `weekday >= 5`) |
| `2024-03-02` | Sat | `SPECIAL` / `VERIFIED` | Sat DR switchover (`09:15–10:00` + `11:30–12:30 IST` = `21` active bars; L6 models `[09:15, 12:30]` = `39`) | `39` | `0` | **L4 Weekday Filter** (`weekday >= 5`) + single-window DR modeling |
| `2024-05-18` | Sat | `SPECIAL` / `VERIFIED` | Sat DR switchover (`09:15–10:00` + `11:30–12:30 IST` = `21` active bars; L6 models `[09:15, 12:30]` = `39`) | `39` | `0` | **L4 Weekday Filter** (`weekday >= 5`) + single-window DR modeling |
| `2025-02-01` | Sat | `SPECIAL` / `VERIFIED` | Sat Union Budget session (`09:15–15:30 IST`, `NSE/CMTR/65729`) | `75` | `0` | **L4 Weekday Filter** (`_is_regular_nse_open` drops `weekday >= 5`) |
| `2026-02-01` | Sun | `SPECIAL` / `VERIFIED` | Sun Union Budget session (`09:15–15:30 IST`, `NSE/CMTR/72349`) | `75` | `0` | **L4 Weekday Filter** (`_is_regular_nse_open` drops `weekday >= 5`) |
| `2026-11-08` | Sun | `MUHURAT` / `VERIFIED` | Sun Diwali Muhurat (`14:20–15:30 IST`, `NSE/CMTR/76941`) | `14` | `0` | **L4 Weekday Filter** (`_is_regular_nse_open` drops `weekday >= 5`) |

---

## 3. Root-Cause Breakdown
- **Genuine missing data (regular weekday sessions):** `0`
- **Calendar holiday omission:** `1` (`2024-11-20`)
- **L4 `_is_regular_nse_open` filter (weekend / evening Muhurat):** `7` (`2024-11-01`, `2024-01-20`, `2024-03-02`, `2024-05-18`, `2025-02-01`, `2026-02-01`, `2026-11-08`)

---

## 4. Recommendation for Phase 2 (`1m`) Readiness

1. **Phase 2 (`2024–2026`, `1m`) is READY TO PROCEED** from a data-pipeline standpoint: the exact same `723` regular + afternoon-Muhurat weekday sessions are expected to backfill cleanly (`0` genuine weekday gaps observed in Phase 1).
2. **Optional pre-Phase-2 or post-Phase-2 calendar hygiene:** Add `2024-11-20` (`HOLIDAY`, Maharashtra Assembly General Elections) to `config/nse_calendar.json` in a dedicated calendar update step so L6 does not count `2024-11-20` as a missing-data session.
3. **Preserve frozen L4 `_is_regular_nse_open` behaviour:** Do not modify frozen L4 `historical.py` without explicit approval; document the `7` weekend/evening-Muhurat sessions as a known `READY_WITH_LIMITATIONS` boundary for L8 research.
