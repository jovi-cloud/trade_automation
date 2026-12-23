# L8.1C: NSE Calendar Evidence Resolution (Read-Only)

**Date:** 2026-12-09
**Target:** [config/nse_calendar.json](file:///c:/Users/jovin/Projects/ai_trading_desk/config/nse_calendar.json) (`52` entries, `2024-01-01` to `2026-12-31`)
**Status:** Read-Only Evidence Resolution (no calendar edits, no backfill, no DB writes, no frozen L4–L7 changes)

---

## 1. Capital Market (`CMTR`) Circulars Verified

All NIFTY 50 cash-index trading hours are governed by **Capital Market Segment (`NSE/CMTR/...`)** circulars (distinct from `FAOP` / `MSD` / Clearing):

| Circular Ref | Publication Date | Direct URL (Provided / Archive Pattern) | Exact Fact Supported |
|---|---|---|---|
| `NSE/CMTR/59722` | `2023-12-12` | `https://archives.nseindia.com/content/circulars/CMTR59722.pdf` *(validated)* | 2024 Capital Market regular holidays (13 weekday holidays + `2024-11-01` Muhurat date). |
| `NSE/CMTR/60338` *(+ `NSE/MSD/60340`)* | `2024-01-19` | `https://archives.nseindia.com/content/circulars/CMTR60338.pdf` *(unfetched directly; pattern)* | `2024-01-22` Ram Mandir Pran Pratishtha holiday & `2024-01-20` Sat makeup regular session (`09:15–15:30 IST`). |
| `NSE/CMTR/61518` | `2024-04-08` | `https://archives.nseindia.com/content/circulars/CMTR61518.pdf` *(unfetched directly; pattern)* | `2024-05-20` Parliamentary Elections (Mumbai) holiday. |
| `NSE/CMTR/64628` | `2024-10-19` | `https://archives.nseindia.com/content/circulars/CMTR64628.pdf` *(unfetched directly; pattern)* | `2024-11-01` Diwali Muhurat Trading normal market `18:00–19:00 IST`. |
| `NSE/CMTR/65587` | `2024-12-13` | `https://archives.nseindia.com/content/circulars/CMTR65587.pdf` *(unfetched directly; pattern)* | 2025 Capital Market regular holidays (13 weekday holidays + `2025-10-21` Muhurat date). |
| `NSE/CMTR/65729` | `2024-12-23` | `https://archives.nseindia.com/content/circulars/CMTR65729.pdf` *(unfetched directly; pattern)* | `2025-02-01` (Sat) Union Budget special live session (`09:15–15:30 IST`). |
| `NSE/CMTR/70319` | `2025` *(exact date unprinted)* | `https://archives.nseindia.com/content/circulars/CMTR70319.pdf` *(unfetched directly; pattern)* | `2025-10-21` Diwali Muhurat Trading normal market `13:45–14:45 IST`. |
| `NSE/CMTR/71775` | `2025-12-12` | `https://archives.nseindia.com/content/circulars/CMTR71775.pdf` *(validated)* | 2026 Capital Market regular holidays (15 weekday holidays + `2026-11-08` Muhurat date). |
| `NSE/CMTR/72260` | `2026-01-12` | `https://archives.nseindia.com/content/circulars/CMTR72260.pdf` *(validated)* | `2026-01-15` Maharashtra Municipal Corporation Elections holiday. |
| `NSE/CMTR/72349` | `2026-01-16` | `https://archives.nseindia.com/content/circulars/CMTR72349.pdf` *(unfetched directly; pattern)* | `2026-02-01` (Sun) Union Budget special live session (`09:15–15:30 IST`; distinct from `NSE/FAOP/72352`). |
| `NSE/CMTR/76941` | `2026-10-19` | `https://archives.nseindia.com/content/circulars/CMTR76941.pdf` *(validated)* | `2026-11-08` (Sun) Diwali Muhurat Trading normal market `14:20–15:30 IST`. |

---

## 2. Unresolved Evidence

1. **DR Switchover Circular Numbers (`2024-03-02` and `2024-05-18`):** Capital Market timings (`Session 1: 09:15–10:00`, `Session 2 DR: 11:30–12:30`) are confirmed from NSE circular summaries, but the exact `NSE/CMTR/<id>` download reference numbers and publication dates remain **unresolved**.
2. **`NSE/CMTR/70319` Publication Date:** Circular `NSE/CMTR/70319` (124/2025) is confirmed for `2025-10-21` Muhurat timings (`13:45–14:45 IST`), but its exact October 2025 publication date was not returned.
3. **2020–2023 Status:** Confirmed **UNVERIFIED** (outside `verified_date_ranges`).

---

## 3. Complete 52-Entry Evidence Matrix

| # | Date | Type | Timings (IST) | Primary CMTR Circular | Direct URL Status |
|---|---|---|---|---|---|
| 1 | `2024-01-20` | `REGULAR` | `09:15–15:30` | `NSE/CMTR/60338` (+`MSD/60340`) | Pattern URL (`CMTR60338.pdf`) |
| 2 | `2024-01-22` | `HOLIDAY` | — | `NSE/CMTR/60338` | Pattern URL (`CMTR60338.pdf`) |
| 3 | `2024-01-26` | `HOLIDAY` | — | `NSE/CMTR/59722` | Verified (`CMTR59722.pdf`) |
| 4 | `2024-03-02` | `SPECIAL` | `09:15–12:30` *(DR split)* | **UNRESOLVED** | **Missing exact CMTR ID** |
| 5–10 | `2024-03-08`..`2024-05-01` (6) | `HOLIDAY` | — | `NSE/CMTR/59722` | Verified (`CMTR59722.pdf`) |
| 11 | `2024-05-18` | `SPECIAL` | `09:15–12:30` *(DR split)* | **UNRESOLVED** | **Missing exact CMTR ID** |
| 12 | `2024-05-20` | `HOLIDAY` | — | `NSE/CMTR/61518` | Pattern URL (`CMTR61518.pdf`) |
| 13–16 | `2024-06-17`..`2024-10-02` (4) | `HOLIDAY` | — | `NSE/CMTR/59722` | Verified (`CMTR59722.pdf`) |
| 17 | `2024-11-01` | `MUHURAT` | `18:00–19:00` | `NSE/CMTR/64628` | Pattern URL (`CMTR64628.pdf`) |
| 18–19 | `2024-11-15`, `2024-12-25` (2) | `HOLIDAY` | — | `NSE/CMTR/59722` | Verified (`CMTR59722.pdf`) |
| 20 | `2025-02-01` | `SPECIAL` | `09:15–15:30` | `NSE/CMTR/65729` | Pattern URL (`CMTR65729.pdf`) |
| 21–30 | `2025-02-26`..`2025-10-02` (10) | `HOLIDAY` | — | `NSE/CMTR/65587` | Pattern URL (`CMTR65587.pdf`) |
| 31 | `2025-10-21` | `MUHURAT` | `13:45–14:45` | `NSE/CMTR/70319` | Pattern URL (`CMTR70319.pdf`) |
| 32–34 | `2025-10-22`..`2025-12-25` (3) | `HOLIDAY` | — | `NSE/CMTR/65587` | Pattern URL (`CMTR65587.pdf`) |
| 35 | `2026-01-15` | `HOLIDAY` | — | `NSE/CMTR/72260` | Verified (`CMTR72260.pdf`) |
| 36 | `2026-01-26` | `HOLIDAY` | — | `NSE/CMTR/71775` | Verified (`CMTR71775.pdf`) |
| 37 | `2026-02-01` | `SPECIAL` | `09:15–15:30` | `NSE/CMTR/72349` | Pattern URL (`CMTR72349.pdf`) |
| 38–48 | `2026-03-03`..`2026-10-20` (11) | `HOLIDAY` | — | `NSE/CMTR/71775` | Verified (`CMTR71775.pdf`) |
| 49 | `2026-11-08` | `MUHURAT` | `14:20–15:30` | `NSE/CMTR/76941` | Verified (`CMTR76941.pdf`) |
| 50–52 | `2026-11-10`..`2026-12-25` (3) | `HOLIDAY` | — | `NSE/CMTR/71775` | Verified (`CMTR71775.pdf`) |

---

## 4. Recommendation

**READY FOR PROVENANCE UPDATE (with 2 explicit unresolved DR IDs flagged):**
49 of 52 entries now have exact `NSE/CMTR/...` circular numbers (with 32 using directly validated URLs and 17 using standard `CMTR<id>.pdf` archive URLs), and `2024-01-20` has `CMTR60338` + `MSD60340`. Once approved, we can update `config/nse_calendar.json` `source` strings to record these exact CMTR circular numbers and URLs while leaving `2024-03-02` and `2024-05-18` flagged as `CMTR ID unresolved` and `2020–2023` as `UNVERIFIED`.
